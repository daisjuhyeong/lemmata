"""S59: the research wiki (Karpathy's "LLM Wiki" pattern, applied to one research project).

    raw     (exists)  the code and paper clones, run records, claims, and the project's source locations (NAS, GPU server,
                      local folders the hub machine can read). Lemmata reads them and never writes to them.
    wiki    (new)     markdown pages written by the researcher's OWN Claude (ADR-015), kept in <hub>/wiki/ as a small git
                      repository so every change has a history. Lemmata never writes page text itself (ADR-016).
    schema  (new)     <hub>/wiki/SCHEMA.md: page types and rules, editable by the researcher; handed to Claude with every brief.

What Karpathy's gist leaves open is how the wiki follows a source that changes after it was ingested. Here every page lists
the exact source ids AND their hashes it was written from (front matter `sources:`). After each scan, rules compare those
hashes with the current source manifest: a page whose source changed is "stale", a source no page cites is a "candidate".
Only those go to Claude ("Update wiki" button, or nightly on the hub). Deciding WHAT needs rewriting takes no model.

Confirmation (founder, 2026-12-15): claim and decision pages wait for the researcher; experiment, method, dataset, note and
overview pages apply at once with a "changed" badge, unless the rules found a problem (a quote not in its sources, a cited
id that does not exist), in which case they wait too. Rules only in this module: no language model runs here.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from .errors import BadRequest, NotFound

SCHEMA = "lemmata.wiki/1"
DIR = "wiki"
PENDING = "wiki_pending.json"
LOCATIONS = "locations.json"
SOURCES_FILE = "wiki_sources.json"

TYPES = {   # type -> (folder or fixed path, needs the researcher's confirmation)
    "overview": ("overview.md", False),
    "claim": ("claims/", True),
    "decision": ("decisions/", True),
    "experiment": ("experiments/", False),
    "method": ("methods/", False),
    "dataset": ("datasets/", False),
    "note": ("notes/", False),
}
TYPE_ORDER = ("overview", "claim", "experiment", "method", "dataset", "decision", "note")
TYPE_WORD = {"overview": "Overview", "claim": "Claims", "experiment": "Experiments", "method": "Methods", "dataset": "Datasets",
             "decision": "Decisions", "note": "Notes"}
CANDIDATE_KINDS = ("section", "table", "figure", "run", "config", "claim")      # sources worth a page or a mention when uncited
LOC_KINDS = ("path", "ssh")
NOTES_ID = "notes"          # S72: the built-in location that holds the Markdown notes the researcher adds in Lemmata
NOTES_DIR = "notes"
NOTES_META = "notes.json"
NOTE_EXT = (".md", ".markdown", ".txt", ".csv")      # S76: .csv for a table exported from Notion or a spreadsheet
MAX_NOTE_BYTES = 1024 * 1024
MAX_NOTES = 500
LOC_ROLES = ("results", "data", "logs", "notes", "code", "other")
TEXT_EXT = {".py", ".sh", ".md", ".txt", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".json", ".jsonl", ".csv", ".tsv", ".tex", ".bib",
            ".log", ".rst", ".ipynb", ".r", ".jl", ".m"}
MAX_TEXT_BYTES = 2 * 1024 * 1024        # larger files and binaries are fingerprinted by size and time, never read
MAX_LOC_FILES = 20000
MAX_PAGES = 400
MAX_BODY = 24000
MAX_SOURCES = 80
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
CITE_RE = re.compile(r"\[src:([^\]\s]{1,200})\]")
QUOTE_RE = re.compile(r"[\"“]([^\"“”\n]{15,400})[\"”]")
LOC_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{0,23}$")
SSH_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}(@[A-Za-z0-9._-]{1,253})?:[^\s;|&`$<>]{1,400}$")

GUIDE = """# How this research wiki is written

You keep a wiki about ONE research project, for the researcher and for later Claude runs. Pages are markdown. The
researcher reads them to check what Lemmata "knows" about their research, and other Lemmata pages (Feedback, Ask) read
them first.

## Page types (one page per thing)
- overview: what the research claims, the questions it tests, the data and methods, where it stands. Exactly one.
- claim: one claim or hypothesis of the paper: the claim, the evidence for and against, the numbers, where the paper says it.
- experiment: one experiment: purpose, setup (configs, datasets, methods), runs, results, what it showed, open issues.
- method: one method, ours or a baseline: what it is, where it lives in the code, how ours differs.
- dataset: one dataset: origin, splits, preprocessing, which experiments use it.
- decision: one choice made during the research (why this metric, why this split): what, why, what it changed.
- note: anything else worth keeping that fits none of the above.

## Rules
1. Every factual sentence cites its source inline as [src:ID], with an ID from the source catalogue (wiki_brief pages
   2 and up). No source, no sentence. List every cited ID in the page's `sources`.
2. Quote exactly. Text in double quotes must appear word for word in one of the page's sources; Lemmata checks this.
3. Copy numbers exactly as the source prints them. Say "not found" rather than guess.
4. Write in plain sentences. Short sections: ## headings, bullets for parallel items, small tables for numbers.
5. Link related pages with markdown links to their paths, e.g. [Main results](experiments/main-results.md).
6. Update, do not duplicate: when a page for the thing exists, propose that page again with the same type and name.
7. Interpretation is the researcher's: report what the sources say; mark your own reading as "Reading:" so they can check it.

## Fields (structured part of a page; Lemmata's other pages read them)
Besides the text, give `fields` (a JSON object) on these page types, in the project-map format (project_brief explains it):
- overview: {"method": {"name", "aliases", "evidence"}, "base": {...} (only for an extension), "goal", "study", "roles", "ignore"}
- claim: {"id": "q1", "kind": "question|hypothesis", "label": "RQ1", "text": "<one sentence>", "claim": "<paper claim id if stated>",
  "scope": "base|extension", "evidence": [{"path", "line", "quote"}]}
- experiment: {"id", "name", "type", "tests": ["q1"], "files": ["results/{dataset}/{method}.csv"], "metric", "lower", "target",
  "method_column", "dataset_column", "where", "paper": ["tab:main"], "note", "planned", "no_results", "criteria"}
