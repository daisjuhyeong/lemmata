"""S58: Feedback, traced. Any comment on the research (a professor, a lab meeting, a co-author, a reviewer, yourself) is split
into points (reviews.py); for each point this module works out

    1. where it lands     the places in the writing, the tables and figures, the experiments, the code and settings, and the
                          claims that the point is about, each with its file, line, quote and why (rules + the dependency
                          graph; the researcher's own Claude may add places it read, each quote checked against the file)
    2. the plan           the researcher's own steps (Lemmata never writes the plan)
    3. the check          what the plan leaves out, what else moves when each step is done (downstream, in the order it is
                          redone), and clashes with the research so far (a setting another experiment reads, a claim that
                          rests on what changes, an earlier decision the step goes back on, Claude's notes on the plan)
    4. tracking           accepted steps become tasks; each step's files are fingerprinted, so the page can say which steps
                          have changed something since the plan and which have not

Founder, 2026-12-15: "whenever a question or feedback is there, Lemmata can identify where the possible change has to be made
... the researcher should plan possible changes or solutions to the feedback and Lemmata confines this based on the research
that has been so far." ADR-016: rules find, the researcher decides, Claude only proposes. No language model runs here.
"""
import hashlib
import json
import re

from .errors import BadRequest, NotFound

LANES = (("writing", "Writing"), ("tables", "Tables and figures"), ("experiments", "Experiments"), ("code", "Code and settings"),
         ("claims", "Claims"))
LANE_WORD = dict(LANES)
STEP_LANES = ("code", "experiments", "tables", "writing", "reply")
STEP_WORD = {"code": "Change code or settings", "experiments": "Run an experiment", "tables": "Change a table or figure",
             "writing": "Change the writing", "reply": "Answer in words only"}
NODE_LANE = {"section": "writing", "thesis": "claims", "rq": "claims", "equation": "writing", "item": "writing",
             "table": "tables", "figure": "tables", "asset": "tables", "result": "experiments", "run": "experiments", "data": "experiments",
             "code": "code", "config": "code", "doc": "code"}
LAYER = {"code": 6, "config": 6, "data": 6, "doc": 6, "run": 5, "result": 4, "asset": 4, "table": 3, "figure": 3, "equation": 3,
         "section": 2, "line": 2, "rq": 1, "thesis": 0, "claim": 0}
SOURCES = (("professor", "Professor or advisor"), ("lab", "Lab meeting"), ("coauthor", "Co-author"), ("reviewer", "Reviewer"),
           ("self", "Myself"))
NOTE_KINDS = ("gap", "already_there", "risk")
NOTE_WORD = {"gap": "The plan may not answer this", "already_there": "The paper may already say this", "risk": "Risk"}
MAX_PLACES, MAX_STEPS = 40, 12
_NUM = re.compile(r"(?<![\w.])(\d+\.\d+)(?![\w])(?!\.\d)")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")
_WORD = re.compile(r"[a-z][a-z\-]{2,}")
_STOP = set("this that with from have been were their there these those which what when where while also into than then they them "
            "would could should about after before other some such only very more most much many does done your yours please paper "
            "section table figure results result still hold fixed why how does the and for are not but you our can its".split())
_SUFFIX = re.compile(r"(?:ments|ment|ings|ing|ed|es|s)$")

GUIDE = """How to trace feedback for Lemmata.

The researcher pasted feedback (from a professor, a lab meeting, a co-author or a reviewer) and wants to know every place in
the research it touches: the writing, the tables and figures, the experiments (result files and runs), the code and settings,
and the claims. Lemmata's rules already found the places listed under each point; add the ones they missed. Open the code and
settings files yourself (Read/Grep), and read the paper text, which follows the points page by page.

Where the researcher has written a plan for a point, also read it and say, with evidence, where it falls short:
  "gap"           the plan does not answer part of what was asked
  "already_there" the paper or the code already does what a step plans (a reply may be enough)
  "risk"          a step would change something the plan does not account for
First, check each point's premises against the project's research wiki (the pages listed under each point; read them with
wiki_page). A premise is what the comment takes for granted ("RQ2 rests on point-adjusted F1", "the threshold was never
tested"). For each, give a verdict:
  "holds"      the wiki and the files behind it agree with the premise
  "addressed"  the research already answers it (say where): the reader may not have found it, so the writing may need work
  "conflicts"  the wiki and the files say otherwise (say where)
  "unknown"    the wiki does not say
Name the wiki pages you used and quote the paper or code they cite (not the wiki text). Lemmata keeps a verdict only with a
wiki page and a quote it finds in the files; a page out of date does not count. Never judge whether the comment is worth
answering: the researcher decides.

Do not write a plan, a fix or a solution; the researcher plans. Then call propose_trace with:
{"points": [{"point": "<point id>",
             "places": [{"path": "<file, e.g. main.tex or code:configs/eval.yaml>", "line": 12, "quote": "<a few words copied exactly>",
                         "lane": "writing" | "tables" | "experiments" | "code" | "claims", "why": "<one sentence>"}],
             "notes": [{"kind": "gap" | "already_there" | "risk", "text": "<one or two sentences>",
                        "where": [{"path": "...", "line": 12, "quote": "..."}]}],
             "premises": [{"premise": "<what the comment takes for granted>", "verdict": "holds" | "addressed" | "conflicts" | "unknown",
                           "why": "<one or two sentences>", "pages": ["<wiki page path, e.g. claims/rq2.md>"],
                           "where": [{"path": "...", "line": 12, "quote": "..."}]}]}]}

Before all that, name the issues. A reviewer often asks one thing in a weakness and again in a question ("W2 ... Q3, Q4").
Group the parts of each review (labels W1, Q2 ... as listed under "parts") into issues, one per thing the reviewer wants, and
for each give a short title (a question, at most 12 words), "ask": one or two plain sentences on what exactly they want the
authors to do or show, and a kind: "justify" | "experiment" | "correctness" | "clarify" | "fix". Add to propose_trace:
"issues": [{"review": "<review id>", "groups": [{"parts": ["W2", "Q3", "Q4"], "title": "...", "ask": "...", "kind": "experiment"}]}]
Every part of the review goes in exactly one group. Lemmata regroups the points; the researcher can move parts afterwards.
Point ids change when parts are regrouped, so send issues in one call and the per-point places and premises in the next call,
after reading the pages with points again (from page 1).

Rules Lemmata enforces: the point id must exist; every quote must really be in that file at or near that line (otherwise the
place is dropped); a note needs a place that passes unless it is a "gap". Report only what you are sure of.
"""


def _clean(s, n):
    return " ".join(str(s or "").split())[:n]


def _stem(w):
    return _SUFFIX.sub("", w) if len(w) > 5 else w


def _wordset(t):
    """Content words, stemmed, hyphens split ("point-adjusted" -> point, adjust), plus short metric names like f1 or auc."""
    low = (t or "").lower()
    out = {_stem(w) for w in re.findall(r"[a-z]{4,}", low) if w not in _STOP}
    return out | {w for w in re.findall(r"\b[a-z]{1,3}\d\b|\b(?:auc|map|mse|mae)\b", low)}


def _sq(t):
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


