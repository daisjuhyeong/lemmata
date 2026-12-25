"""The survey atlas (S76): one taxonomy read from everything the researcher keeps about it.

A survey's taxonomy lives in several places at once: a table of papers (a CSV exported from Notion or a spreadsheet), a
wiki or notes in Markdown (a page per model, concept pages, comparison tables), the model list on GitHub, and the paper
itself (the confirmed survey map). They drift apart: a paper is added to the table and never reaches the wiki, two places
put a model in different categories, a sentence says "only X does this" after a second one arrived. This module lines them
up, model by model and axis by axis:

    axes       the categorical columns of the fullest table; other tables' columns are matched by name ("Label" is
               "Availability of label")
    models     every model with its value on each axis, which source says so, its page in the notes, where else it is named
    unwritten  models in the table, of the kinds the notes have pages for, that have no page yet
    unplaced   models in the table with an axis still empty
    differs    a model whose sources disagree on an axis
    recheck    counts in the notes that no longer match, and sentences with "only", "every", "no" ... about a category
               that has gained models since
    flags      the open problems the researcher listed in the notes themselves
    naming     one value written two ways ("Reconstruction", "Reconstruction error")

Rules only, no model (ADR-006, ADR-016). It never decides who is right: every row shows each source's words and line, and
the researcher marks it fixed or leave as is. Nothing here writes to the notes, the paper or Notion.
"""
import csv
import io
import re
from collections import Counter

from .survey import MODEL_HEADERS, hnorm, md_tables, phrase_re, sha, vnorm

SCHEMA = "lemmata.survey.atlas/1"
MARKS_STORE = "survey_atlas_marks.json"
NOT_AXES = {"paper", "paper name", "paper title", "title", "venue", "year", "url", "link", "links", "github", "code", "status", "person", "priority",
            "note", "notes", "memo", "authors", "author", "reference", "ref", "cite", "citation", "created", "published", "domain", "resources"}
PAPER_COLS = ("paper name", "paper title", "paper", "title")
DROP_COLS = {"delete", "deleted", "exclude", "excluded", "drop", "dropped", "removed"}
NO_WORDS = {"", "no", "none", "false", "n a", "x"}
MAX_VALUE = 40              # a longer cell is a sentence, not a category
MAX_VALUES = 14
MAX_PAGE = 12000
MAX_MENTIONS = 12
MAX_RECHECK = 120
NUMBER_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_NUM = "|".join(w for w in NUMBER_WORDS if w not in ("zero", "one"))
_NOUN = r"(?:models?|methods?|detectors?|approach(?:es)?|papers?|works?)"
# what makes a sentence depend on who is in the category: a quantifier over models, a number of models, or a superlative
SWEEPING = re.compile(r"\b(?:every|each|all|only|no|none|neither|both)\b(?:\W+[\w-]+){0,4}?\W+%s\b|\b(?:%s|\d{1,3})\b(?:\W+[\w-]+){0,2}?\W+%s\b|\b(?:the|these|all|across all) (?:%s)\b(?! [\w-]*(?:properties|sites|windows|forms|tests|principles|axes))"
                      r"|\b(?:densest|untested|unexplored|rarest)\b" % (_NOUN, _NUM, _NOUN, _NUM), re.I)
FLAG_HEAD = re.compile(r"\b(flags?|open (?:issues?|questions?|problems?)|to[ -]?check|to[ -]?do)\b", re.I)
SKIP_HEAD = re.compile(r"^(log|change ?log|history|index|table of contents|contents|references)$|\btable of contents\b", re.I)
HEAD_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*$")
ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")


# ------------------------------------------------------------------ small helpers
def _bare(name):
    """A model's name without its citation: "ToyNet [35]" -> "ToyNet"."""
    return re.sub(r"\s*\[[^\]]*\]", "", name or "").strip()


def _tokens(h):
    return [t[:-1] if len(t) > 3 and t.endswith("s") and not t.endswith("ss") else t for t in hnorm(h).split()]


def _values(cell):
    """The categories one cell holds: "Local Point, Global Group" -> two."""
    out = []
    for v in re.split(r"\s*[,;·]\s*|\s+and\s+", (cell or "").strip()):
        v = v.strip()
        if v and v not in ("-", "—", "–") and v not in out:
            out.append(v)
    return out


def _clean(text):
    return re.sub(r"\s+", " ", re.sub(r"[*_`]{1,3}", "", text or "")).strip()


