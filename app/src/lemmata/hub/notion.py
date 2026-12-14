"""Notion as a read-only source (S54). The hub's owner pastes a Notion internal-integration token (kept 0600 in hub/notion.json,
like the Overleaf token, sent only in the Authorization header, scrubbed from every message) and links one Notion page to a
project. At each sync the hub reads that page, its sub-pages and its tables through the Notion API, writes them as plain text
into the project's `notion/` folder (a small git repository on this computer) and commits only when something changed.
Lemmata never writes to Notion: the client below only issues GET requests and the read-only POST of a table query."""
from __future__ import annotations

import json
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from lemmata.engine import notion as notionmod

from .config import read_json, write_private

NOTION_API = "https://api.notion.com"
NOTION_VERSION = "2025-09-03"      # data sources (databases hold one or more data sources); configurable as notion_version
ID_RE = re.compile(r"([0-9a-fA-F]{8})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{4})-?([0-9a-fA-F]{12})(?![0-9a-fA-F])")
HOSTS = ("notion.so", "www.notion.so", "app.notion.com", "notion.com", "www.notion.com")
BAD_LINK = "That is not a Notion page link. In Notion open the page, choose Share → Copy link, and paste it here."
MAX_BLOCKS = 20000         # per sync, all pages together (row pages that did not change are not read again)
MAX_DEPTH = 6              # nested blocks (toggles, lists, columns)
MAX_SUBPAGES = 30
SUBPAGE_LEVELS = 2
MAX_TABLES = 20
MAX_ROWS = 2000            # per table
MAX_CELL = 500
GAP = 0.34                 # seconds between requests: Notion allows about three a second
SKIP_TYPES = ("last_edited_time", "last_edited_by")      # change on every edit; they would make every sync a change


class NotionError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def parse_page(value):
    """A Notion page id (dashed uuid) from a page link (notion.so, app.notion.com/p/…), a database link or a bare id."""
    if not isinstance(value, str) or not value.strip() or len(value) > 1000:
        raise NotionError(400, "bad_request", BAD_LINK)
    v = value.strip()
    if "://" in v or "/" in v:
        if "://" not in v:
            v = "https://" + v
        u = urllib.parse.urlsplit(v)
        host = (u.hostname or "").lower()
        if u.scheme != "https" or u.username or u.password or u.port not in (None, 443):
            raise NotionError(400, "bad_request", BAD_LINK)
        if host not in HOSTS and not host.endswith(".notion.site"):
            raise NotionError(400, "bad_request", BAD_LINK)
        last = [x for x in u.path.split("/") if x]
        # ?p=<id> is a page opened in a side peek over a table: that page is the one being looked at
        m = ID_RE.search(urllib.parse.parse_qs(u.query).get("p", [""])[0]) or (ID_RE.search(last[-1]) if last else None)
        if not m:
            raise NotionError(400, "bad_request", BAD_LINK)
    else:
        m = ID_RE.fullmatch(v)
        if not m:
            raise NotionError(400, "bad_request", BAD_LINK)
    return "-".join(m.groups()).lower()


def scrub(text, token):
    text = str(text)
    return text.replace(token, "<token>") if token else text