Evidence quotes and file patterns are checked like a project map. Other page types need no fields.
"""


def now_iso():
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _sha(text):
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _norm(s):
    return " ".join(str(s).lower().replace("’", "'").split())


def slug(s):
    out = re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")
    return out[:64].strip("-")


# ================================================================== source locations (NAS, GPU server, local folders)
def load_locations(hub):
    d = hub.read_json(LOCATIONS, None)
    if not isinstance(d, dict) or not isinstance(d.get("locations"), list):
        d = {"schema": "lemmata.locations/1", "locations": []}
    return d


def _patterns(v, name):
    if v is None:
        return []
    if isinstance(v, str):
        v = [x for x in v.split(",") if x.strip()]
    if not isinstance(v, list) or len(v) > 50 or not all(isinstance(x, str) and 0 < len(x.strip()) <= 200 for x in v):
        raise BadRequest("%s must be a list of up to 50 glob patterns" % name)
    return [x.strip() for x in v]


def clean_location(loc):
    """One location as given on the command line -> its stored form. Raises BadRequest."""
    if not isinstance(loc, dict):
        raise BadRequest("a location must be an object")
    lid = loc.get("id")
    if not isinstance(lid, str) or not LOC_ID_RE.match(lid):
        raise BadRequest("location id: lowercase letters, digits, - and _, starting with a letter, at most 24")
    if lid == NOTES_ID:
        raise BadRequest("location id %r is kept for the notes you add in Lemmata; pick another" % NOTES_ID)
    kind = loc.get("kind") or "path"
    if kind not in LOC_KINDS:
        raise BadRequest("location kind must be one of %s" % ", ".join(LOC_KINDS))
    role = loc.get("role") or "results"
    if role not in LOC_ROLES:
        raise BadRequest("location role must be one of %s" % ", ".join(LOC_ROLES))
    out = {"id": lid, "kind": kind, "role": role, "include": _patterns(loc.get("include"), "include"),
           "exclude": _patterns(loc.get("exclude"), "exclude"), "note": str(loc.get("note") or "")[:200]}
    if kind == "path":
        p = loc.get("path")
        if not isinstance(p, str) or not p.strip():
            raise BadRequest("a path location needs a folder")
        pp = Path(p).expanduser()
        if not pp.is_absolute():
            raise BadRequest("the folder must be an absolute path (as the hub machine sees it)")
        out["path"] = str(pp.resolve())
    else:
        r = loc.get("remote")
        if not isinstance(r, str) or not SSH_RE.match(r.strip()) or r.strip().startswith("-"):
            raise BadRequest("an ssh location needs host:/folder (or user@host:/folder)")
        out["remote"] = r.strip()
    return out


def set_location(hub, loc):
    loc = clean_location(loc)
    d = load_locations(hub)
    d["locations"] = [x for x in d["locations"] if x.get("id") != loc["id"]] + [loc]
    d["locations"].sort(key=lambda x: x["id"])
    hub.write_json(LOCATIONS, d)
    return d


def remove_location(hub, lid):
    d = load_locations(hub)
    keep = [x for x in d["locations"] if x.get("id") != lid]
    if len(keep) == len(d["locations"]):
        raise NotFound("no location %r" % lid)
    d["locations"] = keep
    hub.write_json(LOCATIONS, d)
    return d


def notes_location():
    return {"id": NOTES_ID, "kind": "notes", "role": "notes", "include": ["*.md", "*.markdown", "*.txt", "*.csv"], "exclude": [],
            "note": "Markdown notes you added in Lemmata"}


def all_locations(hub):
    """The configured locations plus the built-in notes folder (S72), which is listed only once it holds a note."""
    locs = [l for l in load_locations(hub)["locations"] if l.get("id") != NOTES_ID]
    if notes_dir(hub).is_dir() and any(notes_dir(hub).iterdir()):
        locs = [notes_location()] + locs
    return locs


def location_root(hub, loc):
    """The folder Lemmata reads for a location: the folder itself, or for ssh the read-only mirror the hub pulls into."""
    if loc.get("kind") == "notes":
        return notes_dir(hub)
    if loc.get("kind") == "ssh":
        return hub.path("mirrors", loc["id"])
    return Path(loc["path"])


def _wanted(rel, loc):
    if any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(os.path.basename(rel), p) for p in loc.get("exclude") or []):
        return False
    inc = loc.get("include") or []
    return not inc or any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(os.path.basename(rel), p) for p in inc)


def _file_hash(p, st):
    if p.suffix.lower() in TEXT_EXT and st.st_size <= MAX_TEXT_BYTES:
        try:
            data = p.read_bytes()
        except OSError:
            return None
        return "blob:" + hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    return "stat:%d:%d" % (st.st_size, int(st.st_mtime))


def scan_location(hub, loc):
    """-> (files {rel: {hash, size}}, warning or None). Hidden folders and the usual caches are skipped."""
    root = location_root(hub, loc)
    if not root.is_dir():
        return {}, "folder not reachable: %s" % root
    out, warn = {}, None
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in ("__pycache__", "node_modules", "wandb", ".git"))
        for fn in sorted(filenames):
            if fn.startswith("."):
                continue
            p = Path(dirpath) / fn
            rel = p.relative_to(root).as_posix()
            if not _wanted(rel, loc):
                continue
            try:
                st = p.lstat()
            except OSError:
                continue
            if not p.is_file() or p.is_symlink():
                continue
            h = _file_hash(p, st)
            if h:
                out[rel] = {"hash": h, "size": st.st_size}
            if len(out) >= MAX_LOC_FILES:
                return out, "more than %d files; only the first are tracked (add exclude patterns)" % MAX_LOC_FILES
    return out, warn


# ================================================================== S72: Markdown notes the researcher adds in Lemmata
# (founder, 2026-12-21: "upload a markdown file to Lemmata, it reads it, organizes it and updates the project, and the
# LLM-wiki as well"). A note is stored as a file in <project>/.lemmata/notes/ and becomes a source of the built-in "notes"
# location (loc:notes/<file>). Rules only here: no model runs on the hub. The owner's Claude reads new and changed notes on
# the next wiki run (Update wiki, or the nightly run) and folds them into the pages they are about; claim and decision pages
# still wait for the researcher. Replacing a note marks the pages built on it stale; removing it leaves them citing a
# missing source until the next run rewrites them.
NOTE_NAME_RE = re.compile(r"[^a-z0-9._-]+")


def notes_dir(hub):
    return hub.path(NOTES_DIR)


def note_file(name):
    """A safe file name for a note: lowercase slug, kept extension (.md by default). Raises BadRequest."""
    if not isinstance(name, str) or not name.strip():
        raise BadRequest("a note needs a file name")
    base = os.path.basename(name.strip().replace("\\", "/"))
    stem, ext = os.path.splitext(base)
    ext = ext.lower() if ext.lower() in NOTE_EXT else ".md"
    stem = NOTE_NAME_RE.sub("-", stem.lower()).strip("-.")[:80] or "note"
    return stem + ext


def _notes_meta(hub):
    d = hub.read_json(NOTES_META, None)
    if not isinstance(d, dict) or not isinstance(d.get("notes"), dict):
        d = {"schema": "lemmata.notes/1", "notes": {}}
    return d


def add_note(hub, name, text, by="you", replace=True):
    """Store one note. -> its file name. The same name replaces the earlier note (its pages then turn stale)."""
    if not isinstance(text, str) or not text.strip():
        raise BadRequest("the note is empty")
    data = text.lstrip("\ufeff").replace("\r\n", "\n").encode("utf-8")
    if len(data) > MAX_NOTE_BYTES:
        raise BadRequest("a note can be at most 1 MB of text; split it into several files")
    if "\x00" in text:
        raise BadRequest("this file is not text")
    fn = note_file(name)
    d = notes_dir(hub)
    hub.ensure()
    d.mkdir(parents=True, exist_ok=True)
    p = d / fn
    meta = _notes_meta(hub)
    if not p.exists() and len(meta["notes"]) >= MAX_NOTES:
        raise BadRequest("a project keeps at most %d notes; remove some first" % MAX_NOTES)
    if p.exists() and not replace:
        raise BadRequest("there is already a note called %s" % fn)
    tmp = p.with_name("." + fn + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)
    old = meta["notes"].get(fn) or {}
    meta["notes"][fn] = {"name": os.path.basename(name.strip())[:200], "added_at": old.get("added_at") or now_iso(),
                         "updated_at": now_iso(), "by": by, "bytes": len(data), "versions": int(old.get("versions") or 0) + 1}
    hub.write_json(NOTES_META, meta)
    return fn


def remove_note(hub, fn):
    p = notes_dir(hub) / note_file(fn)
    if not p.is_file():
        raise NotFound("no note %r" % fn)
    p.unlink()
    meta = _notes_meta(hub)
    meta["notes"].pop(p.name, None)
    hub.write_json(NOTES_META, meta)
    return p.name


def _note_title(text, fallback):
    for line in text.split("\n")[:40]:
        t = line.strip()
        if t.startswith("#"):
            return t.lstrip("#").strip()[:120] or fallback
    for line in text.split("\n")[:40]:
        if line.strip() and not line.strip().startswith("---"):
            return line.strip()[:120]
    return fallback


def notes_status(hub, pages, sources):
    """Every note with the pages that cite it (applied or waiting for the researcher), and whether the wiki has read it:
    new (no page cites it), changed (a page cites an older version), waiting (read, but a page built on it waits for the
    researcher's confirmation), read (in the wiki)."""
    d = notes_dir(hub)
    if not d.is_dir():
        return []
    meta = _notes_meta(hub)["notes"]
    pend = load_pending(hub)["pages"]
    out = []
    for p in sorted(d.iterdir()):
        if not p.is_file() or p.name.startswith(".") or p.suffix.lower() not in NOTE_EXT:
            continue
        sid = "loc:%s/%s" % (NOTES_ID, p.name)
        cur = (sources.get(sid) or {}).get("hash")
        by, old = [], False
        for rel, pg in sorted(pages.items()):
            for s, h in pg["meta"].get("sources") or []:
                if s == sid:
                    by.append({"path": rel, "title": pg["meta"].get("title") or rel, "type": pg["meta"].get("type")})
                    old = old or bool(h and cur and h != cur)
        waiting = False
        for rel, pg in sorted(pend.items()):
            if any((x[0] if isinstance(x, (list, tuple)) else x) == sid for x in pg.get("sources") or []):
                waiting = True
                if not any(b["path"] == rel for b in by):
                    by.append({"path": rel, "title": pg.get("title") or rel, "type": pg.get("type"), "waiting": True})
                else:
                    next(b for b in by if b["path"] == rel)["waiting"] = True
        try:
            text = p.read_text(encoding="utf-8", errors="replace")[:20000]
        except OSError:
            text = ""
        m = meta.get(p.name) or {}
        out.append({"file": p.name, "id": sid, "name": m.get("name") or p.name, "title": (m.get("name") or p.name) if p.suffix.lower() == ".csv" else _note_title(text, p.name),
                    "added_at": m.get("added_at"), "updated_at": m.get("updated_at"), "bytes": p.stat().st_size,
                    "state": "new" if not by else "changed" if old else "waiting" if waiting else "read", "pages": by})
    return out


# ================================================================== the source manifest
def build_sources(G, repos, runs_doc, claims_doc, hub):
    """Every raw item a page may cite: id -> {hash, kind, name, path (absolute, for reading), line, end_line}."""
    absof = {r["id"]: r.get("abs_path") for r in repos}
    src = {}
    for n in G.nodes.values():
        h = n.get("hash")
        if not h:
            continue
        loc = n.get("loc") or {}
        base = absof.get(n.get("repo"))
        path = str(Path(base) / loc["path"]) if base and loc.get("path") else None
        src[n["id"]] = {"hash": h, "kind": n["kind"], "name": n.get("name") or n["id"], "path": path,
                        "line": loc.get("line"), "end_line": loc.get("end_line"), "detail": (n.get("detail") or "")[:160]}
    for r in (runs_doc or {}).get("runs") or []:
        rid = r.get("id")
        if not rid:
            continue
        body = json.dumps({k: r.get(k) for k in sorted(r) if k not in ("received", "by")}, sort_keys=True, ensure_ascii=False)
        src["run:" + rid] = {"hash": _sha(body), "kind": "run", "name": "run " + (r.get("command") or rid)[:80], "path": None,
                             "line": None, "end_line": None, "detail": (r.get("time") or "")[:25], "text": body[:20000]}
    for c in (claims_doc or {}).get("claims") or []:
        if c.get("state") == "rejected" or not c.get("id"):
            continue
        cid = c["id"] if str(c["id"]).startswith("claim:") else "claim:" + str(c["id"])
        src[cid] = {"hash": _sha(c.get("text") or ""), "kind": "claim", "name": c.get("label") or cid, "path": None,
                    "line": (c.get("loc") or {}).get("line"), "end_line": None, "detail": (c.get("text") or "")[:160], "text": c.get("text") or ""}
    warnings = []
    for loc in all_locations(hub):
        files, warn = scan_location(hub, loc)
        if warn:
            warnings.append({"location": loc["id"], "message": warn})
        root = location_root(hub, loc)
        for rel, f in files.items():
            src["loc:%s/%s" % (loc["id"], rel)] = {"hash": f["hash"], "kind": "location", "role": loc["role"], "name": "%s: %s" % (loc["id"], rel),
                                                   "path": str(root / rel), "line": None, "end_line": None, "detail": "%d bytes" % f["size"]}
    return src, warnings


def source_text(s, limit=200000):
    """The readable text of one source, for checking quotes (paper units: their own lines only)."""
    if s.get("text") is not None:
        return s["text"]
    p = s.get("path")
    if not p:
        return ""
    pp = Path(p)
    try:
        if not pp.is_file() or pp.stat().st_size > MAX_TEXT_BYTES:
            return ""
        text = pp.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if s.get("line") and s.get("end_line"):
        lines = text.split("\n")
        text = "\n".join(lines[max(0, s["line"] - 1):s["end_line"]])
    return text[:limit]


# ================================================================== pages on disk
def wiki_dir(hub):
    return hub.path(DIR)


def page_path(ptype, name):
    folder = TYPES[ptype][0]
    if ptype == "overview":
        return folder
    return folder + name + ".md"


def render(meta, body):
    lines = ["---", "type: %s" % meta["type"], "title: %s" % meta["title"].replace("\n", " ")]
    if meta.get("summary"):
        lines.append("summary: %s" % meta["summary"].replace("\n", " "))
    lines.append("status: %s" % meta.get("status", "confirmed"))
    lines.append("sources:")
    for sid, h in meta.get("sources") or []:
        lines.append("  - %s %s" % (sid, h))
    for k in ("written_by", "written_at", "confirmed_by", "confirmed_at"):
        if meta.get(k):
            lines.append("%s: %s" % (k, meta[k]))
    if meta.get("fields"):
        lines.append("fields: %s" % json.dumps(meta["fields"], ensure_ascii=False, sort_keys=True))
    lines.append("---")
    return "\n".join(lines) + "\n\n" + body.strip() + "\n"


def parse(text):
    """Front matter + body. Tolerates hand edits; unknown keys are kept as text."""
    meta, body = {"sources": []}, text
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        if end > 0:
            head, body = text[4:end], text[end + 4:].lstrip("\n")
            in_src = False
            for ln in head.split("\n"):
                if ln.startswith("  - ") and in_src:
                    parts = ln[4:].split()
                    if parts:
                        meta["sources"].append((parts[0], parts[1] if len(parts) > 1 else ""))
                    continue
                in_src = False
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    k, v = k.strip(), v.strip()
                    if k == "sources":
                        in_src = True
                    elif k == "fields":
                        try:
                            f = json.loads(v)
                            meta["fields"] = f if isinstance(f, dict) else {}
                        except ValueError:
                            meta["fields"] = {}
                    elif k:
                        meta[k] = v
    return meta, body


def read_pages(hub):
    root = wiki_dir(hub)
    out = {}
    if not root.is_dir():
        return out
    for p in sorted(root.rglob("*.md")):
        rel = p.relative_to(root).as_posix()
        if rel in ("index.md", "log.md", "SCHEMA.md") or rel.startswith("."):
            continue
        try:
            meta, body = parse(p.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        meta.setdefault("type", rel.split("/")[0].rstrip("s") if "/" in rel else "note")
        meta.setdefault("title", rel)
        out[rel] = {"path": rel, "meta": meta, "body": body}
        if len(out) >= MAX_PAGES:
            break
    return out


def _git(hub, args):
    from .tree import run_git
    root = wiki_dir(hub)
    try:
        return run_git(root, ["-c", "user.name=Lemmata", "-c", "user.email=wiki@lemmata.local", "-c", "commit.gpgsign=false"] + args, check=False)
    except OSError:
        return None


def _ensure_dir(hub):
    root = wiki_dir(hub)
    root.mkdir(parents=True, exist_ok=True)
    if not (root / "SCHEMA.md").exists():
        (root / "SCHEMA.md").write_text(GUIDE, encoding="utf-8")
    if not (root / "log.md").exists():
        (root / "log.md").write_text("# Wiki log\n\nAppend-only. `time | operation | page | note`\n\n", encoding="utf-8")
    if not (root / ".git").exists():
        _git(hub, ["init", "-q"])
    return root


def _log(hub, op, page, note=""):
    root = _ensure_dir(hub)
    with open(root / "log.md", "a", encoding="utf-8") as f:
        f.write("%s | %s | %s | %s\n" % (now_iso()[:16].replace("T", " "), op, page or "-", " ".join(str(note).split())[:200]))


def _write_index(hub, pages):
    by = {t: [] for t in TYPE_ORDER}
    for p in pages.values():
        by.setdefault(p["meta"].get("type") or "note", []).append(p)
    lines = ["# Research wiki", "", "One line per page. Written by the researcher's Claude, checked by Lemmata's rules, confirmed by the researcher.", ""]
    for t in by:
        if not by[t]:
            continue
        lines += ["## " + TYPE_WORD.get(t, t.title()), ""]
        for p in sorted(by[t], key=lambda x: x["meta"].get("title", "").lower()):
            m = p["meta"]
            lines.append("- [%s](%s)%s" % (m.get("title"), p["path"], (" - " + m["summary"]) if m.get("summary") else ""))
        lines.append("")
    (_ensure_dir(hub) / "index.md").write_text("\n".join(lines), encoding="utf-8")


def _commit(hub, message):
    _write_index(hub, read_pages(hub))
    _git(hub, ["add", "-A"])
    _git(hub, ["commit", "-q", "-m", message[:200]])


def history(hub, path=None, limit=30):
    if not (wiki_dir(hub) / ".git").exists():
        return []
    args = ["log", "-n", str(limit), "--format=%h%x09%cI%x09%s"] + (["--", path] if path else [])
    p = _git(hub, args)
    if not p or p.returncode != 0:
        return []
    out = []
    for ln in p.stdout.decode("utf-8", "replace").splitlines():
        parts = ln.split("\t", 2)
        if len(parts) == 3:
            out.append({"commit": parts[0], "at": parts[1], "message": parts[2]})
    return out


# ================================================================== status: stale pages and candidates (rules only)
def status(pages, sources, pending):
    cited = set()
    rows = []
    for rel, p in sorted(pages.items()):
        m = p["meta"]
        changed, missing = [], []
        for sid, h in m.get("sources") or []:
            cited.add(sid)
            cur = sources.get(sid)
            if cur is None:
                missing.append(sid)
            elif h and cur["hash"] != h:
                changed.append(sid)
        st = "stale" if (changed or missing) else (m.get("status") or "confirmed")
        rows.append({"path": rel, "type": m.get("type"), "title": m.get("title"), "summary": m.get("summary") or "", "state": st,
                     "changed": changed, "missing": missing, "auto": m.get("status") == "auto", "written_at": m.get("written_at"),
                     "confirmed_by": m.get("confirmed_by"), "pending": rel in pending, "n_sources": len(m.get("sources") or [])})
    cand = [sid for sid, s in sources.items() if sid not in cited and (s["kind"] in CANDIDATE_KINDS or (s["kind"] == "location" and s.get("role") in ("results", "notes", "logs")))]
    cand.sort()
    return rows, cand


def unlinked(pages, sources):
    """Experiment pages that name no result files while the project has some (S62, founder 2026-12-15: the GPU results were
    connected but Claim 4 still said "No results yet"). Rules only: such a page goes back on the work list until its `files`
    field points at the files that hold its tables and figures, or it says why there are none (`planned`)."""
    if not any(s["kind"] in ("result", "data") or (s["kind"] == "location" and s.get("role") == "results") for s in sources.values()):
        return []
    out = []
    for rel, p in sorted(pages.items()):
        m = p["meta"]
        f = m.get("fields") or {}
        if m.get("type") == "experiment" and not f.get("files") and not f.get("no_results"):
            out.append(rel)
    return out


def load_pending(hub):
    d = hub.read_json(PENDING, None)
    if not isinstance(d, dict) or not isinstance(d.get("pages"), dict):
        d = {"schema": "lemmata.wiki_pending/1", "pages": {}}
    return d


def view(hub, sources, warnings, jobs=None):
    pages = read_pages(hub)
    pend = load_pending(hub)["pages"]
    rows, cand = status(pages, sources, pend)
    stale = [r for r in rows if r["state"] == "stale"]
    unl = unlinked(pages, sources)
    counts = {"pages": len(rows), "stale": len(stale), "pending": len(pend), "candidates": len(cand), "unlinked": len(unl),
              "unseen": sum(1 for r in rows if r["auto"] and r["state"] != "stale"), "sources": len(sources)}
    counts["queue"] = (counts["stale"] + counts["candidates"] + counts["unlinked"]) if (rows or pend) else (1 if sources else 0)
    locs = [l for l in all_locations(hub) if l.get("kind") != "notes"]
    notes = notes_status(hub, pages, sources)
    counts["notes"] = len(notes)
    counts["notes_unread"] = sum(1 for n in notes if n["state"] in ("new", "changed"))
    if counts["notes_unread"] and not counts["queue"]:
        counts["queue"] = counts["notes_unread"]
    by_kind = {}
    for s in sources.values():
        by_kind[s["kind"]] = by_kind.get(s["kind"], 0) + 1
    return {"schema": SCHEMA, "built": bool(rows or pend), "counts": counts, "pages": rows,
            "pending": [dict(v, path=k) for k, v in sorted(pend.items())], "candidates": cand[:300], "unlinked": unl,
            "locations": [dict(l, files=sum(1 for k in sources if k.startswith("loc:%s/" % l["id"]))) for l in locs],
            "warnings": warnings, "sources_by_kind": by_kind, "types": {t: {"folder": TYPES[t][0], "confirm": TYPES[t][1]} for t in TYPES},
            "history": history(hub, limit=15), "notes": notes}


def page(hub, path, sources):
    pages = read_pages(hub)
    p = pages.get(path)
    pend = load_pending(hub)["pages"].get(path)
    if p is None and pend is None:
        raise NotFound("no wiki page %r" % path)
    out = {"path": path, "page": None, "pending": pend, "history": history(hub, path, 20)}
    if p:
        m = p["meta"]
        rows, _c = status({path: p}, sources, {})
        out["page"] = {"meta": {k: v for k, v in m.items() if k not in ("sources", "fields")}, "fields": m.get("fields"), "body": p["body"], "state": rows[0]["state"],
                       "changed": rows[0]["changed"], "missing": rows[0]["missing"],
                       "sources": [{"id": sid, "hash": h, "name": (sources.get(sid) or {}).get("name"), "kind": (sources.get(sid) or {}).get("kind"),
                                    "now": "changed" if sid in rows[0]["changed"] else "missing" if sid in rows[0]["missing"] else "same"} for sid, h in m.get("sources") or []]}
    return out


# ================================================================== the brief for the researcher's Claude
PER_PAGE = 250


def brief(hub, sources, project_name, overview, page_no=1):
    pages = read_pages(hub)
    pend = load_pending(hub)["pages"]
    rows, cand = status(pages, sources, pend)
    ids = sorted(sources)
    n_pages = 1 + max(1, (len(ids) + PER_PAGE - 1) // PER_PAGE)
    if page_no == 1:
        root = _ensure_dir(hub)
        schema = (root / "SCHEMA.md").read_text(encoding="utf-8", errors="replace")[:12000]
        stale = [{"path": r["path"], "title": r["title"], "changed": r["changed"][:40], "missing": r["missing"][:40]} for r in rows if r["state"] == "stale"]
        locs = [{"id": l["id"], "role": l["role"], "folder": str(location_root(hub, l)), "note": l.get("note")} for l in all_locations(hub)]
        unl = unlinked(pages, sources)
        work = ("Build the wiki from scratch: an overview page first, then a page per claim, experiment, method and dataset the sources show."
                if not rows else "Update the wiki: rewrite every stale page from its changed sources, and add or extend pages for the uncited candidates that matter. Leave pages that are not stale alone.")
        if unl:
            work += (" These experiment pages name no result files although the project has result files: %s. For each, find the files that hold its "
                     "tables and figures (read any README or index in the results folders that maps paper tables and figures to folders; folder names may "
                     "not follow the paper's numbering), set fields.files to patterns relative to the code repository (e.g. results/paper/RQ1/**/*.csv), "
                     "cite those files, and drop planned. If it truly has no result files yet, keep planned true and set fields.no_results to the reason." % ", ".join(unl))
        nts = [n for n in notes_status(hub, pages, sources) if n["state"] in ("new", "changed")]
        if nts:
            work += (" The researcher added these Markdown notes in Lemmata (new or changed since the wiki last read them): %s. Read each "
                     "one whole. Fold what it says into the pages it is about: a claim, result or open issue into that claim or experiment "
                     "page, a choice and its reason into a decision page, a method or dataset detail into that page; propose each touched "
                     "page again in full, citing the note as [src:loc:notes/<file>] next to the sentences it supports. Give a note page of its "
                     "own only to what fits no other page. A note is the researcher's own word, not a result: where it disagrees with the "
                     "paper, code or results, write both and say so; do not settle it. Every note must be cited by at least one page."
                     % ", ".join(n["file"] for n in nts))
        return {"page": 1, "pages": n_pages, "next_page": 2, "project": project_name, "schema": schema, "work": work,
                "index": [{"path": r["path"], "type": r["type"], "title": r["title"], "summary": r["summary"], "state": r["state"]} for r in rows],
                "stale": stale, "unlinked": unl, "candidates": cand[:200], "candidates_total": len(cand), "locations": locs, "overview": overview,
                "notes": [n for n in notes_status(hub, pages, sources) if n["state"] in ("new", "changed")],
                "how_to_submit": "Call propose_wiki_pages with pages=[{type, name (a short slug; ignored for overview), title, summary, body, sources:[ids]}]. "
                                 "Read a current page with wiki_page. Use Read, Grep and Glob on the absolute paths in the catalogue and in locations."}
    k = page_no - 2
    chunk = ids[k * PER_PAGE:(k + 1) * PER_PAGE]
    cat = []
    for sid in chunk:
        s = sources[sid]
        row = {"id": sid, "kind": s["kind"], "name": s["name"]}
        if s.get("path"):
            row["path"] = s["path"]
        if s.get("line"):
            row["lines"] = [s["line"], s.get("end_line") or s["line"]]
        if s.get("detail"):
            row["detail"] = s["detail"]
        cat.append(row)
    return {"page": page_no, "pages": n_pages, "next_page": page_no + 1 if page_no < n_pages else None, "catalogue": cat}


# ================================================================== proposals: rules check, then apply or wait
def check_page(raw, sources):
    """One proposed page -> (clean page or None, problems list, dropped list). Problems block auto-apply; drops are fixed."""
    dropped, problems = [], []
    if not isinstance(raw, dict):
        return None, [], ["a page must be an object"]
    t = raw.get("type")
    if t not in TYPES:
        return None, [], ["type must be one of %s" % ", ".join(TYPES)]
    name = "overview" if t == "overview" else slug(raw.get("name") or raw.get("title") or "")
    if not name or not SLUG_RE.match(name):
        return None, [], ["%s page needs a name" % t]
    title = " ".join(str(raw.get("title") or "").split())[:120]
    if not title:
        return None, [], ["%s/%s needs a title" % (t, name)]
    body = str(raw.get("body") or "").replace("\r\n", "\n").strip()
    if not body:
        return None, [], ["%s/%s has no body" % (t, name)]
    if len(body) > MAX_BODY:
        body = body[:MAX_BODY]
        dropped.append("body cut to %d characters" % MAX_BODY)
    srcs = raw.get("sources") or []
    if not isinstance(srcs, list):
        srcs = []
    keep = []
    for sid in srcs[:MAX_SOURCES * 2]:
        if not isinstance(sid, str):
            continue
        if sid in sources:
            if sid not in keep:
                keep.append(sid)
        else:
            dropped.append("unknown source %s removed" % sid[:80])
    for sid in CITE_RE.findall(body):
        if sid not in sources:
            problems.append("cites %s, which is not in the catalogue" % sid[:80])
        elif sid not in keep:
            keep.append(sid)
    keep = keep[:MAX_SOURCES]
    if not keep:
        return None, [], ["%s/%s cites no known source" % (t, name)]
    texts = None
    for q in QUOTE_RE.findall(body):
        if texts is None:
            texts = [_norm(source_text(sources[s])) for s in keep]
        if not any(_norm(q) in tx for tx in texts if tx):
            problems.append("quote not found in its sources: \"%s\"" % q[:80])
    fields = raw.get("fields")
    if fields is not None and not isinstance(fields, dict):
        dropped.append("fields must be an object; removed")
        fields = None
    if fields and len(json.dumps(fields, ensure_ascii=False)) > 20000:
        dropped.append("fields over 20000 characters; removed")
        fields = None
    page = {"type": t, "name": name, "path": page_path(t, name), "title": title, "fields": fields or None, "summary": " ".join(str(raw.get("summary") or "").split())[:200],
            "body": body, "sources": [[s, sources[s]["hash"]] for s in keep]}
    return page, problems[:20], dropped[:20]


def _apply(hub, pg, by, confirmed_by=None, status_word=None):
    root = _ensure_dir(hub)
    dest = (root / pg["path"]).resolve()
    if not dest.is_relative_to(root.resolve()):
        raise BadRequest("bad page path")
    dest.parent.mkdir(parents=True, exist_ok=True)
    meta = {"type": pg["type"], "title": pg["title"], "summary": pg.get("summary"), "sources": [tuple(x) for x in pg["sources"]],
            "status": status_word or ("confirmed" if confirmed_by else "auto"), "written_by": pg.get("by") or by, "written_at": pg.get("at") or now_iso(),
            "fields": pg.get("fields")}
    if confirmed_by:
        meta["confirmed_by"], meta["confirmed_at"] = confirmed_by, now_iso()
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.write_text(render(meta, pg["body"]), encoding="utf-8")
    os.replace(tmp, dest)


def propose(hub, raw_pages, sources, by="agent", remove=None):
    """Claude's pages -> rules check -> applied (auto types, no problems) or pending (claims, decisions, problems)."""
    if not isinstance(raw_pages, list) or not raw_pages and not remove:
        raise BadRequest("pages must be a non-empty list")
    if len(raw_pages) > 60:
        raise BadRequest("at most 60 pages per call; send the rest in another call")
    _ensure_dir(hub)
    pend = load_pending(hub)
    applied, waiting, refused, notes = [], [], [], []
    for raw in raw_pages:
        pg, problems, dropped = check_page(raw, sources)
        if pg is None:
            refused += dropped
            continue
        pg.update(by=by, at=now_iso(), problems=problems, dropped=dropped)
        needs = TYPES[pg["type"]][1] or bool(problems)
        if needs:
            old = read_pages(hub).get(pg["path"])
            pg["before"] = old["body"] if old else None
            pend["pages"][pg["path"]] = pg
            waiting.append({"path": pg["path"], "why": "needs your confirmation" if TYPES[pg["type"]][1] else "; ".join(problems[:3])})
        else:
            _apply(hub, pg, by)
            pend["pages"].pop(pg["path"], None)
            applied.append(pg["path"])
            _log(hub, "ingest", pg["path"], "by %s, %d sources" % (by, len(pg["sources"])))
        if dropped:
            notes.append({"path": pg["path"], "fixed": dropped})
    for rel in remove or []:
        if isinstance(rel, str) and rel in read_pages(hub):
            pend["pages"][rel] = {"path": rel, "remove": True, "by": by, "at": now_iso(), "type": read_pages(hub)[rel]["meta"].get("type"),
                                  "title": read_pages(hub)[rel]["meta"].get("title")}
            waiting.append({"path": rel, "why": "removal needs your confirmation"})
    hub.write_json(PENDING, pend)
    if applied:
        _commit(hub, "ingest: %d page(s) by %s" % (len(applied), by))
    return {"applied": applied, "waiting": waiting, "refused": refused, "fixed": notes}


def act(hub, action, path=None, body=None, by="you"):
    pend = load_pending(hub)
    if action == "confirm_all":
        paths = sorted(pend["pages"])
    elif action in ("confirm", "reject"):
        if path not in pend["pages"]:
            raise NotFound("nothing waits for %r" % path)
        paths = [path]
    elif action == "seen":
        pages = read_pages(hub)
        targets = [path] if path else [k for k, p in pages.items() if p["meta"].get("status") == "auto"]
        for rel in targets:
            p = pages.get(rel)
            if not p:
                continue
            m = p["meta"]
            pg = {"type": m.get("type"), "title": m.get("title"), "summary": m.get("summary"), "path": rel, "body": p["body"],
                  "sources": [list(x) for x in m.get("sources") or []], "by": m.get("written_by"), "at": m.get("written_at"), "fields": m.get("fields")}
            _apply(hub, pg, m.get("written_by"), confirmed_by=by)
        if targets:
            _commit(hub, "seen: %d page(s) by %s" % (len(targets), by))
            _log(hub, "confirm", path or "all changed", "seen by %s" % by)
        return {"ok": True}
    elif action == "edit":
        pages = read_pages(hub)
        p = pages.get(path)
        if not p or not isinstance(body, str) or not body.strip():
            raise BadRequest("edit needs an existing page and its new text")
        m = p["meta"]
        pg = {"type": m.get("type"), "title": m.get("title"), "summary": m.get("summary"), "path": path, "body": body[:MAX_BODY],
              "sources": [list(x) for x in m.get("sources") or []], "by": by, "at": now_iso(), "fields": m.get("fields")}
        _apply(hub, pg, by, confirmed_by=by)
        _commit(hub, "edit: %s by %s" % (path, by))
        _log(hub, "edit", path, "by %s" % by)
        return {"ok": True}
    else:
        raise BadRequest("action must be confirm, confirm_all, reject, seen or edit")
    for rel in paths:
        pg = pend["pages"].pop(rel)
        if action == "reject":
            _log(hub, "reject", rel, "by %s" % by)
            continue
        if pg.get("remove"):
            f = wiki_dir(hub) / rel
            if f.is_file():
                f.unlink()
            _log(hub, "remove", rel, "confirmed by %s" % by)
        else:
            _apply(hub, pg, pg.get("by"), confirmed_by=by)
            _log(hub, "confirm", rel, "by %s" % by)
    hub.write_json(PENDING, pend)
    if action != "reject" and paths:
        _commit(hub, "%s: %d page(s) by %s" % (action, len(paths), by))
    return {"ok": True, "paths": paths}


def lint(hub, sources):
    """Rules part of Karpathy's lint: broken page links, pages citing nothing that still exists, duplicate titles."""
    pages = read_pages(hub)
    out = []
    titles = {}
    for rel, p in pages.items():
        for target in re.findall(r"\]\(([^)\s]+\.md)\)", p["body"]):
            t = os.path.normpath(os.path.join(os.path.dirname(rel), target)).replace("\\", "/")
            if t not in pages and t not in ("index.md",):
                out.append({"path": rel, "problem": "links to %s, which does not exist" % target})
        srcs = p["meta"].get("sources") or []
        if srcs and not any(s in sources for s, _h in srcs):
            out.append({"path": rel, "problem": "none of its sources exist any more"})
        k = _norm(p["meta"].get("title", ""))
        if k in titles:
            out.append({"path": rel, "problem": "same title as %s" % titles[k]})
        titles[k] = rel
    return out


# ================================================================== S60: the wiki as Lemmata's ground (claims and the project map)
def map_doc(pages):
    """The project map as the wiki's overview, claim and experiment pages state it (their `fields`). -> (doc or None, {id: page})."""
    ov = next((p for p in pages.values() if p["meta"].get("type") == "overview"), None)
    f = ((ov or {}).get("meta") or {}).get("fields") or {}
    doc = {k: f[k] for k in ("method", "base", "goal", "study", "roles", "ignore") if f.get(k) is not None}
    qs, xs, where = [], [], {}
    for rel, p in sorted(pages.items()):
        m, ff = p["meta"], p["meta"].get("fields") or {}
        stem = rel.rsplit("/", 1)[-1][:-3]
        if m.get("type") == "claim" and ff.get("text"):
            q = dict(ff)
            q["id"] = str(q.get("id") or stem)[:40]
            q.setdefault("kind", "question")
            q.setdefault("label", (m.get("title") or q["id"])[:24])
            q.setdefault("evidence", [])
            qs.append(q)
            where[q["id"]] = rel
        elif m.get("type") == "experiment" and ff.get("files"):
            x = dict(ff)
            x["id"] = str(x.get("id") or stem)[:40]
            x.setdefault("name", m.get("title") or x["id"])
            x.setdefault("tests", [])
            x.setdefault("paper", [])
            xs.append(x)
            where["exp:" + x["id"]] = rel
    if not qs and not xs:
        return None, {}
    doc["questions"], doc["experiments"] = qs, xs
    return doc, where


def ground_key(doc, pages, where):
    body = json.dumps(doc, sort_keys=True, ensure_ascii=False) + "|" + "|".join("%s=%s" % (w, pages[w]["meta"].get("status")) for w in sorted(set(where.values())) if w in pages)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:20]


def _src_near(sources, path, line):
    """The source id that holds path:line: the innermost paper unit around that line, else the file itself."""
    best, size = None, None
    for sid, s in sources.items():
        p = s.get("path") or ""
        if not path or not (p == path or p.endswith("/" + path.lstrip("/"))):
            continue
        a, b = s.get("line"), s.get("end_line")
        if a and b and line and a <= line <= b:
            if size is None or b - a < size:
                best, size = sid, b - a
        elif best is None and not a:
            best = sid
    return best


def migrate_pages(m, sources, project_name, result_ids):
    """Pages from a confirmed project map, so the wiki starts from what the researcher already confirmed. The text is a plain
    listing of the map's own fields (no interpretation is written); Claude can rewrite it later. -> list of raw pages."""
    out = []
    meth = m.get("method") or {}
    ev_src = lambda evs: [x for x in (_src_near(sources, e.get("path"), e.get("line")) for e in evs or []) if x]
    ov_src = ev_src(meth.get("evidence"))
    body = ["## Method", "**%s**%s %s" % (meth.get("name") or "Not named", (" (also: %s)" % ", ".join(meth.get("aliases") or [])) if meth.get("aliases") else "", " ".join("[src:%s]" % s for s in ov_src))]
    if m.get("base"):
        body += ["", "Extends **%s**. Goal: %s" % ((m["base"] or {}).get("name"), m.get("goal") or "not stated")]
    body += ["", "## Questions"] + ["- %s %s ([page](claims/%s.md))" % (q.get("label") or q["id"], q.get("text"), slug(q["id"])) for q in m.get("questions") or []]
    body += ["", "## Experiments"] + ["- %s ([page](experiments/%s.md))" % (x.get("name") or x["id"], slug(x["id"])) for x in m.get("experiments") or []]
    out.append({"type": "overview", "name": "overview", "title": project_name, "summary": "From your confirmed project map", "body": "\n".join(body),
                "sources": ov_src or sorted(s for s in sources if s.startswith("tex:"))[:1] or sorted(sources)[:1],
                "fields": {k: m.get(k) for k in ("method", "base", "goal", "study", "roles", "ignore") if m.get(k) is not None}})
    for q in m.get("questions") or []:
        srcs = ev_src(q.get("evidence")) or ([q["claim_id"]] if q.get("claim_id") in sources else [])
        lines = ["## Claim", q.get("text") or "", ""] + ["> %s [src:%s]" % (e.get("quote") or "", s) for e, s in zip(q.get("evidence") or [], srcs)]
        tests = [x for x in m.get("experiments") or [] if q["id"] in (x.get("tests") or [])]
        lines += ["", "## Tested by"] + (["- [%s](../experiments/%s.md)" % (x.get("name") or x["id"], slug(x["id"])) for x in tests] or ["- No experiment yet."])
        out.append({"type": "claim", "name": slug(q["id"]), "title": "%s: %s" % (q.get("label") or q["id"], (q.get("text") or "")[:80]), "summary": (q.get("text") or "")[:200],
                    "body": "\n".join(lines), "sources": srcs or ov_src or sorted(sources)[:1],
                    "fields": {k: q[k] for k in ("id", "kind", "label", "text", "claim", "scope", "evidence") if q.get(k) is not None}})
    for x in m.get("experiments") or []:
        srcs = [("tex:" + p) if ("tex:" + p) in sources else p for p in x.get("paper") or []]
        srcs = [s for s in srcs if s in sources] + result_ids.get(x["id"], [])[:30]
        lines = ["## Setup", x.get("note") or "No note.", "", "- Type: %s" % (x.get("type") or "other"), "- Main number: %s (%s is better)" % (x.get("metric") or "?", "lower" if x.get("lower") else "higher"),
                 "- Result files: %s" % ", ".join("`%s`" % f for f in x.get("files") or []), "- In the paper: %s" % (" ".join("[src:%s]" % s for s in srcs if s.startswith("tex:")) or "not linked"),
                 "", "## Tests"] + ["- [%s](../claims/%s.md)" % (t, slug(t)) for t in x.get("tests") or []]
        out.append({"type": "experiment", "name": slug(x["id"]), "title": x.get("name") or x["id"], "summary": (x.get("note") or "")[:200], "body": "\n".join(lines),
                    "sources": srcs or ov_src or sorted(sources)[:1], "fields": {k: v for k, v in x.items() if k not in ("matched", "files_found", "status")}})
    return out


def apply_confirmed(hub, raw_pages, sources, actor):
    """Write migrated pages as already confirmed (they restate what the researcher confirmed in the map)."""
    done, refused = [], []
    for raw in raw_pages:
        pg, problems, dropped = check_page(raw, sources)
        if pg is None:
            refused += dropped
            continue
        pg["by"] = "migration"
        _apply(hub, pg, "migration", confirmed_by=actor)
        done.append(pg["path"])
    if done:
        _log(hub, "migrate", "%d pages" % len(done), "from the confirmed project map, by %s" % actor)
        _commit(hub, "migrate: %d page(s) from the confirmed project map" % len(done))
    return {"applied": done, "refused": refused}