# ------------------------------------------------------------------ the project, read once per call
class Ctx:
    """What the trace reads: the graph, the paper, the repositories' text files, claims, decisions in the history."""

    def __init__(self, G, trees, repos, claims_doc=None, events=None, numbers=None, wiki=None):
        self.G, self.trees, self.claims = G, trees, claims_doc or {"claims": []}
        self.wiki = wiki or {}                # S61: {"pages": {path: {type, title, summary, state, sources, body}}, "sources": {...}}
        self.nodes, self.edges = G.nodes, G.edge_list()
        self.P = G.paper
        self.paper_repo = next((r["id"] for r in repos if r["role"] == "paper"), None)
        self.code_repos = [r["id"] for r in repos if r["role"] != "paper"]
        self.events = events or []
        self.numbers = numbers or {}
        self.dep, self.rest = {}, {}          # A depends on B: dep[A] has B, rest[B] has A
        self.refs = {}                        # table/figure node -> [(path, line, text)] sentences that refer to it
        for e in self.edges:
            if e.get("propagates"):
                self.dep.setdefault(e["from"], []).append((e["to"], e["kind"]))
                self.rest.setdefault(e["to"], []).append((e["from"], e["kind"]))
            elif e["kind"] == "refs":
                for ev in e.get("evidence") or []:
                    self.refs.setdefault(e["to"], []).append((ev.get("path"), ev.get("line"), ev.get("text") or ""))
        self._files = None

    # every text file of the code repositories, as (repo, path, [lines]); small files only
    def files(self):
        if self._files is None:
            out = []
            for rid in self.code_repos:
                tr = self.trees.get(rid)
                if tr is None:
                    continue
                try:
                    paths = tr.list_files()
                except Exception:
                    continue
                for p in paths[:600]:
                    nid = "file:%s/%s" % (rid, p)
                    n = self.nodes.get(nid)
                    if n is None or n["kind"] not in ("code", "config", "result", "doc", "data"):
                        continue
                    try:
                        if (tr.size(p) or 0) > 300000:
                            continue
                        out.append((rid, p, tr.read(p).decode("utf-8", "replace").split("\n")))
                    except Exception:
                        continue
            self._files = out
        return self._files

    def code_index(self):
        """The words of the code, kept with the scan it was read in: a new scan makes a new graph, so also a new index."""
        ix = getattr(self.G, "_code_index", None)
        if ix is None:
            ix = self.G._code_index = CodeIndex(self.files())
        return ix

    def unit_of(self, path, line):
        """The smallest paper unit (table, figure, section) whose lines hold path:line."""
        best = None
        for nid, n in self.nodes.items():
            loc = n.get("loc") or {}
            if n["kind"] not in ("section", "table", "figure", "equation") or n.get("repo") != self.paper_repo or loc.get("path") != path:
                continue
            a, b = loc.get("line"), loc.get("end_line") or loc.get("line")
            if a and b and a <= line <= b and (best is None or (b - a) < best[1]):
                best = (nid, b - a)
        return best[0] if best else None

    def file_text(self, repo, path):
        tr = self.trees.get(repo)
        if tr is None:
            return None
        try:
            return tr.read(path).decode("utf-8", "replace").split("\n")
        except Exception:
            return None

    def fingerprint(self, repo, path):
        tr = self.trees.get(repo)
        if tr is None:
            return None
        try:
            return tr.blob_id(path)
        except Exception:
            try:
                return hashlib.sha1(tr.read(path)).hexdigest()
            except Exception:
                return None


# ------------------------------------------------------------------ places
def _node_place(c, nid, why, via=None, source="rules", depth=0):
    n = c.nodes[nid]
    loc = n.get("loc") or {}
    q = ""
    if n["kind"] in ("table", "figure"):
        q = (n.get("attrs") or {}).get("caption") or ""
    elif n["kind"] == "section":
        q = (n.get("attrs") or {}).get("title") or ""
    return {"id": "n:" + nid, "lane": NODE_LANE.get(n["kind"], "code"), "kind": n["kind"], "name": n["name"], "node_id": nid,
            "repo": n.get("repo"), "path": loc.get("path"), "line": loc.get("line"), "end_line": loc.get("end_line"),
            "quote": _clean(q, 140), "why": why, "via": via or [], "source": source, "depth": depth}


def _line_place(c, repo, path, line, quote, why, lane=None, source="rules", depth=0):
    unit = c.unit_of(path, line) if repo == c.paper_repo else None
    if lane is None:
        lane = "writing" if repo == c.paper_repo else ("code" if not re.search(r"\.(csv|tsv|json|jsonl)$", path or "") else "experiments")
        if unit and c.nodes[unit]["kind"] in ("table", "figure"):
            lane = "tables"
    name = "%s:%d" % (path, line)
    if repo == c.paper_repo and quote and source == "rules":
        from .claims import detex
        quote = detex(quote) or quote
    return {"id": "l:%s:%s:%d" % (repo, path, line), "lane": lane, "kind": "line", "name": name, "node_id": unit,
            "repo": repo, "path": path, "line": line, "end_line": None, "quote": _clean(quote, 160), "why": why, "via": [],
            "source": source, "depth": depth}


def _claim_place(cl, why, source="rules"):
    return {"id": "c:" + cl["id"], "lane": "claims", "kind": "claim", "name": cl.get("label") or cl.get("short") or cl["id"],
            "node_id": None, "claim_id": cl["id"], "repo": None, "path": (cl.get("loc") or {}).get("path"),
            "line": (cl.get("loc") or {}).get("line"), "end_line": None, "quote": _clean(cl.get("text"), 160), "why": why, "via": [],
            "source": source, "depth": 1}


def _tokens(text):
    words = [w for w in _WORD.findall(text.lower()) if w not in _STOP]
    stems = [_stem(w.replace("-", "")) for w in words]
    pairs = {(a, b) for a, b in zip(stems, stems[1:]) if len(a) >= 4 and len(b) >= 4}
    singles = {s for s in stems if len(s) >= 7}
    nums = set(_NUM.findall(text))
    return singles, pairs, nums


def _ident_stems(line):
    out = []
    for m in _IDENT.findall(line):
        for part in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", m.replace("_", " ")):
            out.append(_stem(part.lower()))
    return out


_KEYNUM = re.compile(r"[A-Za-z_]\s*[:=]\s*\d")


class CodeIndex:
    """S77: the words of every code and settings line, read once. Each comment then looks its words up instead of reading the
    whole code again (a page with 16 comments on a large project took over a minute)."""

    def __init__(self, files):
        self.rows, self.word, self.numbered = [], {}, []      # rows: (repo, path, line, text, stems); word: stem -> row numbers in order
        for repo, path, lines in files:
            if re.search(r"\.(csv|tsv|jsonl?)$", path):
                continue
            for i, ln in enumerate(lines):
                s = ln.strip()
                if not s or len(s) > 240:
                    continue
                st, n = _ident_stems(s), len(self.rows)
                keyed = bool(_KEYNUM.search(s))
                if not st and not keyed:
                    continue
                self.rows.append((repo, path, i + 1, s, st))
                for w in set(st):
                    self.word.setdefault(w, []).append(n)
                if keyed:
                    self.numbered.append(n)

    def hits(self, singles, pairs, nums):
        """{row number: what it shares}: long words, pairs of words side by side, and numbers with a key beside them."""
        out = {}
        for w in singles:
            for n in self.word.get(w, ()):
                out.setdefault(n, set()).add(w)
        for a, b in pairs:
            few, many = sorted((self.word.get(a, ()), self.word.get(b, ())), key=len)
            for n in set(few).intersection(many) if few else ():
                st = self.rows[n][4]
                if any(st[j] == a and st[j + 1] == b for j in range(len(st) - 1)):
                    out.setdefault(n, set()).add(a + " " + b)
        for num in nums:
            rx = re.compile(r"[A-Za-z_]\s*[:=]\s*%s\b" % re.escape(num))
            for n in self.numbered:
                if rx.search(self.rows[n][3]):
                    out.setdefault(n, set()).add(num)
        return out


def code_hits(c, text, k=6):
    """Lines of code and settings that name what the point names: a pair of words (point adjusted -> point_adjust), a long
    rare word (threshold), or a number with a key beside it (threshold: 0.5)."""
    singles, pairs, nums = _tokens(text)
    if not (singles or pairs or nums):
        return []
    ix = c.code_index()
    scored = []
    for n, hit in ix.hits(singles, pairs, nums).items():
        repo, path, line, s, _st = ix.rows[n]
        score = 2 * sum(" " in h for h in hit) + sum(" " not in h for h in hit) + (1 if s.startswith(("def ", "class ")) or ":" in s[:40] else 0)
        scored.append((score, repo, path, line, s, sorted(hit)))
    scored.sort(key=lambda x: (-x[0], x[2], x[3]))
    out, per = [], {}
    for score, repo, path, line, s, hit in scored:
        if per.get(path, 0) >= 2 or score < 2:
            continue
        per[path] = per.get(path, 0) + 1
        out.append((repo, path, line, s, hit))
        if len(out) >= k:
            break
    return out


