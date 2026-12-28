"""Local HTTP server: static UI from web/ plus the JSON API of data-model.md section 12.

Stdlib only. Binds 127.0.0.1. One lock around every mutating engine call.
Additions beyond the contract (read-only, flagged in the handoff): GET /api/file and GET /api/raw
(file text / image bytes from inside the project repos, for previews and evidence context).
"""
from __future__ import annotations

import base64
import gzip
import json
import mimetypes
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from lemmata import __version__, research

WEB = Path(__file__).resolve().parent / "web"
MAX_BODY = 64 * 1024
MAX_NOTE_BODY = 1200 * 1024     # S72: one Markdown note (up to 1 MB of text) in a JSON body
BINARY_EXT = {".png", ".jpg", ".jpeg", ".pdf", ".svg", ".eps", ".npz", ".npy", ".pkl", ".gz", ".parquet", ".zip", ".pt", ".ckpt", ".bin"}
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml"}
MAX_FILE = 1024 * 1024
MAX_RAW = 5 * 1024 * 1024
STATIC_TYPES = {".js": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
                ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}
# Static files (S53, the garden's first load): sent gzip-compressed when the browser accepts it (the 3D library is 580 KB,
# about a quarter of that compressed) and with an ETag, so a second visit asks "changed?" and gets an empty 304 instead of
# every file again. "no-cache" still revalidates each time, so an update to Lemmata shows on the next load.
GZIP_SUFFIXES = {".js", ".css", ".html", ".json", ".svg", ".txt"}
_gz_cache = {}
_gz_lock = threading.Lock()


def _gzipped(p, etag, data):
    key = str(p)
    with _gz_lock:
        hit = _gz_cache.get(key)
        if hit and hit[0] == etag:
            return hit[1]
    z = gzip.compress(data, 6, mtime=0)
    with _gz_lock:
        _gz_cache[key] = (etag, z)
    return z


def parse_length(value, default=None):
    """Content-Length as a non-negative int. Missing -> `default` (None = 400); negative or non-numeric -> 400 before any read."""
    if value is None or not str(value).strip():
        if default is None:
            raise ApiError(400, "bad_request", "Content-Length is required")
        return default
    v = str(value).strip()
    if not (v.isascii() and v.isdigit()):
        raise ApiError(400, "bad_request", "bad Content-Length")
    return int(v)


def _accepts_by(engine):
    import inspect
    try:
        return "by" in inspect.signature(engine.set_triage).parameters
    except (TypeError, ValueError, AttributeError):
        return False


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _map_exc(exc):
    name = type(exc).__name__
    if name == "NotFound":
        return ApiError(404, "not_found", str(exc) or "not found")
    if name == "BadRequest":
        return ApiError(400, "bad_request", str(exc) or "bad request")
    return None


