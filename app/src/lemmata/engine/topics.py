"""S74: the topic board on the Feedback page. Reviewers share topics and ask different things about them. A topic holds the asks of
several reviewers; each topic passes five checks before its answers are posted:
  1 understood   every ask is restated in plain words and the researcher confirmed it
  2 position     the researcher wrote their own position, in a sentence
  3 answers      every ask points at the sentence of the reply that answers it
  4 proven       every factual sentence of the replies says what it rests on (a number found somewhere is shown, you confirm it); every run needed has a verdict
  5 consistent   the replies agree with each other, and what they say is already done is done
and every weakness and question of every reviewer is in a topic (coverage).

Founder, 2026-12-25: "there were many questions ... some seemed to be redundant, but at a different tone"; "first I had to
understand what the question was asking. Then, I had to write down my personal opinion ... check whether it correctly answers ...
whether the answers were verified by the code and additional experiments".

ADR-016: Claude may propose topics, plain restatements and places where two replies disagree (quotes checked). It never sees or
writes a position, a reply or a note. A status is computed, never set by hand.
"""
import hashlib
import re

from . import runs as runsmod
from . import texout
from .errors import BadRequest, NotFound

SIGNIFICANCE = ("high", "medium", "low")
STANCES = {"agree": "I agree", "partly": "I partly agree", "disagree": "I disagree"}
VERDICTS = {"holds": "The conclusion holds", "exception": "It holds, with an exception", "changes": "The conclusion changes"}
PROOF = {"paper": "In the paper", "code": "In the code", "result": "In a result file", "run": "Needs a run", "opinion": "Opinion or argument"}
CHECKS = (("understood", "Understood"), ("position", "My position"), ("answers", "Answers the ask"), ("proven", "Proven"), ("consistent", "Consistent"))
MAX_TOPICS, MAX_ASKS, MAX_RUNS = 60, 40, 20
AT_SHOWN = 6                                             # places shown for the numbers of one sentence
MAX_LOGGED, LOG_SHOWN, LOG_SEARCHED = 20, 60, 400       # logged runs tied to one entry; offered on the page; searched for a number


def _clean(s, n):
    return " ".join(str(s or "").split())[:n]


def _key(*xs):
    return hashlib.sha1("\x1f".join(re.sub(r"\s+", " ", str(x)).strip() for x in xs).encode("utf-8")).hexdigest()[:12]


# ------------------------------------------------------------------ sentences
_ABBR = re.compile(r"\b(?:Secs?|Figs?|Tabs?|Eqs?|Apps?|Defs?|Props?|Thms?|Refs?|Nos?|vs|cf|al|resp|approx|e\.g|i\.e|etc)\.$", re.I)


def split_sentences(text, ends=".!?"):
    """Sentences of one paragraph. "Sec. 5.4", "Fig. 3", "et al. [2]" and "e.g. this" do not end a sentence."""
    out, cur = [], ""
    for piece in re.split(r"(?<=[%s])(\s+)" % ends, text or ""):
        cur += piece
        if not piece.strip() or not re.search(r"[%s]$" % ends, cur) or _ABBR.search(cur):
            continue
        out.append(cur.strip())
        cur = ""
    if cur.strip():
        out.append(cur.strip())
    return out


_ROW = re.compile(r"^\s*\|.*\|\s*$")


