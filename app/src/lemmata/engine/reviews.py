"""S49: Reviews. Paste a reviewer's review (or an advisor's feedback) and work out how each point folds into the paper; and a
soundness checklist on the paper's core claims and formulas (contradictions, notation, flow).

Founder, 2026-12-11: "a page where I paste feedback or a real reviewer's review and think about how it melts into my paper;
and the robustness of the core claims and formulas (contradicting parts, duplicated notation in equations), each confirmed
as a checklist, and where the flow of the content does not follow."

ADR-016 ("Use AI, not depend on it"): rules split the review and find what each point is about; the researcher's own Claude
(ADR-015) may propose a kind, an action and a reply draft for each point, and statement pairs that contradict or places
where the argument does not follow. Every quote it gives is checked against the paper (otherwise dropped). Nothing becomes a
task until the researcher accepts the point, and a reply draft goes into the rebuttal only after the researcher confirms it.
"""
import re

from . import process as processmod
from .errors import BadRequest, NotFound

SCHEMA = "lemmata.reviews/1"
STORE = "reviews.json"

PARTS = (("summary", "Summary"), ("strength", "Strengths"), ("weakness", "Weaknesses"), ("question", "Questions"),
         ("limitation", "Limitations"), ("other", "Other"))
PART_RE = [
    ("summary", re.compile(r"^(?:paper\s+)?summar(?:y|ies)\b|^synopsis\b", re.I)),
    ("strength", re.compile(r"^(?:main\s+)?strengths?\b|^pros\b|^reasons\s+to\s+accept\b", re.I)),
    ("weakness", re.compile(r"^(?:main\s+|major\s+|minor\s+)?weakness(?:es)?\b|^cons\b|^concerns?\b|^reasons\s+to\s+reject\b|^(?:major|minor)\s+(?:issues|comments)\b", re.I)),
    ("question", re.compile(r"^questions?\b|^(?:questions\s+)?for\s+(?:the\s+)?authors?\b|^clarifications?\b", re.I)),
    ("limitation", re.compile(r"^limitations?\b|^ethic", re.I)),
    ("other", re.compile(r"^(?:other\s+)?comments?\b|^suggestions?\b|^typos?\b|^minor\b|^presentation\b|^clarity\b|^soundness\b|^contribution\b|^originality\b|^significance\b|^quality\b", re.I)),
]
META_RE = re.compile(r"^\s*(rating|overall|score|recommendation|confidence|soundness|presentation|contribution)\s*[:=]\s*(.{1,80})$", re.I)
KINDS = ("weakness", "question", "experiment", "typo", "misreading", "praise")
KIND_WORD = {"weakness": "Weakness", "question": "Question", "experiment": "Asks for an experiment", "typo": "Typo or wording",
             "misreading": "Misreading", "praise": "Praise"}
ACTIONS = ("revise", "experiment", "clarify", "disagree", "none")
ACTION_WORD = {"revise": "Change the paper", "experiment": "Run or add an experiment", "clarify": "Explain in the rebuttal",
               "disagree": "Disagree, with evidence", "none": "Nothing to do"}
STATES = ("open", "accepted", "dismissed")

GUIDE = """How to propose a plan for reviewer points in Lemmata.

Read every point below, and the paper (with Read/Grep when you have the repository, otherwise the paper text in this brief).
For each point decide what it is and what the researcher could do about it. Then call propose_review_plan with:
{"points": [{"point": "<point id>",
             "kind": "weakness" | "question" | "experiment" | "typo" | "misreading" | "praise",
             "action": "revise" | "experiment" | "clarify" | "disagree" | "none",
             "why": "<one or two sentences: what the reviewer really asks and why this action>",
             "where": [{"path": "<paper file>", "line": 12, "quote": "<a few words copied exactly from that line>"}],
             "reply": "<a short draft reply to the reviewer, two to four sentences, in the paper's voice>"}]}

Rules Lemmata enforces: the point id must exist; kind and action must be one of the words above; every "where" needs a quote
that really is in the paper at or near that line (otherwise it is dropped). "misreading" and "disagree" need at least one
"where" that shows what the paper already says. Do not promise results you do not have; a reply that needs a new experiment
says what will be run, not what it will show. The researcher reads and rewrites every reply before it is used.
"""

