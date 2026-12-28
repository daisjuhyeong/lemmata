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
from . import topics as topicsmod
from .errors import BadRequest, NotFound

SCHEMA = "lemmata.reviews/1"
STORE = "reviews.json"

PARTS = (("summary", "Summary"), ("strength", "Strengths"), ("weakness", "Weaknesses"), ("question", "Questions"),
         ("limitation", "Limitations"), ("other", "Other"))
PART_RE = [
    ("weakness", re.compile(r"^strengths?\s+and\s+weakness(?:es)?\b|^summary\s+of\s+(?:the\s+)?weakness(?:es)?\b", re.I)),      # S71: OpenReview and ACL forms
    ("strength", re.compile(r"^summary\s+of\s+(?:the\s+)?strengths?\b", re.I)),
    ("summary", re.compile(r"^(?:paper\s+)?summar(?:y|ies)\b|^synopsis\b", re.I)),
    ("strength", re.compile(r"^(?:main\s+)?strengths?\b|^pros\b|^reasons\s+to\s+accept\b", re.I)),
    ("weakness", re.compile(r"^(?:main\s+|major\s+|minor\s+)?weakness(?:es)?\b|^cons\b|^concerns?\b|^reasons\s+to\s+reject\b|^(?:major|minor)\s+(?:issues|comments)\b", re.I)),
    ("question", re.compile(r"^questions?\b|^(?:questions\s+)?for\s+(?:the\s+)?authors?\b|^clarifications?\b", re.I)),
    ("limitation", re.compile(r"^limitations?\b|^ethic", re.I)),
    ("other", re.compile(r"^(?:other\s+)?comments?\b|^suggestions?\b|^typos?\b|^minor\b|^presentation\b|^clarity\b|^soundness\b|^contribution\b|^originality\b|^significance\b|^quality\b", re.I)),
]
META_RE = re.compile(r"^\s*(rating|overall|score|recommendation|confidence|soundness|presentation|contribution|(?:reviewer\s+)?attestation|code of conduct)\s*[:=]\s*(.{1,200})$", re.I)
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
        if m and len(line) < 240:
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
        if part not in ("summary",) and len(line) >= 30 and re.search(r"[.?!。)]$", line):
            flush()                 # S63: one concern per line, as reviewers write them without bullets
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


# ------------------------------------------------------------------ S63: issues (what the reviewer asks), answers, to-dos
IKINDS = ("justify", "experiment", "correctness", "clarify", "fix", "praise")
IKIND_WORD = {"justify": "Justify a choice", "experiment": "Needs an experiment", "correctness": "Correctness", "clarify": "Explain or clarify",
              "fix": "Fix the paper", "praise": "Praise"}
SHORT = {"weakness": "W", "question": "Q", "limitation": "L", "strength": "S", "summary": "Summary", "other": "C"}


def _label(part, n):
    return SHORT.get(part, "C") + ("" if part == "summary" else str(n))


def issue_defaults(part, text):
    """A title and a kind by rules, until the researcher's Claude (or the researcher) names the issue better."""
    first = re.split(r"(?<=[.?!])\s+", text.strip(), maxsplit=1)[0]
    title = first if len(first) <= 120 else first[:117].rsplit(" ", 1)[0] + "…"
    low = text.lower()
    if part in ("strength",):
        k = "praise"
    elif part == "summary":
        k = None
    elif re.search(r"counterexample|contradict|incorrect|wrong|proof|proposition|theorem|lemma|does not hold|error in", low):
        k = "correctness"
    elif re.search(r"\b(experiment|ablation|test(?:ed)?|still hold|other (?:reasonable )?\w+|different \w+ (?:are|is) used|baseline|datasets?|rule out|validat)", low):
        k = "experiment"
    elif re.search(r"\b(justif|why|rationale|motivat|practical)", low):
        k = "justify"
    elif re.search(r"\b(typo|grammar|unclear|notation|define|missing reference)", low):
        k = "fix"
    else:
        k = "clarify"
    return title, k


def point_parts(p):
    return p.get("parts") or [{"label": p.get("label") or _label(p["part"], p["n"]), "part": p["part"], "text": p["text"]}]


