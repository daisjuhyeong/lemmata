"""Is the thesis backed? (S67) One verdict per claim, one reason per verdict, from three checks.

Founder (2026-12-15): "Regarding the Thesis page, the main purpose is to check whether the claim or thesis (which is the
main message of the paper) is backed up or not ... when I click the page, it is not so helpful because there are too many
words and information for one to follow. Regarding the claims, they should be finalized by the user (with Lemmata's
suggestion after reading the paper and the code organized in wiki). Then Lemmata shows how the claim is backed up or weak,
depending on the results of the experiment, opposition with related works, or mismatching with the paper itself."
He chose "Build all of it" on the mock-up (2026-12-15).

So, per claim the researcher has confirmed:
  results   the experiments that test it (the existing stage rules C2-C10 and link rules L1-L5; nothing new decides here).
            A survey has no experiments: this lens is "Cited works", the works the claim rests on.
  related   a cited work that reports the opposite, or already reported the same result. Proposed by the researcher's own
            Claude (claim_check_brief -> propose_claim_check); counts only after the researcher confirms it, and stops
            counting once they say how their work differs (answered) or that it does not oppose (dismissed).
  paper     places inside the paper that disagree: the rule checks Lemmata already runs (paper vs result file, bold not best,
            "every dataset" with datasets missing, a survey sentence that changed, a model placed in another category),
            put on the claim they hurt; and pairs of places Claude reports, kept only when both quotes are in the paper.

Verdict (rules V1-V4):
  V1 weak       any lens found a problem (a result against it, a confirmed opposition not answered, a mismatch in the paper)
  V2 backed     the results back it and no lens found a problem
  V3 testing    results exist but do not decide yet
  V4 untested   nothing tests it
The reason shown is the most serious problem, in the order results, paper, related.

Claims: the claims the page lists are the project map's questions when there is a map (the wiki's claim pages are its ground,
S60), else the claims drafted from the LaTeX. What still waits for the researcher (a wiki claim page, a drafted claim, the
thesis itself) is listed as a suggestion to confirm, edit or drop. Nothing here calls a model.
"""
import re

from .errors import BadRequest
from . import reviews as reviewsmod
from . import todo as todomod

SCHEMA = "lemmata.thesis/1"
STORE = "claim_check.json"
VERDICTS = ("weak", "testing", "untested", "backed")
VERDICT_WORD = {"backed": "Backed", "weak": "Weak", "testing": "Being tested", "untested": "Not tested"}
RELATIONS = {"opposes": "reports the opposite", "same_result": "already reported the same result"}
RULES = {"V1": "A check found a problem: a result against it, a confirmed opposition you have not answered, or a mismatch in the paper.",
         "V2": "The results back it and no check found a problem.",
         "V3": "Results exist but do not decide it yet.",
         "V4": "Nothing tests it yet."}
MAX_ITEMS, MAX_TEXT = 80, 600

GUIDE = """How to check the confirmed claims for Lemmata's Thesis page.

For each claim listed below, look for two kinds of problem, and report only what you are sure of. "Nothing found" is a fine answer.

1. related: a work the paper cites (use its cite key from the list below) that
   - "opposes": reports the opposite of the claim, or a result that undercuts it, or
   - "same_result": already reported the same result, so the claim is not new unless the paper says how it differs.
   Read the cited work yourself (the web is allowed). Give a short quote copied exactly from the cited work, and, if this paper
   discusses that work, the place in this paper.
2. paper: two places in THIS paper that disagree about the claim: a number, a count, a direction, a dataset or a wording
   (for example the abstract says "four of five datasets" and a table shows all five). Copy a few words exactly from each line.

Then call propose_claim_check with:
{"items": [
  {"claim": "<claim id>", "kind": "related", "relation": "opposes" | "same_result", "work": "<cite key>",
   "text": "<one sentence: what the work found and why it weakens the claim>", "quote": "<exact words from the cited work>",
   "where": [{"path": "<paper file>", "line": 12, "quote": "<a few words copied exactly from that line>"}]},
  {"claim": "<claim id>", "kind": "paper", "text": "<one sentence: what disagrees>",
   "where": [{"path": "...", "line": 3, "quote": "..."}, {"path": "...", "line": 90, "quote": "..."}]}
]}

Rules Lemmata enforces: the claim id must be one listed; the work must be a cite key the paper cites; a paper item needs two places
whose quotes are in the paper; a place whose quote is not found is dropped. Lemmata cannot open the cited work, so a related item
counts only after the researcher confirms it. A new check replaces the last one; the researcher's decisions are kept.
"""