def paper_number_hits(c, text, k=4):
    """Paper sentences that state a number the comment states, next to a word the comment uses ("threshold of 0.5")."""
    singles, pairs, nums = _tokens(text)
    words = {w for w in (_stem(x.replace("-", "")) for x in _WORD.findall(text.lower()) if x not in _STOP) if len(w) >= 5}
    if c.P is None or not nums or not words:
        return []
    out = []
    for ln in c.P.lines:
        found = [x for x in nums if re.search(r"(?<![\d.])%s(?![\d])" % re.escape(x), ln.code)]
        if not found:
            continue
        have = {_stem(x.replace("-", "")) for x in _WORD.findall(re.sub(r"\\[A-Za-z]+", " ", ln.code.lower()))}
        shared = sorted(words & have)
        if shared:
            shared.sort(key=lambda w: -len(w))
            out.append((ln.path, ln.no, ln.code, "States %s with “%s”, as the comment does." % (", ".join(found), shared[0])))
    return out[:k]


def _table_numbers(c, nid):
    """Decimal numbers printed in a table's body."""
    n = c.nodes[nid]
    loc = n.get("loc") or {}
    if c.P is None or not loc.get("line"):
        return set()
    out = set()
    for ln in c.P.lines:
        if ln.path == loc["path"] and loc["line"] <= ln.no <= (loc.get("end_line") or loc["line"]):
            out |= set(_NUM.findall(ln.code))
    return out


def _quoting_lines(c, nid, nums):
    """Paper lines outside every table and figure that quote one of these numbers: the sentences that repeat the table."""
    if c.P is None or not nums:
        return []
    spans = []
    for x, m in c.nodes.items():
        loc = m.get("loc") or {}
        if m["kind"] in ("table", "figure") and loc.get("line"):
            spans.append((loc["path"], loc["line"], loc.get("end_line") or loc["line"]))
    out = []
    for ln in c.P.lines:
        if any(p == ln.path and a <= ln.no <= b for p, a, b in spans):
            continue
        found = [x for x in _NUM.findall(ln.code) if x in nums]
        if found:
            out.append((ln.path, ln.no, ln.code, found))
    return out[:6]


def _claims_on(c, nids):
    """Claims (and research questions) whose support rests on any of these nodes."""
    out = []
    for cl in (c.claims.get("claims") or []):
        if cl.get("state") == "rejected":
            continue
        for s in cl.get("support", []):
            if s.get("how") == "suggested":
                continue
            ch = s.get("chain") or {}
            ids = [s.get("node_id")] + ch.get("results", []) + ch.get("code", []) + ch.get("runs", []) + ch.get("settings", [])
            hit = [x for x in ids if x in nids]
            if hit:
                out.append((cl, hit[0]))
                break
    return out


def where_it_lands(c, point):
    """Rules: the places a point is about, in five lanes."""
    places, order = {}, []

    def add(p):
        if p["id"] in places or len(order) >= MAX_PLACES:
            return False
        places[p["id"]] = p
        order.append(p["id"])
        return True

    text = point.get("text") or ""
    seeds = []
    for t in point.get("targets") or []:
        n = c.nodes.get(t["node_id"])
        if n is None:
            continue
        title = (n.get("attrs") or {}).get("title") or ""
        if n["kind"] == "section" and title and " " not in title.strip() and title not in text and not re.search(r"\b(?:section|sec\.?|§)\s*\d", text, re.I):
            continue                     # "the conclusion of RQ2" is not the Conclusion section
        if add(_node_place(c, t["node_id"], "The comment names it.")):
            seeds.append(t["node_id"])
    # a research question the comment names (RQ2): the question, and the tables and figures that answer it
    for m in sorted(set(re.findall(r"\bRQ\s?(\d+)", text))):
        rq = "rq:RQ%s" % m
        doc = next((x for x in c.claims.get("claims") or [] if x["id"] == rq), None)
        if doc:
            add(_claim_place(doc, "The comment names it."))
        for sp in (doc or {}).get("support", []):
            nid = sp.get("node_id")
            if nid in c.nodes and sp.get("how") != "rejected" and add(_node_place(c, nid, "RQ%s is answered here%s." % (m, "" if sp.get("how") != "suggested" else " (suggested link)"))):
                seeds.append(nid)
    for ln in (point.get("lines") or [])[:3]:
        lp = _line_place(c, c.paper_repo, ln["path"], ln["line"], ln.get("quote"), "Shares words with the comment (%s)." % ", ".join(ln.get("words") or [])[:80])
        add(lp)
        if lp["node_id"] and c.nodes[lp["node_id"]]["kind"] in ("table", "figure") and add(_node_place(c, lp["node_id"], "The closest lines in the paper are in it.")):
            seeds.append(lp["node_id"])
    for path, line, code, why in paper_number_hits(c, text):
        add(_line_place(c, c.paper_repo, path, line, code, why))
    for repo, path, line, s, hit in code_hits(c, text):
        add(_line_place(c, repo, path, line, s, "Names %s, as the comment does." % " and ".join("“%s”" % h for h in hit[:3])))
        fid = "file:%s/%s" % (repo, path)
        if fid in c.nodes:
            seeds.append(fid)
    # the graph: what the seeds rest on (table -> result -> script -> settings) and what else rests on the same files
    seen = set(seeds)
    frontier = [(s, 0, [c.nodes[s]["name"]]) for s in seeds]
    results = set()
    while frontier:
        cur, d, via = frontier.pop(0)
        if d >= 4:
            continue
        for nxt, kind in c.dep.get(cur, []):
            if nxt in seen or nxt not in c.nodes:
                continue
            seen.add(nxt)
            n = c.nodes[nxt]
            if n["kind"] == "asset":
                continue
            word = {"traces_to": "reads", "generated_by": "is drawn by", "produced_by": "is written by", "executes": "runs",
                    "reads": "reads", "imports": "imports", "includes": "includes"}.get(kind, kind)
            add(dict(_node_place(c, nxt, "%s %s %s." % (c.nodes[cur]["name"], word, n["name"]), via + [n["name"]], depth=d + 1), edge=kind))
            if n["kind"] == "result":
                results.add(nxt)
            frontier.append((nxt, d + 1, via + [n["name"]]))
    for r in sorted(results):
        for user, kind in c.rest.get(r, []):
            if user in c.nodes and c.nodes[user]["kind"] in ("table", "figure") and user not in seen:
                seen.add(user)
                add(_node_place(c, user, "Also reads %s." % c.nodes[r]["name"], [c.nodes[r]["name"], c.nodes[user]["name"]], depth=2))
    # the sentences that repeat a table's numbers (an abstract that quotes Table 3), and those that refer to it
    for nid in [x for x in list(order) if x.startswith("n:")]:
        node = nid[2:]
        if c.nodes[node]["kind"] not in ("table", "figure"):
            continue
        for path, line, code, found in _quoting_lines(c, node, _table_numbers(c, node)):
            add(_line_place(c, c.paper_repo, path, line, code, "Quotes %s from %s." % (", ".join(found[:3]), c.nodes[node]["name"]), lane="writing", depth=2))
        for path, line, code in c.refs.get(node, [])[:3]:
            if path and line:
                add(_line_place(c, c.paper_repo, path, line, code, "Refers to %s." % c.nodes[node]["name"], lane="writing", depth=2))
    # claims: those the comment matched, and those resting on what the map holds
    for cl in point.get("claims") or []:
        doc = next((x for x in c.claims.get("claims") or [] if x["id"] == cl["id"]), None)
        if doc:
            add(_claim_place(doc, "Shares words with the comment." if cl.get("why") != "named" else "The comment names it."))
    nids = {p["node_id"] for p in places.values() if p.get("node_id")}
    for cl, on in _claims_on(c, nids):
        add(_claim_place(cl, "Rests on %s." % c.nodes[on]["name"]))
    for pg in wiki_pages_for(c, point, [places[i] for i in order]):
        if pg["type"] in ("claim", "decision", "experiment", "overview"):
            add(_wiki_place(pg))
    return [places[i] for i in order]


# ------------------------------------------------------------------ S61: the research wiki (S59) as the ground for feedback
PREMISE = ("holds", "addressed", "conflicts", "unknown")
PREMISE_WORD = {"holds": "Premise holds", "addressed": "Already addressed: check a reader can find it",
                "conflicts": "Premise conflicts with the research", "unknown": "Not sure", "stale": "Wiki page out of date: not used"}