SOUND_GUIDE = """How to check the paper's soundness for Lemmata.

Read the whole paper. Look for two things only, and report each with exact quotes:
1. contradiction: two statements in the paper that cannot both be true (a claim and a result, a definition and its later use,
   an assumption and a theorem, the introduction and the conclusion). Give both places.
2. flow: a place where the argument does not follow: a step that uses something not yet introduced, a conclusion that does
   not follow from what precedes it, a promised contribution or experiment that never comes, a section that breaks the order.
Then call propose_soundness with:
{"issues": [{"kind": "contradiction" | "flow", "text": "<one or two sentences: what is wrong and what would fix it>",
             "where": [{"path": "<paper file>", "line": 12, "quote": "<a few words copied exactly from that line>"}]}]}

Rules Lemmata enforces: every quote must really be in the paper at or near that line (otherwise that place is dropped); a
contradiction needs two places that pass, a flow issue one. Report nothing you are not sure of; "no issue" is a fine answer:
then call propose_soundness with {"issues": []}. The researcher decides on each issue.
"""


def load(hub):
    d = hub.read_json(STORE, None)
    if not isinstance(d, dict):
        d = {}
    d.setdefault("schema", SCHEMA)
    d.setdefault("reviews", [])
    d.setdefault("points", [])
    d.setdefault("sound", {})
    d["sound"].setdefault("issues", [])      # proposed by Claude, checked
    d["sound"].setdefault("marks", {})       # issue id -> {state: fixed | fine, at, note}
    d["sound"].setdefault("read_at", None)   # when Claude last read the paper for soundness
    return d


def _clean(s, n):
    return " ".join(str(s or "").split())[:n]


# ------------------------------------------------------------------ splitting a review
def split_review(text):
    """-> (meta {rating: .., confidence: ..}, [(part, text)]). Headings (Strengths, Weaknesses, Questions...) set the part;
    a bullet or a numbered item is one point; a paragraph without bullets is one point (a reviewer's paragraph is one concern)."""
    meta, out, part = {}, [], "other"
    para = []

    def flush():
        if para:
            t = " ".join(para).strip()
            if len(t) >= 6:
                out.append((part, t))
            para.clear()
    for raw in text.replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            flush()
            continue
        m = META_RE.match(line)
        if m and len(line) < 100:
            flush()
            meta[m.group(1).lower()] = m.group(2).strip()
            continue
        lead, rest = (line.split(":", 1) + [""])[:2] if ":" in line[:60] else (line, "")
        head = re.sub(r"^[#*_\s]+|[*_:\s]+$", "", lead)
        hit = next((p for p, rx in PART_RE if rx.match(head)), None)
        if hit and len(head) <= 60:
            flush()
            part = hit
            if len(rest.strip()) >= 6:
                para.append(rest.strip())
            continue
        b = re.match(r"^(?:[-*•·]|\(?\d+[.)]|\(?[a-z][.)]|[A-Z]?\d+[.:)]|W\d+[.:)]?|Q\d+[.:)]?)\s+(.*)$", line)
        if b:
            flush()
            para.append(b.group(1).strip())
        else:
            para.append(line)
    flush()
    return meta, out[:80]


def _default_kind(part, text):
    low = text.lower()
    if part == "strength":
        return "praise"
    if part == "question" or text.rstrip().endswith("?"):
        return "question"
    if re.search(r"\b(typo|grammar|misspell|wording)\b", low):
        return "typo"
    if re.search(r"\b(ablation|experiment|baseline|compare (?:with|to|against)|evaluate on|more datasets?|additional datasets?|seeds?)\b", low):
        return "experiment"
    return "weakness" if part in ("weakness", "limitation") else None


