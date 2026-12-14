"""The survey's taxonomy against the author's own Notion model pages (S57). Rules only, no model (ADR-006).

Founder (thread 2026-12-14): "in the individual pages, I have summarized the details of the models, which is very very
important for taxonomy building", and he chose to see how the taxonomy is organised from those pages. The hub keeps a copy
of each table row's page (lemmata.engine.notion: rows/<table>/<row>.md and .rows/<id>.json). Here:

- model_pages():  each model's Notion page (by the row title) with its text and the row's cells.
- brief_models(): what the author's agent reads, after the paper, before it proposes the taxonomy.
- clean_basis():  the agent's "basis" per model (short exact phrases from that model's Notion page that put it in its
                  category); a phrase not found on that page is dropped.
- check():        per model of the confirmed taxonomy: its page, whether each basis phrase is still on it, and whether a
                  Notion column that names the axis's categories says another category.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import notion as notionsrc

MAX_BASIS = 4
MAX_QUOTE = 300
BRIEF_PER_PAGE = 15
BRIEF_TEXT = 2500

GUIDE = """
The author keeps one Notion page per model (below the paper, on the last pages of this brief: "notion_models"). The
taxonomy is built from those pages. For every model you put in a category, add to that category:

  "basis": {"MODEL NAME": ["a short exact phrase (5 to 25 words) from that model's Notion page that places it here", ...]}

Use one to three phrases per model, copied exactly from its page as shown (Lemmata drops a phrase it cannot find on that
model's page). If a model's page places it differently from the paper, follow the paper for "models" and say so in a
phrase from the page; Lemmata shows the author both. Leave a model out of "basis" when its page says nothing about the axis."""


def norm(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def _plain(md):
    """The page's text without markdown marks, for finding a quote."""
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md or "")
    t = re.sub(r"[*_`~>#]+", " ", t)
    return re.sub(r"\s+", " ", t).strip().lower()


