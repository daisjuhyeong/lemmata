"""A local fake of the parts of the Notion API Lemmata reads (S54): pages, block children (paginated), databases with their
data sources, and data source queries (paginated). Bearer TOKEN only; objects not in `shared` answer 404 object_not_found.
`fake.requests` records (method, path); any write method answers 405 and is recorded, so a test can assert none happened."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

TOKEN = "ntn_FAKENOTIONSECRETfakenotionsecret12345"


def rt(text, **ann):
    return [{"type": "text", "plain_text": text, "text": {"content": text}, "annotations": ann, "href": None}]


def block(bid, kind, text=None, children=None, **extra):
    b = {"object": "block", "id": bid, "type": kind, "has_children": bool(children), kind: dict(extra)}
    if text is not None:
        b[kind]["rich_text"] = rt(text)
    return b, children or []


class FakeNotion:
    def __init__(self, page_size=2):
        self.page_size = page_size      # small, so that pagination is exercised
        self.pages, self.children, self.databases, self.sources = {}, {}, {}, {}
        self.shared = set()
        self.edited, self.tick = {}, 0      # row page id -> last_edited_time; bumped when its values or its body change
        self.row_vals = {}
        self.requests = []
        self.fail = None                # (status, code) to answer every request with
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.srv.daemon_threads = True
        self.url = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()

    # --- building the workspace
    def add_page(self, pid, title, blocks, share=True):
        self.pages[pid] = {"object": "page", "id": pid, "properties": {"title": {"type": "title", "title": rt(title)}}}
        self.set_blocks(pid, blocks)
        if share:
            self.shared.add(pid)

    def _bump(self, rid):
        self.tick += 1
        self.edited[rid] = "2026-12-14T03:%02d:%02d.000Z" % (self.tick // 60 % 60, self.tick % 60)

    def set_blocks(self, parent, blocks, top=True):
        """blocks: list of (block, children) as returned by block()."""
        if top and any(parent == r["id"] for ds in self.sources.values() for r in ds["rows"]):
            self._bump(parent)
        self.children[parent] = []
        for b, kids in blocks:
            self.children[parent].append(b)
            if kids:
                self.set_blocks(b["id"], kids, top=False)

    def add_table(self, dbid, title, dsid, schema, rows, share=True):
        """schema: {name: type}; rows: [(row id, {name: value})] with plain python values."""
        self.databases[dbid] = {"object": "database", "id": dbid, "title": rt(title), "data_sources": [{"id": dsid, "name": title}]}
        self.sources[dsid] = {"object": "data_source", "id": dsid, "title": rt(title), "properties": {n: {"type": t} for n, t in schema.items()}, "rows": []}
        self.set_rows(dsid, rows)
        if share:
            self.shared.add(dbid)

    def set_rows(self, dsid, rows):
        schema = self.sources[dsid]["properties"]
        out = []
        for i, (rid, vals) in enumerate(rows):
            props = {}
            for n, p in schema.items():
                t, v = p["type"], vals.get(n)
                if t == "title" or t == "rich_text":
                    props[n] = {"type": t, t: rt(v or "")}
                elif t == "select":
                    props[n] = {"type": t, t: {"name": v} if v else None}
                elif t == "multi_select":
                    props[n] = {"type": t, t: [{"name": x} for x in v or []]}
                elif t == "number":
                    props[n] = {"type": t, t: v}
                elif t == "checkbox":
                    props[n] = {"type": t, t: bool(v)}
                elif t == "last_edited_time":
                    props[n] = {"type": t, t: v or "2026-12-14T00:00:00.000Z"}
                else:
                    props[n] = {"type": t, t: v}
            if self.row_vals.get(rid) != vals:
                self.row_vals[rid] = dict(vals)
                self._bump(rid)
            self.children.setdefault(rid, [])
            out.append({"object": "page", "id": rid, "created_time": "2026-12-%02dT00:00:00.000Z" % (i + 1), "properties": props})
        self.sources[dsid]["rows"] = out

    # --- serving
    def _handler(self):
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, status, obj):
                data = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _nf(self):
                self._send(404, {"object": "error", "status": 404, "code": "object_not_found", "message": "Could not find object."})

            def _auth(self):
                fake.requests.append((self.command, self.path))
                if fake.fail:
                    self._send(fake.fail[0], {"object": "error", "status": fake.fail[0], "code": fake.fail[1], "message": "failing"})
                    return False
                if self.headers.get("Authorization") != "Bearer " + TOKEN:
                    self._send(401, {"object": "error", "status": 401, "code": "unauthorized", "message": "API token is invalid."})
                    return False
                if not self.headers.get("Notion-Version"):
                    self._send(400, {"object": "error", "status": 400, "code": "missing_version", "message": "Notion-Version header failed validation"})
                    return False
                return True

            def _page(self, items, cursor):
                i = int(cursor or 0)
                chunk = items[i:i + fake.page_size]
                more = i + fake.page_size < len(items)
                return {"object": "list", "results": chunk, "has_more": more, "next_cursor": str(i + fake.page_size) if more else None}

            def _owner_shared(self, bid):
                """A block is readable when the page or database it sits in is shared (walk up the tree)."""
                if bid in fake.shared:
                    return True
                for d in fake.databases.values():      # a row of a shared table is a page the integration can read
                    if d["id"] in fake.shared and any(r["id"] == bid for r in fake.sources[d["data_sources"][0]["id"]]["rows"]):
                        return True
                for parent, kids in fake.children.items():
                    if any(k["id"] == bid for k in kids):
                        return self._owner_shared(parent)
                return False

            def do_GET(self):
                if not self._auth():
                    return
                u = urlsplit(self.path)
                parts = [x for x in u.path.split("/") if x]
                q = parse_qs(u.query)
                if parts[:2] == ["v1", "pages"] and len(parts) == 3:
                    pg = fake.pages.get(parts[2])
                    return self._send(200, pg) if pg and self._owner_shared(parts[2]) else self._nf()
                if parts[:2] == ["v1", "blocks"] and len(parts) == 4 and parts[3] == "children":
                    if parts[2] not in fake.children or not self._owner_shared(parts[2]):
                        return self._nf()
                    return self._send(200, self._page(fake.children[parts[2]], (q.get("start_cursor") or [None])[0]))
                if parts[:2] == ["v1", "databases"] and len(parts) == 3:
                    db = fake.databases.get(parts[2])
                    return self._send(200, db) if db and (parts[2] in fake.shared) else self._nf()
                if parts[:2] == ["v1", "data_sources"] and len(parts) == 3:
                    ds = fake.sources.get(parts[2])
                    if not ds or not any(d["data_sources"][0]["id"] == parts[2] and d["id"] in fake.shared for d in fake.databases.values()):
                        return self._nf()
                    return self._send(200, {k: v for k, v in ds.items() if k != "rows"})
                self._nf()

            def do_POST(self):
                if not self._auth():
                    return
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
                parts = [x for x in urlsplit(self.path).path.split("/") if x]
                if parts[:2] == ["v1", "data_sources"] and len(parts) == 4 and parts[3] == "query":
                    ds = fake.sources.get(parts[2])
                    if not ds or not any(d["data_sources"][0]["id"] == parts[2] and d["id"] in fake.shared for d in fake.databases.values()):
                        return self._nf()
                    rows = [dict(r, last_edited_time=fake.edited.get(r["id"])) for r in ds["rows"]]
                    return self._send(200, self._page(rows, body.get("start_cursor")))
                self._send(405, {"object": "error", "status": 405, "code": "invalid_request", "message": "write"})

            def do_PATCH(self):
                fake.requests.append((self.command, self.path))
                self._send(405, {})

            do_PUT = do_DELETE = do_PATCH

        return H