def add_review(store, reviewer, text, nodes, edges, claims_doc, now):
    if not isinstance(text, str) or not text.strip() or len(text) > 40000:
        raise BadRequest("the review must be 1 to 40000 characters")
    if reviewer is not None and (not isinstance(reviewer, str) or len(reviewer) > 80):
        raise BadRequest("reviewer must be at most 80 characters")
    meta, parts = split_review(text)
    if not parts:
        raise BadRequest("no points found in the review")
    rid = "r%d" % (1 + max([int(r["id"][1:]) for r in store["reviews"]] or [0]))
    name = _clean(reviewer, 80) or "Reviewer %d" % (1 + len(store["reviews"]))
    store["reviews"].append({"id": rid, "reviewer": name, "created": now, "text": text.strip(), "meta": meta})
    n0 = 1 + max([int(p["id"][1:]) for p in store["points"]] or [0])
    per = {}
    for i, (part, t) in enumerate(parts):
        targets, cl = processmod.match_targets(t, nodes, claims_doc)
        per[part] = per.get(part, 0) + 1          # W1, W2, Q1: numbered within each part, as reviewers number them
        store["points"].append({"id": "p%d" % (n0 + i), "review": rid, "n": per[part], "part": part, "text": t[:3000],
                                "kind": _default_kind(part, t), "targets": targets, "claims": cl, "proposal": None,
                                "state": "dismissed" if part in ("summary", "strength") else "open",
                                "action": None, "reply": "", "reply_ok": False, "task": None, "note": "", "decided": None})
    return rid


def remove_review(store, rid):
    if not any(r["id"] == rid for r in store["reviews"]):
        raise NotFound("unknown review %r" % rid)
    store["reviews"] = [r for r in store["reviews"] if r["id"] != rid]
    store["points"] = [p for p in store["points"] if p["review"] != rid]