def group(store, rid, groups, nodes, claims_doc, P=None, by="you", at=None):
    """Regroup a review's points into issues. Each group names parts by label (W2, Q3) or whole points by id. A point whose parts
    all go into one group keeps its id, plan and answer; parts that move leave their old point (which disappears when empty).
    Title, ask and kind may come with the group (from the researcher's Claude or the researcher)."""
    if not isinstance(groups, list) or not groups or len(groups) > 40:
        raise BadRequest("groups must be a non-empty list")
    pts = [p for p in store["points"] if p["review"] == rid and p["part"] not in ("summary", "strength")]
    if not pts and not any(r["id"] == rid for r in store["reviews"]):
        raise NotFound("unknown review %r" % rid)
    owner, part = {}, {}
    for p in pts:
        for x in point_parts(p):
            owner[x["label"]], part[x["label"]] = p, x
    used, plan = set(), []
    for g in groups:
        if not isinstance(g, dict):
            raise BadRequest("each group must be an object")
        labels = []
        for ref in g.get("parts") or g.get("points") or []:
            if not isinstance(ref, str):
                continue
            hit = next((q for q in pts if q["id"] == ref), None)
            labels += [x["label"] for x in point_parts(hit)] if hit else [ref.strip().upper()]
        labels = list(dict.fromkeys(labels))
        bad = [x for x in labels if x not in part]
        if bad:
            raise BadRequest("unknown part %s (use labels like W1, Q2 or point ids)" % ", ".join(bad))
        if not labels:
            raise BadRequest("each group needs at least one part")
        twice = [x for x in labels if x in used]
        if twice:
            raise BadRequest("part %s is in two groups" % ", ".join(twice))
        used |= set(labels)
        kind = g.get("kind")
        if kind is not None and kind not in IKINDS:
            raise BadRequest("kind must be one of " + ", ".join(IKINDS))
        plan.append((labels, _clean(g.get("title"), 140), _clean(g.get("ask"), 700), kind))
    n0 = 1 + max([int(p["id"][1:]) for p in store["points"]] or [0])
    for labels, title, ask, kind in plan:
        whole = [p for p in dict.fromkeys(owner[x]["id"] for x in labels) for p in [next(q for q in pts if q["id"] == p)]
                 if all(y["label"] in labels for y in point_parts(p))]
        whole.sort(key=lambda p: (not (p.get("plan") or {}).get("steps"), not (p.get("answer") or {}).get("text"), -len(point_parts(p))))
        if whole:
            keep = whole[0]
        else:
            first = owner[labels[0]]
            keep = {k: v for k, v in first.items()}
            keep.update({"id": "p%d" % n0, "proposal": None, "state": "open", "task": None, "decided": None, "reply": "", "reply_ok": False,
                         "plan": None, "answer": None, "trace_claude": None, "premise": None, "notes": "", "challenge": None})
            n0 += 1
            store["points"].insert(store["points"].index(first) + 1, keep)
            pts.append(keep)
        for lab in labels:                       # take the parts away from the points they were in
            o = owner[lab]
            if o is keep:
                continue
            o["parts"] = [x for x in point_parts(o) if x["label"] != lab]
        keep["parts"] = [part[x] for x in labels]
        for lab in labels:
            owner[lab] = keep
        _refresh(keep, nodes, claims_doc, P)
        dt, dk = issue_defaults(keep["parts"][0]["part"], keep["parts"][0]["text"])
        keep["title"] = title or (keep.get("title") if keep.get("issue_by") != "rules" else None) or dt
        keep["ask"] = ask or keep.get("ask") or ""
        keep["ikind"] = kind or keep.get("ikind") or dk
        keep["issue_by"] = by if (title or ask or kind) else keep.get("issue_by") or "rules"
    # points left without parts disappear; the others are refreshed
    for p in list(pts):
        if p.get("parts") is not None and not p["parts"]:
            store["points"].remove(p)
        elif p.get("parts"):
            _refresh(p, nodes, claims_doc, P)
    return [p["id"] for p in store["points"] if p["review"] == rid]


def _refresh(p, nodes, claims_doc, P):
    parts = point_parts(p)
    p["parts"] = parts
    p["label"] = " · ".join(x["label"] for x in parts)
    p["part"] = parts[0]["part"]
    p["text"] = "\n\n".join(x["text"] for x in parts)[:6000]
    p["targets"], p["claims"] = processmod.match_targets(p["text"], nodes, claims_doc)
    p["lines"] = closest_lines(P, p["text"]) if P is not None else p.get("lines") or []


CITE_RE = re.compile(r"\[@([^\]\n]{1,160})\]")


def set_answer(store, pid, text, ev, at, reply=False):
    """The researcher's answer to an issue, in their words. [@name] cites a piece of evidence Lemmata found for this issue; a
    citation that names no evidence is kept as text and flagged. With reply=True the answer (citations as plain names) becomes the
    confirmed reply for the rebuttal."""
    p = next((x for x in store["points"] if x["id"] == pid), None)
    if p is None:
        raise NotFound("unknown point %r" % pid)
    if not isinstance(text, str) or len(text) > 8000:
        raise BadRequest("the answer must be at most 8000 characters")
    by = {e["name"]: e for e in ev}
    cites, unknown = [], []
    for m in CITE_RE.finditer(text):
        e = by.get(m.group(1).strip())
        if e is None:
            unknown.append(m.group(1).strip())
            continue
        if not any(c["id"] == e["id"] for c in cites):
            cites.append({k: e.get(k) for k in ("id", "name", "src", "repo", "path", "line", "quote", "wiki", "node_id", "claim_id")})
    p["answer"] = {"text": text.strip(), "cites": cites, "unknown": unknown, "at": at}
    if reply:
        plain = CITE_RE.sub(lambda m: "(%s)" % m.group(1).strip(), text.strip())
        if not plain:
            raise BadRequest("write an answer before using it as the reply")
        p["reply"], p["reply_ok"] = plain[:3000], True
        if p["state"] == "open":
            p["state"], p["action"], p["decided"] = "accepted", p.get("action") or "clarify", at
    return p


