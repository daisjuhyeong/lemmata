"""Ready for ACM Computing Surveys? A roadmap for a survey project (S39).

Founder (chat 2026-12-08): "Fully comprehend what is required and somewhat guide a roadmap so that Lemmata can guide the
user to follow what is needed for submitting computing survey level paper." The target is ACM Computing Surveys (CSUR).

Each item is one thing the journal or its reviewers look for, with where the requirement comes from and a state:
    done   the rules found it in the paper (or the researcher marked it done)
    open   the rules found it missing or found rows to look at
    you    only the researcher can say (Lemmata does not compile the paper, read the cover letter or judge the scope)
    na     the researcher marked it as not applying
Rules only. The sources are read on 2026-12-08; what is a written CSUR rule and what is common reviewer practice is said
per item, so the researcher can weigh them.
"""
import re

from .survey import sha

GUIDE = "https://dl.acm.org/journal/csur/author-guidelines"
REVIEW = "https://dl.acm.org/journal/csur/reviewers"
ACM_TPL = "https://www.acm.org/publications/authors/submissions"
LIVING = "https://arxiv.org/abs/2502.00881"
SOURCES = [
    {"url": GUIDE, "title": "CSUR author guidelines", "says": "A survey summarizes and organizes recent research results in a novel way; it emphasises "
     "classification of the existing literature, developing a perspective on the area, and evaluating trends. Long surveys normally at most 35 pages "
     "including references (short surveys 15); abstract at most 100 words, no first person, no citation numbers; ACM template."},
    {"url": REVIEW, "title": "CSUR information for reviewers", "says": "Reviewers judge technical quality, relevance, general interest and presentation; "
     "a substandard level in any one is ground for rejection. Papers mainly presenting new technical results do not fit."},
    {"url": ACM_TPL, "title": "Submitting articles to ACM journals", "says": "The acmart template, with CCS concepts and keywords."},
    {"url": LIVING, "title": "Toward Living Narrative Reviews (2025)", "says": "Survey authors report reviewers asking for a refreshed literature search "
     "after a year under review, and a taxonomy that took several rounds to become informative."},
]

STEPS = (
    ("fit", "Fit the journal"),
    ("cover", "Cover the literature"),
    ("classify", "Classify the literature"),
    ("perspective", "Develop a perspective"),
    ("present", "Present it the ACM way"),
    ("consistent", "Say the same thing everywhere"),
    ("package", "Prepare the submission"),
)

METHOD_RE = re.compile(r"\b(inclusion|exclusion|selection) criteri|\bsearch (string|terms?|quer(y|ies))\b|\b(google scholar|dblp|scopus|ieee xplore|acm digital library|web of science)\b", re.I)
OPEN_RE = re.compile(r"\b(open (problems?|issues?|questions?|challenges?)|challenges?|future (directions?|work|research)|research directions?|outlook)\b", re.I)
RELATED_RE = re.compile(r"\b(surveys?|reviews?)\b", re.I)
RELATED2_RE = re.compile(r"\b(related|existing|prior|previous|other|earlier)\b", re.I)


def _n(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else (many or one + "s"))


def _item(step, iid, label, state, why, source, rows=None, n=None):
    return {"key": sha("csur", iid), "id": iid, "step": step, "label": label, "state": state, "why": why, "source": source,
            "rows": rows or [], "n": n}


def _open(rows):
    return [r for r in rows if r.get("shown", "check") not in ("left", "fixed")]