class App:
    """Holds the engine, the lock and repo lookups; handlers stay thin."""

    def __init__(self, engine):
        self.engine = engine
        self.lock = threading.Lock()
        self.port = 0

    def repos(self):
        return {r["id"]: Path(r["abs_path"]) for r in self.engine.project().get("repos", [])}

    def safe_path(self, repo, rel):
        roots = self.repos()
        if repo not in roots:
            raise ApiError(404, "not_found", "unknown repo")
        root = roots[repo].resolve()
        if not rel or rel.startswith("/") or "\x00" in rel:
            raise ApiError(400, "bad_request", "bad path")
        p = (root / rel).resolve()
        # hidden files and folders (.git, .lemmata, .env, ...) are never served; compare case-insensitively for macOS
        if not p.is_relative_to(root) or any(part.startswith(".") for part in p.relative_to(root).parts) or not p.is_file():
            raise ApiError(404, "not_found", "file not found")
        return p

    def thumb(self, node_id):
        """Picture of a figure: the image file itself, or the first page of a PDF turned into a PNG (cached in .lemmata/thumbs)."""
        fn = getattr(self.engine, "asset_of", None)
        if fn is None:
            raise ApiError(404, "not_found", "no picture")
        with self.lock:
            hit = fn(node_id)
        if not hit:
            raise ApiError(404, "not_found", "no picture")
        p = self.safe_path(hit[0], hit[1])
        if p.stat().st_size > 4 * MAX_RAW:
            raise ApiError(404, "not_found", "picture too large")
        ext = p.suffix.lower()
        if ext in IMAGE_TYPES:
            return p.read_bytes(), IMAGE_TYPES[ext]
        import hashlib
        import shutil
        import subprocess
        import tempfile
        st = p.stat()
        key = hashlib.sha256(("%s|%d|%d" % (p, st.st_size, st.st_mtime_ns)).encode()).hexdigest()[:24]
        cache = self.engine.hub.path("thumbs")
        out = cache / (key + ".png")
        if not out.is_file():
            cache.mkdir(parents=True, exist_ok=True)
            env = {"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": tempfile.gettempdir()}
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td) / "t.png"
                try:
                    if shutil.which("pdftoppm", path=env["PATH"]):
                        subprocess.run(["pdftoppm", "-png", "-r", "110", "-f", "1", "-l", "1", "-singlefile", str(p), str(tmp)[:-4]],
                                       capture_output=True, timeout=25, env=env)
                    elif shutil.which("sips", path=env["PATH"]):   # built into macOS
                        subprocess.run(["sips", "-s", "format", "png", "-Z", "1400", str(p), "--out", str(tmp)], capture_output=True, timeout=25, env=env)
                except (OSError, subprocess.SubprocessError):
                    pass
                if not tmp.is_file() or tmp.stat().st_size == 0 or tmp.stat().st_size > 4 * MAX_RAW:
                    raise ApiError(404, "not_found", "this PDF figure could not be turned into a picture")
                shutil.copyfile(tmp, out)
        return out.read_bytes(), "image/png"

    def read_lines(self, repo, rel, start=1, end=None, cap=400):
        p = self.safe_path(repo, rel)
        if p.suffix.lower() in BINARY_EXT or p.stat().st_size > MAX_FILE:
            return {"repo": repo, "path": rel, "start": 1, "total": None, "binary": True, "lines": []}
        data = p.read_bytes()
        if b"\x00" in data[:4096]:
            return {"repo": repo, "path": rel, "start": 1, "total": None, "binary": True, "lines": []}
        text = data.decode("utf-8", errors="replace").split("\n")
        if text and text[-1] == "":
            text.pop()
        total = len(text)
        start = max(1, start)
        end = min(total, end if end else start + cap - 1, start + cap - 1)
        return {"repo": repo, "path": rel, "start": start, "total": total, "binary": False,
                "lines": [ln.rstrip("\r")[:400] for ln in text[start - 1:end]]}

    # --- export
    def snapshot(self):
        e = self.engine
        from datetime import datetime, timezone
        alarms = e.alarms()
        graph = e.graph()
        nodes = {n["id"]: n for n in graph["nodes"]}
        findings = e.findings()
        snap = {"exported_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "project": e.project(), "graph": graph, "events": e.events(), "findings": findings, "alarms": alarms,
                "checkpoints": e.checkpoints(), "triage": e.triage(), "analyses": {}, "files": {}}
        for name in ("claims", "timeline", "ledger", "tasks", "tree", "notation", "experiments", "setup", "project_map", "review", "todo", "trail", "study", "numbers", "baselines", "related", "latex"):   # research views (absent on fixture data)
            fn = getattr(e, name, None)
            if fn is not None:
                try:
                    snap["map" if name == "project_map" else name] = fn()
                except Exception:
                    pass
        n = 0
        for g in alarms.get("groups", []):
            ids = [c["node_id"] for c in g["changed"]] + [d["node_id"] for d in g["downstream"]]
            for nid in ids:
                if n >= 400:
                    break
                try:
                    snap["analyses"]["%s|%s" % (g["id"], nid)] = e.analyze(g["id"], nid)
                    n += 1
                except Exception:  # an analysis that cannot be built is simply absent from the snapshot
                    pass
        ranges = {}

        def want(repo, path, a, b):
            if path:
                ranges.setdefault((repo, path), []).append((max(1, a), b))

        for nd in nodes.values():
            loc = nd.get("loc") or {}
            if nd["kind"] == "reference":
                continue
            if loc.get("line"):
                want(nd["repo"], loc["path"], loc["line"], min(loc.get("end_line") or loc["line"], loc["line"] + 60))
            elif loc.get("path") and nd["kind"] in ("code", "config", "data", "doc", "result"):
                want(nd["repo"], loc["path"], 1, 30)
        for f in findings.get("findings", []):
            for ev in f.get("evidence", []):
                if ev.get("line"):
                    want(ev["repo"], ev["path"], ev["line"] - 4, ev["line"] + 4)
        for ed in graph["edges"]:
            for ev in (ed.get("evidence") or [])[:2]:
                if ev.get("line"):
                    want(ev["repo"], ev["path"], ev["line"] - 1, ev["line"] + 1)
        for (repo, path), rs in ranges.items():
            rs.sort()
            merged = []
            for a, b in rs:
                if merged and a <= merged[-1][1] + 1:
                    merged[-1][1] = max(merged[-1][1], b)
                else:
                    merged.append([a, b])
            segs = []
            for a, b in merged:
                try:
                    r = self.read_lines(repo, path, a, b, cap=200)
                except ApiError:
                    break
                if r["binary"]:
                    break
                segs.append({"start": r["start"], "lines": r["lines"]})
            if segs:
                snap["files"]["%s|%s" % (repo, path)] = segs
        return snap

    def export_html(self):
        snap = self.snapshot()
        html = (WEB / "index.html").read_text(encoding="utf-8")
        css = (WEB / "app.css").read_text(encoding="utf-8")
        js = (WEB / "app.js").read_text(encoding="utf-8")
        vend = (WEB / "vendor" / "cytoscape.min.js").read_text(encoding="utf-8")

        def esc_script(s):
            return s.replace("</script", "<\\/script")

        data = (json.dumps(snap, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
                .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
        tokens = (WEB / "tokens.css").read_text(encoding="utf-8")
        fonts = (WEB / "fonts.css").read_text(encoding="utf-8")
        fonts = re.sub(r"url\(fonts/([A-Za-z0-9_-]+\.woff2)\)", lambda m: "url(data:font/woff2;base64,%s)" % base64.b64encode((WEB / "fonts" / m.group(1)).read_bytes()).decode("ascii"), fonts)
        shell = (WEB / "shell.css").read_text(encoding="utf-8")      # S47: the greenhouse shell
        sheet = "\n".join([tokens, fonts, css, shell])
        html = html.replace('<link rel="stylesheet" href="tokens.css">\n<link rel="stylesheet" href="fonts.css">\n', "")
        html = html.replace('<link rel="stylesheet" href="shell.css">\n', "")
        html = html.replace('<link rel="stylesheet" href="app.css">', "<style>\n%s\n</style>" % sheet.replace("</style", "<\\/style"))
        html = html.replace('<script src="vendor/cytoscape.min.js"></script>', "<script>\n%s\n</script>" % esc_script(vend))
        # the exported file must work offline as one file: no typesetting library, so formulas show as their TeX source
        html = html.replace('<link rel="stylesheet" href="vendor/katex/katex.min.css">\n', "").replace('<script src="vendor/katex/katex.min.js"></script>\n', "")
        rjs = (WEB / "research.js").read_text(encoding="utf-8")
        html = html.replace('<script src="research.js"></script>', "<script>\n%s\n</script>" % esc_script(rjs))
        html = html.replace('<script src="reviews.js"></script>', "<script>\n%s\n</script>" % esc_script((WEB / "reviews.js").read_text(encoding="utf-8")))      # S49
        html = html.replace('<script src="wiki.js"></script>', "<script>\n%s\n</script>" % esc_script((WEB / "wiki.js").read_text(encoding="utf-8")))      # S59
        html = html.replace('<script src="atlas.js"></script>', "<script>\n%s\n</script>" % esc_script((WEB / "atlas.js").read_text(encoding="utf-8")))      # S76
        html = html.replace('<script src="record.js"></script>', "<script>\n%s\n</script>" % esc_script((WEB / "record.js").read_text(encoding="utf-8")))      # S47-04
        html = html.replace('<script src="app.js"></script>',
                            '<script type="application/json" id="lemmata-snapshot">%s</script>\n<script>\n%s\n</script>' % (data, esc_script(js)))
        return html, snap["project"].get("name", "project")


CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'none'")


class Handler(BaseHTTPRequestHandler):
    """Request handler; `app` is a class attribute (single-project mode) or set per request by the hub."""
    app: App = None
    web_root = WEB

    protocol_version = "HTTP/1.1"
    server_version = "lemmata"

    def log_message(self, fmt, *args):  # quiet by default
        pass

    # --- output helpers
    def _send(self, status, body, ctype, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if "Cache-Control" not in (extra or {}):
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if "Content-Security-Policy" not in (extra or {}):
            self.send_header("Content-Security-Policy", CSP)
        for k, v in (extra or {}).items():
            for one in (v if isinstance(v, (list, tuple)) else [v]):      # several Set-Cookie lines
                self.send_header(k, one)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, status=200):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, status, code, message):
        if status >= 400 and self.command == "POST":
            self.close_connection = True
        self._json({"error": {"code": code, "message": message}}, status)

    # --- guards
    def _host_ok(self):
        host = (self.headers.get("Host") or "").lower()
        return host in ("127.0.0.1:%d" % self.app.port, "localhost:%d" % self.app.port)

    def _origin_ok(self):
        origin = self.headers.get("Origin")
        return origin is None or origin.lower() in ("http://127.0.0.1:%d" % self.app.port, "http://localhost:%d" % self.app.port)

    def _dispatch(self, method):
        try:
            if not self._host_ok():
                raise ApiError(403, "forbidden", "host not allowed")
            url = urlsplit(self.path)
            path = unquote(url.path)
            q = {k: v[-1] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
            if path.startswith("/api/"):
                self._api(method, path, q)
            elif method == "GET":
                self._static(path)
            else:
                raise ApiError(405, "method_not_allowed", "method not allowed")
        except ApiError as e:
            self._error(e.status, e.code, e.message)
        except Exception as e:  # engine errors map by class name, everything else is a 500
            m = _map_exc(e)
            if m:
                self._error(m.status, m.code, m.message)
            else:
                self._error(500, "internal", "%s: %s" % (type(e).__name__, e))

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_HEAD(self):
        self._dispatch("GET")

    # --- Claude for research (S41, ADR-015)
    def _research_backend(self):
        """Who runs Claude here. The local app: the person's own Claude Code. The hub overrides this per signed-in person."""
        p = research.find_claude()
        return research.ClaudeCode(p) if p else None

    def _research_info(self):
        b = self._research_backend()
        return {"backend": b.name if b else None, "label": b.label if b else None,
                "why": None if b else "Claude Code is not installed on this computer. Install it and sign in, or copy the prompt instead.",
                "job": research.job(self.app.engine) if getattr(self.app.engine, "hub", None) is not None else None}

    def _agent_info(self):
        out = self._research_info()
        out.pop("job", None)
        out["jobs"] = research.jobs(self.app.engine) if getattr(self.app.engine, "hub", None) is not None else {}
        out["tasks"] = {k: v[0] for k, v in research.TASKS.items()}
        return out

    def _agent_url(self):
        host = self.server.server_address[0]
        host = "127.0.0.1" if host in ("0.0.0.0", "::", "") else host
        host = "[%s]" % host if ":" in host else host
        return "http://%s:%d%s/api/agent/mcp" % (host, self.server.server_address[1], ("/p/" + self.pid) if getattr(self, "pid", None) else "")

    def _agent_mcp(self):
        h = self.headers.get("Authorization") or ""
        n = parse_length(self.headers.get("Content-Length"), default=0)
        if n > 2 * 1024 * 1024:
            raise ApiError(413, "too_large", "request body over 2 MB")
        raw = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        out = research.mcp_endpoint(raw, h[7:].strip() if h.lower().startswith("bearer ") else None, getattr(self, "pid", None))
        if out is None:
            raise ApiError(401, "unauthorized", "unknown job")
        status, body = out
        if not body:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        return self._send(status, body.encode("utf-8"), "application/json; charset=utf-8")

    # --- static
    def _static(self, path, root=None):
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        if "\x00" in rel:
            raise ApiError(404, "not_found", "not found")
        root = Path(root or self.web_root).resolve()
        p = (root / rel).resolve()
        if not p.is_relative_to(root) or not p.is_file():
            raise ApiError(404, "not_found", "not found")
        ctype = STATIC_TYPES.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        st = p.stat()
        etag = '"%x-%x"' % (st.st_mtime_ns, st.st_size)
        extra = {"Cache-Control": "no-cache", "ETag": etag}
        if etag in [t.strip() for t in (self.headers.get("If-None-Match") or "").split(",")]:
            self.send_response(304)
            for k, v in extra.items():
                self.send_header(k, v)
            self.end_headers()
            return
        data = p.read_bytes()
        if p.suffix.lower() in GZIP_SUFFIXES and len(data) > 1024:
            extra["Vary"] = "Accept-Encoding"
            if "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
                data = _gzipped(p, etag, data)
                extra["Content-Encoding"] = "gzip"
        self._send(200, data, ctype, extra)

    # --- body
    def _body(self, limit=MAX_BODY):
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise ApiError(400, "bad_request", "Content-Type must be application/json")
        if not self._origin_ok():
            raise ApiError(403, "forbidden", "origin not allowed")
        n = parse_length(self.headers.get("Content-Length"), default=0)
        if n > limit:
            raise ApiError(413, "too_large", "request body over %d KB" % (limit // 1024))
        raw = self.rfile.read(n) if n else b""
        try:
            obj = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            raise ApiError(400, "bad_request", "body is not valid JSON")
        if not isinstance(obj, dict):
            raise ApiError(400, "bad_request", "body must be a JSON object")
        return obj

    # --- api
    def _api(self, method, path, q):
        eng = self.app.engine
        r = path[len("/api"):]

        def need(name):   # research routes exist only on the real engine (not on fixture data)
            fn = getattr(eng, name, None)
            if fn is None:
                def missing(*a, **k):
                    raise ApiError(501, "not_implemented", "Not available on fixture data.")
                return missing
            return fn
        gets = {"/health": lambda: {"ok": True, "version": __version__},
                "/project": eng.project, "/graph": eng.graph, "/findings": eng.findings, "/alarms": eng.alarms,
                "/checkpoints": eng.checkpoints, "/triage": eng.triage,
                "/claims": need("claims"), "/timeline": need("timeline"), "/ledger": need("ledger"), "/tasks": need("tasks"), "/reviews": need("reviews"), "/tree": need("tree"), "/notation": need("notation"), "/experiments": need("experiments"), "/setup": need("setup"), "/todo": need("todo"), "/map": need("project_map"), "/brief": need("brief"), "/runs": need("runs"), "/plans": need("plans"), "/bench": need("bench"), "/hypothesis": need("hypothesis"),
                "/study": need("study"), "/survey": need("survey"), "/survey/map": need("survey_map"), "/survey/taxonomy": need("survey_taxonomy"), "/survey/atlas": need("survey_atlas"), "/survey/roadmap": need("survey_roadmap"), "/readiness": lambda: dict(need("venue")(), research=self._research_info()), "/agent": self._agent_info, "/readiness/brief": need("venue_brief"), "/survey/brief": lambda: need("survey_brief")(q.get("page") or 1), "/numbers": need("numbers"), "/numbers/brief": need("numbers_brief"),
                "/baselines": need("baselines"), "/baselines/brief": need("baselines_brief"), "/related": need("related"), "/latex": need("latex"), "/notion": need("notion"),
                "/wiki": need("wiki"), "/wiki/lint": need("wiki_lint")}
        if method == "GET":
            # engine reads wait for a running (re)scan: a half-built scan state must never be served
            if r in gets:
                with self.app.lock:
                    data = gets[r]()
                return self._json(data)
            if r == "/events":
                with self.app.lock:
                    data = eng.events(after_checkpoint=q.get("after_checkpoint") in ("1", "true"))
                return self._json(data)
            if r == "/since":      # S36: what changed since this person last opened Home (reads only; POST records the visit)
                with self.app.lock:
                    return self._json(need("since")(getattr(self, "viewer", None), False))
            if r == "/trail":
                with self.app.lock:
                    data = need("trail")(q.get("from") or None, q.get("to") or None)
                return self._json(data)
            if r == "/review":
                try:
                    days = int(q.get("days", "30"))
                except ValueError:
                    raise ApiError(400, "bad_request", "days must be a number")
                with self.app.lock:
                    data = need("review")(days)
                return self._json(data)
            if r == "/digest":
                try:
                    days = int(q.get("days", "7"))
                except ValueError:
                    raise ApiError(400, "bad_request", "days must be a number")
                with self.app.lock:
                    data = need("digest")(days)
                return self._json(data)
            if r == "/calendar":
                with self.app.lock:
                    data = need("calendar")()
                return self._json(data)
            if r == "/calendar.ics":
                with self.app.lock:
                    text = need("calendar_ics")()
                return self._send(200, text.encode("utf-8"), "text/calendar; charset=utf-8", {"Content-Disposition": 'attachment; filename="lemmata-deadlines.ics"'})
            if r == "/rebuttal.md":      # S49, S71: the answers compiled for OpenReview
                with self.app.lock:
                    md = need("rebuttal")()["markdown"]
                return self._send(200, md.encode("utf-8"), "text/markdown; charset=utf-8", {"Content-Disposition": 'attachment; filename="rebuttal.md"'})
            if r == "/fixes.md":      # S83: what needs to be fixed, for the researcher and their Claude Code
                with self.app.lock:
                    md = need("fix_list")()["markdown"]
                return self._send(200, md.encode("utf-8"), "text/markdown; charset=utf-8", {"Content-Disposition": 'attachment; filename="fixes.md"'})
            if r == "/claims.md":
                with self.app.lock:
                    md = need("claims_markdown")()
                return self._send(200, md.encode("utf-8"), "text/markdown; charset=utf-8", {"Content-Disposition": 'attachment; filename="claims.md"'})
            if r == "/analyze":
                if not q.get("group") or not q.get("node"):
                    raise ApiError(400, "bad_request", "group and node are required")
                with self.app.lock:
                    data = eng.analyze(q["group"], q["node"])
                return self._json(data)
            if r == "/file":
                try:
                    a = int(q.get("start", "1"))
                    b = int(q["end"]) if q.get("end") else None
                except ValueError:
                    raise ApiError(400, "bad_request", "start/end must be integers")
                return self._json(self.app.read_lines(q.get("repo", ""), q.get("path", ""), a, b))
            if r == "/raw":
                p = self.app.safe_path(q.get("repo", ""), q.get("path", ""))
                ct = IMAGE_TYPES.get(p.suffix.lower())
                if not ct or p.stat().st_size > MAX_RAW:
                    raise ApiError(404, "not_found", "not an image")
                return self._send(200, p.read_bytes(), ct)
            if r == "/thumb":
                data, ct = self.app.thumb(q.get("node", ""))
                return self._send(200, data, ct, {"Cache-Control": "private, max-age=300", "Content-Security-Policy": "sandbox; default-src 'none'; style-src 'unsafe-inline'"})
            if r == "/experiment":
                with self.app.lock:
                    return self._json(need("experiment")(q.get("id", "")))
            if r == "/wiki/page":      # S59: one research wiki page with its sources and history
                with self.app.lock:
                    return self._json(need("wiki_page")(q.get("path", "")))
            if r == "/hypothesis/job":
                with self.app.lock:
                    return self._json(need("hypothesis_job")(q.get("id", "")))
            if r in ("/hypothesis/job.md", "/hypothesis/proposal.md"):
                with self.app.lock:
                    md = need("hypothesis_job")(q.get("id", ""))["markdown"] if r == "/hypothesis/job.md" else need("hypothesis_proposal")(q.get("id", ""))
                name = re.sub(r"[^A-Za-z0-9-]+", "-", q.get("id", "x"))[:40]
                fn = ("lemmata-%s.md" % name) if r == "/hypothesis/job.md" else ("%s-lemmata-proposal.md" % time.strftime("%Y-%m-%d"))
                return self._send(200, md.encode("utf-8"), "text/markdown; charset=utf-8", {"Content-Disposition": 'attachment; filename="%s"' % fn})
            if r == "/evidence":
                with self.app.lock:
                    return self._json(need("evidence")(q.get("node", "")))
            if r == "/export":
                with self.app.lock:
                    html, name = self.app.export_html()
                safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in name.lower()).strip("-") or "project"
                return self._send(200, html.encode("utf-8"), "text/html; charset=utf-8",
                                  {"Content-Disposition": 'attachment; filename="%s-report.html"' % safe})
            if r in ("/scan", "/checkpoints.post", "/ask", "/links/decide"):
                raise ApiError(405, "method_not_allowed", "use POST")
            raise ApiError(404, "not_found", "unknown route")
        # POST
        RESEARCH = ("/todo", "/since", "/session", "/deadlines", "/venue", "/venue/target", "/calendar", "/claims", "/claims/link", "/claims/add", "/claims/remove", "/feedback", "/tasks", "/reviews", "/reviews/point", "/reviews/remove", "/reviews/sound", "/reviews/plan", "/reviews/leave", "/reviews/accept", "/reviews/group", "/reviews/answer", "/reviews/todos", "/reviews/notes", "/reviews/rebuttal", "/reviews/topics", "/note", "/notation", "/experiment", "/map", "/map/draft", "/map/edit", "/map/confirm", "/map/discard", "/review", "/plans", "/hypothesis", "/hypothesis/submit", "/hypothesis/change", "/study", "/survey", "/survey/map", "/survey/taxonomy", "/readiness", "/readiness/research", "/agent/run", "/agent/mcp", "/numbers", "/baselines", "/related", "/latex", "/bench", "/wiki", "/wiki/notes", "/survey/atlas")
        if r not in ("/scan", "/checkpoints", "/triage", "/links/decide", "/ask", "/runs") + RESEARCH:
            if r in gets or r in ("/events", "/analyze", "/export", "/file", "/raw"):
                raise ApiError(405, "method_not_allowed", "use GET")
            raise ApiError(404, "not_found", "unknown route")
        if r == "/agent/mcp":       # S42: Lemmata's tools for a running Claude Code job (its one-time token is the only key)
            return self._agent_mcp()
        body = self._body(MAX_NOTE_BODY if r == "/wiki/notes" else MAX_BODY)
        if r == "/ask":
            with self.app.lock:
                return self._json(need("ask")(body.get("question")))
        if r == "/runs":     # run manifests from the VS Code extension or a coding agent's hook (no code, data or weights)
            with self.app.lock:
                return self._json(need("add_runs")(body.get("runs"), getattr(self, "triage_by", None)), 201)
        if r == "/agent/run":       # S42: Claude does one proposal step now (survey map, baselines, key numbers, map, plan, LaTeX)
            if getattr(eng, "venue_brief", None) is None:
                raise ApiError(501, "not_implemented", "Not available on fixture data.")
            backend = self._research_backend()
            if backend is None:
                raise ApiError(409, "no_claude", self._research_info()["why"])
            arg = body.get("arg") if isinstance(body.get("arg"), dict) else {}
            try:
                research.start_task(self.app, backend, body.get("task"), arg, self._agent_url(), getattr(self, "pid", None))
            except research.ResearchError as e:
                raise ApiError(409, "cannot_start", str(e))
            return self._json(self._agent_info(), 202)
        if r == "/readiness/research":     # S41: Claude researches the named venue now (in the background); the page polls /readiness
            if getattr(eng, "venue_brief", None) is None:
                raise ApiError(501, "not_implemented", "Not available on fixture data.")
            backend = self._research_backend()
            if backend is None:
                raise ApiError(409, "no_claude", self._research_info()["why"])
            try:
                j, _th = research.start(self.app, backend)
            except research.ResearchError as e:
                raise ApiError(409, "cannot_start", str(e))
            return self._json(dict(need("venue")(), research=self._research_info()), 202)
        if r in RESEARCH:
            def txt(k, req=False):
                v = body.get(k)
                if v is None and not req:
                    return None
                if not isinstance(v, str):
                    raise ApiError(400, "bad_request", "%s must be text" % k)
                return v
            with self.app.lock:
                if r == "/claims":
                    return self._json(need("set_claim")(txt("id", True), txt("state"), txt("text"), txt("note"), txt("stage")))
                if r == "/claims/link":
                    return self._json(need("link_claim")(txt("id", True), txt("target", True), body.get("on", True) is not False))
                if r == "/claims/add":
                    return self._json(need("add_claim")(txt("text", True), txt("kind") or "claim"), 201)
                if r == "/claims/remove":
                    return self._json(need("remove_claim")(txt("id", True)))
                if r == "/study":      # S29: method paper or benchmark study (or auto: let the map or the rule decide)
                    return self._json(need("set_study")(txt("kind", True)))
                if r == "/survey/map":   # S37: propose a map (the researcher's own), or confirm / discard / forget
                    if body.get("map") is not None:
                        return self._json(need("propose_survey_map")(body["map"], "you"), 201)
                    return self._json(need("survey_map_act")(txt("action", True)))
                if r == "/readiness":     # S40: name the venue, take a ready-made profile, propose / confirm / discard / forget one, mark an item
                    if body.get("profile") is not None:
                        return self._json(need("propose_venue")(body["profile"], "you"), 201)
                    return self._json(need("venue_act")(txt("action", True), txt("preset"), txt("venue"), txt("track"), txt("row"), txt("state")))
                if r == "/survey/taxonomy":   # S39: look for recent work on OpenAlex now, or mark a taxonomy row
                    return self._json(need("survey_taxonomy_act")(txt("action", True), txt("row"), txt("state")))
                if r == "/survey/atlas":      # S76: mark a row of the survey atlas dealt with, right as it is, or open again
                    return self._json(need("survey_atlas_act")(txt("action", True), txt("row"), txt("state")))
                if r == "/survey":       # S37: compare with a version, mark a row fixed or leave as is, or confirm this version
                    return self._json(need("survey_act")(txt("action", True), txt("rev"), txt("row"), txt("state")))
                if r == "/numbers":      # S29: propose a list of key numbers, or confirm / discard the proposal, or remove one
                    if body.get("numbers") is not None:
                        return self._json(need("propose_numbers")({"numbers": body["numbers"]}, "you"), 201)
                    return self._json(need("decide_numbers")(txt("action", True), txt("number")))
                if r == "/latex":          # S31: ask for LaTeX, hand some in, or remove a request or a snippet
                    act = txt("action", True)
                    if act == "request":
                        return self._json(need("latex_request")(txt("kind", True), body.get("target"), txt("ask")), 201)
                    if act == "submit":
                        if not isinstance(body.get("snippet"), dict):
                            raise ApiError(400, "bad_request", "snippet must be an object")
                        return self._json(need("submit_latex")(body["snippet"], "you"), 201)
                    return self._json(need("decide_latex")(act, txt("id", True)))
                if r == "/baselines":      # S30: save one card (yours, counts at once), propose cards, or confirm / discard / remove
                    if body.get("baselines") is not None:
                        return self._json(need("propose_baselines")({"baselines": body["baselines"]}, "you"), 201)
                    if txt("action", True) == "save":
                        if not isinstance(body.get("fields"), dict):
                            raise ApiError(400, "bad_request", "fields must be an object")
                        return self._json(need("save_baseline")(txt("name", True), body["fields"]))
                    return self._json(need("decide_baselines")(txt("action", True), txt("name")))
                if r == "/wiki":           # S59: confirm, reject, mark seen or edit research wiki pages (Claude writes them via MCP)
                    act = txt("action", True)
                    by = getattr(self, "triage_by", None) or "you"
                    return self._json(need("wiki_act")(act, txt("path"), txt("body"), by))
                if r == "/wiki/notes":     # S72: add (or replace) or remove a Markdown note; the next wiki run reads it
                    by = getattr(self, "triage_by", None) or "you"
                    return self._json(need("wiki_notes_act")(txt("action", True), txt("name", True), txt("text"), by), 201 if body.get("action") == "add" else 200)
                if r == "/related":        # S55/S65: set a work's role, tags and note, ignore an uncited one, or accept every proposal
                    act = txt("action", True)
                    if act == "confirm_all":
                        return self._json(need("confirm_related")())
                    if act == "clear":
                        return self._json(need("mark_related")(txt("id", True), clear=True))
                    if act == "mark":
                        note = body.get("note") if "note" in body else body.get("why") if "why" in body else None
                        return self._json(need("mark_related")(txt("id", True), txt("role") or txt("category"), note,
                                                               tags=body.get("tags") if "tags" in body else None,
                                                               ignored=bool(body["ignored"]) if "ignored" in body else None,
                                                               use=body.get("use") if isinstance(body.get("use"), str) else None))
                    raise ApiError(400, "bad_request", "action must be mark, clear or confirm_all")
                if r == "/map":
                    if not isinstance(body.get("map"), dict):
                        raise ApiError(400, "bad_request", "map must be an object")
                    return self._json(need("propose_map")(body["map"], "you"), 201)
                if r == "/map/edit":
                    return self._json(need("edit_map")(body.get("change")))
                if r == "/map/confirm":
                    return self._json(need("confirm_map")(getattr(self, "actor", "you")))      # S36: the actor is known only for a browser session
                if r in ("/map/draft", "/map/discard"):
                    return self._json(need(r[5:] + "_map")())
                if r == "/hypothesis":
                    ts, fs = body.get("targets"), body.get("fields")
                    if ts is not None and not (isinstance(ts, list) and all(isinstance(t, str) for t in ts)):
                        raise ApiError(400, "bad_request", "targets must be a list of ids")
                    if fs is not None and not (isinstance(fs, dict) and all(isinstance(v, str) for v in fs.values())):
                        raise ApiError(400, "bad_request", "fields must be an object of text")
                    return self._json(need("hypothesis_act")(txt("action", True), txt("target"), txt("text"), txt("note"), ts, fs, txt("stage"), txt("prediction")))
                if r == "/hypothesis/submit":
                    if not isinstance(body.get("result"), dict):
                        raise ApiError(400, "bad_request", "result must be an object")
                    return self._json(need("submit_hypothesis_job")(txt("job", True), body["result"], "you"))
                if r == "/hypothesis/change":
                    w = body.get("which")
                    if w is not None and not (isinstance(w, list) and all(isinstance(i, int) and not isinstance(i, bool) for i in w)):
                        raise ApiError(400, "bad_request", "which must be a list of numbers")
                    return self._json(need("hypothesis_change")(txt("id", True), txt("decision", True), w))
                if r == "/review":
                    rs, mine, days = body.get("resolve"), body.get("mine"), body.get("days", 30)
                    if (rs is not None and (not isinstance(rs, int) or isinstance(rs, bool))) or (mine is not None and not isinstance(mine, bool)) or days not in (30, 7, 1):
                        raise ApiError(400, "bad_request", "resolve must be a number, mine true or false, days 30, 7 or 1")
                    return self._json(need("set_review")(txt("hoped"), txt("question"), rs, mine, days))
                if r == "/plans":     # the researcher keeps, edits or drops a planned experiment
                    sp = body.get("spec")
                    if sp is not None and not isinstance(sp, dict):
                        raise ApiError(400, "bad_request", "spec must be an object")
                    return self._json(need("set_plan")(txt("id", True), txt("state"), sp, txt("title")))
                if r == "/since":      # S36: record that this person has now looked at Home; the answer is what they had not seen
                    # only a browser session records a visit; a bearer-token client (an agent, VS Code) gets the same answer as GET
                    return self._json(need("since")(getattr(self, "viewer", None), getattr(self, "actor", "you") == "you"))
                if r == "/todo":
                    return self._json(need("snooze_todo")(txt("key", True), txt("snooze_until")))
                if r == "/bench":     # S35: the researcher attaches a run to an experiment by hand (an empty experiment undoes it)
                    if txt("action", True) != "attach":
                        raise ApiError(400, "bad_request", "action must be attach")
                    return self._json(need("attach_run")(txt("run", True), txt("experiment")))
                if r == "/session":
                    return self._json(need("session_note")(txt("id", True), txt("text"), txt("action")))
                if r == "/deadlines":
                    return self._json(need("set_deadline")(txt("date"), txt("title"), txt("target"), txt("remove"), txt("kind"), txt("venue")))
                if r == "/venue/target":      # the venue this research aims at, and its due dates
                    if body.get("clear") is True:
                        return self._json(need("target_venue")(clear=True))
                    yr = body.get("year")
                    if not isinstance(yr, int) or isinstance(yr, bool):
                        raise ApiError(400, "bad_request", "year must be a number")
                    return self._json(need("target_venue")(txt("name", True), yr))
                if r == "/venue":
                    yr = body.get("year")
                    if not isinstance(yr, int) or isinstance(yr, bool):
                        raise ApiError(400, "bad_request", "year must be a number")
                    if body.get("add") is True:
                        return self._json(need("add_venue")(txt("name", True), yr))
                    return self._json(need("venue_lookup")(txt("name", True), yr))
                if r == "/calendar":
                    return self._json(need("calendar")(txt("action", True)))
                if r == "/experiment":
                    lo = body.get("lower")
                    if lo is not None and not isinstance(lo, bool):
                        raise ApiError(400, "bad_request", "lower must be true or false")
                    if "claim" in body:
                        cr = body.get("criterion")
                        if cr is not None and not isinstance(cr, dict):
                            raise ApiError(400, "bad_request", "criterion must be an object")
                        return self._json(need("set_experiment")(txt("id", True), claim=txt("claim", True), criterion=cr))
                    return self._json(need("set_experiment")(txt("id", True), txt("ours"), txt("metric"), lo, txt("measure")))
                if r == "/notation":
                    ig = body.get("ignore")
                    if ig is not None and not isinstance(ig, bool):
                        raise ApiError(400, "bad_request", "ignore must be true or false")
                    return self._json(need("set_notation")(txt("symbol", True), txt("meaning"), ig, txt("link"), txt("unlink")))
                if r == "/note":
                    return self._json(need("set_note")(txt("node", True), txt("caveat"), txt("purpose")))
                if r == "/feedback":
                    return self._json(need("add_feedback")(txt("text", True), txt("source")), 201)
                if r == "/reviews":
                    return self._json(need("add_review")(txt("text", True), txt("reviewer"), txt("source")), 201)
                if r == "/reviews/plan":      # S58: the researcher's plan for one point
                    if not isinstance(body.get("steps"), list):
                        raise ApiError(400, "bad_request", "steps must be a list")
                    return self._json(need("set_feedback_plan")(txt("id", True), body["steps"]))
                if r == "/reviews/leave":
                    return self._json(need("leave_feedback_place")(txt("id", True), txt("place", True), txt("note"), body.get("undo") is True))
                if r == "/reviews/accept":
                    return self._json(need("accept_feedback_plan")(txt("id", True)))
                if r == "/reviews/group":      # S63: which weaknesses and questions make one issue
                    if not isinstance(body.get("groups"), list):
                        raise ApiError(400, "bad_request", "groups must be a list")
                    return self._json(need("group_review")(txt("review", True), body["groups"]))
                if r == "/reviews/answer":
                    if not isinstance(body.get("text"), str):
                        raise ApiError(400, "bad_request", "text must be a string")
                    return self._json(need("set_feedback_answer")(txt("id", True), body["text"], body.get("reply") is True))
                if r == "/reviews/todos":
                    return self._json(need("feedback_todos")(txt("id", True)))
                if r == "/reviews/notes":      # S71: the researcher's own notes on an issue (never compiled, never sent to Claude)
                    if not isinstance(body.get("text"), str):
                        raise ApiError(400, "bad_request", "text must be a string")
                    return self._json(need("set_feedback_notes")(txt("id", True), body["text"]))
                if r == "/reviews/rebuttal":   # S71: rebuttal settings, the general comment, a reviewer's opening lines
                    return self._json(need("set_rebuttal")({k: v for k, v in body.items() if k in ("venue", "closes", "limit", "links", "escape", "general", "opening", "review")}))
                if r == "/reviews/topics":     # S74: one change to the topic board (body.op says which)
                    return self._json(need("set_topics")({k: v for k, v in body.items() if k != "project"}))
                if r == "/reviews/remove":
                    return self._json(need("remove_review")(txt("id", True)))
                if r == "/reviews/sound":
                    return self._json(need("mark_soundness")(txt("id", True), txt("state", True), txt("note")))
                if r == "/reviews/point":
                    ok = body.get("reply_ok")
                    if ok is not None and not isinstance(ok, bool):
                        raise ApiError(400, "bad_request", "reply_ok must be true or false")
                    return self._json(need("set_review_point")(txt("id", True), txt("state"), txt("action"), txt("kind"), txt("reply"), ok, txt("note"),
                                                               body.get("use_proposal") is True))
                return self._json(need("set_task")(txt("id", True), txt("state"), txt("note"), txt("add_target"), txt("remove_target"), txt("text")))
        if r == "/scan":
            if not self.app.lock.acquire(blocking=False):
                raise ApiError(409, "busy", "a scan is running")
            try:
                return self._json(eng.scan())
            finally:
                self.app.lock.release()
        with self.app.lock:
            if r == "/checkpoints":
                note = body.get("note", "")
                at = body.get("at")
                if not isinstance(note, str) or len(note) > 500 or not (at is None or isinstance(at, dict)):
                    raise ApiError(400, "bad_request", "note must be text up to 500 characters; at must be an object or null")
                return self._json(eng.create_checkpoint(note=note, at=at, actor=getattr(self, "actor", "you")), 201)
            if r == "/triage":
                note = body.get("note", "")
                if not isinstance(note, str) or len(note) > 2000:
                    raise ApiError(400, "bad_request", "note must be text up to 2000 characters")
                for k in ("target_type", "target_id", "state"):
                    if not isinstance(body.get(k), str):
                        raise ApiError(400, "bad_request", "%s is required" % k)
                by = getattr(self, "triage_by", None)
                if by and _accepts_by(eng):
                    return self._json(eng.set_triage(body["target_type"], body["target_id"], body["state"], note, by=by))
                return self._json(eng.set_triage(body["target_type"], body["target_id"], body["state"], note))
            if r == "/links/decide":
                for k in ("edge_id", "decision"):
                    if not isinstance(body.get(k), str):
                        raise ApiError(400, "bad_request", "%s is required" % k)
                return self._json(eng.decide_link(body["edge_id"], body["decision"]))


def make_handler(app: App):
    return type("Handler", (Handler,), {"app": app})


def bind(engine, host="127.0.0.1", port=8765, tries=100):
    """Create the server on the first free port at or after `port`."""
    app = App(engine)
    handler = make_handler(app)
    last = None
    for p in range(port, port + tries):
        try:
            srv = ThreadingHTTPServer((host, p), handler)
        except OSError as e:
            last = e
            continue
        srv.daemon_threads = True
        app.port = srv.server_address[1]
        srv.app = app
        return srv
    raise OSError("no free port in %d-%d: %s" % (port, port + tries - 1, last))