def wiki_pages_for(c, point, places, k=6):
    """Wiki pages a point is about: pages citing a source on the point's map, or sharing words with the comment."""
    pages = (c.wiki or {}).get("pages") or {}
    if not pages:
        return []
    ids = set()
    for x in places:
        if x.get("node_id"):
            ids.add(x["node_id"])
        if x.get("repo") and x.get("path"):
            ids.add("file:%s/%s" % (x["repo"], x["path"]))
        if x.get("claim_id"):
            ids |= {x["claim_id"], "claim:" + x["claim_id"]}
    words = _wordset(point.get("text"))
    out = []
    for path, pg in pages.items():
        cited = [sid for sid, _h in pg.get("sources") or []]
        hit = [sid for sid in cited if sid in ids]
        common = words & _wordset("%s %s" % (pg.get("title"), pg.get("summary")))
        if not hit and len(common) < 2:
            continue
        label = {("claim:" + x["id"]): x.get("label") for x in c.claims.get("claims") or []}
        why = ("Cites %s, which the comment touches." % ", ".join((c.nodes.get(h) or {}).get("name") or label.get(h) or h for h in hit[:2])) if hit else \
            "Shares words with the comment (%s)." % ", ".join(sorted(common)[:4])
        out.append({"path": path, "type": pg.get("type"), "title": pg.get("title"), "summary": pg.get("summary") or "", "state": pg.get("state"),
                    "why": why, "score": 2 * len(hit) + len(common), "sources": cited[:12]})
    out.sort(key=lambda x: (-x["score"], x["path"]))
    return out[:k]


def _wiki_place(pg):
    return {"id": "w:" + pg["path"], "lane": "claims", "kind": "wiki", "name": pg["title"] or pg["path"], "node_id": None, "repo": None,
            "path": None, "wiki": pg["path"], "line": None, "end_line": None, "quote": _clean(pg.get("summary"), 160),
            "why": "Wiki %s page%s. %s" % (pg.get("type") or "", " (out of date)" if pg.get("state") == "stale" else "", pg["why"]),
            "via": [], "source": "wiki", "depth": 1}


def check_premises(c, items):
    """Claude's premise labels -> kept (verdict checked against the wiki and the raw files) and notes."""
    pages = (c.wiki or {}).get("pages") or {}
    kept, notes = [], []
    for k, it in enumerate((items or [])[:8]):
        if not isinstance(it, dict) or it.get("verdict") not in PREMISE or not _clean(it.get("premise"), 300):
            notes.append("dropped premise %d: needs the premise in a few words and a verdict (%s)" % (k + 1, ", ".join(PREMISE)))
            continue
        cited = [x for x in (it.get("pages") or []) if isinstance(x, str)][:4]
        unknown = [x for x in cited if x not in pages]
        cited = [x for x in cited if x in pages]
        if unknown:
            notes.append("premise %d: no applied wiki page %s (pages waiting for confirmation do not count)" % (k + 1, ", ".join(unknown[:3])))
        where = []
        for w in (it.get("where") or [])[:4]:
            hit = find_in(c, (w or {}).get("path"), (w or {}).get("line"), (w or {}).get("quote")) if isinstance(w, dict) else None
            if hit:
                where.append({"repo": hit[0], "path": hit[1], "line": hit[2], "quote": _clean(w.get("quote"), 160)})
            elif isinstance(w, dict):
                notes.append("premise %d: dropped a place, its quote %r is not in %s" % (k + 1, _clean(w.get("quote"), 50), _clean(w.get("path"), 50)))
        verdict, was = it["verdict"], None
        if verdict != "unknown" and not (cited and where):
            notes.append("premise %d: %s needs a wiki page and a quote from the paper or code behind it; kept as 'unknown'" % (k + 1, verdict))
            verdict, was = "unknown", it["verdict"]
        if verdict != "unknown" and any(pages[x].get("state") == "stale" for x in cited):
            verdict, was = "stale", it["verdict"]
        kept.append({"premise": _clean(it.get("premise"), 300), "verdict": verdict, "was": was, "why": _clean(it.get("why"), 600),
                     "pages": cited, "where": where})
    return kept, notes


def premise_view(c, p):
    """The premise labels as they stand now: a page that went stale since Claude read it turns its label into 'stale'."""
    pr = p.get("premise") or {}
    pages = (c.wiki or {}).get("pages") or {}
    out = []
    for it in pr.get("items") or []:
        it = dict(it)
        if it["verdict"] not in ("unknown", "stale") and any((pages.get(x) or {}).get("state") == "stale" or x not in pages for x in it["pages"]):
            it["was"], it["verdict"] = it["verdict"], "stale"
        out.append(it)
    return {"items": out, "at": pr.get("at"), "by": pr.get("by")} if pr else None


def wiki_decisions(c, step, sfiles, snodes):
    """Decision pages of the wiki a plan step touches: they cite a file or node the step changes, or share two words with it."""
    out = []
    for path, pg in ((c.wiki or {}).get("pages") or {}).items():
        if pg.get("type") != "decision":
            continue
        cited = {sid for sid, _h in pg.get("sources") or []}
        hit = [sid for sid in cited if sid in snodes or any(sid == "file:%s/%s" % f for f in sfiles)]
        common = _wordset(step["text"]) & _wordset("%s %s %s" % (pg.get("title"), pg.get("summary"), (pg.get("body") or "")[:600]))
        if hit or len(common) >= 2:
            out.append((path, pg, hit))
    return out


# ------------------------------------------------------------------ Claude's places and notes, checked
def find_in(c, path, line, quote):
    """Where a quote is: in the paper (main.tex or paper:main.tex) or a code repository's file (code:eval.py). -> place or None."""
    from . import reviews as rv
    q = _sq(quote)
    if len(q) < 4:
        return None
    path = str(path or "").strip()
    repo = None
    if ":" in path.split("/", 1)[0]:
        repo, path = path.split(":", 1)
    path = path.lstrip("./")
    if repo in (None, c.paper_repo) and c.P is not None:
        hit = rv.find_quote(rv.paper_index(c.P), path, line, quote)
        if hit:
            return (c.paper_repo, hit["path"], hit["line"])
    for rid in ([repo] if repo else c.code_repos):
        lines = c.file_text(rid, path)
        if not lines:
            continue
        try:
            line = int(line)
        except (TypeError, ValueError):
            line = 0
        idx = sorted(range(len(lines)), key=lambda i: abs(i + 1 - line)) if line else range(len(lines))
        for i in idx:
            if q in _sq(lines[i]) or (i + 1 < len(lines) and q in _sq(lines[i] + " " + lines[i + 1])):
                return (rid, path, i + 1)
    return None


def propose(store, c, items, by, at):
    if not isinstance(items, list) or not items:
        raise BadRequest("points must be a non-empty list")
    known = {p["id"]: p for p in store["points"]}
    notes = []
    for it in items[:120]:
        if not isinstance(it, dict) or it.get("point") not in known:
            notes.append("dropped: unknown point %r" % (it.get("point") if isinstance(it, dict) else it,))
            continue
        p = known[it["point"]]
        kept_places, kept_notes = [], []
        for w in (it.get("places") or [])[:20]:
            if not isinstance(w, dict):
                continue
            hit = find_in(c, w.get("path"), w.get("line"), w.get("quote"))
            if not hit:
                notes.append("dropped a place (%s): its quote %r is not in %s" % (p["id"], _clean(w.get("quote"), 60), _clean(w.get("path"), 60)))
                continue
            lane = w.get("lane") if w.get("lane") in LANE_WORD else None
            kept_places.append(_line_place(c, hit[0], hit[1], hit[2], w.get("quote"), _clean(w.get("why"), 300) or "Claude read it here.", lane, source="Claude"))
        for k, n in enumerate((it.get("notes") or [])[:10]):
            if not isinstance(n, dict) or n.get("kind") not in NOTE_KINDS or not _clean(n.get("text"), 600):
                notes.append("dropped note %d (%s): kind must be one of %s, with text" % (k + 1, p["id"], ", ".join(NOTE_KINDS)))
                continue
            where = []
            for w in (n.get("where") or [])[:4]:
                hit = find_in(c, (w or {}).get("path"), (w or {}).get("line"), (w or {}).get("quote")) if isinstance(w, dict) else None
                if hit:
                    where.append({"repo": hit[0], "path": hit[1], "line": hit[2], "quote": _clean(w.get("quote"), 160)})
            if n["kind"] != "gap" and not where:
                notes.append("dropped note %d (%s): %s needs a place whose quote is in the files" % (k + 1, p["id"], n["kind"]))
                continue
            kept_notes.append({"kind": n["kind"], "text": _clean(n.get("text"), 600), "where": where})
        p["trace_claude"] = {"places": kept_places, "notes": kept_notes, "by": _clean(by, 60) or "agent", "at": at,
                             "plan_seen": plan_key(p)}
        if it.get("premises") is not None:
            items, pn = check_premises(c, it.get("premises") if isinstance(it.get("premises"), list) else [])
            notes += ["%s (%s)" % (x, p["id"]) for x in pn]
            p["premise"] = {"items": items, "by": _clean(by, 60) or "agent", "at": at}
        notes.append("kept (%s): %d place%s, %d note%s" % (p["id"], len(kept_places), "" if len(kept_places) == 1 else "s",
                                                          len(kept_notes), "" if len(kept_notes) == 1 else "s"))
    return notes