def roadmap(files, places, conf, taxo, survey_counts, findings, list_rows, marks):
    """files: {path: tex}; places: the paper's places; conf: the confirmed survey map or None; taxo: survey_taxonomy();
    survey_counts: survey()["counts"]; findings: the paper checks; list_rows: the model-list rows; marks: {key: {state}}."""
    code = "\n".join(files.values())
    heads = [p for p in places if p["kind"] == "heading"]
    texts = [p for p in places if p["kind"] in ("text", "heading")]
    rows_by = {}
    for r in taxo.get("rows") or []:
        rows_by.setdefault(r["kind"], []).append(r)
    for r in (taxo.get("venue") or {}).get("rows") or []:
        rows_by.setdefault(r["kind"], []).append(r)
    pick = lambda *ks: _open([r for k in ks for r in rows_by.get(k, [])])
    F = lambda *cs: [f for f in findings or [] if f.get("check") in cs]
    out = []

    # 1. fit
    out.append(_item("fit", "type", "Article type and length: a long survey (at most 35 pages with references) or a short one (15)", "you",
                     "Lemmata does not compile the paper, so it cannot count pages. Check the PDF; material beyond the limit can go in an electronic supplement.", GUIDE))
    rel = [p for p in heads if RELATED_RE.search(p["plain"]) and RELATED2_RE.search(p["plain"])]
    rel_tab = [p for p in places if p["kind"] == "row" and p.get("is_header") and RELATED_RE.search(p["plain"])]
    out.append(_item("fit", "related", "Say how this survey differs from earlier surveys", "done" if rel or rel_tab else "open",
                     ("Found: %s." % (rel or rel_tab)[0]["plain"][:80]) if rel or rel_tab else
                     "No section or table names earlier surveys. Not a written CSUR rule, but reviewers commonly ask what a new survey adds over the ones before it.", REVIEW))
    qs = (conf or {}).get("questions") or []
    out.append(_item("fit", "scope", "State the scope as research questions the survey answers",
                     "done" if qs else ("open" if conf else "you"),
                     ("%s in the confirmed map." % _n(len(qs), "research question")) if qs else
                     ("The confirmed map has no research question." if conf else "Map the survey first (Thesis): your agent reads the paper and proposes its questions."), GUIDE))
    # 2. cover
    meth = [p for p in texts if METHOD_RE.search(p["plain"])]
    out.append(_item("cover", "method", "Describe how the papers were found and chosen (where you searched, the terms, the criteria, the cut-off date)",
                     "done" if len(meth) >= 2 else "open",
                     ("Found at %s:%s." % (meth[0]["path"], meth[0]["line"])) if len(meth) >= 2 else
                     "No sentence names search sources or inclusion criteria. CSUR does not require a systematic protocol, but a stated method lets reviewers judge coverage and lets you refresh the search when they ask.", LIVING))
    missed = taxo.get("missed")
    mopen = _open((missed or {}).get("rows") or [])
    if not taxo.get("online"):
        st, why = "you", "Online lookup is off for this project, so Lemmata cannot look for recent work. Turn it on in Settings."
    elif not missed:
        st, why = "open", "Not looked yet. Look for recent papers that cite several of yours and are not in your bibliography."
    else:
        st, why = ("open" if mopen else "done"), ("%s several of yours and %s not cited (looked %s)." % (_n(len(mopen), "recent paper cites", "recent papers cite"), "is" if len(mopen) == 1 else "are", (missed.get("at") or "")[:10]) if mopen
                                                 else "No recent paper left to look at (looked %s)." % (missed.get("at") or "")[:10])
    out.append(_item("cover", "recent", "Cover recent work: the journal asks for recent research results", st, why, GUIDE, rows=mopen[:10], n=len(mopen)))
    stale = pick("stale")
    out.append(_item("cover", "stale", "No category of the taxonomy stops years ago without saying why", "open" if stale else ("done" if conf else "you"),
                     "%s no model from the last two years." % _n(len(stale), "category has", "categories have") if stale else "Every category with three or more models has recent ones." if conf else "Needs the confirmed map.", GUIDE, rows=stale))
    refs = F("reference_unmatched", "undefined_cite")
    out.append(_item("cover", "refs", "Every reference exists and every citation has an entry", "open" if refs else "done",
                     "%s to look at: references not matched, or citations with no entry." % _n(len(refs), "finding") if refs else "The reference check found nothing.", ACM_TPL, n=len(refs)))
    # 3. classify
    out.append(_item("classify", "taxonomy", "Organise the literature in a taxonomy of your own (axes, categories, models)",
                     "done" if (conf or {}).get("taxonomy") else "open",
                     "%s confirmed." % _n(len(conf["taxonomy"]), "axis", "axes") if (conf or {}).get("taxonomy") else "No confirmed taxonomy yet (Thesis).", GUIDE))
    snd = pick("unplaced", "twice", "empty", "single", "not_shown", "outside")
    out.append(_item("classify", "sound", "The taxonomy is applied cleanly: every model placed once on every axis, no empty or one-model category, every surveyed model inside it",
                     "open" if snd else ("done" if conf else "you"), "%s to look at." % _n(len(snd), "place") if snd else ("Nothing found." if conf else "Needs the confirmed map."), GUIDE, rows=snd))
    tree = [p for p in places if p["kind"] == "node"] or re.search(r"\\caption\{[^}]*taxonom", code, re.I)
    out.append(_item("classify", "figure", "Draw the taxonomy as a figure", "done" if tree else "open",
                     "A taxonomy tree or a figure captioned taxonomy is in the paper." if tree else "No forest tree and no figure captioned taxonomy.", GUIDE))
    big = {}
    for p in places:
        if p["kind"] == "row" and not p.get("is_header") and p["cites"]:
            t = (p["path"], tuple(p.get("header") or ()))
            big[t] = big.get(t, 0) + 1
    out.append(_item("classify", "table", "Compare the surveyed methods side by side in a summary table", "done" if any(v >= 5 for v in big.values()) else "open",
                     "A table compares five or more cited methods." if any(v >= 5 for v in big.values()) else "No table with five or more cited rows.", GUIDE))
    lst = _open([r for r in list_rows or [] if r.get("kind") in ("add", "update")])
    if list_rows is not None:
        out.append(_item("classify", "list", "The public model list (GitHub) agrees with the paper", "open" if lst else "done",
                         "%s to add or update." % _n(len(lst), "row") if lst else "In step.", GUIDE, n=len(lst)))
    # 4. perspective
    per = pick("no_perspective")
    out.append(_item("perspective", "claims", "Develop a perspective: gaps, positions and limitations stated as claims", "open" if per else ("done" if conf else "you"),
                     "No confirmed claim is a gap, a position, a limitation or a direction for future work." if per else ("The map has gap, position or limitation claims." if conf else "Needs the confirmed map."), GUIDE, rows=per))
    tr = pick("trend_narrow", "uncited")
    out.append(_item("perspective", "trends", "Back each trend and finding with papers from several years", "open" if tr else ("done" if conf else "you"),
                     "%s to look at." % _n(len(tr), "claim") if tr else ("Every trend rests on papers from several years." if conf else "Needs the confirmed map."), GUIDE, rows=tr))
    op = [p for p in heads if OPEN_RE.search(p["plain"])]
    out.append(_item("perspective", "open", "End with open problems and future directions", "done" if op else "open",
                     ("Section: %s." % op[0]["plain"][:80]) if op else "No section heading names open problems, challenges or future directions.", GUIDE))
    # 5. present
    cls = re.search(r"\\documentclass\s*(\[[^\]]*\])?\s*\{acmart\}", code)
    fmt = cls and re.search(r"acmsmall|manuscript", cls.group(1) or "")
    out.append(_item("present", "template", "Use the ACM template (acmart, acmsmall or manuscript format)", "done" if fmt else "open",
                     "acmart %s." % (cls.group(1) or "") if fmt else ("acmart without acmsmall or manuscript." if cls else "The main file does not use \\documentclass{acmart}."), ACM_TPL))
    ab = pick("abstract_long", "abstract_first_person", "abstract_cite")
    out.append(_item("present", "abstract", "Abstract: at most 100 words, no first person, no citations", "open" if ab else "done",
                     "; ".join(r["why"] for r in ab) if ab else "The abstract meets the three rules.", GUIDE, rows=ab))
    ccs = re.search(r"\\ccsdesc", code)
    kw = re.search(r"\\keywords\s*\{", code)
    out.append(_item("present", "indicators", "Content indicators: CCS concepts and keywords", "done" if ccs and kw else "open",
                     "Both are there." if ccs and kw else "Missing: %s." % ", ".join(x for x, y in (("CCS concepts (\\ccsdesc)", ccs), ("keywords", kw)) if not y), GUIDE))
    bst = re.search(r"\\bibliographystyle\s*\{ACM-Reference-Format\}", code)
    out.append(_item("present", "bibstyle", "References in the ACM reference format", "done" if bst else "open",
                     "ACM-Reference-Format." if bst else "\\bibliographystyle{ACM-Reference-Format} not found.", ACM_TPL))
    # 6. consistent
    c = survey_counts or {}
    nchg = (c.get("differs") or 0) + (c.get("still") or 0) + (c.get("check") or 0)
    out.append(_item("consistent", "ripple", "Every change applied everywhere it appears (Changes to apply)", "open" if nchg else "done",
                     "%s what you changed." % _n(nchg, "place still says", "places still say") if nchg else "Nothing left to apply.", REVIEW, n=nchg))
    lab = F("undefined_ref", "unreferenced_float")
    out.append(_item("consistent", "labels", "Every figure and table is referenced, every reference points somewhere", "open" if lab else "done",
                     "%s to look at (figures, tables or references)." % _n(len(lab), "finding") if lab else "Nothing found.", REVIEW, n=len(lab)))
    # 7. package
    out.append(_item("package", "letter", "Cover letter: what this survey adds over recent surveys of the area, in CSUR and elsewhere", "you",
                     "Recommended, not required. Lemmata does not read the letter.", GUIDE))
    out.append(_item("package", "prior", "Any earlier version (a conference paper) noted on the title page", "you",
                     "CSUR accepts an expanded conference paper only with significant amplification, and it must be noted.", GUIDE))
    out.append(_item("package", "response", "In a revision: every reviewer point answered, with where the paper changed", "you",
                     "Lemmata's Changes to apply lists what moved between the submitted and the revised version.", REVIEW))

    for it in out:
        mk = (marks or {}).get(it["key"])
        it["mark"] = mk["state"] if mk else None
        if it["mark"] == "fixed":
            it["state"] = "done"
        elif it["mark"] == "leave":
            it["state"] = "na"
    steps = []
    for sid, title in STEPS:
        its = [it for it in out if it["step"] == sid]
        steps.append({"id": sid, "title": title, "items": its, "done": sum(1 for i in its if i["state"] in ("done", "na")), "total": len(its)})
    cnt = {k: sum(1 for i in out if i["state"] == k) for k in ("done", "open", "you", "na")}
    nxt = next((i for s in steps for i in s["items"] if i["state"] == "open"), None) or next((i for s in steps for i in s["items"] if i["state"] == "you"), None)
    return {"schema": "lemmata.survey.csur/1", "venue": "ACM Computing Surveys", "steps": steps, "counts": dict(cnt, total=len(out)),
            "next": {"id": nxt["id"], "label": nxt["label"], "step": nxt["step"]} if nxt else None, "sources": SOURCES}
