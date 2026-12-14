"""Notion pages followed read-only (S54, ADR-017 proposed). The hub keeps a copy of one Notion page, its sub-pages and its
tables in the project folder `notion/`, a small git repository with one commit per change it saw. This module reads that
history and says what changed: rows added, removed or edited (field by field, old -> new), lines of page text changed, and
where the paper names a changed row. Rules only, no model (ADR-006); nothing here talks to Notion.

Layout of the copy (written by lemmata.hub.notion):
    page.md                    the followed page as markdown
    pages/<slug>-<id8>.md      its sub-pages (two levels at most)
    tables/<slug>-<id8>.md     each table (data source) as a markdown table, the title column first
    rows/<table>/<row>.md      the page behind each row (for the ODAD survey: one page per model, with his summary of it)
    .rows/<data source id>.json  the same table as {"title", "columns", "rows": {row id: {"title", "cells": {column: text}}}}
"""
from __future__ import annotations

import difflib
import json
import re

from .tree import run_git

SCHEMA = "lemmata.notion/1"
DIR = "notion"
STATUS = "notion.json"          # in the project's .lemmata/: what the hub last saw (page, title, checked_at, error)
MAX_COMMITS = 120
MAX_ROWS_SHOWN = 30
MAX_LINES_SHOWN = 20
MAX_MENTIONS = 5
COPY_SUBJECT = "Copied the page behind each row of "      # the hub's commit right after following (hub.projects)
LIST_HEADS = ("model", "models", "method", "methods", "dataset", "datasets", "dataset name")


def _git(mirror, args):
    p = run_git(mirror, args, check=False)
    return p.stdout.decode("utf-8", "replace") if p.returncode == 0 else None


def _show(mirror, rev, path):
    if not rev:
        return None
    return _git(mirror, ["show", "%s:%s" % (rev, path)])


def _rows(text):
    try:
        d = json.loads(text) if text else None
    except ValueError:
        return None
    return d if isinstance(d, dict) and isinstance(d.get("rows"), dict) else None


def rows_diff(old, new):
    """Two .rows documents (either may be None) -> what changed, row by row and field by field."""
    o = (old or {}).get("rows") or {}
    n = (new or {}).get("rows") or {}
    out = {"title": (new or old or {}).get("title") or "Table", "added": [], "removed": [], "changed": [],
           "columns_added": [c for c in (new or {}).get("columns") or [] if c not in ((old or {}).get("columns") or [])] if old else [],
           "columns_removed": [c for c in (old or {}).get("columns") or [] if c not in ((new or {}).get("columns") or [])] if new else []}
    for rid in n:
        if rid not in o:
            out["added"].append({"id": rid, "title": n[rid].get("title") or "(untitled)"})
    for rid in o:
        if rid not in n:
            out["removed"].append({"id": rid, "title": o[rid].get("title") or "(untitled)"})
    for rid in n:
        if rid not in o:
            continue
        a, b = o[rid], n[rid]
        fields = []
        if (a.get("title") or "") != (b.get("title") or ""):
            fields.append({"col": "title", "old": a.get("title") or "", "new": b.get("title") or ""})
        ac, bc = a.get("cells") or {}, b.get("cells") or {}
        for col in sorted(set(ac) | set(bc)):
            if col in out["columns_added"] or col in out["columns_removed"]:
                continue      # a whole new column is said once, not on every row
            if (ac.get(col) or "") != (bc.get(col) or ""):
                fields.append({"col": col, "old": ac.get(col) or "", "new": bc.get(col) or ""})
        if fields:
            out["changed"].append({"id": rid, "title": b.get("title") or a.get("title") or "(untitled)", "old_title": a.get("title") or "", "fields": fields})
    return out