# ------------------------------------------------------------------ the researcher's plan
def plan_key(p):
    steps = (p.get("plan") or {}).get("steps") or []
    return hashlib.sha1(repr([(s["lane"], s["text"], sorted(s.get("places") or [])) for s in steps]).encode()).hexdigest()[:12]


def set_plan(store, pid, steps, at):
    p = next((x for x in store["points"] if x["id"] == pid), None)
    if p is None:
        raise NotFound("unknown point %r" % pid)
    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise BadRequest("steps must be a list of at most %d" % MAX_STEPS)
    old = {s["id"]: s for s in ((p.get("plan") or {}).get("steps") or [])}
    out, n = [], 1 + max([int(s["id"][1:]) for s in old.values()] or [0])
    for s in steps:
        if not isinstance(s, dict):
            raise BadRequest("each step must be an object")
        text = _clean(s.get("text"), 600)
        if not text:
            raise BadRequest("each step needs a few words on what you will do")
        lane = s.get("lane")
        if lane not in STEP_LANES:
            raise BadRequest("lane must be one of " + ", ".join(STEP_LANES))
        places = [x for x in (s.get("places") or []) if isinstance(x, str) and len(x) <= 300][:20]
        files = [_clean(x, 300) for x in (s.get("files") or []) if isinstance(x, str) and x.strip()][:10]
        sid = s.get("id") if s.get("id") in old else "s%d" % n
        if sid == "s%d" % n:
            n += 1
        keep = old.get(sid) or {}
        out.append({"id": sid, "lane": lane, "text": text, "places": places, "files": files,
                    "task": keep.get("task"), "prints": keep.get("prints") or {}})
    plan = p.get("plan") or {}
    p["plan"] = {"steps": out, "updated": at, "accepted": plan.get("accepted") if out else None, "leave": plan.get("leave") or {}}
    return p


def leave(store, pid, place_id, note, at, undo=False):
    p = next((x for x in store["points"] if x["id"] == pid), None)
    if p is None:
        raise NotFound("unknown point %r" % pid)
    if not isinstance(place_id, str) or not place_id or len(place_id) > 300:
        raise BadRequest("place must be given")
    p.setdefault("plan", {"steps": [], "updated": at, "accepted": None, "leave": {}})
    p["plan"].setdefault("leave", {})
    if undo:
        p["plan"]["leave"].pop(place_id, None)
    else:
        p["plan"]["leave"][place_id] = {"note": _clean(note, 300), "at": at}
    return p


def _covers(sel, place, c):
    """Does a place the plan names (sel) cover a place on the map?"""
    if sel["id"] == place["id"]:
        return True
    if sel.get("repo") and sel.get("repo") == place.get("repo") and sel.get("path") == place.get("path"):
        if sel.get("repo") != c.paper_repo:
            return True                                   # the same code, settings or result file
        a, b = sel.get("line"), sel.get("end_line") or sel.get("line")
        if sel["kind"] in ("section", "table", "figure") and a and b and place.get("line") and a <= place["line"] <= b:
            return True                                   # a line inside the section or table the step changes
    if sel.get("node_id") and sel.get("node_id") == place.get("node_id") and place["kind"] == "line":
        return True
    return False


def _files_of(c, step, places):
    out = []
    for pid in step.get("places") or []:
        p = places.get(pid)
        if p and p.get("repo") and p.get("path") and p["kind"] != "claim":
            out.append((p["repo"], p["path"]))
    for f in step.get("files") or []:
        repo, _, path = f.partition(":") if ":" in f.split("/", 1)[0] else (None, "", f)
        repo = repo or (c.code_repos[0] if c.code_repos else c.paper_repo)
        out.append((repo, path.lstrip("./")))
    return sorted(set(out))


def _downstream(c, starts):
    """What rests on these nodes, nearest first: results, then tables and figures; with each table's sentences and claims."""
    seen, out = set(starts), []
    frontier = list(starts)
    while frontier:
        cur = frontier.pop(0)
        for user, kind in c.rest.get(cur, []):
            if user in seen or user not in c.nodes:
                continue
            seen.add(user)
            out.append((user, cur))
            frontier.append(user)
    return out