class Notion:
    """Token store and a small read-only client."""

    def __init__(self, data, cfg):
        self.data, self.cfg = data, cfg
        self.calls = 0
        self._last = 0.0

    @property
    def path(self):
        return self.data.hub / "notion.json"

    def token(self):
        d = read_json(self.path, None)
        t = d.get("token") if isinstance(d, dict) else None
        return t if isinstance(t, str) and t else None

    def configured(self):
        return bool(self.token())

    def save(self, token):
        t = token.strip() if isinstance(token, str) else ""
        if not t or len(t) > 300 or re.search(r"\s|[\x00-\x1f\x7f]", t):
            raise NotionError(400, "bad_request", "Paste the integration's secret (it starts with ntn_ or secret_, no spaces).")
        write_private(self.path, json.dumps({"token": t}) + "\n")

    def remove(self):
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass

    def base(self):
        """https://api.notion.com, or (tests) a loopback URL set in config; anything else is ignored."""
        b = str(self.cfg.load().get("notion_api") or NOTION_API).rstrip("/")
        if b == NOTION_API or (urllib.parse.urlsplit(b).hostname or "") in ("127.0.0.1", "localhost"):
            return b
        return NOTION_API

    # --- requests
    def _req(self, method, path, body=None, token=None):
        token = token or self.token()
        if not token:
            raise NotionError(409, "notion_token_missing", "Save your Notion integration secret on the hub page first.")
        if method not in ("GET", "POST") or (method == "POST" and not path.endswith("/query")):
            raise NotionError(500, "read_only", "Lemmata only reads from Notion.")      # never anything that writes
        if self.calls >= MAX_BLOCKS // 4 + 500:
            raise NotionError(413, "notion_too_large", "The Notion page is too large to follow (more than %d blocks)." % MAX_BLOCKS)
        wait = GAP - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        url = self.base() + "/v1" + path
        data = json.dumps(body).encode() if body is not None else None
        hdr = {"Authorization": "Bearer " + token, "Notion-Version": str(self.cfg.load().get("notion_version") or NOTION_VERSION),
               "Accept": "application/json", "User-Agent": "lemmata-hub"}
        if data is not None:
            hdr["Content-Type"] = "application/json"
        for attempt in (0, 1):
            self._last = time.time()
            self.calls += 1
            try:
                with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=hdr, method=method), timeout=30) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                try:
                    err = json.loads(e.read().decode("utf-8", "replace"))
                except ValueError:
                    err = {}
                if e.code == 429 and attempt == 0:
                    try:
                        time.sleep(min(5.0, float(e.headers.get("Retry-After") or 1)))
                    except ValueError:
                        time.sleep(1)
                    continue
                raise self._error(e.code, err, token)
            except (urllib.error.URLError, OSError, ValueError) as e:
                raise NotionError(502, "notion_unavailable", "Notion is not reachable from the hub right now (%s); will retry at the next sync." % scrub(e, token)[:120])
        raise NotionError(429, "notion_rate_limited", "Notion is rate-limiting; will retry at the next sync.")

    @staticmethod
    def _error(status, err, token):
        code = err.get("code") if isinstance(err, dict) else None
        if status == 401:
            return NotionError(401, "notion_auth_failed", "Notion refused the integration secret. Make a new one at notion.so/my-integrations and paste it again.")
        if status in (403, 404) or code in ("object_not_found", "restricted_resource"):
            return NotionError(404, "notion_not_shared", "Notion did not show that page to Lemmata. In Notion open the page, choose ••• → Connections, and add your Lemmata integration.")
        if status == 429:
            return NotionError(429, "notion_rate_limited", "Notion is rate-limiting; will retry at the next sync.")
        if status == 400:
            return NotionError(400, "notion_bad_request", "Notion did not accept the request: %s" % scrub((err or {}).get("message") or "", token)[:200])
        return NotionError(502, "notion_unavailable", "Notion answered %s; will retry at the next sync." % status)

    def get(self, path):
        return self._req("GET", path)

    def query(self, path, body):
        return self._req("POST", path, body)

    def children(self, block_id):
        out, cursor = [], None
        while True:
            q = "?page_size=100" + ("&start_cursor=" + urllib.parse.quote(cursor) if cursor else "")
            r = self.get("/blocks/%s/children%s" % (block_id, q))
            out += r.get("results") or []
            if not r.get("has_more") or not r.get("next_cursor") or len(out) > MAX_BLOCKS:
                return out
            cursor = r["next_cursor"]


# ---------------------------------------------------------------- Notion objects -> text
def rich(rt):
    out = []
    for x in rt or []:
        t = x.get("plain_text")
        if t is None:
            t = ((x.get("text") or {}).get("content")) or ""
        if x.get("type") == "equation":
            t = "$%s$" % ((x.get("equation") or {}).get("expression") or t)
        a = x.get("annotations") or {}
        if t.strip():
            if a.get("code"):
                t = "`%s`" % t
            if a.get("bold"):
                t = "**%s**" % t
            if a.get("italic"):
                t = "*%s*" % t
            if a.get("strikethrough"):
                t = "~~%s~~" % t
        href = x.get("href")
        if href and x.get("type") == "text" and t.strip():
            t = "[%s](%s)" % (t, href)
        out.append(t)
    return "".join(out)


def plain(rt):
    return "".join((x.get("plain_text") or "") for x in rt or [])


def _date(d):
    if not isinstance(d, dict) or not d.get("start"):
        return ""
    return d["start"] + (" → " + d["end"] if d.get("end") else "")