WILL_RE = re.compile(r"\b(we will|we'll|will (?:add|run|re-?run|report|include|clarify|explain|revise|rewrite|fix|move|show|test|sweep|compare|discuss|state|cite)|"
                     r"we plan to|we are (?:adding|running)|to do:|todo:)", re.I)


def _step_lane(t):
    low = t.lower()
    if re.search(r"\b(re-?run|run|sweep|experiment|ablation|train|evaluate|test (?:whether|if|on))\b", low):
        return "experiments"
    if re.search(r"\b(code|script|scorer|implement\w*|function|config\w*|setting|package|\w+\.py)\b", low):
        return "code"
    if re.search(r"\b(table|figure|fig\.|plot)\b", low):
        return "tables"
    if re.search(r"\b(rebuttal|reply|respond|answer the reviewer)\b", low):
        return "reply"
    return "writing"


def todos_from_answer(p):
    """Rules only: each sentence of the researcher's answer that says what they will do becomes a step, with the evidence cited in
    that sentence as its places. Lemmata does not invent steps; the researcher edits them after."""
    a = p.get("answer") or {}
    text = a.get("text") or ""
    by = {c["name"]: c for c in a.get("cites") or []}
    have = {s["text"] for s in ((p.get("plan") or {}).get("steps") or [])}
    out = []
    for sent in [s for ln in text.split("\n") for s in topicsmod.split_sentences(ln, "!?;.")]:      # S74: "in Sec. 5.4" is one sentence
        if not WILL_RE.search(sent):
            continue
        places = [by[m.group(1).strip()]["id"] for m in CITE_RE.finditer(sent) if m.group(1).strip() in by and not by[m.group(1).strip()]["id"].startswith("w:")]
        clean = _clean(re.sub(r"^\(?[a-z0-9]\)\s*", "", CITE_RE.sub("", sent)).strip(" ;"), 300)
        clean = re.sub(r"\s+([.,;:])", r"\1", clean)
        clean = re.sub(r"^(?:and\s+)?we(?:'ll| will| plan to)\s+", "", clean, flags=re.I)
        clean = clean[:1].upper() + clean[1:]
        if len(clean) < 8 or clean in have:
            continue
        out.append({"lane": _step_lane(clean), "text": clean, "places": places})
    return out


def add_review(store, reviewer, text, nodes, edges, claims_doc, now, P=None, source=None):
    if not isinstance(text, str) or not text.strip() or len(text) > 40000:
        raise BadRequest("the review must be 1 to 40000 characters")
    if reviewer is not None and (not isinstance(reviewer, str) or len(reviewer) > 80):
        raise BadRequest("reviewer must be at most 80 characters")
    meta, parts = split_review(text)
    if not parts:
        raise BadRequest("no points found in the review")
    rid = "r%d" % (1 + max([int(r["id"][1:]) for r in store["reviews"]] or [0]))
    name = _clean(reviewer, 80) or "Reviewer %d" % (1 + len(store["reviews"]))
    if source is not None and source not in ("professor", "lab", "coauthor", "reviewer", "self"):
        raise BadRequest("source must be professor, lab, coauthor, reviewer or self")
    store["reviews"].append({"id": rid, "reviewer": name, "created": now, "text": text.strip(), "meta": meta, "source": source or "reviewer",
                             "split": SPLIT_VERSION})
    _make_points(store, rid, parts, nodes, claims_doc, P)
    return rid


SPLIT_VERSION = 2


def resplit_stale(store, nodes, claims_doc, P):
    """S63: a review split by the older rules (one lump per paragraph, rating lines as points) is split again, but only while
    the researcher has not worked on it (no answer, plan, task or decision). Claude's earlier reading is dropped: it was made on
    the old points, and asking Claude again also names the issues. Returns True if anything changed."""
    changed = False
    for r in store["reviews"]:
        if r.get("split") == SPLIT_VERSION:
            continue
        pts = [p for p in store["points"] if p["review"] == r["id"]]
        worked = any(p.get("answer") or (p.get("plan") or {}).get("steps") or p.get("task") or p.get("decided") for p in pts)
        r["split"] = SPLIT_VERSION
        changed = True
        if worked:
            continue
        meta, parts = split_review(r.get("text") or "")
        if not parts:
            continue
        r["meta"] = meta
        store["points"] = [p for p in store["points"] if p["review"] != r["id"]]
        _make_points(store, r["id"], parts, nodes, claims_doc, P)
    return changed