def check(c, p, places_list):
    """The plan against the map and the research so far."""
    plan = p.get("plan") or {}
    steps = plan.get("steps") or []
    places = {x["id"]: x for x in places_list}
    leave_ = plan.get("leave") or {}
    if not steps:
        return None
    # 1. not in the plan
    chosen = [x for s in steps for x in (_resolve(c, i, places) for i in (s.get("places") or [])) if x]
    files = {f for s in steps for f in _files_of(c, s, places)}
    missed = []
    for x in places_list:
        if x["lane"] == "claims" or x["id"] in leave_:
            continue
        if any(_covers(sel, x, c) for sel in chosen) or (x.get("repo"), x.get("path")) in files and x.get("repo") != c.paper_repo:
            continue
        missed.append(x)
    # 2. what else moves, per step, in the order it is redone
    moves, all_down = [], set()
    for s in steps:
        starts = set()
        for pid in s.get("places") or []:
            x = places.get(pid)
            if x and x.get("node_id"):
                starts.add(x["node_id"])
        for repo, path in _files_of(c, s, places):
            nid = "file:%s/%s" % (repo, path)
            if nid in c.nodes:
                starts.add(nid)
        rows = []
        for nid in sorted(starts):
            if c.nodes[nid]["kind"] in ("table", "figure"):
                for path, line, code, found in _quoting_lines(c, nid, _table_numbers(c, nid)):
                    lp = _line_place(c, c.paper_repo, path, line, code, "")
                    rows.append({"id": lp["id"], "node_id": None, "name": "%s:%d" % (path, line), "kind": "line", "lane": "writing", "because": c.nodes[nid]["name"],
                                 "quote": _clean(code, 140), "layer": 2, "covered": any(_covers(sel, lp, c) for sel in chosen) or lp["id"] in leave_})
        for nid, because in _downstream(c, starts):
            n = c.nodes[nid]
            if n["kind"] == "asset":
                continue
            all_down.add(nid)
            covered = any(_covers(sel, _node_place(c, nid, ""), c) for sel in chosen) or ("n:" + nid) in leave_
            rows.append({"id": "n:" + nid, "node_id": nid, "name": n["name"], "kind": n["kind"], "lane": NODE_LANE.get(n["kind"], "code"),
                         "because": c.nodes[because]["name"], "layer": LAYER.get(n["kind"], 3), "covered": covered})
            if n["kind"] in ("table", "figure"):
                for path, line, code, found in _quoting_lines(c, nid, _table_numbers(c, nid)):
                    lp = _line_place(c, c.paper_repo, path, line, code, "")
                    rows.append({"id": lp["id"], "node_id": None, "name": "%s:%d" % (path, line), "kind": "line", "lane": "writing", "because": n["name"],
                                 "quote": _clean(code, 140), "layer": 2, "covered": any(_covers(sel, lp, c) for sel in chosen) or lp["id"] in leave_})
        rows.sort(key=lambda r: -r["layer"])
        moves.append({"step": s["id"], "rows": rows})
    # 3. clashes with the research so far
    clashes = []
    mine = {x["node_id"] for x in places_list if x.get("node_id")}
    for s in steps:
        for repo, path in _files_of(c, s, places):
            nid = "file:%s/%s" % (repo, path)
            if nid not in c.nodes or c.nodes[nid]["kind"] not in ("code", "config", "data"):
                continue
            others = [u for u, _ in _downstream(c, {nid}) if c.nodes[u]["kind"] in ("table", "figure") and u not in mine]
            if others:
                names = ", ".join(c.nodes[u]["name"] for u in others)
                clashes.append({"kind": "shared", "step": s["id"], "text": "%s also feeds %s, which this comment is not about. Changing it changes %s too." % (
                    c.nodes[nid]["name"], names, names),
                    "where": [{"repo": repo, "path": path, "line": None, "quote": ""}]})
    # earlier decisions: a commit that decided something (switch, replace, drop...) on a file a step touches, or about what a step
    # talks about (two content words in common)
    from .process import DECISION_RE
    seen_commits, seen_pages = set(), set()
    for s in steps:
        sfiles = set(_files_of(c, s, places))
        snodes = {places[i]["node_id"] for i in s.get("places") or [] if i in places and places[i].get("node_id")}
        wd = wiki_decisions(c, s, sfiles, snodes)
        for path, pg, hit in wd:
            if path in seen_pages:
                continue
            seen_pages.add(path)
            stale = pg.get("state") == "stale"
            clashes.append({"kind": "wiki_decision", "step": s["id"], "wiki": path, "stale": stale,
                            "text": "Your wiki records the decision “%s”%s: %s This step is about the same thing: check that it does not quietly go back on it, or say in the paper why it does." % (
                                pg.get("title"), " (confirmed by you)" if pg.get("state") == "confirmed" else "", _clean(pg.get("summary"), 240) or ""),
                            "where": []})
        if wd:
            continue                     # the wiki's decision pages say what was decided; commit messages are only a guess
        swords = _wordset(s["text"])
        for ev in c.events:
            subj = ev.get("subject") or ""
            if ev.get("kind") != "commit" or not (DECISION_RE.search(subj) or re.search(r"\bswitch", subj, re.I)):
                continue
            cid = (ev.get("id") or "").split(":")[-1][:10]
            if cid in seen_commits:
                continue
            touched = [f.get("path") for f in ev.get("files") or [] if (ev.get("repo"), f.get("path")) in sfiles]
            ewords = _wordset(subj)
            common = sorted(w for w in swords & ewords if len(w) >= 2)
            if not touched and len(common) < 2:
                continue
            seen_commits.add(cid)
            f0 = touched[0] if touched else ((ev.get("files") or [{}])[0].get("path") or "")
            clashes.append({"kind": "decision", "step": s["id"], "text": "On %s you decided “%s” (a commit to %s). This step is about the same thing: check that it does not quietly go back on that decision, or say in the paper why it does." % (
                (ev.get("time") or "")[:10], _clean(subj, 120), f0), "where": [{"repo": ev.get("repo"), "path": f0, "line": None, "quote": ""}], "commit": cid})
    for cl, on in _claims_on(c, all_down | {x["node_id"] for x in chosen if x.get("node_id")}):
        clashes.append({"kind": "claim", "step": None, "text": "%s rests on %s: re-check it after the change (“%s”)." % (
            cl.get("label") or cl.get("short"), c.nodes[on]["name"], _clean(cl.get("text"), 120)), "where": []})
    for g in (c.numbers.get("groups") or []):
        for n in g.get("numbers", []):
            f = (n.get("file") or {}).get("path") if isinstance(n.get("file"), dict) else n.get("file")
            if f and any(c.nodes.get(x, {}).get("loc", {}).get("path") == f for x in all_down):
                clashes.append({"kind": "number", "step": None, "text": "Key number “%s” is read from %s; it will change." % (n.get("label") or n.get("id"), f), "where": []})
    tc = p.get("trace_claude") or {}
    stale = bool(tc) and tc.get("plan_seen") != plan_key(p)
    for n in tc.get("notes") or []:
        clashes.append({"kind": "claude:" + n["kind"], "step": None, "text": n["text"], "where": n.get("where") or [], "stale": stale})
    out = {"missed": missed, "moves": moves, "clashes": clashes, "left": leave_}
    out["digest"] = digest(c, p, places_list, out)
    return out


def _resolve(c, pid, places):
    """A place a step names: one on the map, or a node / paper line from the check (a sentence that quotes a table)."""
    if pid in places:
        return places[pid]
    if pid.startswith("n:") and pid[2:] in c.nodes:
        return _node_place(c, pid[2:], "")
    m = re.match(r"l:([^:]+):(.+):(\d+)$", pid)
    if m:
        return _line_place(c, m.group(1), m.group(2), int(m.group(3)), "", "")
    return None


# ------------------------------------------------------------------ S62: the check, digested (what needs the researcher, per step, folded)
WEAK_WHY = re.compile(r"^(Shares words with the comment|Names )")


def is_weak(x, downstream_ids=()):
    """A place is weak when only words tie it to the comment: no graph path, no number, no claim, and no step reaches it.
    Weak places are folded, never dropped; everything else stays in view."""
    return (x.get("kind") == "line" and x.get("source") == "rules" and not x.get("depth") and bool(WEAK_WHY.match(x.get("why") or ""))
            and x["id"] not in downstream_ids)


def _key(*parts):
    return "k:" + ":".join(str(x or "") for x in parts)[:280]