def prop_text(p):
    """One property value as short text (the cell of the table copy)."""
    if not isinstance(p, dict):
        return ""
    t = p.get("type")
    v = p.get(t)
    if t in ("title", "rich_text"):
        s = plain(v)
    elif t == "number":
        s = "" if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v))
    elif t in ("select", "status"):
        s = (v or {}).get("name") or ""
    elif t == "multi_select":
        s = ", ".join(x.get("name") or "" for x in v or [])
    elif t == "date":
        s = _date(v)
    elif t == "checkbox":
        s = "yes" if v else "no"
    elif t in ("url", "email", "phone_number"):
        s = v or ""
    elif t == "people":
        s = ", ".join((x.get("name") or "someone") for x in v or [])
    elif t == "relation":
        s = "%d linked" % len(v or []) if v else ""
    elif t == "files":
        s = ", ".join(x.get("name") or "file" for x in v or [])
    elif t == "created_time":
        s = (v or "")[:10]
    elif t == "created_by":
        s = (v or {}).get("name") or ""
    elif t == "unique_id":
        s = ("%s-%s" % (v.get("prefix"), v.get("number")) if v.get("prefix") else str(v.get("number") or "")) if v else ""
    elif t == "formula":
        ft = (v or {}).get("type")
        fv = (v or {}).get(ft)
        s = _date(fv) if ft == "date" else ("yes" if fv else "no") if ft == "boolean" else "" if fv is None else str(fv)
    elif t == "rollup":
        rt = (v or {}).get("type")
        if rt == "array":
            s = ", ".join(prop_text(x) for x in (v.get("array") or []))
        elif rt == "date":
            s = _date(v.get("date"))
        else:
            s = "" if (v or {}).get(rt) is None else str(v.get(rt))
    elif t == "verification":
        s = (v or {}).get("state") or ""
    else:
        s = ""
    s = re.sub(r"\s+", " ", s).strip()
    return s[:MAX_CELL]


def title_of(obj):
    if obj.get("object") in ("database", "data_source"):
        return plain(obj.get("title")) or "Untitled table"
    for p in (obj.get("properties") or {}).values():
        if isinstance(p, dict) and p.get("type") == "title":
            return plain(p.get("title")) or "Untitled"
    return "Untitled"


def slug(t):
    s = re.sub(r"[^a-z0-9]+", "-", (t or "").lower()).strip("-")[:40]
    return s or "untitled"


def cell(s):
    return (s or "").replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