def _name_re(name):
    """A model's name in prose. An all-capitals name may also be a word (ADJUSTS, "adjusts"), so its case counts."""
    rx = phrase_re(name)
    return re.compile(rx.pattern) if name.isupper() else rx


def match_axis(header, axes):
    """The axis a column is about: the same name, or one name's words all inside the other's. None when two fit."""
    h = set(_tokens(header))
    if not h:
        return None
    same = [a for a in axes if set(_tokens(a)) == h]
    if same:
        return same[0]
    near = [a for a in axes if h < set(_tokens(a)) or set(_tokens(a)) < h]
    return near[0] if len(near) == 1 else None


def _places(text):
    """Line references the researcher wrote down: L903 to 905."""
    return list(dict.fromkeys(re.findall(r"\bL\d{2,5}(?:(?: to |-|–)\d{2,5})?", text)))[:8]


# ------------------------------------------------------------------ reading the sources
def read_csv(name, text):
    """A spreadsheet or Notion export as one table: {source, line, header, rows}. None when it has no model column."""
    text = (text or "").lstrip("\ufeff")
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error:
        return None
    if len(rows) < 2:
        return None
    return {"source": name, "line": 1, "header": [c.strip() for c in rows[0]],
            "rows": [{"line": k + 2, "cells": [c.strip() for c in r]} for k, r in enumerate(rows[1:]) if any(c.strip() for c in r)]}


def _model_col(header):
    hs = [hnorm(x) for x in header]
    named = [k for k, x in enumerate(hs) if x in MODEL_HEADERS and x != "name"]
    return named[0] if named else hs.index("name") if "name" in hs else None


def model_tables(name, text):
    """The tables of one source that have a column of models and at least one more."""
    ts = [read_csv(name, text)] if name.lower().endswith(".csv") else [dict(t, source=name) for t in md_tables(name, text)]
    out = []
    for t in ts:
        k = _model_col(t["header"]) if t else None
        if k is not None and len(t["header"]) >= 2 and t["rows"]:
            out.append(dict(t, col=k))
    return out


def headings(text):
    """[{level, title, line, end}]: end is the last line of the section, sub-sections included. Code fences are skipped."""
    out, fence = [], False
    lines = (text or "").split("\n")
    for i, ln in enumerate(lines, 1):
        if ln.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else HEAD_RE.match(ln)
        if m:
            out.append({"level": len(m.group(1)), "title": _clean(m.group(2)), "line": i, "end": len(lines)})
    for k, h in enumerate(out):
        nxt = next((x for x in out[k + 1:] if x["level"] <= h["level"]), None)
        if nxt:
            h["end"] = nxt["line"] - 1
    return out


# ------------------------------------------------------------------ one value, several spellings
def value_groups(raw):
    """raw: Counter of spellings on one axis. -> {spelling key: canonical spelling}, and the pairs written two ways.
    Joined: the same words; a word and its longer form (Incremental, Incrementally); a phrase that begins with the other when
    only one does (Reconstruction, Reconstruction error); "None" and the axis's one "No ..." value."""
    best = {}
    for v, n in raw.items():
        best.setdefault(hnorm(v), Counter())[v] += n
    keys = sorted(best, key=lambda k: (-sum(best[k].values()), k))
    parent = {k: k for k in keys}

    def root(k):
        while parent[k] != k:
            k = parent[k]
        return k

    def join(a, b):
        a, b = root(a), root(b)
        if a != b:
            lo, hi = sorted((a, b), key=keys.index)
            parent[hi] = lo

    for k in keys:
        longer = [o for o in keys if o != k and o.startswith(k + " ")]
        if len(longer) == 1:
            join(k, longer[0])
        for o in keys:
            if o != k and " " not in k and " " not in o and len(k) >= 8 and o.startswith(k) and len(o) - len(k) <= 3:
                join(k, o)
    nos = [k for k in keys if k.startswith("no ") and k != "no"]
    if "none" in best and len(nos) == 1:
        join("none", nos[0])
    shown = {root(k): best[root(k)].most_common(1)[0][0] for k in keys}
    if "none" in best and len(nos) == 1:      # "No detection" says more than "None" on its own
        shown[root("none")] = best[nos[0]].most_common(1)[0][0]
    canon = {k: shown[root(k)] for k in keys}
    pairs = {}
    for k in keys:
        pairs.setdefault(canon[k], []).append(best[k].most_common(1)[0][0])
    return canon, {c: vs for c, vs in pairs.items() if len(vs) > 1}