def digest(c, p, places_list, chk):
    """The same findings as the check, sorted for reading: what needs the researcher (each with a one-line why and the fixes),
    one card per step, and the weak word matches folded. Rules decide what goes where; nothing is dropped."""
    steps = (p.get("plan") or {}).get("steps") or []
    idx = {s["id"]: i + 1 for i, s in enumerate(steps)}
    leave_ = chk["left"]
    places = {x["id"]: x for x in places_list}
    down_ids = {r["id"] for m in chk["moves"] for r in m["rows"]}
    needs, done = [], 0

    def need(key, why, detail, fixes, where=None, kind=""):
        nonlocal done
        if key in leave_:
            done += 1
            return
        needs.append({"key": key, "kind": kind, "why": why, "detail": detail, "fixes": fixes, "where": where or []})

    # earlier decisions
    for x in chk["clashes"]:
        if x["kind"] in ("wiki_decision", "decision"):
            n = idx.get(x["step"])
            title = x.get("wiki") and (c.wiki.get("pages") or {}).get(x["wiki"], {}).get("title")
            what = ("your decision “%s”" % title) if title else "a decision you made in a commit"
            if x.get("stale"):
                what += " (its wiki page is out of date)"
            need(_key("dec", x["step"], x.get("wiki") or x.get("commit")), "To-do %s may go back on %s." % (n, what), x["text"],
                 [{"do": "add_step", "label": "Keep it: add a to-do to explain why", "step": {"lane": "writing", "text": "Say in the paper why this change does not undo the decision%s" % (" “%s”" % title if title else "")}},
                  {"do": "open", "label": "See the decision", "wiki": x.get("wiki"), "where": x.get("where")},
                  {"do": "leave", "label": "Fine as is"}], x.get("where"), "decision")
    # shared settings: one line per step
    by_step = {}
    for x in chk["clashes"]:
        if x["kind"] == "shared":
            by_step.setdefault(x["step"], []).append(x)
    for sid, xs in by_step.items():
        names = sorted({t.strip() for x in xs for t in re.search(r"also feeds (.+?), which", x["text"]).group(1).split(",")})
        tnodes = {k for k, v in c.nodes.items() if v["name"] in names and v["kind"] in ("table", "figure")}
        rqs = sorted({cl.get("label") or cl["id"] for cl, _ in _claims_on(c, tnodes)})
        files = [x["where"][0]["path"] for x in xs]
        tabs = " and ".join(names)
        need(_key("shared", sid, ",".join(names)), "To-do %s also changes %s%s, which the comment isn't about." % (idx.get(sid), tabs, " (%s)" % ", ".join(rqs) if rqs else ""),
             "%s feed%s %s too, so those numbers move as well." % (" and ".join(files), "s" if len(files) == 1 else "", tabs),
             [{"do": "add_step", "label": "Add a to-do to redo %s" % tabs, "step": {"lane": "experiments", "text": "Re-run and re-check %s after the shared change" % tabs}},
              {"do": "leave", "label": "Fine, intended"}], [x["where"][0] for x in xs], "shared")
    # sentences that quote a number that will change, not in any step
    quotes, taken = {}, set()
    for m in reversed(chk["moves"]):         # the last step that changes a table is where its sentences get fixed
        for r in m["rows"]:
            if r["kind"] == "line" and not r["covered"] and r["id"] not in leave_ and r["id"] not in taken:
                taken.add(r["id"])
                quotes.setdefault((m["step"], r["because"]), []).append(r)
    seen_q = set()
    for (sid, because), rs in sorted(quotes.items(), key=lambda kv: idx.get(kv[0][0], 0)):
        rs = [r for r in rs if r["id"] not in seen_q]
        if not rs:
            continue
        seen_q.update(r["id"] for r in rs)
        bnode = next((k for k, v in c.nodes.items() if v["name"] == because), None)
        nums = sorted({n for r in rs for n in _NUM.findall(r.get("quote") or "")} & (_table_numbers(c, bnode) if bnode else set()))
        lines = ", ".join(r["name"] for r in rs)
        need(_key("num", sid, because), "%s repeat%s numbers from %s, which will change, and no to-do updates %s." % (
                 lines, "s" if len(rs) == 1 else "", because, "it" if len(rs) == 1 else "them"),
             "To-do %s changes %s; %s quote%s %s from it." % (idx.get(sid), because, "this sentence" if len(rs) == 1 else "these sentences",
                                                         "s" if len(rs) == 1 else "", ", ".join(nums) or "numbers"),
             [{"do": "add_places", "label": "Add to to-do %s" % idx.get(sid), "step_id": sid, "places": [r["id"] for r in rs]},
              {"do": "leave", "label": "Leave as is", "places": [r["id"] for r in rs]}],
             [{"repo": c.paper_repo, "path": r["name"].rsplit(":", 1)[0], "line": int(r["name"].rsplit(":", 1)[1]), "quote": r.get("quote")} for r in rs], "number")
    for x in chk["clashes"]:
        if x["kind"] == "number":
            need(_key("key", x["text"]), x["text"], "", [{"do": "leave", "label": "Seen"}], [], "number")
    # places the comment points to that no step changes and no step reaches (strong ones only)
    strong = [x for x in chk["missed"] if not is_weak(x, down_ids) and x["id"] not in down_ids]
    weak = [x for x in chk["missed"] if is_weak(x, down_ids)]
    if strong:
        names = ", ".join(x["name"] for x in strong[:4]) + (" and %d more" % (len(strong) - 4) if len(strong) > 4 else "")
        need(_key("miss", ",".join(sorted(x["id"] for x in strong))), "No to-do changes %s, which %s tied to the comment." % (names, "is" if len(strong) == 1 else "are"),
             "Add each to a to-do, or leave it as is.", [{"do": "places", "places": [x["id"] for x in strong]}], [], "missed")
    # what Claude noted
    for x in chk["clashes"]:
        if x["kind"].startswith("claude:"):
            need(_key("cl", x["text"][:80]), "Claude: " + _clean(x["text"], 140) + (" (written before your last change)" if x.get("stale") else ""), x["text"],
                 [{"do": "leave", "label": "Seen"}], x.get("where"), "claude")
    # one card per step
    cards = []
    for s in steps:
        m = next((m for m in chk["moves"] if m["step"] == s["id"]), {"rows": []})
        rows = [r for r in m["rows"] if r["kind"] != "line"]
        lines = [r for r in m["rows"] if r["kind"] == "line"]
        count = {}
        for r in rows:
            k = {"run": "run", "result": "result", "table": "table", "figure": "figure"}.get(r["kind"], "code file")
            count[k] = count.get(k, 0) + 1
        if lines:
            count["paper line"] = len(lines)
        nids = {r["node_id"] for r in rows if r.get("node_id")}
        rech = [(cl.get("label") or cl.get("short") or cl["id"]) for cl, _ in _claims_on(c, nids)]
        watch = [n["why"] for n in needs if n["key"].split(":")[2:3] == [s["id"]]]
        cards.append({"step": s["id"], "n": idx[s["id"]], "text": s["text"],
                      "changes": [(_resolve(c, i, places) or {}).get("name") or i for i in s.get("places") or []] + list(s.get("files") or []),
                      "moves": count, "rows": m["rows"], "todo": [r for r in rows if not r["covered"] and r["kind"] in ("table", "figure")],
                      "recheck": sorted(set(rech)), "watch": len(watch)})
    return {"needs": needs, "resolved": done, "cards": cards, "weak": weak, "total": len(places_list),
            "files": len({f for s in steps for f in _files_of(c, s, places)})}


# ------------------------------------------------------------------ accepting the plan and following it
def _write_tasks(store, tasks, c, p, at, reopen=False):
    """One task per step, in the plan's order. A step keeps its task; the files of a step are fingerprinted once, when they enter the
    plan. reopen: accepting again brings back a dropped task; editing the plan does not."""
    plan = p["plan"]
    places = {x["id"]: x for x in where_it_lands(c, p) + ((p.get("trace_claude") or {}).get("places") or [])}
    rv = next((r for r in store["reviews"] if r["id"] == p["review"]), {})
    who = rv.get("reviewer") or "Feedback"
    bid = "fb-" + p["review"]
    if not any(b["id"] == bid for b in tasks["batches"]):
        tasks["batches"].append({"id": bid, "source": who, "created": at, "text": ""})
    for k, s in enumerate(plan["steps"]):
        old = {} if reopen else s.get("prints") or {}
        keys = ["%s:%s" % f for f in _files_of(c, s, places)]
        s["prints"] = {key: old[key] if key in old else c.fingerprint(*key.split(":", 1)) for key in keys}
        t = next((x for x in tasks["tasks"] if x["id"] == s.get("task")), None)
        text = ("%s %s (step %d of %d): %s" % (who, _label(p), k + 1, len(plan["steps"]), s["text"]))[:1000]
        targets, tseen = [], set()
        for i in s.get("places") or []:
            x = places.get(i)
            if not x:
                continue
            nid = x.get("node_id") or ("file:%s/%s" % (x.get("repo"), x.get("path")) if x.get("repo") and x.get("path") else None)
            if nid in c.nodes and nid not in tseen:
                tseen.add(nid)
                targets.append({"node_id": nid, "name": c.nodes[nid]["name"], "kind": c.nodes[nid]["kind"], "why": "plan"})
        if t is None:
            tid = "t%d" % (1 + max([int(x["id"][1:]) for x in tasks["tasks"] if x["id"][1:].isdigit()] or [0]))
            tasks["tasks"].append({"id": tid, "batch": bid, "text": text, "state": "open", "created": at, "done_at": None, "note": "",
                                   "targets": targets, "claims": [], "point": p["id"], "step": s["id"]})
            s["task"] = tid
        else:
            t["text"] = text
            t["targets"] = targets if reopen else targets + [x for x in t["targets"] if x.get("why") != "plan" and x["node_id"] not in tseen]
            if reopen and t["state"] == "dropped":
                t["state"], t["done_at"] = "open", None


def sync_tasks(store, tasks, ctx, p, at):
    """S82: once a plan is accepted, its steps and Tasks are one list. A new step becomes a task, a changed step changes its task, and
    the open task of a removed step is dropped. ctx: a function that gives the Ctx. Returns True when the tasks changed."""
    plan = p.get("plan") or {}
    kept = {s.get("task") for s in plan.get("steps") or []}
    gone = [t for t in tasks["tasks"] if t.get("point") == p["id"] and t.get("step") and t["state"] == "open" and t["id"] not in kept]
    for t in gone:
        t["state"], t["done_at"] = "dropped", at
    if plan.get("accepted"):
        _write_tasks(store, tasks, ctx(), p, at)
        return True
    if p["state"] == "accepted" and not p.get("reply_ok") and any(t.get("point") == p["id"] and t.get("step") for t in tasks["tasks"]):       # the last to-do was removed: the issue waits for an answer again
        p["state"], p["decided"], p["action"] = "open", None, None
    return bool(gone)