def model_pages(mirror: Path):
    """{normalised model name: {"title", "path", "text", "table", "cells"}} from the Notion copy (empty when there is none)."""
    out = {}
    rows_dir = mirror / "rows"
    if not rows_dir.is_dir():
        return out
    cells = {}       # (table id prefix, row id prefix), 8 hex each, as in rows/<table>-<id8>/<row>-<id8>.md -> (table title, cells)
    meta = mirror / ".rows"
    if meta.is_dir():
        for f in sorted(meta.glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            for rid, r in (d.get("rows") or {}).items():
                cells[(f.stem[:8], rid.replace("-", "")[:8])] = (d.get("title") or "Table", r.get("cells") or {}, r.get("title") or "")
    for f in sorted(rows_dir.rglob("*.md")):
        if f.is_symlink() or not f.is_file() or f.stat().st_size > 2 * 1024 * 1024:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        m = re.match(r"\s*#\s+(.+)", text)
        title = m.group(1).strip() if m else f.stem
        key = (f.parent.name.rsplit("-", 1)[-1], f.stem.rsplit("-", 1)[-1])
        table, cs, _ = cells.get(key, (f.parent.name.rsplit("-", 1)[0].replace("-", " "), {}, title))
        k = norm(title)
        if k and k not in out:
            out[k] = {"title": title, "path": f.relative_to(mirror).as_posix(), "text": text, "table": table, "cells": cs}
    return out


def find_page(pages, model):
    return pages.get(norm(model))


def brief_models(pages, page):
    """One page of the Notion models for the agent: [{"model", "table", "fields", "text"}] and how many pages there are."""
    items = sorted(pages.values(), key=lambda p: (p["table"], p["title"].lower()))
    n = (len(items) + BRIEF_PER_PAGE - 1) // BRIEF_PER_PAGE
    chunk = items[(page - 1) * BRIEF_PER_PAGE: page * BRIEF_PER_PAGE] if page >= 1 else []
    return [{"model": p["title"], "table": p["table"], "fields": p["cells"],
             "text": p["text"][:BRIEF_TEXT] + ("\n[… page continues]" if len(p["text"]) > BRIEF_TEXT else "")} for p in chunk], n


def clean_basis(doc, clean, pages, note):
    """Copy the agent's basis into the cleaned map, keeping only phrases found on that model's Notion page."""
    if not pages:
        return
    raw = {}
    for ax in (doc.get("taxonomy") or []) if isinstance(doc.get("taxonomy"), list) else []:
        for cat in (ax.get("categories") or []) if isinstance(ax, dict) and isinstance(ax.get("categories"), list) else []:
            if isinstance(cat, dict) and isinstance(cat.get("basis"), dict):
                raw[(str(ax.get("name") or "").strip(), str(cat.get("name") or "").strip())] = cat["basis"]
    for ax in clean.get("taxonomy") or []:
        for cat in ax["categories"]:
            b = raw.get((ax["name"], cat["name"])) or {}
            kept = {}
            for model in cat["models"]:
                qs = b.get(model)
                if qs is None:
                    qs = next((v for k, v in b.items() if norm(k) == norm(model)), None)
                if not isinstance(qs, list):
                    continue
                pg = find_page(pages, model)
                if pg is None:
                    note("dropped", cat["id"], "no Notion page for model %r, so its basis was dropped" % model)
                    continue
                body = _plain(pg["text"])
                ok = []
                for q in qs[:MAX_BASIS]:
                    q = q.strip() if isinstance(q, str) else ""
                    if not q or len(q) > MAX_QUOTE:
                        continue
                    if _plain(q) and _plain(q) in body:
                        ok.append(q)
                    else:
                        note("dropped", cat["id"], "phrase not found on the Notion page of %s: %r" % (model, q[:70]))
                if ok:
                    kept[model] = ok
            if kept:
                cat["basis"] = kept


def _axis_columns(axis, pages):
    """Notion columns that name this axis's categories: a column is the axis's when its values name at least two of them,
    or when every value it holds is one of them."""
    names = {norm(c["name"]): c for c in axis["categories"]}
    hits, allv = {}, {}
    for p in pages.values():
        for col, val in (p["cells"] or {}).items():
            for v in re.split(r",\s*", val or ""):
                if not norm(v):
                    continue
                allv.setdefault(col, set()).add(norm(v))
                if norm(v) in names:
                    hits.setdefault(col, set()).add(norm(v))
    return [col for col, vs in hits.items() if len(vs) >= 2 or vs == allv.get(col)]


def check(conf, pages):
    """-> rows, one per model of each axis: the category, its Notion page, the basis phrases (still on the page or not),
    and what a Notion column says. state: ok | no_page | no_basis | basis_changed | notion_differs."""
    rows = []
    if not conf or not pages:
        return rows
    for ax in conf.get("taxonomy") or []:
        cols = _axis_columns(ax, pages)
        names = {norm(c["name"]): c["name"] for c in ax["categories"]}
        for cat in ax["categories"]:
            basis = cat.get("basis") or {}
            for model in cat["models"]:
                pg = find_page(pages, model)
                r = {"key": hashlib.sha1(("nt|%s|%s|%s" % (ax["name"], cat["name"], norm(model))).encode("utf-8")).hexdigest()[:12], "axis": ax["name"], "axis_id": ax["id"], "category": cat["name"],
                     "category_id": cat["id"], "model": model, "page": None, "basis": [], "notion": [], "state": "ok"}
                if pg is None:
                    r["state"], r["why"] = "no_page", "No Notion page for %s." % model
                    rows.append(r)
                    continue
                r["page"] = {"title": pg["title"], "path": pg["path"], "table": pg["table"]}
                body = _plain(pg["text"])
                for q in basis.get(model) or []:
                    r["basis"].append({"quote": q, "found": _plain(q) in body})
                for col in cols:
                    vals = [v for v in re.split(r",\s*", (pg["cells"] or {}).get(col) or "") if norm(v)]
                    said = [names[norm(v)] for v in vals if norm(v) in names]
                    if said:
                        r["notion"].append({"column": col, "says": said})
                differs = [n for x in r["notion"] for n in x["says"] if norm(n) != norm(cat["name"])]
                same = any(norm(n) == norm(cat["name"]) for x in r["notion"] for n in x["says"])
                if differs and not same:
                    r["state"], r["why"] = "notion_differs", "Notion's %s says %s; the taxonomy puts %s under %s." % (
                        r["notion"][0]["column"], ", ".join(differs), model, cat["name"])
                elif r["basis"] and not all(b["found"] for b in r["basis"]):
                    r["state"], r["why"] = "basis_changed", "%s's Notion page no longer says what placed it under %s." % (model, cat["name"])
                elif not r["basis"]:
                    r["state"], r["why"] = "no_basis", "Nothing on %s's Notion page is tied to %s yet." % (model, cat["name"])
                rows.append(r)
    for r in rows:
        r["status"] = r["state"]
    return rows


def unplaced(conf, pages):
    """Models with a Notion page that the confirmed taxonomy does not place at all."""
    placed = {norm(m) for ax in (conf or {}).get("taxonomy") or [] for c in ax["categories"] for m in c["models"]}
    tables = {p["table"] for k, p in pages.items() if k in placed}      # only tables the taxonomy draws from (not a to-do table)
    return sorted(p["title"] for k, p in pages.items() if k not in placed and p["table"] in tables)


def mirror_of(root):
    return Path(root) / notionsrc.DIR