def text_diff(old, new):
    """Changed lines of a page: [{"old": line or None, "new": line or None}], blank lines ignored."""
    a = [x for x in (old or "").splitlines() if x.strip()]
    b = [x for x in (new or "").splitlines() if x.strip()]
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        olds, news = a[i1:i2], b[j1:j2]
        for k in range(max(len(olds), len(news))):
            out.append({"old": olds[k] if k < len(olds) else None, "new": news[k] if k < len(news) else None})
    return out


def _page_title(text, path):
    m = re.match(r"\s*#\s+(.+)", text or "")
    return m.group(1).strip() if m else path


def summary_line(tables, pages):
    """One line for a commit message and the Trail, e.g. "Models: 1 added, 2 edited (Category); page text: 3 lines"."""
    parts = []
    for t in tables:
        bits = []
        if t["added"]:
            bits.append("%d added" % len(t["added"]))
        if t["removed"]:
            bits.append("%d removed" % len(t["removed"]))
        if t["changed"]:
            cols = []
            for r in t["changed"]:
                for f in r["fields"]:
                    if f["col"] not in cols:
                        cols.append(f["col"])
            bits.append("%d edited (%s)" % (len(t["changed"]), ", ".join(cols[:3]) + (", …" if len(cols) > 3 else "")))
        if t["columns_added"]:
            bits.append("new column %s" % ", ".join(t["columns_added"][:3]))
        if t["columns_removed"]:
            bits.append("column removed: %s" % ", ".join(t["columns_removed"][:3]))
        if bits:
            parts.append("%s: %s" % (t["title"], ", ".join(bits)))
    rp = [p for p in pages if p.get("row")]
    if len(rp) > 3:      # many row pages at once (a new table, or the first copy of its pages): one phrase
        parts.append("%d row pages (%s)" % (len(rp), ", ".join(p["title"] for p in rp[:3]) + ", …"))
        pages = [p for p in pages if not p.get("row")]
    for p in pages:
        n = len(p["lines"])
        if p.get("state") == "added":
            parts.append("new page %s" % p["title"])
        elif p.get("state") == "removed":
            parts.append("page removed: %s" % p["title"])
        elif n:
            parts.append("%s: %d line%s" % (p["title"], n, "" if n == 1 else "s"))
    return "; ".join(parts) or "Notion copy updated"


def compare_trees(read_old, read_new, names_old, names_new):
    """What changed between two versions of the copy. read_*: path -> text or None; names_*: the file names in each."""
    tables, pages = [], []
    for path in sorted(set(names_old) | set(names_new)):
        if path.startswith(".rows/") and path.endswith(".json"):
            a, b = _rows(read_old(path)) if path in names_old else None, _rows(read_new(path)) if path in names_new else None
            d = rows_diff(a, b)
            if b is None and a is not None:
                d["gone"] = True
            if a is None and b is not None:
                d["new"] = True
            if d["added"] or d["removed"] or d["changed"] or d["columns_added"] or d["columns_removed"] or d.get("gone"):
                tables.append(d)
        elif path.endswith(".md") and (path == "page.md" or path.startswith(("pages/", "rows/"))):
            a = read_old(path) if path in names_old else None
            b = read_new(path) if path in names_new else None
            if a == b:
                continue
            p = {"path": path, "title": _page_title(b if b is not None else a, path), "lines": text_diff(a, b), "row": path.startswith("rows/")}
            if a is None:
                p["state"], p["lines"] = "added", []
            elif b is None:
                p["state"], p["lines"] = "removed", []
            pages.append(p)
    return tables, pages