def _make_points(store, rid, parts, nodes, claims_doc, P):
    n0 = 1 + max([int(p["id"][1:]) for p in store["points"]] or [0])
    per = {}
    for i, (part, t) in enumerate(parts):
        targets, cl = processmod.match_targets(t, nodes, claims_doc)
        per[part] = per.get(part, 0) + 1          # W1, W2, Q1: numbered within each part, as reviewers number them
        label = _label(part, per[part])
        title, ikind = issue_defaults(part, t)
        store["points"].append({"id": "p%d" % (n0 + i), "review": rid, "n": per[part], "part": part, "text": t[:3000],
                                "label": label, "parts": [{"label": label, "part": part, "text": t[:3000]}],
                                "title": title, "ask": "", "ikind": ikind, "issue_by": "rules",
                                "kind": _default_kind(part, t), "targets": targets, "claims": cl, "proposal": None,
                                "lines": closest_lines(P, t) if part not in ("summary", "strength") else [],
                                "state": "dismissed" if part in ("summary", "strength") else "open",
                                "action": None, "reply": "", "reply_ok": False, "task": None, "note": "", "decided": None})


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
            if p["review"] != r["id"] or META_RE.match(p.get("text") or ""):      # a rating or confidence line is not a point
                continue
            v = dict(p)
            v["targets"] = [x for x in p["targets"] if x["node_id"] in nodes]
            v["task_state"] = tstate.get(p.get("task"))
            v["done"] = p["state"] == "dismissed" or (p["state"] == "accepted" and (p.get("action") == "none" or v["task_state"] == "done"))
            steps = (p.get("plan") or {}).get("steps") or []
            states = [tstate.get(s.get("task")) for s in steps]
            if (p.get("plan") or {}).get("accepted") and "done" in states and all(x in ("done", "dropped") for x in states):      # S82: its to-dos are settled in Tasks
                v["done"] = True
            pts.append(v)
        c = {"points": len(pts), "open": sum(p["state"] == "open" for p in pts), "accepted": sum(p["state"] == "accepted" for p in pts),
             "proposed": sum(bool(p["proposal"]) and p["state"] == "open" for p in pts),
             "replies": sum(p["reply_ok"] for p in pts if p["state"] == "accepted"),
             "to_reply": sum(p["state"] == "accepted" and p.get("action") in ("clarify", "disagree", "experiment", "revise") for p in pts),
             "done": sum(p["done"] for p in pts)}
        reviews.append({"id": r["id"], "reviewer": r["reviewer"], "created": r["created"], "meta": r.get("meta") or {}, "points": pts, "counts": c,
                        "source": r.get("source") or "reviewer"})
    allp = [p for r in reviews for p in r["points"]]
    return {"schema": SCHEMA, "reviews": reviews,
            "counts": {"reviews": len(reviews), "points": len(allp), "open": sum(p["state"] == "open" for p in allp),
                       "proposed": sum(bool(p["proposal"]) and p["state"] == "open" for p in allp),
                       "accepted": sum(p["state"] == "accepted" for p in allp), "done": sum(p["done"] for p in allp),
                       "replies": sum(r["counts"]["replies"] for r in reviews), "to_reply": sum(r["counts"]["to_reply"] for r in reviews)},
            "kinds": KIND_WORD, "actions": ACTION_WORD, "parts": dict(PARTS), "ikinds": IKIND_WORD}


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


def sound_rules(P, notation, findings, claims_doc, numbers=None, defined=None):
    """Issues rules can find, in three groups. Each issue: {id, kind, text, where, source: 'rules'}."""
    out = {"notation": [], "contradiction": [], "flow": [], "unfinished": []}
    for i in (notation or {}).get("issues", []):
        if i["kind"] not in ("conflict", "synonym", "variant"):
            continue
        sym = next((s for s in notation["symbols"] if s["key"] == i["symbol"]), None)
        if sym is None or sym.get("ignored"):
            continue
        if i["kind"] == "conflict":
            ms = [m for m in i["meanings"] if not _weak_meaning(m["text"])]
            if len({_sq(m["text"]) for m in ms}) < 2:
                continue                          # what is left is one meaning, or words like "highest", "small"
            i = dict(i, meanings=ms)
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
    # flow by rules: a symbol used in the body before the paper says what it is. A mention in the abstract or the
    # introduction is not counted: introducing a symbol informally there and defining it later is normal.
    order = _order(P)
    front = _front_end(P)
    for s in (notation or {}).get("symbols", []):
        if s.get("ignored") or not s.get("meanings") or not s.get("first"):
            continue
        m0 = s["meanings"][0]
        a, b = order.get((s["first"]["path"], s["first"]["line"])), order.get((m0["loc"]["path"], m0["loc"]["line"]))
        if a is not None and b is not None and a >= front and b - a > 6 and not m0.get("in_appendix") and not _named_here(P, a, s["key"]):
            out["flow"].append({"id": "f:before:%s" % s["key"], "kind": "flow",
                                "text": "$%s$ is used before the paper says what it is (“%s”, %d lines later)." % (s["key"], m0["text"], b - a),
                                "where": [dict(s["first"], quote=s["key"]), dict(m0["loc"], quote=m0["text"])], "source": "rules"})
    out["flow"] += roadmap_gaps(P)
    # symbols the main text uses again and again without ever saying what they are: one issue for all of them
    never = [s for s in (notation or {}).get("symbols", []) if not s.get("meaning") and not s.get("ignored") and not s.get("appendix_only")
             and s.get("uses", 0) >= 2 and s["key"] not in INDEX_SYMBOLS and s.get("first") and s["key"] not in (defined or ())
             and not _named_here(P, order.get((s["first"]["path"], s["first"]["line"])), s["key"])]
    never.sort(key=lambda s: -s["uses"])
    for s in never[:10]:        # one issue per symbol, so "Not a problem" on one stays when the others change
        out["notation"].append({"id": "n:never:%s" % s["key"], "kind": "notation",
                                "text": "$%s$ is used %d times but the paper never says what it is." % (s["key"], s["uses"]),
                                "where": [dict(s["first"], quote=s["key"])], "source": "rules"})
    out["notation"] += undefined_macros(P, defined or {})
    out["contradiction"] += count_mismatches(P)
    out["unfinished"] = unfinished(P)
    return out