# ------------------------------------------------------------------ quotes in the paper
def _sq(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def paper_index(P):
    """[(path, line, squashed text)] of the paper's lines, comments removed."""
    if P is None:
        return []
    return [(ln.path, ln.no, _sq(ln.code)) for ln in P.lines]


def find_quote(idx, path, line, quote):
    """Where a quote is in the paper: near the given line first, then anywhere. -> {path, line, quote} or None."""
    q = _sq(quote)
    if len(q) < 6 or not idx:
        return None
    path = str(path or "").split(":", 1)[-1].lstrip("./")
    try:
        line = int(line)
    except (TypeError, ValueError):
        line = None
    cands = range(len(idx))
    if path and line:
        near = sorted((i for i, (p, n, _) in enumerate(idx) if p == path and abs(n - line) <= 3), key=lambda i: abs(idx[i][1] - line))
        ns = set(near)
        cands = near + [i for i in range(len(idx)) if i not in ns]
    for span in (1, 3):      # a quote on one line first; then one that runs over a line break
        for i in cands:
            if q in " ".join(t for _, _, t in idx[i:i + span]):
                return {"path": idx[i][0], "line": idx[i][1], "quote": _clean(quote, 200)}
    return None


def _where(idx, ws, notes, what):
    kept = []
    for w in (ws if isinstance(ws, list) else [])[:6]:
        if not isinstance(w, dict):
            continue
        hit = find_quote(idx, w.get("path"), w.get("line"), w.get("quote"))
        if hit:
            kept.append(hit)
        else:
            notes.append("dropped a place (%s): its quote %r is not in the paper" % (what, _clean(w.get("quote"), 60)))
    return kept


# ------------------------------------------------------------------ Claude's plan for the points
def propose(store, P, items, by, at):
    if not isinstance(items, list) or not items:
        raise BadRequest("points must be a non-empty list")
    idx = paper_index(P)
    known = {p["id"]: p for p in store["points"]}
    notes = []
    for it in items[:120]:
        if not isinstance(it, dict) or it.get("point") not in known:
            notes.append("dropped: unknown point %r" % (it.get("point") if isinstance(it, dict) else it,))
            continue
        pid = it["point"]
        kind, action = it.get("kind"), it.get("action")
        if kind not in KINDS or action not in ACTIONS:
            notes.append("dropped (%s): kind must be one of %s and action one of %s" % (pid, ", ".join(KINDS), ", ".join(ACTIONS)))
            continue
        where = _where(idx, it.get("where"), notes, pid)
        if kind == "misreading" or action == "disagree":
            if not where:
                notes.append("dropped (%s): %s needs a place in the paper that shows what it already says" % (pid, kind if kind == "misreading" else "disagree"))
                continue
        known[pid]["proposal"] = {"kind": kind, "action": action, "why": _clean(it.get("why"), 600), "where": where,
                                  "reply": str(it.get("reply") or "").strip()[:1500], "by": _clean(by, 60) or "agent", "at": at}
        notes.append("kept (%s): %s, %s, %d place%s" % (pid, kind, action, len(where), "" if len(where) == 1 else "s"))
    return notes


def _task_text(p, reviewer):
    act = ACTION_WORD.get(p.get("action") or "", "")
    return ("%s: %s%s" % (reviewer, p["text"], (" (%s)" % act.lower()) if act else ""))[:1000]


def decide(store, tasks, pid, state=None, action=None, kind=None, reply=None, reply_ok=None, note=None, use_proposal=False, at=None):
    """The researcher's decision on one point. Accepting makes it a task (Tasks, Home, Trail); dismissing drops that task."""
    p = next((x for x in store["points"] if x["id"] == pid), None)
    if p is None:
        raise NotFound("unknown point %r" % pid)
    pr = p.get("proposal") or {}
    if use_proposal:
        if not pr:
            raise BadRequest("there is no proposal for this point")
        p["kind"], p["action"] = pr["kind"], pr["action"]
        if pr.get("reply") and not p["reply"]:
            p["reply"], p["reply_ok"] = pr["reply"], False      # a draft: the researcher confirms it below
        state = state or "accepted"
    if kind is not None:
        if kind not in KINDS:
            raise BadRequest("kind must be one of " + ", ".join(KINDS))
        p["kind"] = kind
    if action is not None:
        if action not in ACTIONS:
            raise BadRequest("action must be one of " + ", ".join(ACTIONS))
        p["action"] = action
    if reply is not None:
        if not isinstance(reply, str) or len(reply) > 3000:
            raise BadRequest("reply must be at most 3000 characters")
        if reply.strip() != p["reply"]:
            p["reply"], p["reply_ok"] = reply.strip(), bool(reply_ok)
    if reply_ok is not None:
        if reply_ok and not p["reply"]:
            raise BadRequest("write a reply before confirming it")
        p["reply_ok"] = bool(reply_ok)
    if note is not None:
        if not isinstance(note, str) or len(note) > 2000:
            raise BadRequest("note must be at most 2000 characters")
        p["note"] = note.strip()
    if state is not None:
        if state not in STATES:
            raise BadRequest("state must be one of " + ", ".join(STATES))
        p["state"], p["decided"] = state, at if state != "open" else None
    rv = next((r for r in store["reviews"] if r["id"] == p["review"]), {})
    t = next((x for x in tasks["tasks"] if x["id"] == p.get("task")), None)
    wants = p["state"] == "accepted" and p.get("action") not in (None, "none")
    if wants and t is None:
        bid = "rv-" + p["review"]
        if not any(b["id"] == bid for b in tasks["batches"]):
            tasks["batches"].append({"id": bid, "source": rv.get("reviewer") or "Reviewer", "created": at, "text": ""})
        tid = "t%d" % (1 + max([int(x["id"][1:]) for x in tasks["tasks"] if x["id"][1:].isdigit()] or [0]))
        tasks["tasks"].append({"id": tid, "batch": bid, "text": _task_text(p, rv.get("reviewer") or "Reviewer"), "state": "open",
                               "created": at, "done_at": None, "note": "", "targets": p["targets"], "claims": p["claims"], "point": pid})
        p["task"] = tid
    elif t is not None:
        if wants:
            t["text"] = _task_text(p, rv.get("reviewer") or "Reviewer")
            if t["state"] == "dropped":
                t["state"], t["done_at"] = "open", None
        elif t["state"] == "open":
            t["state"], t["done_at"] = "dropped", at
    return p


# ------------------------------------------------------------------ the page
def view(store, tasks, nodes):
    tstate = {t["id"]: t["state"] for t in tasks["tasks"]}
    reviews = []
    for r in store["reviews"]:
        pts = []
        for p in store["points"]:
            if p["review"] != r["id"]:
                continue
            v = dict(p)
            v["targets"] = [x for x in p["targets"] if x["node_id"] in nodes]
            v["task_state"] = tstate.get(p.get("task"))
            v["done"] = p["state"] == "dismissed" or (p["state"] == "accepted" and (p.get("action") == "none" or v["task_state"] == "done"))
            pts.append(v)
        c = {"points": len(pts), "open": sum(p["state"] == "open" for p in pts), "accepted": sum(p["state"] == "accepted" for p in pts),
             "proposed": sum(bool(p["proposal"]) and p["state"] == "open" for p in pts),
             "replies": sum(p["reply_ok"] for p in pts if p["state"] == "accepted"),
             "to_reply": sum(p["state"] == "accepted" and p.get("action") in ("clarify", "disagree", "experiment", "revise") for p in pts),
             "done": sum(p["done"] for p in pts)}
        reviews.append({"id": r["id"], "reviewer": r["reviewer"], "created": r["created"], "meta": r.get("meta") or {}, "points": pts, "counts": c})
    allp = [p for r in reviews for p in r["points"]]
    return {"schema": SCHEMA, "reviews": reviews,
            "counts": {"reviews": len(reviews), "points": len(allp), "open": sum(p["state"] == "open" for p in allp),
                       "proposed": sum(bool(p["proposal"]) and p["state"] == "open" for p in allp),
                       "accepted": sum(p["state"] == "accepted" for p in allp), "done": sum(p["done"] for p in allp),
                       "replies": sum(r["counts"]["replies"] for r in reviews), "to_reply": sum(r["counts"]["to_reply"] for r in reviews)},
            "kinds": KIND_WORD, "actions": ACTION_WORD, "parts": dict(PARTS)}


def brief(store, P, page=1, per=24000):
    """What Claude reads: the open points, what rules matched, and the paper text with file:line, in pages."""
    pts = [{"id": p["id"], "reviewer": next((r["reviewer"] for r in store["reviews"] if r["id"] == p["review"]), ""), "part": p["part"],
            "text": p["text"], "matched": [t["name"] for t in p["targets"]] + [c["label"] for c in p["claims"]]}
           for p in store["points"] if p["state"] == "open" and p["part"] not in ("summary", "strength")]
    text, nxt = paper_text(P, page, per)
    return {"guide": GUIDE, "points": pts if page == 1 else [], "paper": text, "page": page, "next_page": nxt}


def paper_text(P, page=1, per=24000):
    if P is None:
        return "", None
    size, pages, cur = 0, [], []
    for ln in P.lines:
        if not ln.code.strip():
            continue
        s = "%s:%d: %s" % (ln.path, ln.no, ln.code.rstrip())
        if size + len(s) > per and cur:
            pages.append(cur)
            cur, size = [], 0
        cur.append(s)
        size += len(s) + 1
    if cur:
        pages.append(cur)
    page = max(1, int(page or 1))
    if page > len(pages):
        return "", None
    return "\n".join(pages[page - 1]), (page + 1 if page < len(pages) else None)


def rebuttal(store, project_name):
    """The confirmed replies, by reviewer, as Markdown. A reply that is still a draft is left out and counted."""
    L = ["# Rebuttal draft: %s" % project_name, ""]
    for r in store["reviews"]:
        pts = [p for p in store["points"] if p["review"] == r["id"] and p["state"] == "accepted"]
        if not pts:
            continue
        L += ["## %s" % r["reviewer"], ""]
        waiting = 0
        for p in pts:
            if not p["reply_ok"]:
                waiting += p.get("action") not in (None, "none")
                continue
            L += ["> **%s%d.** %s" % ({"question": "Q", "weakness": "W"}.get(p["part"], ""), p["n"], _clean(p["text"], 400)), "", p["reply"], ""]
        if waiting:
            L += ["_%d more point%s accepted without a confirmed reply._" % (waiting, "" if waiting == 1 else "s"), ""]
    return "\n".join(L).rstrip() + "\n"


# ------------------------------------------------------------------ soundness: the three checklist items
def _order(P):
    return {(ln.path, ln.no): i for i, ln in enumerate(P.lines)} if P is not None else {}


def sound_rules(P, notation, findings, claims_doc, numbers=None):
    """Issues rules can find, in three groups. Each issue: {id, kind, text, where, source: 'rules'}."""
    out = {"notation": [], "contradiction": [], "flow": []}
    for i in (notation or {}).get("issues", []):
        if i["kind"] not in ("conflict", "synonym", "variant"):
            continue
        sym = next((s for s in notation["symbols"] if s["key"] == i["symbol"]), None)
        if sym is None or sym.get("ignored"):
            continue
        if i["kind"] == "conflict":
            text = "$%s$ is used for different things: %s." % (i["symbol"], "; ".join("“%s”" % m["text"] for m in i["meanings"]))
            where = [dict(m["loc"], quote=m["text"]) for m in i["meanings"]]
        elif i["kind"] == "synonym":
            group = sorted([i["symbol"]] + list(i["others"]))
            if group[0] != i["symbol"]:
                continue                          # one issue for the group, not one per symbol
            text = "“%s” has more than one symbol: %s." % (i["meaning"], ", ".join("$%s$" % s for s in [i["symbol"]] + list(i["others"])))
            where = [dict(sym["first"], quote=i["symbol"])] if sym.get("first") else []
        else:
            text = "$%s$ and $%s$ look like the same symbol written two ways." % (i["symbol"], i["others"][0])
            where = [dict(sym["first"], quote=i["symbol"])] if sym.get("first") else []
        out["notation"].append({"id": "n:%s:%s" % (i["kind"], "+".join(sorted([i["symbol"]] + list(i.get("others") or []))) if i["kind"] == "synonym" else i["symbol"]), "kind": "notation", "text": text, "where": where, "source": "rules"})
    for f in (findings or []):
        if f.get("check") == "main_appendix_mismatch":
            ev = [e for e in f.get("evidence", []) if e.get("path")]
            out["contradiction"].append({"id": "c:%s" % f.get("id"), "kind": "contradiction", "text": f.get("message") or "Main text and appendix differ.",
                                         "where": [{"path": e["path"], "line": e.get("line"), "quote": _clean(e.get("text"), 120)} for e in ev[:3]], "source": "rules"})
    for g in ((numbers or {}).get("groups") or []):
        for n in g.get("numbers", []):
            if n.get("status") == "mismatch":
                q = n.get("quoted") or {}
                out["contradiction"].append({"id": "k:%s" % n.get("id"), "kind": "contradiction",
                                             "text": "%s · %s: %s" % (g.get("label") or "Key number", n.get("label") or n.get("id"), n.get("why") or "the paper and the file differ."),
                                             "where": [{"path": q["path"], "line": q.get("line"), "quote": _clean(q.get("text"), 80)}] if q.get("path") else [], "source": "rules"})
    # flow by rules: a symbol used before the paper says what it is; a contribution promised and never backed
    order = _order(P)
    for s in (notation or {}).get("symbols", []):
        if s.get("ignored") or not s.get("meanings") or not s.get("first"):
            continue
        m0 = s["meanings"][0]
        a, b = order.get((s["first"]["path"], s["first"]["line"])), order.get((m0["loc"]["path"], m0["loc"]["line"]))
        if a is not None and b is not None and b - a >= 3 and not m0.get("in_appendix"):
            out["flow"].append({"id": "f:before:%s" % s["key"], "kind": "flow",
                                "text": "$%s$ is used before the paper says what it is (“%s”, %d lines later)." % (s["key"], m0["text"], b - a),
                                "where": [dict(s["first"], quote=s["key"]), dict(m0["loc"], quote=m0["text"])], "source": "rules"})
    for c in (claims_doc or {}).get("claims", []):
        if c.get("kind") == "contribution" and c.get("state") != "rejected" and c.get("status") == "unsupported":
            out["flow"].append({"id": "f:promise:%s" % c["id"], "kind": "flow",
                                "text": "%s is promised in the introduction, but nothing later in the paper backs it: “%s”" % (c["label"], _clean(c["text"], 160)),
                                "where": [c["loc"]] if isinstance(c.get("loc"), dict) else [], "source": "rules"})
    return out


ITEMS = (("contradiction", "No two parts of the paper contradict each other", "Claims, results, definitions and the appendix agree"),
         ("notation", "No symbol is reused or duplicated in the equations", "One symbol, one meaning; one meaning, one symbol"),
         ("flow", "The argument flows in order", "Nothing used before it is introduced; every promise kept"))


def soundness(store, rules):
    s = store["sound"]
    marks = s["marks"]
    items = []
    for key, label, sub in ITEMS:
        iss = list(rules.get(key, []))
        if key != "notation":
            iss += [dict(x, source="Claude") for x in s["issues"] if x["kind"] == key]
        for x in iss:
            mk = marks.get(x["id"]) or {}
            x["state"], x["mark_note"] = mk.get("state") or "open", mk.get("note") or ""
        n_open = sum(x["state"] == "open" for x in iss)
        read = key == "notation" or bool(s["read_at"])
        state = "open" if n_open else ("done" if read else "unread")
        items.append({"id": key, "label": label, "sub": sub, "state": state, "issues": iss, "open": n_open,
                      "rules_only": not read})
    return {"items": items, "read_at": s["read_at"], "counts": {"open": sum(i["open"] for i in items),
                                                                 "done": sum(i["state"] == "done" for i in items), "items": len(items)}}


def propose_sound(store, P, issues, by, at):
    if not isinstance(issues, list):
        raise BadRequest("issues must be a list (empty when the paper has none)")
    idx = paper_index(P)
    notes, kept = [], []
    for k, it in enumerate(issues[:40]):
        if not isinstance(it, dict) or it.get("kind") not in ("contradiction", "flow"):
            notes.append("dropped issue %d: kind must be contradiction or flow" % (k + 1))
            continue
        text = _clean(it.get("text"), 600)
        where = _where(idx, it.get("where"), notes, "issue %d" % (k + 1))
        need = 2 if it["kind"] == "contradiction" else 1
        if not text or len(where) < need:
            notes.append("dropped issue %d: a %s needs %d place%s whose quote is in the paper" % (k + 1, it["kind"], need, "" if need == 1 else "s"))
            continue
        key = _sq(" ".join("%s:%s" % (w["path"], w["line"]) for w in where) + " " + it["kind"])[:120]
        kept.append({"id": "a:" + re.sub(r"\s+", "-", key), "kind": it["kind"], "text": text, "where": where, "by": _clean(by, 60) or "agent", "at": at})
    store["sound"]["issues"] = kept       # a fresh read replaces the last one; marks are kept by id
    store["sound"]["read_at"] = at
    notes.append("kept %d issue%s" % (len(kept), "" if len(kept) == 1 else "s"))
    return notes


def mark_sound(store, iid, state, note=None, at=None):
    if state not in ("fixed", "fine", "open"):
        raise BadRequest("state must be fixed, fine or open")
    if not isinstance(iid, str) or not iid or len(iid) > 200:
        raise BadRequest("issue id must be given")
    if state == "open":
        store["sound"]["marks"].pop(iid, None)
    else:
        store["sound"]["marks"][iid] = {"state": state, "at": at, "note": _clean(note, 600)}


def sound_brief(P, page=1):
    text, nxt = paper_text(P, page)
    return {"guide": SOUND_GUIDE if page == 1 else "", "paper": text, "page": page, "next_page": nxt}
