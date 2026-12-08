"""Is the survey's taxonomy sound? (S39, after S37 and ADR-013)

S37 checks that the paper agrees with itself when a sentence changes. This module asks what a co-author asks of the
taxonomy itself, from the confirmed survey map (proposed by the researcher's own agent, confirmed by the researcher) and
the paper's text and bibliography:

    soundness  every model the taxonomy names is placed on every axis, once per axis; no category is empty or holds one
               model only; each category's name appears in a table or the taxonomy tree, not only in prose; every model the
               paper surveys (the GitHub list's models the paper names) has a place in the taxonomy; every claim cites a paper.
               Each row is "check": the rules cannot tell a deliberate choice from a slip, so the researcher marks it
               fixed or leave as is (the S37 marks).
    coverage   per axis, how many models each category holds by year of publication. The year comes from the
               bibliography entry of the model's cite key; the cite key is the one that stands next to the model's name in
               the paper's tables, tree and text.
    missed     recent papers that cite several of the surveyed papers but are not in the bibliography, looked up on
               OpenAlex when the researcher asks (the same service the reference lookup already uses: titles and DOIs go
               out, nothing else). The hub calls no language model (ADR-006).

Rules only. Nothing here writes to the paper or to the repository.
"""
import datetime
import json
import re
import urllib.parse
import urllib.request
from collections import Counter

from . import refs as refsmod
from .survey import phrase_re, plain, sha, strip_comment

MISSED_STORE = "survey_missed.json"
MARKS_STORE = "survey_taxonomy_marks.json"
MISSED_SCHEMA = "lemmata.survey.missed/1"
MAX_SEEDS = 150            # surveyed papers looked up per run
MAX_MISSED = 40            # candidates kept
MIN_SHARED = 3             # a candidate must cite at least this many surveyed papers (fewer when the survey is small)
WINDOW_DAYS = 548          # about 18 months
PER_PAGE = 200
OPENALEX = "https://api.openalex.org"


# ------------------------------------------------------------------ the model -> cite key -> year link
def model_keys(models, places):
    """{model: cite key}: the key that most often stands alone beside the model's name in a table row, tree node or sentence."""
    out = {}
    for mm in models:
        rx = phrase_re(mm)
        votes = Counter()
        for p in places:
            if p["kind"] not in ("row", "node", "text") or not p["cites"]:
                continue
            if not rx.search(p["plain"]):
                continue
            if p["kind"] == "row" and len(p["cites"]) == 1:
                votes[p["cites"][0]] += 3
            elif len(p["cites"]) == 1:
                votes[p["cites"][0]] += 1
            else:       # a sentence with several cites: the cite right after the name
                m = rx.search(p.get("raw") or "")
                if m:
                    after = re.search(r"\\cite\w*\*?(?:\[[^\]]*\])*\{([^},]*)", p["raw"][m.end():m.end() + 80])
                    if after and after.group(1).strip() in p["cites"]:
                        votes[after.group(1).strip()] += 1
        if votes:
            out[mm] = votes.most_common(1)[0][0]
    return out


def years_of(bib_entries):
    return {e["key"]: e.get("year") for e in bib_entries or () if e.get("key")}


# ------------------------------------------------------------------ soundness
def _row(kind, why, **kw):
    ident = [kind] + [str(kw.get(k) or "") for k in ("axis_id", "category_id", "model", "claim")]
    return dict({"key": sha("taxo", *ident), "status": "check", "kind": kind, "why": why, "source": "paper"}, **kw)