ITEMS = (("contradiction", "No two parts of the paper contradict each other", "Claims, results, counts, definitions and the appendix agree"),
         ("notation", "The equations' notation holds", "One symbol, one meaning; every symbol and macro defined"),
         ("flow", "The argument flows in order", "Nothing used before it is introduced; the roadmap matches the sections"),
         ("unfinished", "Nothing is left unfinished in the source", "No \\todo or TODO, no label defined twice, no glued typo"))
CLAUDE_KINDS = ("contradiction", "flow")


def soundness(store, rules):
    s = store["sound"]
    marks = s["marks"]
    items = []
    for key, label, sub in ITEMS:
        iss = list(rules.get(key, []))
        if key in CLAUDE_KINDS:
            iss += [dict(x, source="Claude") for x in s["issues"] if x["kind"] == key]
        for x in iss:
            mk = marks.get(x["id"]) or {}
            x["state"], x["mark_note"] = mk.get("state") or "open", mk.get("note") or ""
        n_open = sum(x["state"] == "open" for x in iss)
        read = key not in CLAUDE_KINDS or bool(s["read_at"])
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


# ------------------------------------------------------------------ S49-02: more rules, from the persona test on the alarm-analyzer paper
# (founder's own paper, read by hand: undefined macros, leftover \todo, a label defined twice, metric counts 29/26/20,
# symbols never defined, a section roadmap missing 4.3, glued typos). Each rule below is one kind found there.
INDEX_SYMBOLS = {"i", "j", "k", "l", "m", "n", "t", "s", "x", "y", "z", "T", "N", "d", "e", "f", "g", "h", "p", "q", "r", "u", "v", "a", "b", "c",
                 "0", "1", "\\infty", "\\ell"}
# math commands KaTeX does not know but papers use through common packages; not "undefined"
EXTRA_MATH = set("""bm boldsymbol mathds mathbbm bbm coloneqq eqqcolon textsc textnormal ensuremath nonumber notag intertext shortintertext
tag qedhere xspace SI si num unit qty ang cref Cref eqref ref label cite citep citet autoref nameref hl color textcolor mbox hbox vbox
hspace vspace quad qquad allowbreak displaystyle textstyle scriptstyle scriptscriptstyle mathlarger mathsmaller smash phantom vphantom
hphantom underbrace overbrace stackrel substack operatorname operatorname* argmax argmin E Pr Var Cov tr diag sign softmax sgn
vcentcolon mathclap mathllap mathrlap cramped prescript adjustlimits DeclarePairedDelimiter abs norm ceil floor set given middle
centering raggedright noindent footnote footnotemark footnotetext emph textbf textit texttt textrm textsf mathrm mathit mathbf mathsf
mathtt mathcal mathbb mathfrak mathscr up upshape itshape bfseries scshape small footnotesize scriptsize tiny large Large normalsize
ldots cdots dots dotsc dotsb dotsm dotsi dotso vdots ddots iff impliedby implies mid nmid parallel nparallel perp top bot""".split())
_KATEX = None


def _katex_names():
    global _KATEX
    if _KATEX is None:
        import os
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "vendor", "katex", "katex.min.js")
        try:
            with open(path, encoding="utf-8") as f:
                _KATEX = set(re.findall(r"\\\\([A-Za-z]+)", f.read()))
        except OSError:
            _KATEX = set()
    return _KATEX


def _body_range(P):
    lines = P.lines
    start = next((i for i, l in enumerate(lines) if "\\begin{document}" in l.code), -1) + 1
    end = next((i for i, l in enumerate(lines) if "\\end{document}" in l.code), len(lines))
    return start, end


def _units(P):
    u = getattr(P, "units", None) or []
    return list(u.values()) if isinstance(u, dict) else list(u)


def _front_end(P):
    """Index of the first line after the introduction (abstract and introduction are 'front matter' for flow rules)."""
    if P is None:
        return 0
    secs = sorted((u for u in _units(P) if u.get("kind") == "section" and u.get("level", 1) == 1), key=lambda u: u["begin"])
    for k, u in enumerate(secs):
        if re.search(r"intro", u.get("title") or "", re.I):
            return secs[k + 1]["begin"] if k + 1 < len(secs) else len(P.lines)
    return secs[0]["begin"] if secs else 0


def _ev(P, i, quote):
    ln = P.lines[i]
    return {"path": ln.path, "line": ln.no, "quote": _clean(quote, 120)}


def defined_macros(P, extra_texts=()):
    """Every command the paper defines: \\newcommand and friends in the paper and in its own .sty/.cls/.tex files, plus
    environments from \\newtheorem (their names are not commands, but keep them out of the way)."""
    from . import notation as nt
    names = set(nt.macros(P.lines)) if P is not None else set()
    rx = re.compile(r"\\(?:(?:re)?newcommand\*?|providecommand\*?|(?:g|e|x)?def|DeclareMathOperator\*?|DeclareRobustCommand\*?|NewDocumentCommand|newcommandx|let|"
                    r"DeclarePairedDelimiter(?:X|XPP)?|newacronym|SetMathAlphabet|DeclareMathSymbol|DeclareMathAlphabet)\s*\{?\s*\\([A-Za-z]+)")
    texts = [l.code for l in (P.lines if P is not None else [])] + list(extra_texts)
    for t in texts:
        for m in rx.finditer(t):
            names.add("\\" + m.group(1))
    return names