def load(hub):
    d = hub.read_json(STORE, None)
    if not isinstance(d, dict):
        d = {}
    d.setdefault("items", [])
    d.setdefault("marks", {})
    d.setdefault("read_at", None)
    d.setdefault("read_by", None)
    d["schema"] = "lemmata.claim_check/1"
    return d


def _clean(s, n=MAX_TEXT):
    return " ".join(str(s or "").split())[:n]


def _key(*parts):
    return re.sub(r"[^A-Za-z0-9:._|-]+", "-", "|".join(str(p) for p in parts))[:160]


# ------------------------------------------------------------------ Claude's check
def brief(claims, works, P, page=1):
    """What Claude reads: the claims, the works the paper cites, and the paper as numbered lines, one page at a time."""
    try:
        page = max(1, int(page or 1))
    except (TypeError, ValueError):
        raise BadRequest("page must be a whole number from 1")
    text, nxt = reviewsmod.paper_text(P, page)
    out = {"guide": GUIDE if page == 1 else "", "page": page, "next_page": nxt, "paper": text, "claims": [], "works": []}
    if page == 1:
        out["claims"] = [{"id": c["id"], "label": c["label"], "text": c["text"], "where": c.get("loc"), "results": c["lenses"]["results"]["word"]}
                         for c in claims]
        out["works"] = [{"key": w["key"], "name": w["name"], "title": w.get("title"), "year": w.get("year"), "role": w.get("role"),
                         "cited_at": ["%s:%s %s" % (x.get("path"), x.get("line"), _clean(x.get("text"), 160)) for x in (w.get("cites") or [])[:3]]}
                        for w in works if w.get("key")]
    return out


def propose(store, P, claim_ids, work_keys, items, by, at):
    if not isinstance(items, list):
        raise BadRequest("items must be a list (empty when you found nothing)")
    idx = reviewsmod.paper_index(P)
    notes, kept = [], []
    for k, it in enumerate(items[:MAX_ITEMS]):
        what = "item %d" % (k + 1)
        if not isinstance(it, dict):
            notes.append("dropped %s: not an object" % what)
            continue
        cid, kind, text = it.get("claim"), it.get("kind"), _clean(it.get("text"))
        if cid not in claim_ids:
            notes.append("dropped %s: claim %r is not one of the listed claims" % (what, _clean(cid, 40)))
            continue
        if kind not in ("related", "paper") or not text:
            notes.append("dropped %s: kind must be related or paper, with a text" % what)
            continue
        where = reviewsmod._where(idx, it.get("where"), notes, what)
        if kind == "paper":
            if len(where) < 2:
                notes.append("dropped %s: a paper mismatch needs two places whose quote is in the paper" % what)
                continue
            iid = "p:" + _key(cid, *("%s:%s" % (w["path"], w["line"]) for w in where[:2]))
            kept.append({"id": iid, "claim": cid, "kind": "paper", "text": text, "where": where, "by": _clean(by, 60) or "agent", "at": at})
            continue
        rel, work = it.get("relation"), it.get("work")
        if rel not in RELATIONS:
            notes.append("dropped %s: relation must be opposes or same_result" % what)
            continue
        if work not in work_keys:
            notes.append("dropped %s: %r is not a cite key the paper cites" % (what, _clean(work, 40)))
            continue
        quote = _clean(it.get("quote"), 400)
        if len(quote) < 6:
            notes.append("dropped %s: give a quote from the cited work" % what)
            continue
        kept.append({"id": "r:" + _key(cid, work, rel), "claim": cid, "kind": "related", "relation": rel, "work": work, "text": text,
                     "quote": quote, "where": where, "by": _clean(by, 60) or "agent", "at": at})
    seen, uniq = set(), []
    for x in kept:
        if x["id"] not in seen:
            seen.add(x["id"])
            uniq.append(x)
    store["items"], store["read_at"], store["read_by"] = uniq, at, _clean(by, 60) or "agent"
    notes.append("kept %d item%s" % (len(uniq), "" if len(uniq) == 1 else "s"))
    return notes


def mark(store, iid, state, note=None, at=None):
    """The researcher's decision on one of Claude's items. related: confirmed | answered (needs a note) | dismissed | open;
    paper: fixed | fine | open."""
    item = next((x for x in store["items"] if x["id"] == iid), None)
    if item is None:
        raise BadRequest("no such item in the last check")
    ok = ("confirmed", "answered", "dismissed", "open") if item["kind"] == "related" else ("fixed", "fine", "open")
    if state not in ok:
        raise BadRequest("state must be one of %s" % ", ".join(ok))
    note = _clean(note)
    if state == "answered" and not note:
        raise BadRequest("say in a sentence how your work differs")
    if state == "open":
        store["marks"].pop(iid, None)
    else:
        store["marks"][iid] = {"state": state, "note": note, "at": at}