def history(mirror, n=MAX_COMMITS):
    """The copy's commits, newest first, each with what it changed."""
    out = []
    log = _git(mirror, ["log", "-n", str(n), "--format=%H%x1f%P%x1f%cI%x1f%s"])
    for ln in (log or "").splitlines():
        parts = ln.split("\x1f")
        if len(parts) != 4:
            continue
        sha, parents, t, subj = parts
        parent = parents.split()[0] if parents.strip() else None
        names_new = set((_git(mirror, ["ls-tree", "-r", "--name-only", sha]) or "").splitlines())
        if parent is None:      # the first copy: nothing changed yet, it is where following started
            tables_n = sum(1 for x in names_new if x.startswith(".rows/"))
            pages_n = sum(1 for x in names_new if x == "page.md" or x.startswith("pages/"))
            rows_n = sum(1 for x in names_new if x.startswith("rows/"))
            out.append({"sha": sha, "short": sha[:7], "time": t, "subject": subj[:300], "first": True, "tables": [], "pages": [],
                        "counts": {"tables": tables_n, "pages": pages_n, "row_pages": rows_n}})
            continue
        if subj.startswith(COPY_SUBJECT):      # the pages behind the rows, copied right after following: not edits
            out.append({"sha": sha, "short": sha[:7], "time": t, "subject": subj[:300], "first": True, "tables": [], "pages": [],
                        "counts": {"row_pages": sum(1 for x in names_new if x.startswith("rows/"))}})
            continue
        touched = set((_git(mirror, ["diff", "--name-only", parent, sha]) or "").splitlines())
        names_old = set((_git(mirror, ["ls-tree", "-r", "--name-only", parent]) or "").splitlines())
        tables, pages = compare_trees(lambda p_: _show(mirror, parent, p_), lambda p_: _show(mirror, sha, p_),
                                      names_old & touched, names_new & touched)
        out.append({"sha": sha, "short": sha[:7], "time": t, "subject": subj[:300], "first": False, "tables": tables, "pages": pages})
    return out


def trim(entry):
    """Keep a commit small enough for a page: the first rows and lines only, with how many more there were."""
    e = dict(entry)
    tabs = []
    for t in entry.get("tables") or []:
        t = dict(t)
        for k in ("added", "removed", "changed"):
            if len(t[k]) > MAX_ROWS_SHOWN:
                t[k + "_more"] = len(t[k]) - MAX_ROWS_SHOWN
                t[k] = t[k][:MAX_ROWS_SHOWN]
        tabs.append(t)
    pages = []
    allp = entry.get("pages") or []
    if len(allp) > MAX_ROWS_SHOWN:
        e["pages_more"] = len(allp) - MAX_ROWS_SHOWN
        allp = allp[:MAX_ROWS_SHOWN]
    for p in allp:
        p = dict(p)
        if len(p["lines"]) > MAX_LINES_SHOWN:
            p["more"] = len(p["lines"]) - MAX_LINES_SHOWN
            p["lines"] = p["lines"][:MAX_LINES_SHOWN]
        pages.append(p)
    e["tables"], e["pages"] = tabs, pages
    return e


def mentions(name, places, phrase_re):
    """Places of the paper that name a row (whole words, any case). Names shorter than 3 characters are not looked for."""
    name = (name or "").strip()
    if len(name) < 3 or len(name) > 120:
        return []
    rx = phrase_re(name)
    out = []
    for p in places:
        if rx.search(p.get("plain") or ""):
            out.append({"path": p["path"], "line": p["line"], "kind": p.get("kind"), "text": (p.get("plain") or "")[:200]})
            if len(out) >= MAX_MENTIONS:
                break
    return out


def list_files(mirror_dir, read):
    """The copy's table files that the survey's list check can read: a table whose first column is named Model, Method or
    Dataset. A Notion table's first column is its title, which Notion calls Name by default, so Name alone is not enough."""
    out = {}
    base = mirror_dir / "tables"
    if not base.is_dir():
        return out
    for f in sorted(base.iterdir()):
        if not f.name.endswith(".md") or f.is_symlink() or not f.is_file():
            continue
        text = read(f)
        if text is None:
            continue
        m = re.search(r"^\|\s*([^|\n]+?)\s*\|", text, re.M)
        if m and re.sub(r"[^a-z ]+", " ", m.group(1).lower()).strip() in LIST_HEADS:
            out["tables/" + f.name] = text
    return out