def undefined_macros(P, defined):
    """Commands used inside math that neither the paper nor KaTeX/common packages define: they print as an error or vanish."""
    if P is None:
        return []
    from . import notation as nt
    known = _katex_names() | EXTRA_MATH
    a, b = _body_range(P)
    body = P.lines[a:b]
    offs, pos = [], 0
    for l in body:
        offs.append(pos)
        pos += len(l.code) + 1
    text = "\n".join(l.code for l in body)
    seen = {}
    import bisect
    for m in nt.MATH_RE.finditer(text):
        inner = next((g for g in (m.group(1), m.group(2), m.group(3), m.group(4), m.group(6)) if g is not None), "")
        for c in re.finditer(r"\\([A-Za-z]+)", inner):
            name = c.group(1)
            if name in known or ("\\" + name) in defined:
                continue
            i = a + bisect.bisect_right(offs, m.start() + (m.group(0).find(inner) if inner else 0) + c.start()) - 1
            seen.setdefault(name, []).append(i)
    out = []
    for name, idx in sorted(seen.items(), key=lambda kv: kv[1][0]):
        out.append({"id": "n:macro:%s" % name, "kind": "notation",
                    "text": "\\%s is used in %d equation%s but defined nowhere in the paper's files; it will not print." % (name, len(idx), "" if len(idx) == 1 else "s"),
                    "where": [_ev(P, i, "\\" + name) for i in idx[:3]], "source": "rules"})
    return out[:20]


TODO_CMD = re.compile(r"\\(todo|TODO|fixme|FIXME|note|hl|missing|tbd|TBD|xxx|XXX)\b\s*(?:\[[^\]]*\])?\s*(\{[^}]{0,80}\})?")
TODO_WORD = re.compile(r"\b(TODO|FIXME|XXX|TBD|TK)\b")
GLUED = re.compile(r"(?<![\w.\\{$])(\d+(?:\.\d+)?)([a-z]{5,})\b")
UNITS_OK = {"ghz", "mhz", "khz", "bytes", "times", "stage", "steps", "layer", "layers", "fold", "folds", "shot", "shots", "class", "classes",
            "level", "gram", "grams", "point", "points", "nodes", "epochs", "bit", "bits", "dimensional", "hours", "minutes", "seconds"}


def unfinished(P):
    """What a reviewer must not see: \\todo and TODO left in, a label defined twice, a number glued to a word."""
    if P is None:
        return []
    out = []
    a, b = _body_range(P)
    for i in range(a, b):
        ln = P.lines[i]
        for m in TODO_CMD.finditer(ln.code):
            if m.group(1) in ("note", "hl") and not m.group(2):
                continue
            if m.group(1) in ("note", "hl"):
                continue                       # \note{..} and \hl{..} are often real formatting; only the todo family counts
            out.append({"id": "u:todo:%s:%d" % (ln.path, ln.no), "kind": "unfinished",
                        "text": "\\%s%s is still in the text." % (m.group(1), m.group(2) or ""), "where": [_ev(P, i, m.group(0))], "source": "rules"})
        if ln.comment and TODO_WORD.search(ln.comment):
            out.append({"id": "u:todo-comment:%s:%d" % (ln.path, ln.no), "kind": "unfinished",
                        "text": "A TODO is left in a comment: “%s”. Comments ship with an arXiv source upload." % _clean(ln.comment.lstrip("% "), 120),
                        "where": [{"path": ln.path, "line": ln.no, "quote": _clean(ln.comment, 80)}], "source": "rules"})
        prose = re.sub(r"\$[^$]*\$|\\[A-Za-z]+\*?(?:\[[^\]]*\])?(?:\{[^}]*\})?", " ", ln.code)
        for m in GLUED.finditer(prose):
            if m.group(2).lower() in UNITS_OK:
                continue
            out.append({"id": "u:glued:%s:%d:%s" % (ln.path, ln.no, m.group(0)), "kind": "unfinished",
                        "text": "“%s” looks like a number glued to a word (a typo?)." % m.group(0), "where": [_ev(P, i, m.group(0))], "source": "rules"})
    for w in getattr(P, "warnings", []) or []:
        if w.get("code") == "duplicate_label":
            ev = w.get("evidence") or {}
            lab = (w.get("message") or "").replace("label ", "").replace(" defined twice", "")
            first = (P.labels.get(lab) or (None, None))[1] if hasattr(P, "labels") else None
            where = ([_ev(P, first, "\\label{%s}" % lab)] if first is not None else []) + ([{"path": ev["path"], "line": ev.get("line"), "quote": "\\label{%s}" % lab}] if ev.get("path") else [])
            out.append({"id": "u:label:%s" % lab, "kind": "unfinished", "text": "\\label{%s} is defined twice; every \\ref to it points at the first one." % lab,
                        "where": where, "source": "rules"})
    return out[:40]