class Snapshot:
    """Reads one page tree from Notion and builds the files of the copy: {path: text}.

    S54 (founder, 2026-12-14): "in the individual pages, I have summarized the details of the models, which is very very
    important for taxonomy building". So every row of a table is also a page: its body is copied to rows/<table>/<row>.md.
    A row whose last_edited_time is the same as at the last look keeps the text already copied (`prev`, `edited`), so
    only rows that changed are read again."""

    def __init__(self, client, prev=None, edited=None, bodies=True):
        self.c = client
        self.prev = prev or {}           # path -> text of the copy as it is now
        self.edited = edited or {}       # row id -> last_edited_time seen when its body was copied
        self.seen = {}                   # row id -> last_edited_time now
        self.bodies = bodies
        self.files = {}
        self.blocks = 0
        self.subpages = []       # (id, title, level)
        self.tables = []         # database ids, in the order met
        self.warnings = []

    def build(self, page_id):
        try:
            root = self.c.get("/pages/%s" % page_id)
            kind = "page"
        except NotionError as e:
            if e.code != "notion_not_shared":
                raise
            root = self.c.get("/databases/%s" % page_id)       # the link may be a full-page table
            kind = "database"
        title = title_of(root)
        if kind == "database":
            self.tables.append(page_id)
            self.files["page.md"] = "# %s\n\n(A Notion table; its rows are in tables/.)\n" % title
        else:
            self.files["page.md"] = self.page_text(page_id, title, 0)
        done = set()
        i = 0
        while i < len(self.subpages):
            pid, ptitle, level = self.subpages[i]
            i += 1
            if pid in done:
                continue
            done.add(pid)
            self.files["pages/%s-%s.md" % (slug(ptitle), pid.replace("-", "")[:8])] = self.page_text(pid, ptitle, level)
        for dbid in list(dict.fromkeys(self.tables))[:MAX_TABLES]:
            self.table(dbid)
        if len(self.tables) > MAX_TABLES:
            self.warnings.append("Only the first %d tables are followed." % MAX_TABLES)
        return {"kind": kind, "title": title, "files": self.files, "warnings": self.warnings, "seen": self.seen}

    def page_text(self, pid, title, level):
        lines = ["# " + title, ""]
        self.render(self.c.children(pid), lines, 0, level)
        return "\n".join(lines).rstrip() + "\n"

    def render(self, blocks, lines, depth, level):
        num = 0
        for b in blocks:
            self.blocks += 1
            if self.blocks > MAX_BLOCKS:
                raise NotionError(413, "notion_too_large", "The Notion page is too large to follow (more than %d blocks)." % MAX_BLOCKS)
            t = b.get("type")
            v = b.get(t) or {}
            ind = "  " * depth
            num = num + 1 if t == "numbered_list_item" else 0
            kids = True
            if t in ("heading_1", "heading_2", "heading_3", "heading_4"):
                lines += ["#" * (int(t[-1]) + 1) + " " + rich(v.get("rich_text")), ""]
            elif t == "paragraph":
                txt = rich(v.get("rich_text"))
                lines.append(ind + txt if txt else "")
            elif t == "bulleted_list_item":
                lines.append(ind + "- " + rich(v.get("rich_text")))
            elif t == "numbered_list_item":
                lines.append(ind + "%d. " % num + rich(v.get("rich_text")))
            elif t == "to_do":
                lines.append(ind + "- [%s] " % ("x" if v.get("checked") else " ") + rich(v.get("rich_text")))
            elif t == "toggle":
                lines.append(ind + "▸ " + rich(v.get("rich_text")))
            elif t == "quote":
                lines.append(ind + "> " + rich(v.get("rich_text")))
            elif t == "callout":
                ic = (v.get("icon") or {}).get("emoji") or "!"
                lines.append(ind + "> %s %s" % (ic, rich(v.get("rich_text"))))
            elif t == "code":
                lines += [ind + "```" + (v.get("language") or ""), *(ind + x for x in plain(v.get("rich_text")).splitlines()), ind + "```"]
            elif t == "equation":
                lines.append(ind + "$$ %s $$" % (v.get("expression") or ""))
            elif t == "divider":
                lines.append(ind + "---")
            elif t in ("bookmark", "embed", "link_preview"):
                lines.append(ind + "<%s>" % (v.get("url") or ""))
            elif t in ("image", "file", "pdf", "video", "audio"):
                cap = plain(v.get("caption")) or v.get("name") or ""
                lines.append(ind + "[%s%s]" % (t, ": " + cap if cap else ""))
            elif t == "child_page":
                lines.append(ind + "[page] " + (v.get("title") or "Untitled"))
                if level < SUBPAGE_LEVELS and len(self.subpages) < MAX_SUBPAGES:
                    self.subpages.append((b["id"], v.get("title") or "Untitled", level + 1))
                kids = False
            elif t == "child_database":
                lines.append(ind + "[table] " + (v.get("title") or "Untitled table"))
                self.tables.append(b["id"])
                kids = False
            elif t == "link_to_page":
                lines.append(ind + "[link to a %s]" % (v.get("type") or "page").replace("_id", ""))
            elif t == "table":
                rows = self.c.children(b["id"]) if b.get("has_children") else []
                for k, r in enumerate(rows):
                    cells = [cell(rich(c)) for c in (r.get("table_row") or {}).get("cells") or []]
                    lines.append(ind + "| " + " | ".join(cells) + " |")
                    if k == 0:
                        lines.append(ind + "|" + "---|" * len(cells))
                    self.blocks += 1
                kids = False
            elif t in ("table_of_contents", "breadcrumb", "column_list", "column", "synced_block", "template"):
                pass      # containers and navigation: only their children carry text
            else:
                lines.append(ind + "[%s]" % t)
            if kids and b.get("has_children") and depth < MAX_DEPTH:
                self.render(self.c.children(b["id"]), lines, depth + (0 if t in ("column_list", "column", "synced_block") else 1), level)

    def table(self, dbid):
        try:
            db = self.c.get("/databases/%s" % dbid)
        except NotionError as e:
            if e.code == "notion_not_shared":      # a linked view of a table that lives elsewhere
                self.warnings.append("A table on the page is not shared with the integration.")
                return
            raise
        sources = db.get("data_sources") or []
        dtitle = title_of(db)
        if not sources:
            self.warnings.append("The table %s has no data source Lemmata can read." % dtitle)
            return
        for s in sources:
            ds = self.c.get("/data_sources/%s" % s["id"])
            props = ds.get("properties") or {}
            tcol = next((n for n, p in props.items() if p.get("type") == "title"), "Name")
            cols = sorted(n for n, p in props.items() if p.get("type") != "title" and p.get("type") not in SKIP_TYPES)
            name = dtitle if len(sources) == 1 else "%s · %s" % (dtitle, s.get("name") or title_of(ds))
            rows, cursor = {}, None
            order, edited, row_path = [], {}, {}
            while True:
                body = {"page_size": 100, "sorts": [{"timestamp": "created_time", "direction": "ascending"}]}
                if cursor:
                    body["start_cursor"] = cursor
                r = self.c.query("/data_sources/%s/query" % s["id"], body)
                for pg in r.get("results") or []:
                    pp = pg.get("properties") or {}
                    rows[pg["id"]] = {"title": prop_text(pp.get(tcol)), "cells": {c: prop_text(pp.get(c)) for c in cols if pp.get(c) is not None}}
                    order.append(pg["id"])
                    edited[pg["id"]] = pg.get("last_edited_time") or ""
                if len(rows) >= MAX_ROWS:
                    self.warnings.append("Only the first %d rows of %s are followed." % (MAX_ROWS, name))
                    break
                if not r.get("has_more") or not r.get("next_cursor"):
                    break
                cursor = r["next_cursor"]
            key = s["id"].replace("-", "")
            if self.bodies:
                folder = "rows/%s-%s" % (slug(name), key[:8])
                for rid in order:
                    path = "%s/%s-%s.md" % (folder, slug(rows[rid]["title"]), rid.replace("-", "")[:8])
                    old = self.prev.get(path)
                    if old is not None and edited[rid] and self.edited.get(rid) == edited[rid]:
                        text = old            # unchanged since the last look: not read again
                    else:
                        text = self.page_text(rid, rows[rid]["title"] or "Untitled", SUBPAGE_LEVELS)
                    self.files[path] = text
                    self.seen[rid] = edited[rid]
            self.files[".rows/%s.json" % key] = json.dumps({"title": name, "columns": cols, "rows": rows}, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
            md = ["# " + name, "", "| " + " | ".join(cell(x) for x in [tcol] + cols) + " |", "|" + "---|" * (len(cols) + 1)]
            for rid in order:
                if rid in rows:
                    md.append("| " + " | ".join(cell(x) for x in [rows[rid]["title"]] + [rows[rid]["cells"].get(c, "") for c in cols]) + " |")
            self.files["tables/%s-%s.md" % (slug(name), key[:8])] = "\n".join(md) + "\n"


PATH_RE = re.compile(r"(page\.md|(pages|tables)/[a-z0-9-]+\.md|rows/[a-z0-9-]+/[a-z0-9-]+\.md|\.rows/[0-9a-f]{32}\.json)")


def read_copy(mirror: Path, dirs=("pages", "tables", ".rows", "rows")):
    """{path: text} of the copy's files now on disk (page.md is read by the caller)."""
    out = {}
    for d in dirs:
        base = mirror / d
        if not base.is_dir() or base.is_symlink():
            continue
        for f in sorted(base.rglob("*")):
            if f.is_file() and not f.is_symlink():
                rel = f.relative_to(mirror).as_posix()
                if PATH_RE.fullmatch(rel):
                    out[rel] = f.read_text(encoding="utf-8")
    return out


def load_edited(mirror: Path):
    """Row id -> last_edited_time of the copied row pages (kept beside the copy, outside its history)."""
    d = read_json(mirror / ".git" / "lemmata-edited.json", None)
    return d if isinstance(d, dict) else {}


def save_edited(mirror: Path, seen):
    write_private(mirror / ".git" / "lemmata-edited.json", json.dumps(seen, sort_keys=True) + "\n")


def write_copy(mirror: Path, files):
    """Replace the copy's files with `files` (paths are ours, never Notion's). Returns the old texts of what it replaced."""
    mirror.mkdir(parents=True, exist_ok=True)
    old = {}
    for sub in ("page.md",):
        p = mirror / sub
        if p.is_file():
            old[sub] = p.read_text(encoding="utf-8")
    old.update(read_copy(mirror, ("pages", "tables", ".rows", "rows")))
    for d in ("pages", "tables", ".rows", "rows"):
        base = mirror / d
        if base.is_dir() and not base.is_symlink():
            shutil.rmtree(base)
    for path, text in files.items():
        assert PATH_RE.fullmatch(path), path
        p = mirror / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    if "page.md" not in files and (mirror / "page.md").exists():
        (mirror / "page.md").unlink()
    return old


def message_for(old, new):
    """The commit message: what changed, in one line (engine rules, the same the Trail shows)."""
    tables, pages = notionmod.compare_trees(old.get, new.get, set(old), set(new))
    return notionmod.summary_line(tables, pages)