# ------------------------------------------------------------------ the three lenses
def _lens(state, word, items=None):
    return {"state": state, "word": word, "items": items or []}


def results_lens(c, sec, bench):
    """From the stage rules and the experiment links. c: the claim (or None for a map question with no drafted claim)."""
    links = list(((sec or {}).get("links") or {}).values()) if sec and sec.get("kind") != "other" else []
    xs = {x["id"]: x for x in (sec or {}).get("experiments") or []}
    items = [{"x": l.get("id") or k, "name": (xs.get(k) or {}).get("name") or k, "status": l["status"], "why": l.get("why"), "rule": l.get("rule")}
             for k, l in (((sec or {}).get("links") or {}).items() if sec else [])]
    against = [i for i in items if i["status"] == "contradicts"]
    stage = (c or {}).get("stage") or (sec or {}).get("stage")
    why = (c or {}).get("stage_why") or (sec or {}).get("stage_why")
    test = "test" if bench else "experiment"
    if against or stage == "refuted":
        a = against[0] if against else None
        return _lens("bad", "%d against" % len(against) if against else "not supported",
                     items), (a["why"] if a else why) or "A result goes against it."
    n_sup = sum(1 for i in items if i["status"] == "supports")
    if stage == "finding" or (stage is None and n_sup):
        return _lens("ok", "%d %s%s" % (n_sup, test, "" if n_sup == 1 else "s") if n_sup else "evidence traced", items), why or "The results back it."
    if links or stage == "testing":
        return _lens("wait", "no verdict yet", items), why or "Its experiments do not decide it yet."
    return _lens("none", "nothing tests it", items), why or "No experiment or result file tests it yet."


def survey_lens(cl):
    n = len(cl.get("cites") or [])
    if n:
        return _lens("ok", "%d cited work%s" % (n, "" if n == 1 else "s"), [{"key": k} for k in cl["cites"]]), "Rests on %d cited work%s." % (n, "" if n == 1 else "s")
    return _lens("none", "no cited work", []), "No cited work is named behind it."


def paper_rule_items(sec, coverage):
    """The mismatches Lemmata's rules already find, on the claim they hurt (the same rules as Review's Mismatches)."""
    out = []
    for x in (sec or {}).get("experiments") or []:
        tl, probs, tg = x.get("tally") or {}, x.get("problems") or [], {"view": "experiments", "sel": "x:" + x["id"]}
        if tl.get("differs"):
            p = next((p for p in probs if p.get("kind") == "differs"), None)
            out.append({"source": "rules", "kind": "differs", "target": tg,
                        "text": ("%s, %s %s: the paper says %s, the result file says %s." % (x["name"], p.get("row"), p.get("col"), p.get("paper"), p.get("file")))
                        if p else "%s: %d numbers differ from the result file." % (x["name"], tl["differs"])})
        if tl.get("untraced"):
            out.append({"source": "rules", "kind": "untraced", "target": tg, "text": "%s: %d number%s in the paper %s not in any result file." % (
                x["name"], tl["untraced"], "" if tl["untraced"] == 1 else "s", "is" if tl["untraced"] == 1 else "are")})
        bp = next((p for p in probs if p.get("kind") == "bold"), None)
        if bp:
            out.append({"source": "rules", "kind": "bold", "target": tg, "text": "%s bolds %s in “%s”, which is not the best value." % (x["name"], bp.get("paper"), bp.get("col"))})
    if coverage:
        phrase, missing, names, xids = coverage
        out.append({"source": "rules", "kind": "coverage", "target": {"view": "experiments", "sel": "x:" + xids[0]},
                    "text": "It says “%s”, but %d of %d datasets have no run (%s)." % (phrase, len(missing), len(names), ", ".join(missing[:4]))})
    return out


def _claude_items(store, cid, works):
    marks, rel, pap = store["marks"], [], []
    for x in store["items"]:
        if x["claim"] != cid:
            continue
        m = marks.get(x["id"]) or {}
        if x["kind"] == "related":
            w = works.get(x["work"]) or {}
            st = m.get("state") or "proposed"
            rel.append(dict(x, state=st, note=m.get("note") or "", source="Claude",
                            work_name=w.get("name") or x["work"], work_title=w.get("title"), work_year=w.get("year"), work_role=w.get("role"),
                            relation_word=RELATIONS[x["relation"]]))
        else:
            pap.append(dict(x, state=m.get("state") or "open", note=m.get("note") or "", source="Claude"))
    return rel, pap