# ------------------------------------------------------------------ the atlas
def _axes_of(t):
    """The columns of a table that sort models into categories: short, repeated values."""
    out = []
    for k, h in enumerate(t["header"]):
        hn = hnorm(h)
        if k == t["col"] or not hn or hn in NOT_AXES or hn in DROP_COLS:
            continue
        cells = [r["cells"][k] for r in t["rows"] if k < len(r["cells"]) and r["cells"][k].strip()]
        vals = {hnorm(v) for c in cells for v in _values(c)}
        if len(cells) < 3 or not vals or len(vals) > min(MAX_VALUES, max(2, len(cells) * 0.6)):
            continue
        if any(len(v) > MAX_VALUE for v in vals) or all(re.fullmatch(r"[\d. ]+", v) for v in vals):
            continue
        out.append((k, h))
    return out


def build(notes, lists=None, survey_map=None):
    """notes: {file: text} the researcher added (.csv, .md, .txt). lists: {path: text} of the GitHub or Notion model lists.
    survey_map: the confirmed map. -> the atlas, without marks."""
    texts = dict(notes)
    tables = [dict(t, kind="table" if n.lower().endswith(".csv") else "notes") for n in sorted(notes) for t in model_tables(n, notes[n])]
    tables += [dict(t, kind="list") for n in sorted(lists or {}) for t in model_tables(n, lists[n])]
    ranked = sorted(((len(_axes_of(t)) >= 2, t["kind"] == "table", len(t["rows"]), len(_axes_of(t)), -k) for k, t in enumerate(tables)), reverse=True)
    out = {"schema": SCHEMA, "state": "none", "sources": [], "axes": [], "models": [], "unwritten": [], "unplaced": [], "differs": [], "recheck": [], "flags": [], "naming": []}
    if not ranked or not ranked[0][0]:
        return out
    ref = tables[-ranked[0][-1]]
    axes = [h for _, h in _axes_of(ref)]
    # the notes' own fullest table says in which order the researcher thinks of the axes; the first one is the main axis
    own = max((t for t in tables if t["kind"] == "notes"), key=lambda t: sum(1 for h in t["header"] if match_axis(h, axes)), default=None)
    if own is not None:
        order = [a for a in (match_axis(h, axes) for h in own["header"]) if a]
        axes = list(dict.fromkeys(order)) + [a for a in axes if a not in order]

    # every statement "model M is V on axis A", with the source and line that says it
    names, models, said = {}, {}, []

    def model(name):
        name = _bare(name)
        k = vnorm(name)
        if not k or len(name) > 60:
            return None
        if k not in names:
            names[k] = name
            models[k] = {"name": name, "paper": None, "venue": None, "year": None, "excluded": False, "in": [], "pages": [], "mentions": []}
        return k

    for t in sorted(tables, key=lambda t: t is not ref):
        cols = {k: match_axis(h, axes) for k, h in enumerate(t["header"]) if k != t["col"]}
        hs = [hnorm(h) for h in t["header"]]
        if t["kind"] == "list" and sum(1 for a in cols.values() if a) < 2:
            continue
        for r in t["rows"]:
            m = model(r["cells"][t["col"]]) if t["col"] < len(r["cells"]) else None
            if not m:
                continue
            M = models[m]
            if t["source"] not in M["in"]:
                M["in"].append(t["source"])
            for k, cell in enumerate(r["cells"][:len(hs)]):
                if hs[k] in DROP_COLS and hnorm(cell) not in NO_WORDS:
                    M["excluded"] = True
                elif hs[k] in PAPER_COLS and k != t["col"]:
                    M["paper"] = M["paper"] or cell or None
                elif hs[k] == "venue":
                    M["venue"] = M["venue"] or cell or None
                elif hs[k] == "year" and re.match(r"(19|20)\d\d", cell):
                    M["year"] = M["year"] or int(cell[:4])
                elif cols.get(k):
                    vs = _values(cell)
                    if vs and all(len(v) <= MAX_VALUE for v in vs):
                        said.append({"model": m, "axis": cols[k], "raw": vs, "source": t["source"], "line": r["line"], "kind": t["kind"]})
    for ax in (survey_map or {}).get("taxonomy") or []:
        a = match_axis(ax["name"], axes)
        by = {}
        for c in ax["categories"] if a else []:
            for mm in c["models"]:
                by.setdefault(mm, []).append((c["name"], (c.get("where") or [{}])[0]))
        for mm, cs in by.items():
            m = model(mm)
            if m:
                if "paper" not in models[m]["in"]:
                    models[m]["in"].append("paper")
                w = cs[0][1]
                said.append({"model": m, "axis": a, "raw": [c for c, _ in cs], "source": w.get("path") or "paper", "line": w.get("line"), "kind": "paper"})

    # the notes' pages: a heading that is a model's name. Its own "A · B · C" lines are statements too.
    canon, naming = {}, []
    for a in axes:
        raw = Counter(v for s in said if s["axis"] == a for v in s["raw"])
        canon[a], pairs = value_groups(raw)
        naming += [{"axis": a, "use": c, "also": [v for v in vs if v != c], "key": sha("atlas-name", a, c)} for c, vs in sorted(pairs.items())]
    owner = {}
    for a in axes:
        for k in canon[a]:
            owner.setdefault(k, []).append(a)
    owner = {k: v[0] for k, v in owner.items() if len(v) == 1 and k != "none"}
    heads = {n: headings(texts[n]) for n in notes if not n.lower().endswith(".csv")}
    for n, hs in heads.items():
        lines = texts[n].split("\n")
        for h in hs:
            m = vnorm(_bare(h["title"]))
            if m not in models:
                continue
            body = "\n".join(lines[h["line"]:h["end"]]).strip()
            if not body:
                continue
            models[m]["pages"].append({"file": n, "line": h["line"], "end": h["end"], "body": body[:MAX_PAGE], "cut": len(body) > MAX_PAGE})
            if n not in models[m]["in"]:
                models[m]["in"].append(n)
            for i in range(h["line"], h["end"]):
                parts = _values(re.sub(r"^[^.:]{1,30}[.:]\s+", "", _clean(ITEM_RE.sub(r"\1", lines[i]))))
                by = {}
                for p in parts:
                    if hnorm(p) in owner:
                        by.setdefault(owner[hnorm(p)], []).append(p)
                if len(parts) >= 3 and " · " in lines[i] and len(by) >= 2:
                    said += [{"model": m, "axis": a, "raw": vs, "source": n, "line": i + 1, "kind": "notes"} for a, vs in by.items()]

    for s in said:
        s["values"] = sorted({canon[s["axis"]].get(hnorm(v), v) for v in s["raw"]})
    where = {}
    for s in said:
        where.setdefault((s["model"], s["axis"]), []).append(s)
    for m, M in models.items():
        M["key"] = m
        M["values"] = {a: where[(m, a)][0]["values"] for a in axes if (m, a) in where}      # the reference table was read first

    # which kinds of model the notes are about: the main axis's values among the models with a page
    main = axes[0]
    paged = [M for M in models.values() if M["pages"] and not M["excluded"]]
    kinds = {v for M in paged for v in M["values"].get(main, [])}
    live = [M for M in models.values() if not M["excluded"]]
    for M in live:
        M["scope"] = not kinds or bool(kinds & set(M["values"].get(main, [])))
    joined = [M for M in live if M["scope"] and paged and not M["pages"]]
    out["scope"] = {"axis": main, "values": sorted(kinds)}

    for M in live:
        miss = [a for a in axes if a not in M["values"]]
        if miss:
            out["unplaced"].append({"key": sha("atlas-unplaced", M["key"]), "status": "check", "model": M["name"], "missing": miss, "all": len(miss) == len(axes)})
    placed = [M for M in live if any(a in M["values"] for a in axes[1:])]
    listed = {v for M in placed if set(M["in"]) & set(heads) for v in M["values"].get(main, [])}      # kinds of model the notes have at least in a table
    for M in placed:
        need = "page" if M in joined else "row" if heads and not M["scope"] and not set(M["in"]) & set(heads) and listed & set(M["values"].get(main, [])) else None
        if need:
            out["unwritten"].append({"key": sha("atlas-unwritten", M["key"]), "status": "check", "need": need, "model": M["name"], "values": M["values"], "year": M["year"], "paper": M["paper"]})
    # the file with the most pages is the wiki its sentences were written for: a model whose page came in another file is still new to it
    pages_in = lambda n: [M for M in live if any(p["file"] == n for p in M["pages"])]      # noqa: E731
    wiki_file = max(heads, key=lambda n: len(pages_in(n)), default=None) if paged else None
    noted = [M for M in live if wiki_file in M["in"]]
    totals = {}      # the wiki's own totals, which a sentence may repeat: all models, and those with a page
    if paged and len(live) > len(noted):
        totals = {len(noted): sum(1 for M in live if M["values"].get(main)), len(pages_in(wiki_file)): sum(1 for M in live if M["scope"])}
    for (m, a), ss in where.items():
        if models[m]["excluded"] or len({tuple(s["values"]) for s in ss}) < 2:
            continue
        says = {}
        for s in ss:
            says.setdefault((s["source"], tuple(s["values"])), {"source": s["source"], "line": s["line"], "values": s["values"], "kind": s["kind"]})
        out["differs"].append({"key": sha("atlas-differs", m, a, *["/".join(v["values"]) for v in says.values()]), "status": "differs", "model": models[m]["name"], "axis": a, "says": list(says.values())})

    names_re = {m: _name_re(M["name"]) for m, M in models.items()}
    for n, hs in heads.items():
        new = [M for M in live if M["scope"] and M not in pages_in(n)] if n == wiki_file else joined
        _read_prose(out, n, texts[n].split("\n"), hs, axes, canon, live, new, models, names_re, totals)
    out["recheck"] = out["recheck"][:MAX_RECHECK]

    for a in axes:
        n = Counter(v for M in live for v in M["values"].get(a, []))
        out["axes"].append({"name": a, "values": [{"name": v, "n": c, "scope": sum(1 for M in live if M["scope"] and v in M["values"].get(a, []))} for v, c in n.most_common()]})
    for n, k in [(t["source"], t["kind"]) for t in tables] + [(n, "notes") for n in heads] + ([("paper", "paper")] if any(s["kind"] == "paper" for s in said) else []):
        if not any(x["name"] == n for x in out["sources"]) and any(n in M["in"] for M in models.values()):
            out["sources"].append({"name": n, "kind": k, "models": sum(1 for M in models.values() if n in M["in"] and not M["excluded"]),
                                   "pages": sum(1 for M in models.values() if any(p["file"] == n for p in M["pages"])), "reference": n == ref["source"]})
    out["naming"] = naming
    out["models"] = sorted(models.values(), key=lambda M: (M["excluded"], M["name"].lower()))
    out["state"] = "ok"
    return out