def soundness(m, places, surveyed=()):
    """Rows the researcher should look at. m: the confirmed survey map. surveyed: models the paper surveys outside the map
    (the GitHub list's models that the paper names)."""
    rows = []
    axes = (m or {}).get("taxonomy") or []
    all_models = []
    for ax in axes:
        for c in ax["categories"]:
            for mm in c["models"]:
                if mm not in all_models:
                    all_models.append(mm)
    shown = [p for p in places if p["kind"] in ("row", "node")]
    for ax in axes:
        where = {}
        for c in ax["categories"]:
            for mm in c["models"]:
                where.setdefault(mm, []).append(c)
            n = len(c["models"])
            if n == 0:
                rows.append(_row("empty", "%s (%s) holds no model. Drop it, merge it, or name the models it stands for." % (c["name"], ax["name"]),
                                 axis=ax["name"], axis_id=ax["id"], category=c["name"], category_id=c["id"], where=c.get("where") or []))
            elif n == 1 and len(ax["categories"]) > 2:
                rows.append(_row("single", "%s (%s) holds one model only (%s). A category of one may be better merged or named for what makes it different." % (
                    c["name"], ax["name"], c["models"][0]), axis=ax["name"], axis_id=ax["id"], category=c["name"], category_id=c["id"], model=c["models"][0],
                    where=c.get("where") or []))
            rx = phrase_re(c["name"])
            if n and not any(rx.search(p["plain"]) for p in shown):
                rows.append(_row("not_shown", "%s (%s) appears in no table and no node of the taxonomy tree; readers meet it only in prose." % (c["name"], ax["name"]),
                                 axis=ax["name"], axis_id=ax["id"], category=c["name"], category_id=c["id"], where=c.get("where") or []))
        for mm in all_models:
            cs = where.get(mm) or []
            if not cs:
                rows.append(_row("unplaced", "%s is in the taxonomy but has no place on the axis %s." % (mm, ax["name"]),
                                 axis=ax["name"], axis_id=ax["id"], model=mm))
            elif len(cs) > 1:
                rows.append(_row("twice", "%s sits in %s on the axis %s. If the axis is meant to split methods, choose one; if a method can be both, say so in the paper." % (
                    mm, " and ".join(c["name"] for c in cs), ax["name"]), axis=ax["name"], axis_id=ax["id"], model=mm))
    if axes:
        low = {x.lower() for x in all_models}
        for mm in surveyed:
            if mm.lower() not in low:
                rows.append(_row("outside", "The paper names %s and the model list has it, but the taxonomy places it nowhere." % mm, model=mm))
    for cl in (m or {}).get("claims") or []:
        if cl.get("kind") in ("finding", "trend", "gap", "position") and not cl.get("cites"):
            ev = (cl.get("where") or [{}])[0]
            rows.append(_row("uncited", "Claim %s (%s) cites no surveyed paper. A survey's %s should rest on the papers it reviews." % (cl["id"], cl["kind"], cl["kind"]),
                             claim=cl["id"], path=ev.get("path"), line=ev.get("line"), quote=ev.get("quote")))
    return rows