def related_lens(rel, checked):
    bad = [r for r in rel if r["state"] == "confirmed"]
    look = [r for r in rel if r["state"] == "proposed"]
    if bad:
        r = bad[0]
        return _lens("bad", "%d oppose%s" % (len(bad), "s" if len(bad) == 1 else ""), rel), \
            "%s %s, and the paper does not yet say how yours differs." % (r["work_name"], r["relation_word"])
    if look:
        return _lens("look", "%d to check" % len(look), rel), "Claude suggests %s %s: confirm or dismiss." % (look[0]["work_name"], look[0]["relation_word"])
    if not checked:
        return _lens("none", "not checked yet", rel), None
    return _lens("ok", "none against" if not rel else "answered", rel), None


def paper_lens(items):
    open_ = [i for i in items if i.get("state", "open") == "open"]
    if open_:
        return _lens("bad", "%d mismatch%s" % (len(open_), "" if len(open_) == 1 else "es"), items), open_[0]["text"]
    return _lens("ok", "agrees", items), None


def verdict(res, res_why, pap, pap_why, rel, rel_why):
    if res["state"] == "bad":
        return "weak", res_why, "V1"
    if pap["state"] == "bad":
        return "weak", pap_why, "V1"
    if rel["state"] == "bad":
        return "weak", rel_why, "V1"
    if res["state"] == "ok":
        tail = rel_why if rel["state"] == "look" else ""
        return "backed", " ".join(x for x in (res_why, tail) if x), "V2"
    if res["state"] == "wait":
        return "testing", res_why, "V3"
    return "untested", res_why, "V4"


def _row(cid, label, text, loc, res, res_why, store, works, rules_paper, checked, source):
    rel_items, cl_paper = _claude_items(store, cid, works)
    pap = paper_lens(rules_paper + cl_paper)
    pap, pap_why = pap
    rel, rel_why = related_lens(rel_items, checked)
    v, why, rule = verdict(res, res_why, pap, pap_why, rel, rel_why)
    return {"id": cid, "label": label, "text": text, "loc": loc, "source": source, "verdict": v, "verdict_word": VERDICT_WORD[v],
            "reason": why or "", "rule": rule, "rule_why": RULES[rule], "lenses": {"results": res, "related": rel, "paper": pap}}