def _read_prose(out, name, lines, hs, axes, canon, live, joined, models, names_re, totals):
    """Mentions, flags and statements to check again, from one Markdown file."""
    spell = {a: sorted({(v, c) for k, c in canon[a].items() for v in (k, hnorm(c))}, key=lambda x: -len(x[0])) for a in axes}
    page_lines = {i for M in models.values() for p in M["pages"] if p["file"] == name for i in range(p["line"], p["end"] + 1)}

    def named(text):
        """The categories a text names: [(axis, value)]. Longest spelling first, each place read once."""
        t, got = " " + hnorm(text) + " ", []
        for a in axes:
            rest = t
            for sp, c in spell[a]:
                if sp and sp != "none" and " %s " % sp in rest:
                    rest = rest.replace(" %s " % sp, " | ")
                    if (a, c) not in got:
                        got.append((a, c))
        return got

    def has(M, a, v):
        return v in M["values"].get(a, [])

    stack, group, fence = [], None, False
    heads = {h["line"]: h for h in hs}
    for i, ln in enumerate(lines, 1):
        if ln.lstrip().startswith("```"):
            fence = not fence
        if i in heads:
            h = heads[i]
            stack = [x for x in stack if x["level"] < h["level"]] + [h]
            group = None
            continue
        raw = ln.strip()
        if fence or not raw or raw.startswith((">", "---")):
            continue
        section = stack[-1]["title"] if stack else None
        if any(SKIP_HEAD.search(x["title"]) for x in stack):
            continue
        table = raw.startswith("|")
        item = ITEM_RE.match(ln)
        text = _clean(item.group(1) if item else raw)
        if not table and re.fullmatch(r"\*\*[^*]+\*\*", raw):
            group = text
            continue
        hit = [m for m, rx in names_re.items() if rx.search(text)]
        if any(FLAG_HEAD.search(x["title"]) for x in stack) and item and not table:
            m = re.match(r"\*\*(.+?)\*\*\s*(.*)$", item.group(1).strip())
            title = _clean(m.group(1)).rstrip(".") if m else None
            body = _clean(m.group(2)) if m else text
            out["flags"].append({"key": sha("atlas-flag", name, title or body), "status": "check", "title": title, "text": body, "group": group, "file": name, "line": i,
                                 "models": [models[x]["name"] for x in hit], "places": _places(text)})
            continue
        if i in page_lines:
            continue
        if not table:
            for m in hit:
                if len(models[m]["mentions"]) < MAX_MENTIONS:
                    models[m]["mentions"].append({"file": name, "line": i, "section": section, "text": text[:700]})
        # counts: "Unsupervised 12 · Window 7" and "Members (3)" under a category
        pairs = [(named(p.group(1)), int(p.group(2))) for p in re.finditer(r"([A-Za-z][A-Za-z\- ]+?)\s+(\d{1,4})(?=\s*(?:[·|,;.]|$))", text)]
        pairs = [(c[0], n) for c, n in pairs if len(c) == 1]
        counts = []
        if len(pairs) >= 2:
            counts = pairs
        else:
            mb = re.search(r"\b(?:members|models)\b[^()]{0,12}\((\d{1,4})\)", text, re.I)
            if mb:
                lead = re.match(r"\s*\*\*(.+?)\*\*", item.group(1)) if item else None
                c = (named(lead.group(1)) if lead else []) or (named(section or ""))
                if len(c) == 1:
                    counts = [(c[0], int(mb.group(1)))]
        wrong = []
        for (a, v), n in counts:
            now = sum(1 for M in live if M["scope"] and has(M, a, v))
            if now != n:
                wrong.append({"axis": a, "value": v, "was": n, "now": now, "new": [M["name"] for M in joined if has(M, a, v)]})
        if wrong:
            out["recheck"].append({"key": sha("atlas-count", name, text), "status": "check", "kind": "count", "file": name, "line": i, "section": section, "text": text[:700], "counts": wrong, "places": _places(text), "about": [],
                                   "new": sorted({x for w in wrong for x in w["new"]})})
            continue
        if table or not joined:
            continue
        # sentences that depend on who is in a category, about a category that gained models
        above = {}
        for x in stack:
            for a, v in named(x["title"]):
                above[a] = {v}
        lead = re.match(r"\*\*(.+?)\*\*\s*(.*)$", item.group(1).strip()) if item else None      # a bold label names what the line is about
        if lead:
            above.update({a: {v} for a, v in named(_clean(lead.group(1)))})
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z])", _clean(lead.group(2)) if lead else text):
            w = SWEEPING.search(sent)
            solo = next((m for m in hit if re.search(r"\b(?:[Oo]nly|[Ss]ole|[Ss]ingle)\s+(?:\w+\s+)?" + names_re[m].pattern + r"|" + names_re[m].pattern + r"\s+(?:is|was) the (?:only|sole|one)\b", sent)), None)
            if not w and solo is None:
                continue
            old = [(int(x) if x.isdigit() else NUMBER_WORDS[x.lower()]) for x in re.findall(r"\b(\d{1,3}|%s)\b(?=(?:\W+[\w-]+){0,2}?\W+%s\b)" % (_NUM, _NOUN), sent, re.I)]
            total = next(({"axis": None, "value": "models in all", "was": n, "now": totals[n], "new": []} for n in old if n > 2 and totals.get(n, n) != n), None)
            own = {}
            for a, v in named(sent):
                own.setdefault(a, set()).add(v)
            by = dict(above, **own)
            fits = lambda M, d: all(vs & set(M["values"].get(a, [])) for a, vs in d.items())      # noqa: E731
            new = [M for M in joined if fits(M, by)] if by or solo is not None else []      # "X is the only model that ..." is about every newcomer
            if len(own) >= 2 and not total and re.search(r"\b(?:every|all|only)\b", sent, re.I):
                # "every A is B" / "B only under A": true whichever way it is meant when no newcomer is one without the other
                part = [M for M in joined if all(a in M["values"] for a in own) and any(vs & set(M["values"][a]) for a, vs in own.items())]
                if all(fits(M, own) for M in part):
                    continue
            if new or total:
                out["recheck"].append({"key": sha("atlas-sweep", name, sent), "status": "check", "kind": "count" if total else "sentence", "file": name, "line": i, "section": section, "text": sent[:700],
                                       "counts": [total] if total else [], "about": [{"axis": a, "value": v} for a, vs in by.items() for v in sorted(vs)], "places": _places(text),
                                       "new": [M["name"] for M in (new or joined)]})


def counts(d):
    """What still waits for the researcher, per list (rows marked fixed or left are done)."""
    c = {k: sum(1 for r in d[k] if not r.get("mark")) for k in ("unwritten", "unplaced", "differs", "recheck", "flags")}
    c["open"] = sum(c.values())
    return c