def accept_plan(store, tasks, c, pid, at):
    """Every step becomes a task, in the plan's order; each step's files are fingerprinted so later scans can tell what changed."""
    p = next((x for x in store["points"] if x["id"] == pid), None)
    if p is None:
        raise NotFound("unknown point %r" % pid)
    plan = p.get("plan") or {}
    if not plan.get("steps"):
        raise BadRequest("write at least one step before accepting the plan")
    _write_tasks(store, tasks, c, p, at, reopen=not plan.get("accepted"))
    plan["accepted"] = at
    p["state"], p["decided"] = "accepted", at
    if not p.get("action"):
        lanes = {s["lane"] for s in plan["steps"]}
        p["action"] = "experiment" if "experiments" in lanes else ("clarify" if lanes == {"reply"} else "revise")
    return p


def _label(p):
    return {"weakness": "W", "question": "Q", "limitation": "L"}.get(p.get("part"), "#") + str(p.get("n") or "")


def progress(c, p, tstate):
    """Per accepted step: which of its files changed since the plan was accepted, and its task's state."""
    plan = p.get("plan") or {}
    if not plan.get("accepted"):
        return None
    out = []
    for s in plan.get("steps") or []:
        changed, same = [], []
        for key, fp in (s.get("prints") or {}).items():
            repo, _, path = key.partition(":")
            now = c.fingerprint(repo, path)
            (changed if now != fp else same).append(path)
        ts = tstate.get(s.get("task"))
        out.append({"step": s["id"], "changed": changed, "same": same, "task": s.get("task"), "task_state": ts,
                    "state": ts if ts in ("done", "dropped") else "no task" if ts is None else ("changed" if changed else ("reply" if s["lane"] == "reply" else "not yet"))})
    return out


def view_point(c, p, tstate):
    rules = where_it_lands(c, p)
    tc = p.get("trace_claude") or {}
    ids = {x["id"] for x in rules}
    places = rules + [x for x in tc.get("places") or [] if x["id"] not in ids]
    lanes = [{"id": k, "label": w, "places": [x for x in places if x["lane"] == k]} for k, w in LANES]
    wpages, prem = wiki_pages_for(c, p, places), premise_view(c, p)
    return {"lanes": lanes, "count": len(places), "check": check(c, p, places), "progress": progress(c, p, tstate),
            "claude_at": tc.get("at"), "plan_key": plan_key(p),
            "wiki": {"built": bool((c.wiki or {}).get("pages")), "pages": wpages, "premise": prem},
            "evidence": evidence(c, places, wpages, prem)}


# ------------------------------------------------------------------ S63: evidence to write an answer with
def _src_of(c, x):
    if x.get("kind") == "wiki":
        return "wiki"
    if x.get("lane") == "claims":
        return "claim"
    if x.get("repo") == c.paper_repo:
        return "paper"
    return "result" if x.get("lane") == "experiments" else "code"


def evidence(c, places, wpages, prem):
    """What the researcher can cite in an answer, strongest first: the quotes Claude's premise verdicts rest on (checked), places
    the rules can prove (named, on a path, quoting a number, a claim), the wiki pages about the point, then word-only matches.
    Each has a short name to cite it by: [@name] in the answer."""
    out, seen, names = [], set(), set()

    def add(e):
        if e["id"] in seen:
            return
        seen.add(e["id"])
        base, k = e["name"], 2
        while e["name"] in names:
            e["name"], k = "%s (%d)" % (base, k), k + 1
        names.add(e["name"])
        out.append(e)
    for it in (prem or {}).get("items") or []:
        if it.get("verdict") in ("stale", "unknown"):
            continue
        for w in it.get("where") or []:
            if not w.get("path") or not w.get("line"):
                continue
            repo = w.get("repo") or c.paper_repo
            add({"id": "l:%s:%s:%d" % (repo, w["path"], w["line"]), "name": "%s:%d" % (w["path"].rsplit("/", 1)[-1], w["line"]),
                 "src": "paper" if repo == c.paper_repo else "code", "repo": repo, "path": w["path"], "line": w["line"],
                 "quote": _clean(w.get("quote"), 200), "why": "Claude checked it for: “%s”" % _clean(it.get("premise"), 120), "strong": True})
    weak = []
    for x in places:
        if x.get("kind") == "wiki":
            continue
        e = {"id": x["id"], "name": x["name"], "src": _src_of(c, x), "repo": x.get("repo"), "path": x.get("path"), "line": x.get("line"),
             "node_id": x.get("node_id"), "claim_id": x.get("claim_id"), "quote": _clean(x.get("quote"), 200), "why": x.get("why"),
             "strong": not is_weak(x)}
        (add if e["strong"] else weak.append)(e)
    for pg in wpages:
        add({"id": "w:" + pg["path"], "name": pg.get("title") or pg["path"], "src": "wiki", "wiki": pg["path"], "type": pg.get("type"),
             "quote": _clean(pg.get("summary"), 220), "why": pg.get("why"), "state": pg.get("state"), "strong": True})
    for e in weak:
        add(e)
    return out[:40]


BRIEF_PAGE = 45000        # characters of one page of the brief: under the 60,000 one MCP answer may hold
RULES_SHOWN = 30


def _brief_points(store, c):
    """Every open point as Claude reads it. The review's words are whole; the files a script merely imports are only counted, and a long
    list of places says how many it leaves out."""
    from . import reviews as rv
    who = {r["id"]: r["reviewer"] for r in store["reviews"]}
    for p in store["points"]:
        if p["state"] == "dismissed" or p["part"] in ("summary", "strength"):
            continue
        pl = where_it_lands(c, p)
        found = [x for x in pl if x.get("edge") != "imports"]
        more = [w for n, w in ((len(pl) - len(found), "files only imported by the scripts above"), (max(0, len(found) - RULES_SHOWN), "more places")) if n for w in ["%d %s" % (n, w)]]
        yield {"id": p["id"], "review": p["review"], "from": who.get(p["review"], ""),
               "parts": [{"label": x["label"], "text": x["text"]} for x in rv.point_parts(p)], "title": p.get("title"), "issue_by": p.get("issue_by"),
               "rules_found": ["%s: %s%s" % (LANE_WORD[x["lane"]], x["name"], (" (%s)" % x["why"]) if x["why"] else "") for x in found[:RULES_SHOWN]],
               "rules_not_listed": ", ".join(more),
               "plan": [{"lane": s["lane"], "text": s["text"]} for s in (p.get("plan") or {}).get("steps") or []],
               "wiki_pages": [{"path": w["path"], "type": w["type"], "title": w["title"], "summary": w["summary"], "state": w["state"]}
                              for w in wiki_pages_for(c, p, pl)]}


def brief(store, c, page=1, per=24000):
    """What Claude reads, in pages: the guide and every point of every review first (as many pages as they need), then the paper."""
    from . import reviews as rv
    files = ["%s:%s" % (r, f) for r, f, _ in c.files()][:300]
    pages, size = [[]], len(GUIDE) + sum(len(f) + 2 for f in files)
    for pt in _brief_points(store, c):
        n = len(json.dumps(pt, ensure_ascii=False, indent=1)) + 60
        if size + n > BRIEF_PAGE:
            pages.append([])
            size = 0
        pages[-1].append(pt)
        size += n
    page, total = max(1, int(page or 1)), sum(len(x) for x in pages)
    first = page == 1
    out = {"guide": GUIDE if first else "", "points": pages[page - 1] if page <= len(pages) else [], "points_total": total, "points_pages": len(pages),
           "code_files": files if first else [], "paper": "", "page": page, "next_page": page + 1}
    if page < len(pages):
        return out
    if page > len(pages):
        text, nxt = rv.paper_text(c.P, page - len(pages), per)
        return dict(out, paper=text, next_page=nxt and len(pages) + nxt)
    return dict(out, next_page=page + 1 if rv.paper_text(c.P, 1, per)[0] else None)