COUNT_NOUNS = {"metric": "metrics", "metrics": "metrics", "dataset": "datasets", "datasets": "datasets", "corpus": "corpora", "corpora": "corpora",
               "detector": "detectors", "detectors": "detectors", "baseline": "baselines", "baselines": "baselines", "method": "methods",
               "methods": "methods", "model": "models", "models": "models", "benchmark": "benchmarks", "benchmarks": "benchmarks",
               "family": "families", "families": "families", "task": "tasks", "tasks": "tasks", "series": "series", "seed": "seeds", "seeds": "seeds",
               "participant": "participants", "participants": "participants", "paper": "papers", "papers": "papers", "domain": "domains", "domains": "domains"}
NUM_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                         "seventeen eighteen nineteen twenty".split())}
COUNT_RE = re.compile(r"\b(\d{1,4}|" + "|".join(NUM_WORDS) + r")\s+(?:(?:[A-Za-z\-]+)\s+){0,2}?(" + "|".join(COUNT_NOUNS) + r")\b", re.I)


SUBSET_RE = re.compile(r"(?:\b(?:subset|only|top|first|last|remaining|selected|among|excluding|except|including|of these|of them|of which|out of)\b[^.;]{0,25}$)|(?:\bof\s*$)")
SUBSET_AFTER = re.compile(r"^\s*(?:of|out of|from|in the subset|selected)\b")
WEAK_MEANING = set("highest lowest best worst small large big high low higher lower larger smaller positive negative same different "
                   "first last final main other new old good bad strong weak full total overall".split())


CONNECTIVES = set("rather than because their which that whose since although though while whereas so thus hence therefore not".split())


def _weak_meaning(t):
    """A 'meaning' that is no name for a thing: a lone adjective ("highest") or a clause cut mid-sentence ("negative rather than because their")."""
    w = _sq(t).split()
    return (not w or (len(w) == 1 and (w[0] in WEAK_MEANING or w[0].endswith("est"))) or all(x in WEAK_MEANING for x in w)
            or any(x in CONNECTIVES for x in w))


DEF_CUE = re.compile(r"\b(?:denote[sd]?|called|define[sd]?|we write|refer(?:red)? to as|is the|are the|is a|is an|stands for|represents?|"
                     r"the set of|the number of|let)\b|:=|\\coloneqq|\\triangleq|\\equiv", re.I)
NOT_NAMING = set("use uses using compute computes apply applies set get obtain where and or of with to by for from in on as is are be then "
                 "than so if at that this when while between over under into via per".split())


def _named_here(P, i, key):
    """Does the sentence where a symbol first appears also say what it is? "the prediction set $\\Pset = ...$",
    "$\\B = ...$ is the set of alarm times", "F1 alarm $\\FA$": a name right before it, a definition cue, or the symbol
    on the left of '=' in its own math."""
    if P is None or i is None or i >= len(P.lines):
        return False
    code = P.lines[i].code + " " + (P.lines[i + 1].code if i + 1 < len(P.lines) else "")
    mk = re.search(re.escape(key) + r"(?![A-Za-z])", code)
    k = mk.start() if mk else -1
    if k < 0:
        return bool(DEF_CUE.search(code))
    if DEF_CUE.search(code[max(0, k - 60):k + len(key) + 80]):
        return True
    if re.match(r"\s*(?:_\{[^}]*\}|_\w)?\s*(?:=|:=|\\coloneqq|\\triangleq|\\equiv)", code[k + len(key):]):
        return True
    if "$" not in code and "\\(" not in code:
        return False                              # a line of a display equation: no prose around the symbol
    before = code[:k]
    opened = max(before.rfind("$"), before.rfind("\\("))
    if opened >= 0 and before.count("$") % 2 == 1 or before.rfind("\\(") > before.rfind("\\)"):
        if before[opened:].strip("$\\( "):
            return False                          # inside a formula after other terms: "a + F", no name
        before = before[:opened]
    before = re.sub(r"\\[A-Za-z]+\*?|[_^]\{[^}]*\}|[_^]\w", " ", before)
    words = [w.lower() for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]*", before[-40:])][-2:]
    return len(words) == 2 and not any(w in NOT_NAMING or w in STOPW_EN for w in words)      # "F1 alarm $\\FA$", not "We threshold $\\iota$"


STOPW_EN = set("the a an of in for to by with that which where and or at on from as when if then is are be we our this these those its "
               "each every any all some such given".split())