def build(study, E, C, store, related, findings=None, numbers=None, wiki_pending=None, survey=None):
    """The Thesis page. study: method | benchmark | survey; E, C: the experiments and claims documents (None for a survey);
    related: the Related works view; survey: the survey map view (survey only)."""
    works = {w["key"]: w for w in (related or {}).get("rows") or [] if w.get("key")}
    checked = bool(store.get("read_at"))
    rows, suggested = [], []
    lens_words = {"results": "Cited works" if study == "survey" else "Results", "related": "Related works", "paper": "Paper itself"}
    thesis = None
    if study == "survey":
        sv = survey or {}
        conf = sv.get("confirmed") or {}
        if conf.get("thesis"):
            thesis = {"text": conf["thesis"], "state": "confirmed", "loc": None}
        tax = [r for r in sv.get("taxonomy_rows") or [] if r.get("shown") != "left"]
        cat_name = {c["id"]: c["name"] for ax in conf.get("taxonomy") or [] for c in ax["categories"]}
        for cl in sv.get("claims") or []:
            res, res_why = survey_lens(cl)
            rp = []
            for ev in cl.get("gone") or []:
                rp.append({"source": "rules", "kind": "changed", "target": {"view": "experiments"}, "text": "The sentence it rests on changed: “%s”." % _clean(ev, 120)})
            names = {cat_name.get(t) for t in cl.get("taxonomy") or []}
            for r in tax:
                if r.get("category") in names or r.get("said") in names:
                    rp.append({"source": "rules", "kind": "taxonomy", "target": {"view": "survey"}, "text": r["why"],
                               "where": [{"path": r.get("path"), "line": r.get("line"), "quote": r.get("quote")}]})
            first = (cl.get("where") or [None])[0]
            loc = {"path": first.get("path"), "line": first.get("line")} if isinstance(first, dict) else None
            rows.append(_row(cl["id"], cl["id"], cl["text"], loc, res, res_why, store, works, rp, checked, "survey map"))
        if sv.get("state") == "proposed":
            suggested.append({"id": "survey_map", "src": "survey", "label": "Survey map", "text": "%d claims and the taxonomy, proposed by %s." % (
                len((sv.get("proposed") or {}).get("claims") or []), sv.get("proposed_by") or "Claude"), "why": "Nothing counts until you confirm the survey map."})
    else:
        bench = study == "benchmark"
        by = {c["id"]: c for c in (C or {}).get("claims") or []}
        core = (C or {}).get("core")
        if core and core.get("text"):
            thesis = {"id": "core", "text": core["text"], "state": core.get("state"), "loc": core.get("loc")}
            if core.get("state") == "proposed":
                suggested.append({"id": "core", "src": "claims", "label": "Thesis", "text": core["text"], "loc": core.get("loc"),
                                  "why": "Drafted by rules from the abstract. Edit it into the one sentence your paper argues."})
        mapped = (E or {}).get("unmapped") is not None
        cov = {c["id"]: (phrase, missing, names, xids) for c, phrase, names, missing, xids in todomod.coverage_items(E or {}, C or {})}
        seen = set()
        for sec in (E or {}).get("sections") or []:
            if sec.get("kind") == "other":
                continue
            cid = sec.get("claim_id") or sec["id"]
            c = by.get(cid)
            if c and c.get("state") == "rejected":
                continue
            if c and c.get("state") == "proposed" and not mapped:
                continue                                  # waits for the researcher: listed as a suggestion below
            seen.add(cid)
            res, res_why = results_lens(c, sec, bench)
            rows.append(_row(cid, (c or {}).get("short") or sec.get("label") or cid, sec.get("text") or (c or {}).get("text") or "",
                             sec.get("loc") or (c or {}).get("loc"), res, res_why, store, works, paper_rule_items(sec, cov.get(cid)), checked,
                             "project map" if mapped else "your paper"))
        for c in (C or {}).get("claims") or []:
            if c["id"] in seen or c.get("state") == "rejected":
                continue
            if c.get("state") == "proposed":
                if not mapped:
                    suggested.append({"id": c["id"], "src": "claims", "label": c.get("short") or c["label"], "text": c["text"], "loc": c.get("loc"),
                                      "why": "Drafted by rules from the paper."})
                continue
            res, res_why = results_lens(c, None, bench)
            rows.append(_row(c["id"], c.get("short") or c["label"], c["text"], c.get("loc"), res, res_why, store, works, [], checked, "your paper"))
    for pg in wiki_pending or []:
        if pg.get("type") == "claim" and not pg.get("remove"):
            suggested.append({"id": pg["path"], "src": "wiki", "label": "Wiki claim", "text": pg.get("summary") or pg.get("title") or pg["path"],
                              "title": pg.get("title"), "path": pg["path"], "why": "Claude wrote this claim page after reading the paper and code (%s)." % (pg.get("by") or "Claude")})
    # the whole paper's own mismatches (main text vs appendix, a key number vs its file): they sit on the thesis
    tp = []
    for f in (findings or {}).get("findings", []):
        if f.get("check") in todomod.PAPER_CHECKS and f.get("check") == "main_appendix_mismatch":
            tp.append({"source": "rules", "kind": "finding", "text": _clean(f.get("message") or f.get("title"), 200), "target": {"view": "checks"}})
    for g in (numbers or {}).get("groups", []):
        for n in g["numbers"]:
            if n.get("state") != "proposed" and n.get("status") == "mismatch":
                tp.append({"source": "rules", "kind": "number", "text": "%s: %s" % (_clean(n["label"], 80), _clean(n.get("why") or "the report and the file disagree.", 160)),
                           "target": {"view": "numbers", "sel": n["id"]}})
    if thesis is not None:
        thesis["paper"] = tp
    order = {v: i for i, v in enumerate(VERDICTS)}
    rows.sort(key=lambda r: order[r["verdict"]])
    counts = {v: sum(1 for r in rows if r["verdict"] == v) for v in VERDICTS}
    counts.update(total=len(rows), suggested=len(suggested), to_check=sum(1 for r in rows for i in r["lenses"]["related"]["items"] if i["state"] == "proposed"))
    return {"schema": SCHEMA, "study": study, "thesis": thesis, "claims": rows, "suggested": suggested, "counts": counts,
            "lens_words": lens_words, "check": {"read_at": store.get("read_at"), "by": store.get("read_by"), "items": len(store["items"])},
            "verdict_word": VERDICT_WORD, "rules": RULES}