def units(text):
    """The answer as units that can be proven one by one: sentences, and each Markdown table as one. -> [{kind, text, rows?}]"""
    out, para, table = [], [], []

    def flush():
        if para:
            out.extend({"kind": "sentence", "text": s} for s in split_sentences(" ".join(para)))
            para.clear()
        if table:
            rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in table]
            rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c) for c in r if c)]
            out.append({"kind": "table", "text": "\n".join(table), "rows": rows})
            table.clear()
    for ln in (text or "").split("\n"):
        if _ROW.match(ln):
            if para:
                flush()
            table.append(ln)
            continue
        if table or not ln.strip() or re.match(r"^\s*(?:[-*]|\d+\.)\s", ln):
            flush()
        if ln.strip() and not ln.lstrip().startswith((">", "#")):
            para.append(re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", ln).strip())
    flush()
    return out


CITE = re.compile(r"\[@([^\]\n]{1,160})\]")
_THANKS = re.compile(r"\b(?:thank|grateful|appreciate|we hope (?:our|that|this|these)|kindly)\b", re.I)
_AGREE = re.compile(r"^(?:yes|no)?[,.]?\s*(?:we (?:fully |partly |respectfully )?(?:agree|disagree|acknowledge)|the reviewer is right)\b", re.I)
WILL = re.compile(r"\b(?:we will|we'll|will (?:add|run|re-?run|report|include|clarify|explain|revise|rewrite|fix|move|show|test|sweep|compare|discuss|state|cite)|we plan to|we are (?:adding|running))\b", re.I)
DONE = re.compile(r"\b(?:we (?:have|'ve) (?:now |also |already )?(?:added|revised|replaced|restated|corrected|fixed|rewritten|clarified|updated|addressed|included|moved|proofread)|we (?:also |therefore |thus )?now (?:state|say|specify|report|include|define)|we (?:state|report|describe) [^.]{0,80}\bin (?:the (?:paper|appendix|caption)|Sec)"
                  r"|(?:have|has) (?:all |now |already )?been (?:added|revised|replaced|corrected|fixed|addressed|updated))\b", re.I)
_WHERE = re.compile(r"\b(?:Sec(?:tion|\.)?|Fig(?:ure|\.)?|Tab(?:le|\.)?|Eq(?:uation|\.)?|App(?:endix|\.)?|Def(?:inition|\.)?|Prop(?:osition|\.)?|Theorem|line)s?\s*~?\(?(?:\d+(?:\.\d+)*[a-z]?|[A-Z](?:\.\d+)*)\b|\bthe appendix\b|\bthe caption\b", re.I)


def is_courtesy(s):
    return bool(_THANKS.search(s)) and not re.search(r"\d", CITE.sub("", s))


# what makes a sentence a fact somebody can check: a measured number, something that was run or found, or what the paper or code says
_LABELS = re.compile(r"\[\d+(?:\s*,\s*\d+)*\]|\(?\b[A-Z]{1,2}\d+\)?|\b(?:Sec(?:tion|\.)?|Fig(?:ure|\.)?|Tab(?:le|\.)?|Eq(?:uation|\.)?|App(?:endix|\.)?|Def(?:inition|\.)?|Prop(?:osition|\.)?|Theorem|line)s?\s*\(?\d[\d.]*")
_FACT = re.compile(r"\b(?:we (?:also |therefore |then )?(?:ran|re-?ran|swept|recomputed|repeated|computed|measured|tested|excluded|trained|found|observed|use|used|set|normali[sz]e)|(?:our|the) (?:[\w-]+ ){0,2}(?:results?|experiments?|code|appendix|conclusions?|findings?)"
                   r"|(?:is|are|was|were|remains?|stays?) (?:not |never |partly |fully )?(?:un)?(?:changed|excluded|scaled|normali[sz]ed|computed|proved|included|preserved|inflated)|in (?:the|our) (?:paper|code|appendix)|uses? the same|(?:no|every|all|none of the) (?:[\w-]+ ){0,3}(?:metrics?|datasets?|models?|detectors?|baselines?|seeds?))\b", re.I)


def is_fact(s):
    bare = _LABELS.sub(" ", CITE.sub("", s))
    return bool(re.search(r"\d", bare) or _FACT.search(bare))


def _numbers(s):
    s = re.sub(r"\$[^$\n]+\$|\b9[059]\s*\\?%\s+(?:bootstrap|confidence|CI\b|interval)", " ", CITE.sub("", s))
    return list(dict.fromkeys(m.group(1) or m.group(2) for m in re.finditer(r"(?<![\w.$\\])[−-]?(\d+\.\d+)(?![\w.]*\d)|(?<![\w.])(\d+(?:\.\d+)?)\s*%", s)))


# ------------------------------------------------------------------ the store
def topics(store):
    return store.setdefault("topics", [])


def _reviews(store):
    return [r for r in store["reviews"] if (r.get("source") or "reviewer") == "reviewer"]


def parts_of(store):
    """Every weakness, question, limitation or other comment of every reviewer, in order: (review, label) -> {.., point}. A point
    set aside with "Nothing to do" stays: coverage counts it, the checks pass it."""
    out = {}
    for r in _reviews(store):
        for p in store["points"]:
            if p["review"] != r["id"] or p["part"] in ("summary", "strength"):
                continue
            for x in p.get("parts") or [{"label": p.get("label"), "part": p["part"], "text": p["text"]}]:
                if re.match(r"^\s*(?:rating|confidence)\b", x.get("text") or "", re.I):
                    continue
                out[(r["id"], x["label"])] = {"review": r["id"], "reviewer": r["reviewer"], "label": x["label"], "text": x["text"], "point": p}
    return out


def _topic(store, tid):
    t = next((x for x in topics(store) if x["id"] == tid), None)
    if t is None:
        raise NotFound("unknown topic %r" % tid)
    return t


def _ask(t, aid):
    a = next((x for x in t["asks"] if x["id"] == aid), None)
    if a is None:
        raise NotFound("unknown ask %r" % aid)
    return a


def _next(store, kind):
    n = store["topic_seq"] = int(store.get("topic_seq") or 0) + 1
    return "%s%d" % (kind, n)


def _new_topic(store, title, significance="medium", by="you"):
    if len(topics(store)) >= MAX_TOPICS:
        raise BadRequest("at most %d topics" % MAX_TOPICS)
    title = _clean(title, 140)
    if not title:
        raise BadRequest("a topic needs a title")
    t = {"id": _next(store, "t"), "title": title, "significance": significance if significance in SIGNIFICANCE else "medium", "stance": None,
         "position": "", "position_at": None, "asks": [], "runs": [], "by": by}
    topics(store).append(t)
    return t


def _new_ask(store, t, review, label, ask="", settles="", by="you"):
    if len(t["asks"]) >= MAX_ASKS:
        raise BadRequest("at most %d asks in a topic" % MAX_ASKS)
    a = {"id": _next(store, "a"), "review": review, "part": label, "ask": _clean(ask, 500), "settles": _clean(settles, 300), "ok": False, "sentence": "", "by": by}
    t["asks"].append(a)
    return a


def worked(t):
    """Has the researcher put work in this topic? Claude's proposal never replaces such a topic."""
    return bool(t.get("position") or t.get("stance") or t.get("runs") or t.get("by") == "you" or any(a.get("ok") or a.get("sentence") or a.get("by") == "you" for a in t["asks"]))


def prune(store):
    """Asks whose comment is gone (a review was removed) go; a topic left empty goes unless the researcher worked on it."""
    have = parts_of(store)
    for t in list(topics(store)):
        n = len(t["asks"])
        t["asks"] = [a for a in t["asks"] if (a["review"], a["part"]) in have]
        if n and not t["asks"] and not t.get("position") and not t.get("runs"):
            topics(store).remove(t)


def _txt(body, k, n, required=False):
    v = body.get(k)
    if v is None and not required:
        return None
    if not isinstance(v, str) or len(v) > n or (required and not v.strip()):
        raise BadRequest("%s must be text of at most %d characters" % (k, n))
    return v.strip()


def _one_of(body, k, allowed):
    v = body.get(k)
    if v not in allowed:
        raise BadRequest("%s must be one of %s" % (k, ", ".join(str(x) for x in allowed)))
    return v


def change(store, body, at, log=()):
    """One change to the board. body["op"] says which. log: the project's logged runs (engine/runs.py view rows), newest first."""
    if not isinstance(body, dict):
        raise BadRequest("the change must be an object")
    op, have = body.get("op"), parts_of(store)
    if op == "start":            # one topic per issue that is in no topic yet; the researcher merges them
        placed = {(a["review"], a["part"]) for t in topics(store) for a in t["asks"]}
        by_point = {}
        for k, x in have.items():
            if k not in placed:
                by_point.setdefault(x["point"]["id"], []).append(x)
        if not by_point:
            raise BadRequest("every comment is in a topic already")
        for xs in by_point.values():
            p = xs[0]["point"]
            t = _new_topic(store, p.get("title") or xs[0]["text"][:120], by="rules")
            for x in xs:
                _new_ask(store, t, x["review"], x["label"], (p.get("ask") or "") if len(xs) == 1 else "", by="rules")
    elif op == "new":
        _new_topic(store, _txt(body, "title", 300, True))
    elif op == "topic":
        t = _topic(store, body.get("id"))
        if "title" in body:
            t["title"] = _clean(_txt(body, "title", 300, True), 140)
        if "significance" in body:
            t["significance"] = _one_of(body, "significance", SIGNIFICANCE)
        if "stance" in body:
            t["stance"] = _one_of(body, "stance", (None,) + tuple(STANCES))
        if "position" in body:
            t["position"], t["position_at"] = _txt(body, "position", 1000) or "", at
    elif op == "merge":
        t, into = _topic(store, body.get("id")), _topic(store, body.get("into"))
        if t is into:
            raise BadRequest("a topic cannot be merged into itself")
        if len(into["asks"]) + len(t["asks"]) > MAX_ASKS or len(into["runs"]) + len(t["runs"]) > MAX_RUNS:
            raise BadRequest("the merged topic would be too large")
        into["asks"] += t["asks"]
        into["runs"] += t["runs"]
        if t.get("position"):        # nothing the researcher wrote is lost
            into["position"] = (into["position"] + "\n" + t["position"]).strip() if into.get("position") else t["position"]
        into["stance"] = into.get("stance") or t.get("stance")
        if SIGNIFICANCE.index(t["significance"]) < SIGNIFICANCE.index(into["significance"]):
            into["significance"] = t["significance"]
        topics(store).remove(t)
    elif op == "remove":
        topics(store).remove(_topic(store, body.get("id")))
    elif op == "add_ask":        # a comment may ask two things: it can be in more than one topic
        t, k = _topic(store, body.get("id")), (body.get("review"), body.get("part"))
        if k not in have:
            raise NotFound("unknown comment %s %s" % k)
        _new_ask(store, t, k[0], k[1], _txt(body, "ask", 500) or "")
    elif op == "ask":
        t = _topic(store, body.get("id"))
        a = _ask(t, body.get("ask_id"))
        for k, n in (("ask", 500), ("settles", 300)):
            if k in body:
                v = _clean(_txt(body, k, n), n)
                if v != a[k]:
                    a[k], a["ok"], a["by"] = v, False, "you"
        if "ok" in body:
            if not isinstance(body["ok"], bool):
                raise BadRequest("ok must be true or false")
            if body["ok"] and not a["ask"]:
                raise BadRequest("say in plain words what they ask before you confirm it")
            a["ok"] = body["ok"]
        if "sentence" in body:
            v = _txt(body, "sentence", 3000) or ""
            pt = (have.get((a["review"], a["part"])) or {}).get("point")
            if v and not any(_key(v) == _key(u["text"]) for u in units(_answer(pt))):
                raise BadRequest("that sentence is not in your saved reply")
            a["sentence"] = v
        if body.get("to"):
            dst = _topic(store, body["to"])
            if dst is not t:
                if len(dst["asks"]) >= MAX_ASKS:
                    raise BadRequest("at most %d asks in a topic" % MAX_ASKS)
                t["asks"].remove(a)
                dst["asks"].append(a)
        if body.get("remove") is True:
            t["asks"].remove(a)
        if not t["asks"] and not t.get("position") and not t.get("runs"):
            topics(store).remove(t)
    elif op == "run":
        t = _topic(store, body.get("id"))
        if body.get("run_id"):
            r = next((x for x in t["runs"] if x["id"] == body["run_id"]), None)
            if r is None:
                raise NotFound("unknown run %r" % body["run_id"])
            if body.get("remove") is True:
                t["runs"].remove(r)
                return
        else:
            if len(t["runs"]) >= MAX_RUNS:
                raise BadRequest("at most %d runs in a topic" % MAX_RUNS)
            r = {"logged": [], "claim": _clean(_txt(body, "claim", 300, True), 300), "change_mind": "", "result": "", "verdict": None, "exception": "", "at": at}
        new = dict(r, logged=list(r.get("logged") or []))
        if body.get("link") is not None:         # S75: tie a run from the log; its result file fills in, its numbers are read live
            row = next((x for x in log if x["run_id"] == body["link"]), None)
            if row is None:
                raise NotFound("that run is not in the log")
            if row["run_id"] not in new["logged"]:
                if len(new["logged"]) >= MAX_LOGGED:
                    raise BadRequest("at most %d logged runs for one claim" % MAX_LOGGED)
                new["logged"].append(row["run_id"])
            new["result"] = new["result"] or _clean(_result_of(row), 300)
        if body.get("unlink") is not None:
            new["logged"] = [x for x in new["logged"] if x != body["unlink"]]
        for k, n in (("claim", 300), ("change_mind", 300), ("result", 300), ("exception", 400)):
            if k in body:
                new[k] = _clean(_txt(body, k, n, k == "claim"), n)
        if "verdict" in body:
            new["verdict"] = _one_of(body, "verdict", (None,) + tuple(VERDICTS))
        if new["verdict"] and not new["result"]:
            raise BadRequest("name the result (a file, a table, a run) before the verdict")
        if new["verdict"] == "exception" and not new["exception"]:
            raise BadRequest("say what the exception is")
        r.update(new)
        if "id" not in r:
            r["id"] = _next(store, "x")
            t["runs"].append(r)
    elif op == "proof":          # what a sentence of a reply rests on
        p = next((x for x in store["points"] if x["id"] == body.get("point")), None)
        if p is None:
            raise NotFound("unknown point %r" % body.get("point"))
        label = _one_of(body, "label", (None,) + tuple(PROOF))
        keys = {_key(u["text"]) for u in units(_answer(p))}
        if isinstance(body.get("keys"), list) and label:        # the sentences left in one reply, all from the same place
            if not set(map(str, body["keys"])) <= keys:
                raise NotFound("your saved reply changed; look at the sentences again")
            p["proof"] = dict({k: v for k, v in (p.get("proof") or {}).items() if k in keys}, **{str(k): label for k in body["keys"]})
            return
        if body.get("key") not in keys:
            raise NotFound("that sentence is not in your saved reply any more")
        d = {k: v for k, v in (p.get("proof") or {}).items() if k in keys}
        d.pop(body["key"], None)
        if label:
            d[body["key"]] = label
        p["proof"] = d
    elif op == "seen":           # a difference the researcher looked at and is fine with, or a "done" claim they checked
        k = _txt(body, "key", 80, True)
        seen = store.setdefault("topic_seen", {})
        if body.get("undo") is True:
            seen.pop(k, None)
        else:
            seen[k] = {"at": at, "note": _clean(_txt(body, "note", 300), 300)}
    elif op == "use_proposal":
        _use_proposal(store, at)
    elif op == "drop_proposal":
        store.pop("topic_proposal", None)
    else:
        raise BadRequest("unknown change %r" % op)


# ------------------------------------------------------------------ the five checks
def _answer(p):
    if not p:
        return ""
    return ((p.get("answer") or {}).get("text") or "").strip() or ((p.get("reply") or "").strip() if p.get("reply_ok") else "")


def _result_of(row):
    """What a logged run gives as its result: a result file the hub tracks, any file it wrote, else the run itself."""
    fs = [x["path"] for x in row.get("tracked") or []] or [a["path"] for a in row.get("artifacts") or []]
    return fs[0] if fs else "run " + row["run_id"]


def _brief_run(r):
    return {"id": r["run_id"], "command": _clean(r.get("command") or "", 200) or "Results watcher: " + _result_of(r), "time": r.get("time") or "", "host": r.get("host"), "state": r.get("state"),
            "sha": (r.get("git_sha") or "")[:7], "metrics": dict(list((r.get("metrics") or {}).items())[:12]), "files": [a["path"] for a in r.get("artifacts") or []][:4]}


def linked_numbers(rows):
    """Numbers of the linked runs that finished: [(value, where it is from)], with the mean of a metric over several runs."""
    ok = [r for r in rows if r.get("state") != "failed"]
    out, by = [], {}
    for r in ok:
        for k, v in (r.get("metrics") or {}).items():
            out.append((v, "%s of a linked run" % k))
            by.setdefault(k, []).append(v)
    out += [(sum(vs) / len(vs), "mean %s of %d linked runs" % (k, len(vs))) for k, vs in by.items() if len(vs) > 1]
    return out


class LogIndex:
    """Which logged runs hold a printed number, compared at its printed precision (a percentage may be a share)."""

    def __init__(self, log):
        self.rows = [r for r in log if r.get("metrics") and r.get("state") != "failed"][:LOG_SEARCHED]
        self.at = {}

    def runs(self, lit):
        dec = len(lit.split(".", 1)[1]) if "." in lit else 0
        if dec not in self.at:
            d = self.at[dec] = {}
            for i, r in enumerate(self.rows):
                for v in r["metrics"].values():
                    for x in (v, v * 100):
                        d.setdefault("%.*f" % (dec, abs(x)), set()).add(i)
        return self.at[dec].get(lit, set())

    def holding(self, nums):
        """(the newest run that holds the most of these numbers, how many), or None. A table often comes from several runs, so one run
        need not hold them all. One short number is in many runs by chance, so it is not enough."""
        hits = {}
        for n in dict.fromkeys(nums):
            for i in self.runs(n):
                hits.setdefault(i, []).append(n)
        good = [i for i, ns in hits.items() if len(ns) > 1 or len(ns[0].partition(".")[2]) >= 3]
        best = min(good, key=lambda i: (-len(hits[i]), i), default=None)
        return None if best is None else (self.rows[best], len(hits[best]))


def proof_rows(p, pool, linked=(), index=None):
    """Every unit of a reply that states a fact, with what it rests on. Thanks, plain agreement, questions and promises are left
    out (promises have their own list). A cited [@evidence] proves its sentence; numbers found in the project's results or paper
    are shown with the place, and the researcher says whether it is the same number; a sentence whose numbers are all in a table of the same reply rests on that table; a sentence that
    states nothing checkable is an argument. The rest needs the researcher to say."""
    labels, tables = p.get("proof") or {}, set()
    cites = {c["name"]: c for c in (p.get("answer") or {}).get("cites") or []}
    out, us = [], units(_answer(p))
    for u in us:
        if u["kind"] == "table":
            tables |= {n.lstrip("+-−") for r in u["rows"] for c in r for n in re.findall(r"\d+(?:[.,]\d+)*", c)}
    for u in us:
        t, k = u["text"], _key(u["text"])
        nums = _numbers(t)
        if u["kind"] == "sentence":
            bare = CITE.sub("", t).strip()
            if len(re.sub(r"[*_`]", "", bare)) < 25 or is_courtesy(t) or bare.endswith("?") or re.fullmatch(r"\*\*.+\*\*:?", bare) or (_AGREE.match(bare) and not nums) or WILL.search(bare):
                continue
        row = {"key": k, "kind": u["kind"], "text": _clean(t, 400) if u["kind"] == "sentence" else "Table: " + " | ".join(u["rows"][0] if u["rows"] else [])[:200], "point": p["id"], "label": None, "auto": False, "why": ""}
        missing = [n for n in nums if not texout.held(n, pool)]
        from_run = [(n, src) for n in missing for src in [next((s for v, s in linked if texout.held(n, (abs(v),))), None)] if src]
        missing = [n for n in missing if n not in dict(from_run)]
        if missing:
            from_run = []            # the sentence is proven only when every number is found
        row["missing"] = missing[:6]
        got = [cites[m.group(1).strip()] for m in CITE.finditer(t) if m.group(1).strip() in cites]
        if k in labels:
            row["label"] = labels[k]
        elif got:
            src = got[0].get("src")
            row.update(label=src if src in PROOF else "paper", auto=True, why="cites " + ", ".join(c["name"] for c in got[:3]))
        elif nums and any(len(n.partition(".")[2]) >= 2 for n in nums) and from_run:
            row.update(label="result", auto=True, why="from your log: " + ", ".join("%s is the %s" % x for x in from_run[:3]))
        elif u["kind"] == "sentence" and nums and all(n in tables for n in nums):
            row.update(label="result", auto=True, why="its numbers are in the table of this reply")
            row["missing"] = missing = []
        elif nums and not missing and any(len(n.split(".")[-1]) >= 2 for n in nums if "." in n):
            at = pool.where(nums, t) if hasattr(pool, "where") else []
            row.update(at=at[:AT_SHOWN], at_more=max(0, len(at) - AT_SHOWN), suggest="paper" if at and all((x["place"] or {}).get("src") == "paper" for x in at) else "result",
                       why="the same digits are in your project; is this where %s from?" % ("the number comes" if len(nums) == 1 else "the numbers come"))
        elif u["kind"] == "sentence" and not is_fact(t):
            row.update(label="opinion", auto=True, why="names no number, result or setting; change this if it states one")
        hit = index.holding(missing) if index and missing else None
        if hit:
            row["found"] = {"id": hit[0]["run_id"], "command": _brief_run(hit[0])["command"], "n": hit[1], "of": len(set(missing))}
        if missing:
            row["why"] = (row["why"] + "; " if row["why"] else "") + "%s not in your results or the paper" % ", ".join(missing[:4])
        out.append(row)
    return out


def _slow_start(text):
    """True when the reply opens without a verdict: its first two sentences are thanks or a promise to explain."""
    ss = [u for u in units(text)][:2]
    return bool(ss) and all(u["kind"] == "sentence" and (is_courtesy(u["text"]) or re.search(r"\b(?:we (?:first )?clarify|below|as follows|we (?:address|respond))\b", u["text"], re.I)) for u in ss)


def _check(done, total, todo):
    return {"ok": not todo and total > 0, "done": done, "total": total, "todo": todo}


def check_topic(t, have, pool, findings, claims_done, by_run=None, index=None):
    by_run = by_run or {}
    asks = [dict(a, reviewer=have[(a["review"], a["part"])]["reviewer"], text=have[(a["review"], a["part"])]["text"],
                 point=have[(a["review"], a["part"])]["point"]["id"], aside=have[(a["review"], a["part"])]["point"].get("state") == "dismissed")
            for a in t["asks"] if (a["review"], a["part"]) in have]
    live = [a for a in asks if not a["aside"]]
    n, C = len(live), {}
    ok = sum(bool(a["ok"]) for a in live)
    C["understood"] = _check(ok, n, "%d of %d ask%s to confirm" % (n - ok, n, "" if n == 1 else "s") if ok < n else "")
    pos = bool(t.get("stance") and t.get("position"))
    C["position"] = _check(int(pos), 1, "" if pos else "say where you stand" if not t.get("stance") else "write why, in a sentence")
    pts = list(dict.fromkeys(a["point"] for a in live))
    pmap = {x["point"]["id"]: x["point"] for x in have.values()}
    linked, no_reply = 0, []
    for a in live:
        us = units(_answer(pmap[a["point"]]))
        a["replied"] = bool(us)
        a["linked"] = bool(a.get("sentence")) and any(_key(a["sentence"]) == _key(u["text"]) for u in us)
        a["moved"] = bool(a.get("sentence")) and not a["linked"]       # the reply was edited: the sentence is not there any more
        linked += a["linked"]
        if not us:
            no_reply.append(a)
    slow = [pid for pid in pts if _slow_start(_answer(pmap[pid]))]
    C["answers"] = _check(linked, n, ("%d of %d ask%s %s no reply yet" % (len(no_reply), n, "" if n == 1 else "s", "has" if len(no_reply) == 1 else "have") if no_reply else
                                      "%d of %d ask%s not tied to a sentence" % (n - linked, n, "" if n == 1 else "s")) if linked < n else "")
    C["answers"]["slow"] = slow
    tied = {x: by_run[x] for r in t["runs"] for x in r.get("logged") or [] if x in by_run}
    rows = [r for pid in pts for r in proof_rows(pmap[pid], pool, linked_numbers(tied.values()), index)]
    runs = [dict(r, log=[_brief_run(tied[x]) if x in tied else {"id": x, "state": "gone", "metrics": {}, "files": [], "command": "", "time": ""} for x in r.get("logged") or []]) for r in t["runs"]]
    for r in runs:                   # the same command was run again after the ones tied here
        cmds = {tied[x].get("command"): tied[x].get("time") or "" for x in sorted(r.get("logged") or [], key=lambda x: (tied.get(x) or {}).get("time") or "") if x in tied and tied[x].get("command")}
        r["newer"] = next((_brief_run(x) for x in by_run.values() if x.get("command") in cmds and x["run_id"] not in r["logged"] and x.get("kind") == "experiment"
                           and (x.get("time") or "") != cmds[x["command"]] and runsmod.newer(x.get("time"), cmds[x["command"]])), None)
    failed = [r for r in runs if r["log"] and all(x["state"] in ("failed", "gone") for x in r["log"]) and any(x["state"] == "failed" for x in r["log"])]
    need = [r for r in rows if not r["label"]]
    bare = [r for r in need if not r.get("suggest")]
    open_runs = [r for r in t["runs"] if not r.get("verdict")]
    wants_run = [r for r in rows if r["label"] == "run"]
    todo = ("no reply to prove yet" if no_reply and not rows else "%d sentence%s with nothing behind %s" % (len(bare), "" if len(bare) == 1 else "s", "it" if len(bare) == 1 else "them") if bare else
            "%d sentence%s whose numbers you have not confirmed" % (len(need), "" if len(need) == 1 else "s") if need else
            "%d linked run%s failed: link one that finished" % (len(failed), "" if len(failed) == 1 else "s") if failed else
            "%d run%s without a verdict" % (len(open_runs), "" if len(open_runs) == 1 else "s") if open_runs else
            "%d sentence%s a run: add it" % (len(wants_run), " needs" if len(wants_run) == 1 else "s need") if wants_run and not t["runs"] else "")
    C["proven"] = {"ok": not todo and not no_reply and n > 0, "done": len(rows) - len(need), "total": len(rows), "todo": todo or ("some asks have no reply yet" if no_reply else "")}
    pset = set(pts)
    mine = [f for f in findings if pset & set(f["points"])]
    claims = [c for c in claims_done if c["point"] in pset]
    opened = [f for f in mine if not f["seen"]]
    unchecked = [c for c in claims if not c["seen"]]
    todo = ("some asks have no reply yet" if no_reply else "%d difference%s between replies" % (len(opened), "" if len(opened) == 1 else "s") if opened else
            "%d “already done” to check" % len(unchecked) if unchecked else "")
    C["consistent"] = {"ok": not todo and n > 0, "done": len(mine) + len(claims) - len(opened) - len(unchecked), "total": len(mine) + len(claims), "todo": todo}
    aside = bool(asks) and not live
    if aside:
        C = {k: {"ok": True, "done": 0, "total": 0, "todo": ""} for k, _w in CHECKS}
    first = next((k for k, _w in CHECKS if not C[k]["ok"]), None)
    return dict(t, asks=asks, runs=runs, checks=C, at_check=first, status="Set aside" if aside else "Ready" if first is None else dict(CHECKS)[first] + ": " + (C[first]["todo"] or "nothing here yet"),
                reviewers=list(dict.fromkeys(a["reviewer"] for a in asks)), proof=rows, findings=[f["key"] for f in mine], claims_done=[c["key"] for c in claims],
                exceptions=[{"run": r["id"], "claim": r["claim"], "text": r["exception"]} for r in t["runs"] if r.get("verdict") == "exception"], worked=worked(t))


# ------------------------------------------------------------------ do the replies agree with each other?
_WORDNUM = re.compile(r"(?<![\w.\-–−])(\d{1,5})\s+((?:[A-Za-z][A-Za-z\-]+\s+){1,2}[A-Za-z][A-Za-z\-]+)")
_NOT_NAMES = {"mean", "average", "total", "all", "overall", "median", "std", "other", "others", "metric", "metrics", "method", "case"}


def _norm_name(s):
    s = re.sub(r"[*_`$\\{}]", "", re.sub(r"\([^)]*\)", "", s)).strip(" .,:;").lower()
    return re.sub(r"\s+", " ", s)


def _lists(us):
    """Named lists in a reply: "The 10 metrics are A, B, C and D" and the first column of a table. -> [(names, shown, unit text)]"""
    out = []
    for u in us:
        if u["kind"] == "table":
            names = [r[0] for r in u["rows"][1:] if r and r[0]]
        else:
            m = re.search(r"\b(?:are|include|includes|namely|:)\s+(.+)$", CITE.sub("", u["text"]))
            if not m or m.group(1).count(",") < 3:
                continue
            seg = re.split(r",\s*(?:which|where|because|since|while|so)\b|\s\(|;", m.group(1))[0]
            names = re.split(r",\s*(?:and\s+)?|\s+and\s+", seg)
        shown = {}
        for x in names:
            k = _norm_name(x)
            if k and len(k) <= 40 and len(k.split()) <= 3 and not k.split()[0] in _NOT_NAMES and re.search(r"[a-z]", k):
                shown.setdefault(k, x.strip(" .*"))
        if len(shown) >= 4:
            out.append((set(shown), shown, u["text"]))
    return out


def _counts(us):
    """"10 threshold-free metrics" -> {"threshold-free metrics": {10: unit text}}. Only phrases with a word before the noun, so that
    "24 detectors" in one place and "22 of the 24 detectors" in another do not clash."""
    out = {}
    for u in us:
        if u["kind"] != "sentence":
            continue
        for m in _WORDNUM.finditer(CITE.sub("", u["text"])):
            ws = m.group(2).lower().split()
            for n in (3, 2):
                w = ws[:n]
                if len(w) == n and re.search(r"[^s]s$", w[-1]) and not set(w[:-1]) & {"of", "the", "and", "or", "in", "to", "are", "is", "with", "at", "for", "from", "on", "by"}:
                    out.setdefault(" ".join(w), {}).setdefault(int(m.group(1)), u["text"])
                    break
    return out


def _shown(text, names):
    return "Table of " + ", ".join(names.values()) if text.lstrip().startswith("|") else text


def _side(p, text):
    return {"point": p["id"], "review": p["review"], "label": p.get("label") or "", "quote": _clean(text, 300)}


def differences(store):
    """Places where the replies to different comments do not agree, by rule: nearly the same list with a member missing, and a
    different count of the same thing. Claude's own finds (quotes checked) are added when it was asked."""
    seen = store.get("topic_seen") or {}
    rev = {r["id"]: r["reviewer"] for r in _reviews(store)}
    pts = [p for p in store["points"] if p["review"] in rev and p["part"] not in ("summary", "strength") and p.get("state") != "dismissed" and _answer(p)]
    info = [(p, units(_answer(p))) for p in pts]
    L = [(p, _lists(us)) for p, us in info]
    N = [(p, _counts(us)) for p, us in info]
    out = []

    def add(kind, text, a, b):
        k = "d:" + _key(kind, a["quote"], b["quote"], text)
        if not any(f["key"] == k for f in out):
            out.append({"key": k, "kind": kind, "text": text, "a": dict(a, reviewer=rev[a["review"]]), "b": dict(b, reviewer=rev[b["review"]]),
                        "points": [a["point"], b["point"]], "seen": k in seen, "note": (seen.get(k) or {}).get("note") or ""})
    for i, (pa, la) in enumerate(L):
        for pb, lb in L[i + 1:]:
            for sa, na, ta in la:
                for sb, nb, tb in lb:
                    j = len(sa & sb) / float(len(sa | sb))
                    if j < 0.6 or sa == sb:
                        continue
                    only_a, only_b = [na[x] for x in na if x not in sb], [nb[x] for x in nb if x not in sa]
                    bits = (["%s only in the reply to %s (%s)" % (", ".join(only_a[:5]), rev[pa["review"]], pa.get("label"))] if only_a else []) + \
                           (["%s only in the reply to %s (%s)" % (", ".join(only_b[:5]), rev[pb["review"]], pb.get("label"))] if only_b else [])
                    add("list", "Two lists of the same things differ: " + "; ".join(bits) + ".", _side(pa, _shown(ta, na)), _side(pb, _shown(tb, nb)))
    for i, (pa, ca) in enumerate(N):
        for pb, cb in N[i + 1:]:
            for ph in ca:
                if ph in cb and not set(ca[ph]) & set(cb[ph]):
                    x, y = sorted(ca[ph])[0], sorted(cb[ph])[0]
                    add("count", "“%d %s” in the reply to %s, “%d %s” in the reply to %s." % (x, ph, rev[pa["review"]], y, ph, rev[pb["review"]]), _side(pa, ca[ph][x]), _side(pb, cb[ph][y]))
    by = {p["id"]: p for p in pts}
    for c in store.get("topic_conflicts") or []:
        pa, pb = by.get(c["a"]["point"]), by.get(c["b"]["point"])
        if pa and pb and _in(c["a"]["quote"], _answer(pa)) and _in(c["b"]["quote"], _answer(pb)):       # gone once the reply is edited
            add("claude", c["why"], _side(pa, c["a"]["quote"]), _side(pb, c["b"]["quote"]))
    return out


def promises(store):
    """Every sentence of the replies that says the paper will change, or already did, with the place it names."""
    seen = store.get("topic_seen") or {}
    src = [("", "General comment", "", (store.get("rebuttal") or {}).get("general") or "")]
    src += [(p["id"], r["reviewer"], p.get("label") or "", _answer(p)) for r in _reviews(store) for p in store["points"]
            if p["review"] == r["id"] and p.get("state") != "dismissed" and p["part"] not in ("summary", "strength")]
    out = []
    for pid, who, label, text in src:
        for u in units(text):
            kind = None if u["kind"] != "sentence" else "done" if DONE.search(u["text"]) else "will" if WILL.search(u["text"]) else None
            if not kind:
                continue
            bare, k = CITE.sub("", u["text"]), "p:" + _key(pid, u["text"])
            out.append({"key": k, "kind": kind, "text": _clean(bare, 400), "where": list(dict.fromkeys(m.group(0).strip() for m in _WHERE.finditer(bare)))[:6],
                        "point": pid, "reviewer": who, "label": label, "seen": k in seen})
    return out


def _in(quote, text):
    q = re.sub(r"\s+", " ", quote or "").strip()
    return len(q) >= 8 and q in re.sub(r"\s+", " ", text or "")


def view(store, pool, log=()):
    have = parts_of(store)
    if not have:
        return None
    ds, pr = differences(store), promises(store)
    done = [x for x in pr if x["kind"] == "done"]
    by_run, index = {r["run_id"]: r for r in log}, LogIndex(log)
    rows = [check_topic(t, have, pool, ds, done, by_run, index) for t in topics(store)]
    rows.sort(key=lambda t: (SIGNIFICANCE.index(t["significance"]), -len(t["reviewers"])))
    placed = {(a["review"], a["part"]) for t in topics(store) for a in t["asks"]}
    prop = store.get("topic_proposal")
    return {"topics": rows, "checks": [{"id": k, "label": w} for k, w in CHECKS], "stances": STANCES, "verdicts": VERDICTS, "proof_labels": PROOF,
            "coverage": {"total": len(have), "placed": sum(k in placed for k in have), "answered": sum(bool(_answer(x["point"])) or x["point"].get("state") == "dismissed" for x in have.values()),
                         "missing": [{k: x[k] for k in ("review", "reviewer", "label", "text")} for key, x in have.items() if key not in placed]},
            "parts": [{k: x[k] for k in ("review", "reviewer", "label")} for x in have.values()],
            "answers": {pid: [u["text"] for u in units(_answer(p))] for pid, p in {x["point"]["id"]: x["point"] for x in have.values()}.items() if _answer(p)},
            "log": [_brief_run(r) for r in log if r.get("kind") == "experiment"][:LOG_SHOWN],
            "differences": ds, "promises": pr, "ready": sum(t["at_check"] is None for t in rows),
            "proposal": {"at": prop["at"], "topics": [{"title": g["title"], "significance": g["significance"], "asks": len(g["asks"]),
                                                       "reviewers": list(dict.fromkeys(have[(a["review"], a["part"])]["reviewer"] for a in g["asks"] if (a["review"], a["part"]) in have))} for g in prop["topics"]]} if prop else None}


# ------------------------------------------------------------------ Claude: propose topics, restate asks, find disagreements
GUIDE = """How to sort reviewer comments into topics for Lemmata.

Below is every weakness and question of every reviewer of the researcher's paper. Reviewers often share a topic and ask different
things about it: one wants a reason for a design, another wants to know whether the conclusion survives another design.

1. Topics. Put comments that the same evidence would settle in one topic, across reviewers. Split comments that need different
   evidence. A comment that asks two things may be in two topics. Every comment must be in at least one topic. Give each topic a
   short title (at most 10 words) and a significance: "high" (a core claim rests on it, or several reviewers raise it), "medium", "low".
2. Asks. For each comment in a topic say, in one plain sentence, what this reviewer wants to know or see ("ask"), keeping the
   difference between reviewers, and what would settle it ("settles"). Restate; do not judge, answer, or suggest a reply.
3. Differences. Where replies are listed, find places where two replies to different comments disagree: another number, another list
   of members, one says done and the other says will. Copy a quote of at least 8 characters exactly from each reply, and say in
   one sentence what differs. Report only real disagreements.

Never write a position, a reply, or wording for one. Then call propose_topics with:
{"topics": [{"title": "...", "significance": "high", "asks": [{"review": "r1", "part": "W1", "ask": "...", "settles": "..."}]}],
 "differences": [{"a": {"point": "p3", "quote": "..."}, "b": {"point": "p9", "quote": "..."}, "why": "..."}]}
Send "topics" only when comments are not in topics yet or you were asked to sort them again; "differences" may be sent alone.
"""


def brief(store):
    """What Claude reads: the comments, the topics so far, and the replies. Never the notes or the researcher's positions."""
    have = parts_of(store)
    where = {}
    for t in topics(store):
        for a in t["asks"]:
            where.setdefault((a["review"], a["part"]), []).append(t["title"])
    pts = {x["point"]["id"]: x["point"] for x in have.values()}
    return {"guide": GUIDE, "comments": [{"review": x["review"], "reviewer": x["reviewer"], "part": x["label"], "text": x["text"], "in_topics": where.get(k, [])} for k, x in have.items()],
            "replies": [{"point": pid, "review": p["review"], "label": p.get("label"), "reply": _answer(p)} for pid, p in pts.items() if _answer(p) and p.get("state") != "dismissed"]}


def propose(store, groups, diffs, at):
    have, notes, out, placed = parts_of(store), [], [], set()
    for g in (groups or [])[:MAX_TOPICS]:
        title = _clean(g.get("title"), 140) if isinstance(g, dict) else ""
        if not title or not isinstance(g.get("asks"), list):
            notes.append("dropped a topic without a title or asks")
            continue
        asks, keys = [], set()
        for a in g["asks"][:MAX_ASKS]:
            k = (a.get("review"), str(a.get("part") or "").strip().upper()) if isinstance(a, dict) else None
            if k not in have:
                notes.append("%s: dropped an ask on a comment that does not exist (%s)" % (title, k))
                continue
            if k in keys:
                continue
            keys.add(k)
            asks.append({"review": k[0], "part": k[1], "ask": _clean(a.get("ask"), 500), "settles": _clean(a.get("settles"), 300)})
        if asks:
            out.append({"title": title, "significance": g.get("significance") if g.get("significance") in SIGNIFICANCE else "medium", "asks": asks})
            placed |= keys
    if out:
        store["topic_proposal"] = {"at": at, "topics": out}
        left = ["%s %s" % (have[k]["reviewer"], k[1]) for k in have if k not in placed]
        notes.append("%d topics proposed" % len(out) + ("; not in any topic: " + ", ".join(left[:20]) if left else "; every comment is in a topic"))
    if diffs is not None:
        kept, by = [], {x["point"]["id"]: x["point"] for x in have.values()}
        for d in diffs[:20]:
            try:
                a, b, why = d["a"], d["b"], _clean(d.get("why"), 400)
                good = why and a["point"] != b["point"] and all(_in(s.get("quote"), _answer(by.get(s["point"]))) and len(s["quote"]) <= 600 for s in (a, b))
            except (TypeError, KeyError, AttributeError):
                good = False
            if not good:
                notes.append("dropped a difference: it needs two replies, an exact quote from each, and why")
                continue
            kept.append({"a": {"point": a["point"], "quote": a["quote"]}, "b": {"point": b["point"], "quote": b["quote"]}, "why": why})
        store["topic_conflicts"] = kept
        notes.append("%d differences kept" % len(kept))
    return notes


def _use_proposal(store, at):
    """Topics nobody worked on are replaced; the researcher's own stay as they are, with their comments."""
    prop = store.get("topic_proposal")
    if not prop:
        raise BadRequest("there is no proposal to use")
    have = parts_of(store)
    store["topics"] = [t for t in topics(store) if worked(t)]
    mine = {(a["review"], a["part"]) for t in topics(store) for a in t["asks"]}
    for g in prop["topics"]:
        asks = [a for a in g["asks"] if (a["review"], a["part"]) in have and (a["review"], a["part"]) not in mine]
        if not asks:
            continue
        t = _new_topic(store, g["title"], g["significance"], "Claude")
        for a in asks:
            _new_ask(store, t, a["review"], a["part"], a["ask"], a["settles"], "Claude")
    store.pop("topic_proposal", None)