def count_mismatches(P):
    """The same thing counted differently ("29 metrics" in the abstract, "20 metrics" in a section): one issue per noun."""
    if P is None:
        return []
    a, b = _body_range(P)
    by = {}
    for i in range(a, b):
        code = re.sub(r"\\(?:cite[a-z]*|ref|cref|Cref|eqref|label)\*?\{[^}]*\}", " ", P.lines[i].code)
        code = re.sub(r"\\[A-Za-z]+\*?", " ", code).replace("~", " ").replace("{", " ").replace("}", " ")
        for m in COUNT_RE.finditer(code):
            raw = m.group(1).lower()
            n = NUM_WORDS.get(raw, None) if not raw.isdigit() else int(raw)
            if n is None or n < 4:
                continue
            noun = COUNT_NOUNS[m.group(2).lower()]
            before = code[max(0, m.start() - 40):m.start()].lower()
            if SUBSET_RE.search(before) or SUBSET_AFTER.match(code[m.end():m.end() + 30].lower()):
                continue                          # "9 of the 29 metrics", "a subset of 20 metrics": a part, not a recount
            by.setdefault(noun, {}).setdefault(n, []).append(i)
    out = []
    for noun, vals in by.items():
        top = max(vals)
        # a smaller number on a line that also states the full count is that count's part ("20 of the 29 metrics")
        vals = {v: [i for i in ix if v == top or not re.search(r"\b%d\b" % top, P.lines[i].code)] for v, ix in vals.items()}
        vals = {v: ix for v, ix in vals.items() if ix}
        if len(vals) < 2:
            continue
        ks = sorted(vals, key=lambda v: -len(vals[v]))
        out.append({"id": "k:count:%s:%s" % (noun, "/".join(str(v) for v in sorted(vals))), "kind": "contradiction",
                    "text": "The paper counts %s differently: %s. Say which is right, or why they differ (a subset, a filter)." % (
                        noun, ", ".join("%d (%d place%s)" % (v, len(vals[v]), "" if len(vals[v]) == 1 else "s") for v in ks)),
                    "where": [_ev(P, vals[v][0], "%d %s" % (v, noun)) for v in ks[:4]], "source": "rules"})
    return out


def roadmap_gaps(P):
    """A section whose opening paragraph walks through its subsections ("Section 4.1 ..., Section 4.2 ...") but leaves one out."""
    if P is None or not hasattr(P, "labels"):
        return []
    units = _units(P)
    by_key = {u["key"]: u for u in units}
    secs = sorted((u for u in units if u.get("kind") == "section"), key=lambda u: u["begin"])
    out = []
    for k, s in enumerate(secs):
        if s.get("level", 1) != 1:
            continue
        nxt = next((t["begin"] for t in secs[k + 1:] if t.get("level", 1) == 1), len(P.lines))
        subs = [t for t in secs if s["begin"] < t["begin"] < nxt and t.get("level", 1) == 2]
        if len(subs) < 3:
            continue
        intro = range(s["begin"], subs[0]["begin"])
        named = set()
        for i in intro:
            for m in re.finditer(r"\\(?:ref|cref|Cref|autoref)\{([^}]+)\}", P.lines[i].code):
                for lab in m.group(1).split(","):
                    hit = P.labels.get(lab.strip())
                    if hit and hit[0] is not None and hit[0] in by_key:
                        named.add(hit[0])
            for m in re.finditer(r"(?:Section|Sec\.|§)\s*~?\s*(\d+\.\d+)", P.lines[i].code):
                named |= {t["key"] for t in subs if t.get("number") == m.group(1)}
        hit_subs = [t for t in subs if t["key"] in named]
        if len(hit_subs) < 2:
            continue
        missing = [t for t in subs if t["key"] not in named]
        if missing:
            i0 = next(i for i in intro if re.search(r"\\(?:ref|cref|Cref|autoref)\{|Section|Sec\.|§", P.lines[i].code))
            out.append({"id": "f:roadmap:%s" % s["key"], "kind": "flow",
                        "text": "The opening of %s %s lists its subsections but leaves out %s." % (
                            s.get("number") or "", s.get("title") or "this section", ", ".join("%s %s" % (t.get("number") or "", t.get("title") or "") for t in missing)),
                        "where": [_ev(P, i0, P.lines[i0].code[:60])] + [_ev(P, t["begin"], P.lines[t["begin"]].code[:60]) for t in missing[:2]], "source": "rules"})
    return out


# ------------------------------------------------------------------ the paper's lines closest to a reviewer point
_WORD = re.compile(r"[a-z][a-z\-]{3,}")
_STOP = set("this that with from have been were their there these those which what when where while also into than then they them "
            "such only more most other some your paper authors author would could should please section table figure equation results "
            "result method approach work does about over under very much many make made using used uses based show shows shown".split())


def closest_lines(P, text, k=2):
    if P is None:
        return []
    want = {w for w in _WORD.findall(text.lower()) if w not in _STOP}
    if len(want) < 3:
        return []
    a, b = _body_range(P)
    scored = []
    for i in range(a, b):
        code = P.lines[i].code
        if len(code.strip()) < 30:
            continue
        have = {w for w in _WORD.findall(re.sub(r"\\[A-Za-z]+", " ", code.lower())) if w not in _STOP}
        hit = want & have
        if len(hit) >= 3:
            scored.append((len(hit) / (len(want) * max(len(have), 1)) ** 0.5, i, hit))
    scored.sort(key=lambda x: -x[0])
    out = []
    for sc, i, hit in scored[:k]:
        prose = " ".join(re.sub(r"\\[A-Za-z]+\*?(\{[^}]*\})?|[{}$]", " ", P.lines[i].code).split())
        out.append({"path": P.lines[i].path, "line": P.lines[i].no, "quote": _clean(prose, 160), "words": sorted(hit)[:6]})
    return out