# ------------------------------------------------------------------ what ACM Computing Surveys asks of a survey
# Author guidelines (dl.acm.org/journal/csur/author-guidelines, read 2026-12-08): a survey "summarizes and organizes recent
# research results in a novel way"; it emphasises "the classification of the existing literature", "developing a perspective
# on the area" and "evaluating trends"; the abstract is at most 100 words, with no first person and no citation numbers; a long
# survey should not normally exceed 35 pages including references. Reviewers (dl.acm.org/journal/csur/reviewers) judge
# technical quality, relevance, general interest and presentation; a substandard level in any is ground for rejection.
# Positioning against earlier surveys is not in the guidelines; it is a common reviewer request, and is said so in its row.
ABSTRACT_RE = re.compile(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", re.S)
FIRST_PERSON = re.compile(r"\b([Ww]e|[Oo]urs?|[Uu]s|I|[Mm]y)\b")
ABSTRACT_MAX = 100
VENUES = {"csur": "ACM Computing Surveys"}


def venue_rows(files, places, m, keys_years, venue="csur"):
    rows = []
    name = VENUES.get(venue, venue)
    for path in sorted(files):
        code = "\n".join(strip_comment(l) for l in files[path].split("\n"))
        a = ABSTRACT_RE.search(code)
        if not a:
            continue
        line = code[:a.start()].count("\n") + 1
        txt = " ".join(plain(a.group(1)).split())
        n = len(re.findall(r"[A-Za-z0-9][\w'-]*", txt))
        if n > ABSTRACT_MAX:
            rows.append(_row("abstract_long", "The abstract has %d words; %s asks for at most %d." % (n, name, ABSTRACT_MAX), path=path, line=line, quote=txt[:240], venue=venue))
        fp = sorted({w.lower() for w in FIRST_PERSON.findall(txt)})
        if fp:
            rows.append(_row("abstract_first_person", "The abstract uses the first person (%s); %s asks for none." % (", ".join(fp), name), path=path, line=line, quote=txt[:240], venue=venue))
        if re.search(r"\\cite", a.group(1)):
            rows.append(_row("abstract_cite", "The abstract cites a paper; %s asks for no citations in the abstract." % name, path=path, line=line, quote=txt[:240], venue=venue))
        break
    if m:
        kinds = {c.get("kind") for c in m.get("claims") or []}
        if not kinds & {"gap", "future", "position", "limitation"}:
            rows.append(_row("no_perspective", "No confirmed claim is a gap, a position, a limitation or a direction for future work. %s values a survey that develops a perspective on the area, not only a classification." % name, venue=venue))
        for cl in m.get("claims") or []:
            if cl.get("kind") != "trend":
                continue
            ys = sorted({keys_years.get(k) for k in cl.get("cites") or [] if keys_years.get(k)})
            if len(ys) < 2:
                ev = (cl.get("where") or [{}])[0]
                rows.append(_row("trend_narrow", "Claim %s states a trend, but the papers it cites %s. A trend needs papers from several years behind it." % (
                    cl["id"], "come from %d only" % ys[0] if ys else "have no year in the bibliography"), claim=cl["id"], path=ev.get("path"), line=ev.get("line"), quote=ev.get("quote"), venue=venue))
    heads = [p for p in places if p["kind"] == "heading"]
    if heads and not any(re.search(r"\b(survey|review)s?\b", p["plain"], re.I) and re.search(r"\b(related|existing|prior|previous|other)\b", p["plain"], re.I) for p in heads):
        rows.append(_row("no_related_surveys", "No section heading names earlier surveys (\"Related surveys\", \"Existing reviews\"). Not a written %s rule, but reviewers commonly ask how a survey differs from the ones before it." % name, venue=venue))
    return rows


# ------------------------------------------------------------------ coverage by category and year
def coverage(m, keys, years):
    out = []
    for ax in (m or {}).get("taxonomy") or []:
        ys, cats = set(), []
        for c in ax["categories"]:
            by, unknown, missing = Counter(), 0, []
            for mm in c["models"]:
                y = years.get(keys.get(mm))
                if y:
                    by[y] += 1
                    ys.add(y)
                else:
                    unknown += 1
                    missing.append(mm)
            cats.append({"id": c["id"], "name": c["name"], "n": len(c["models"]), "by_year": {str(k): v for k, v in sorted(by.items())},
                         "unknown": unknown, "no_year": missing[:20], "latest": max(by) if by else None})
        span = list(range(min(ys), max(ys) + 1)) if ys else []
        out.append({"id": ax["id"], "name": ax["name"], "years": span, "categories": cats})
    return out


def coverage_rows(cov, this_year):
    """A category with three or more models and none in the last two years may be missing recent work."""
    rows = []
    for ax in cov:
        for c in ax["categories"]:
            if c["n"] >= 3 and c["latest"] and c["latest"] < this_year - 2:
                rows.append(_row("stale", "%s (%s): the newest of its %d models is from %d. Recent work may be missing, or the category may be fading; the paper could say which." % (
                    c["name"], ax["name"], c["n"], c["latest"]), axis=ax["name"], axis_id=ax["id"], category=c["name"], category_id=c["id"]))
    return rows


# ------------------------------------------------------------------ recent work you may have missed (OpenAlex, on request)
def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "lemmata/0.1 (survey coverage; local tool)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _wid(url):
    m = re.search(r"(W\d+)", url or "")
    return m.group(1) if m else None


def seeds(bib_entries, cache, keys):
    """The surveyed papers to start from: [(cite key, OpenAlex work id or None, doi, title)]. The taxonomy's papers first."""
    by_key = {e["key"]: e for e in bib_entries or () if e.get("key")}
    order = [k for k in dict.fromkeys(keys) if k in by_key] + [k for k in by_key if k not in set(keys)]
    out = []
    for k in order[:MAX_SEEDS]:
        e = by_key[k]
        r = refsmod.record_for(cache, e) or {}
        match = r.get("match") or {}
        out.append((k, _wid(match.get("url")) if r.get("source") == "openalex" else None, (e.get("doi") or match.get("doi") or "").lower() or None, e.get("title")))
    return out


def look(bib_entries, cache, keys, today, get=_get, min_shared=MIN_SHARED, window_days=WINDOW_DAYS):
    """Ask OpenAlex who recently cited the surveyed papers. -> record to store. get(url) is injectable for tests."""
    since = (today - datetime.timedelta(days=window_days)).isoformat()
    ss = seeds(bib_entries, cache, keys)
    have_doi = {(e.get("doi") or "").lower() for e in bib_entries or () if e.get("doi")}
    have_title = {refsmod.norm_title(e.get("title")) for e in bib_entries or () if e.get("title")}
    counts, info, by, failed, found, ids = Counter(), {}, {}, 0, 0, set()
    for key, wid, doi, title in ss:
        try:
            if not wid and doi:
                wid = _wid(get("%s/works/doi:%s?select=id" % (OPENALEX, urllib.parse.quote(doi, safe="/"))).get("id"))
            if not wid and title:
                q = urllib.parse.urlencode({"search": title, "per-page": 3, "select": "id,title,publication_year"})
                for w in get("%s/works?%s" % (OPENALEX, q)).get("results", []):
                    if refsmod.norm_title(w.get("title")) == refsmod.norm_title(title):
                        wid = _wid(w.get("id"))
                        break
            if not wid:
                continue
            found += 1
            ids.add(wid)
            q = urllib.parse.urlencode({"filter": "cites:%s,from_publication_date:%s" % (wid, since), "per-page": PER_PAGE,
                                        "select": "id,title,publication_year,publication_date,doi,cited_by_count,primary_location"})
            for w in get("%s/works?%s" % (OPENALEX, q)).get("results", []):
                cid = _wid(w.get("id"))
                if not cid:
                    continue
                counts[cid] += 1
                by.setdefault(cid, []).append(key)
                if cid not in info:
                    src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name")
                    info[cid] = {"title": w.get("title"), "year": w.get("publication_year"), "date": w.get("publication_date"),
                                 "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower() or None, "cited_by": w.get("cited_by_count") or 0,
                                 "venue": src, "url": "https://openalex.org/" + cid}
        except Exception:
            failed += 1
    need = max(2, min(min_shared, found // 10 or 2))
    rows = []
    for cid, n in counts.most_common():
        if n < need or cid in ids:
            continue
        w = info[cid]
        if (w["doi"] and w["doi"] in have_doi) or refsmod.norm_title(w["title"]) in have_title:
            continue
        rows.append(dict(w, key=sha("missed", cid), id=cid, shared=n, cites=sorted(by[cid])[:12], status="check", kind="missed", source="openalex",
                         why="Cites %d of the papers you survey (%s), and is not in your bibliography." % (n, ", ".join(sorted(by[cid])[:4]) + (", ..." if n > 4 else ""))))
        if len(rows) >= MAX_MISSED:
            break
    rows.sort(key=lambda r: (-r["shared"], -(r["cited_by"] or 0)))
    return {"schema": MISSED_SCHEMA, "at": None, "since": since, "seeds": len(ss), "found": found, "failed": failed, "min_shared": need, "rows": rows}


def load_missed(hub):
    d = hub.read_json(MISSED_STORE, None)
    return d if isinstance(d, dict) and d.get("schema") == MISSED_SCHEMA else None


def load_marks(hub):
    d = hub.read_json(MARKS_STORE, None)
    if not isinstance(d, dict) or not isinstance(d.get("marks"), dict):
        d = {"schema": "lemmata.survey.taxonomy.marks/1", "marks": {}}
    return d
