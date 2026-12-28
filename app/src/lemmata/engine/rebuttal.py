"""S71: Rebuttal mode on the Feedback page. Reviews come in as text files; for each issue the researcher thinks it through with
a private notes pad, questions Lemmata asks, and evidence in three groups (what the comment affects, writing in the paper that
can be reused, details that are in the code but not in the paper); then Lemmata compiles the answers into Markdown with LaTeX
math as OpenReview takes it, and lists every change it made and everything that needs the researcher.

Founder, 2026-12-21: "Lemmata can verify which parts are affected, where I can use the existing writing, or even find details
that are located in the github, but not in the paper ... I want to use Lemmata as a thinking assistant, not doing it for me.
Also, I should be able to write down notes freely."

ADR-016 ("Use AI, not depend on it"): nothing here writes reply text. Rules find, compile and check; the researcher's own Claude
may only ask follow-up questions the reviewer could ask ("Challenge my reply"), never rewrite. Notes are never compiled and never
sent to Claude.

OpenReview (docs.openreview.net, read 2026-12-21): comment fields take Markdown and TeX math in $...$ and $$...$$ (MathJax, math
mode only); in Markdown fields backslashes and word-edge underscores in math must be escaped; a "<" in math needs spaces round
it; the default comment field takes 5,000 characters.
"""
import hashlib
import math
import re

from . import reviews as reviewsmod
from . import texout
from .errors import BadRequest, NotFound

LIMIT = 5000
LINKS = ("drop", "words")
NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
             "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "fifty": 50, "hundred": 100}
MAX_NOTES, MAX_OPENING, MAX_GENERAL = 20000, 3000, 5000
CONFIG_EXT = (".yaml", ".yml", ".toml", ".json", ".cfg", ".ini", ".conf", ".env")
_KV = re.compile(r"^\s*([A-Za-z_][\w.\-]{1,60})\s*[:=]\s*([^#\n]{1,60}?)\s*(?:#.*)?$")
_ARG = re.compile(r"add_argument\(\s*['\"]--?([\w\-]{2,40})['\"][^)]*?default\s*=\s*([^,)]{1,40})")
_CONST = re.compile(r"^([A-Z][A-Z0-9_]{2,40})\s*=\s*(-?\d[\d.e\-]*|['\"][\w\-.]{1,30}['\"]|True|False)\s*(?:#.*)?$")
_STOPKEY = set("name path dir file root url host port type mode version id key log debug verbose output input out data cache tmp".split())


def _clean(s, n):
    return " ".join(str(s or "").split())[:n]


# ------------------------------------------------------------------ settings, notes, opening lines (the researcher's own words)
def settings(store):
    s = store.setdefault("rebuttal", {})
    s.setdefault("venue", "")
    s.setdefault("closes", "")
    s.setdefault("limit", LIMIT)
    s.setdefault("links", "drop")
    s.setdefault("general", "")
    s.setdefault("escape", True)
    return s


def set_settings(store, body):
    s = settings(store)
    if "venue" in body:
        s["venue"] = _clean(body["venue"], 120)
    if "closes" in body:
        v = _clean(body["closes"], 25)
        if v and not re.match(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?)?$", v):
            raise BadRequest("closes must be a date like 2027-01-13 or 2027-01-13T08:59+09:00")
        s["closes"] = v
    if "limit" in body:
        try:
            n = int(body["limit"])
        except (TypeError, ValueError):
            raise BadRequest("limit must be a whole number of characters")
        if not 500 <= n <= 100000:
            raise BadRequest("limit must be between 500 and 100000 characters")
        s["limit"] = n
    if "links" in body:
        if body["links"] not in LINKS:
            raise BadRequest("links must be one of " + ", ".join(LINKS))
        s["links"] = body["links"]
    if "escape" in body:
        if not isinstance(body["escape"], bool):
            raise BadRequest("escape must be true or false")
        s["escape"] = body["escape"]
    if "general" in body:
        if not isinstance(body["general"], str) or len(body["general"]) > MAX_GENERAL:
            raise BadRequest("the general comment must be text of at most %d characters" % MAX_GENERAL)
        s["general"] = body["general"].strip()
    if "opening" in body:
        r = next((x for x in store["reviews"] if x["id"] == body.get("review")), None)
        if r is None:
            raise NotFound("unknown review %r" % body.get("review"))
        if not isinstance(body["opening"], str) or len(body["opening"]) > MAX_OPENING:
            raise BadRequest("the opening must be text of at most %d characters" % MAX_OPENING)
        r["opening"] = body["opening"].strip()
    return s


def set_notes(store, pid, text, at):
    """The researcher's notes on one issue. Free text, kept as written; never compiled, never in a brief for Claude."""
    p = next((x for x in store["points"] if x["id"] == pid), None)
    if p is None:
        raise NotFound("unknown point %r" % pid)
    if not isinstance(text, str) or len(text) > MAX_NOTES:
        raise BadRequest("notes must be text of at most %d characters" % MAX_NOTES)
    p["notes"] = text
    p["notes_at"] = at
    return p


# ------------------------------------------------------------------ the paper as words (for "is this in the paper?")
def _paper_lines(c):
    P = c.P
    return [] if P is None else [ln for ln in P.lines if ln.code.strip()]


def _words(t):
    low = (t or "").lower().replace("_", " ").replace("-", " ")
    return set(re.findall(r"[a-z][a-z0-9]{1,}", low))


def _stem(w):
    return re.sub(r"(?:isation|ization|ations|ation|ings|ing|ed|es|s)$", "", w) if len(w) > 4 else w


def _value_forms(v):
    """How a value may be printed: 3 -> {"3", "three"}; 0.50 -> {"0.50", "0.5"}; f1_point_adjusted -> the words."""
    v = v.strip().strip("'\"")
    out = {v.lower()}
    try:
        f = float(v)
        out.add(("%g" % f).lower())
        if f == int(f):
            out |= {w for w, n in NUM_WORDS.items() if n == int(f)}
    except ValueError:
        pass
    return out


def _in_paper(c, key, value, cache):
    """-> "yes" (a paper line names the key and states the value), "key" (the key is named, never with this value) or "no"."""
    if (key, value) in cache:
        return cache[(key, value)]
    if "lines" not in cache:
        cache["lines"] = [(ws, {_stem(w) for w in ws}, ln.code.lower()) for ln in _paper_lines(c) for ws in [_words(ln.code)]]
    kstems = {_stem(w) for w in _words(key) if w not in _STOPKEY and len(w) > 2}
    forms = [re.compile(r"(?<![\w.])%s(?![\w])" % re.escape(f)) for f in _value_forms(value) if f]
    vwords = _words(value)
    said = "no"
    for ws, st, low in cache["lines"]:
        if kstems and not (kstems & st):
            continue
        if kstems:
            said = "key"
        if any(f.search(low) for f in forms) or (len(vwords) > 1 and vwords <= ws):
            said = "yes"
            break
    cache[(key, value)] = said
    return said


# ------------------------------------------------------------------ evidence: only in the repo
def config_facts(c):
    """Settings the code repositories state: key: value lines in configuration files, argparse defaults, UPPER_CASE constants."""
    if getattr(c, "_rb_facts", None) is not None:
        return c._rb_facts
    out = []
    for repo, path, lines in c.files():
        low = path.lower()
        cfg = low.endswith(CONFIG_EXT)
        py = low.endswith(".py")
        if not (cfg or py) or "/test" in "/" + low:
            continue
        for i, line in enumerate(lines[:3000], 1):
            m = None
            if cfg:
                m = _KV.match(line.replace('"', "").replace(",", "")) if not line.lstrip().startswith(("#", ";", "//", "[")) else None
            elif py:
                m = _ARG.search(line) or _CONST.match(line)
            if not m:
                continue
            key, val = m.group(1), m.group(2).strip().strip("'\"")
            if not val or val in ("{", "[", "|", ">") or len(val) > 40:
                continue
            out.append({"repo": repo, "path": path, "line": i, "key": key, "value": val, "text": line.strip()[:200]})
    c._rb_facts = out
    return out


def repo_only(c, p, places, k=6):
    """Settings in the code that bear on this issue and that the paper never states. A setting bears on the issue when its file is
    one of the places the issue lands on, or when the setting's name shares a word with what the reviewer wrote."""
    ask = " ".join([p.get("text") or "", p.get("ask") or "", p.get("title") or ""] + [x.get("text") or "" for x in p.get("parts") or []])
    istems = {_stem(w) for w in _words(ask) if len(w) > 3}
    files = {(x.get("repo"), x.get("path")) for x in places if x.get("path") and x.get("repo") != c.paper_repo}
    if getattr(c, "_rb_said", None) is None:      # S77: what the paper says about each setting, asked once for all issues
        c._rb_said = {}
    cache, out, seen = c._rb_said, [], set()
    for f in config_facts(c):
        kst = {_stem(w) for w in _words(f["key"]) if w not in _STOPKEY and len(w) > 2}
        near = (f["repo"], f["path"]) in files
        if not near and not (kst & istems):
            continue
        sig = (f["key"].lower(), f["value"].lower())
        if sig in seen:
            continue
        hit = _in_paper(c, f["key"], f["value"], cache)
        if hit == "yes":
            continue
        seen.add(sig)
        why = ("The paper mentions %s but never says %s." % (f["key"].replace("_", " "), f["value"]) if hit == "key"
               else "The paper never states %s = %s." % (f["key"], f["value"]))
        out.append((0 if near else 1, 0 if hit == "key" else 1, {
            "id": "r:%s:%s:%d" % (f["repo"], f["path"], f["line"]), "name": "%s:%d" % (f["path"].rsplit("/", 1)[-1], f["line"]),
            "src": "code", "group": "repo", "repo": f["repo"], "path": f["path"], "line": f["line"], "quote": f["text"],
            "why": why, "strong": True}))
    out.sort(key=lambda t: (t[0], t[1]))
    return [x[2] for x in out[:k]]


# ------------------------------------------------------------------ evidence: writing you can reuse
_SKIP_LINE = re.compile(r"^\s*\\(?:title|author|maketitle|begin|end|label|caption|includegraphics|centering|toprule|midrule|bottomrule|hline|item\s*$|section|subsection|input|usepackage|documentclass)")


def reusable(c, p, skip=(), k=4):
    """Sentences of the paper that already say part of what the reviewer asks about, rarest shared words first (at least two words
    shared). Places already listed as affected are left out, so each group says something new."""
    import math
    ask = " ".join([p.get("text") or "", p.get("ask") or "", p.get("title") or ""] + [x.get("text") or "" for x in p.get("parts") or []])
    istems = {_stem(w) for w in _words(ask) if len(w) > 3} - {"paper", "author", "result", "section", "table", "figure", "show", "would", "could", "also"}
    if not istems:
        return []
    P = c.P
    lines = [ln for ln in _paper_lines(c) if len(ln.code.strip()) >= 40 and not _SKIP_LINE.match(ln.code.strip()) and ln.code.count("&") < 2]
    sets = [(ln, {_stem(w) for w in _words(ln.code)}) for ln in lines]
    df = {}
    for _ln, st in sets:
        for w in st & istems:
            df[w] = df.get(w, 0) + 1
    n = max(len(sets), 1)
    scored = []
    for ln, st in sets:
        shared = st & istems
        if len(shared) < 2 or "%s:%d" % (ln.path.rsplit("/", 1)[-1], ln.no) in skip:
            continue
        scored.append((-sum(math.log(1 + n / df[w]) for w in shared), len(shared), ln))
    scored.sort(key=lambda t: t[0])
    out = []
    for _s, ns, ln in scored[:k]:
        md, _ch, _pr = to_markdown(ln.code.strip(), {"macros": macros(P), "labels": _labels(P), "bib": {}, "escape": False})
        out.append({"id": "u:%s:%s:%d" % (P.repo, ln.path, ln.no), "name": "%s:%d" % (ln.path.rsplit("/", 1)[-1], ln.no), "src": "paper",
                    "group": "reuse", "repo": P.repo, "path": ln.path, "line": ln.no, "quote": _clean(ln.code, 300), "markdown": md.strip(),
                    "why": "Shares %d words with what they ask." % ns, "strong": True})
    return out


# ------------------------------------------------------------------ questions to think about (rules; never an answer)
_EXP_SENT = re.compile(r"\b(?:re-?run|run|rerun|experiment|ablation|sweep|evaluate|train)\b", re.I)


def questions(c, p, places, ev, repo, reuse, sett, others, now=None):
    """Questions for the researcher, from what Lemmata found. Each says why it is asked and what to open. Lemmata asks; it never
    suggests a sentence."""
    out = []
    a = (p.get("answer") or {}).get("text") or ""
    cited = {m.group(1).strip() for m in re.finditer(r"\[@([^\]\n]{1,160})\]", a)}
    tabs = [x for x in places if x.get("lane") == "tables"]
    if tabs:
        res = [x for x in places if x.get("lane") == "experiments"]
        out.append({"q": "Which tables and figures show what this issue is about?",
                    "why": ", ".join(x["name"] for x in tabs[:4]) + ((" (reading " + ", ".join(x["name"] for x in res[:2]) + ")") if res else "") + ".",
                    "show": [x["id"] for x in tabs[:4]]})
    cl = [x for x in places if x.get("lane") == "claims"]
    if cl:
        out.append({"q": "If these numbers change, which claims change with them?",
                    "why": "; ".join(_clean(x.get("name"), 80) for x in cl[:3]) + ".", "show": [x["id"] for x in cl[:3]]})
    for it in ((p.get("premise") or {}).get("items") or [])[:4]:
        if it.get("verdict") == "conflicts":
            out.append({"q": "Your research says otherwise about “%s”. Is the reviewer wrong, or does the paper not say it clearly?" % _clean(it.get("premise"), 120),
                        "why": _clean(it.get("why"), 200) or "Claude found files that disagree with this premise.", "show": []})
        elif it.get("verdict") == "addressed":
            out.append({"q": "The research already answers “%s”. Why did the reviewer not find it?" % _clean(it.get("premise"), 120),
                        "why": _clean(it.get("why"), 200) or "A reader may have missed where the paper says it.", "show": []})
    writ = [x for x in places if x.get("lane") == "writing" and x.get("repo") == c.paper_repo and not str(x.get("id", "")).startswith("w:")]
    if a and len(writ) >= 2:
        names = {x["name"] for x in writ}
        k = len(names & cited)
        if k < len(names):
            out.append({"q": "%d places in the paper are about this; your answer names %d. Do the others need to change too?" % (len(names), k),
                        "why": ", ".join(sorted(names - cited)[:4]) + ".", "show": [x["id"] for x in writ if x["name"] not in cited][:4]})
    if p.get("ikind") == "experiment":
        if not a:
            days = _days_left(sett.get("closes"), now)
            out.append({"q": "They ask for an experiment. Will you run it before the rebuttal closes%s, or explain why not?" % (" (%d days)" % days if days is not None else ""),
                        "why": "Decide this before you write the answer.", "show": []})
        elif not _EXP_SENT.search(a):
            out.append({"q": "They ask for an experiment. Your answer does not say whether you will run one.", "why": "A reviewer reads silence as no.", "show": []})
    if repo:
        out.append({"q": "%d setting%s in the code %s not in the paper. Should the paper or your reply state %s?" % (len(repo), "" if len(repo) == 1 else "s", "is" if len(repo) == 1 else "are", "it" if len(repo) == 1 else "them"),
                    "why": ", ".join("%s: %s" % (x["quote"].split(":")[0].split("=")[0].strip()[:30], _value_of(x)) for x in repo[:3]) + ".", "show": [x["id"] for x in repo[:3]]})
    if reuse and a and not any(x["name"] in cited for x in reuse):
        out.append({"q": "The paper already has sentences close to this question. Can you point to them instead of writing new ones?",
                    "why": ", ".join(x["name"] for x in reuse[:3]) + ".", "show": [x["id"] for x in reuse[:3]]})
    for o in others[:2]:
        out.append({"q": "%s asks something close (%s). One answer for both?" % (o["reviewer"], o["label"]), "why": "“%s”" % _clean(o["title"], 100), "show": [], "point": o["id"]})
    return out[:8]


def _value_of(e):
    q = e.get("quote") or ""
    m = re.search(r"default\s*=\s*([^,)]+)", q) or re.search(r"[:=]\s*(.+)$", q)
    return _clean(m.group(1).split("#")[0].strip().strip("'\""), 30) if m else ""


def _days_left(closes, now):
    if not closes or not now:
        return None
    try:
        import datetime as dt
        a = dt.date.fromisoformat(closes[:10])
        b = dt.date.fromisoformat(now[:10])
        return (a - b).days
    except ValueError:
        return None


def similar_issues(points, reviews):
    """Issues of different reviewers that ask about the same thing: many shared words in title, ask and text."""
    by = {r["id"]: r for r in reviews}
    sets = {}
    for p in points:
        if p["part"] in ("summary", "strength") or p.get("state") == "dismissed" or (by.get(p["review"]) or {}).get("source", "reviewer") != "reviewer":
            continue
        t = " ".join([p.get("title") or "", p.get("ask") or "", p.get("text") or ""])
        sets[p["id"]] = (p, {_stem(w) for w in _words(t) if len(w) > 3})
    out = {}
    ids = list(sets)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            pa, sa = sets[a]
            pb, sb = sets[b]
            if pa["review"] == pb["review"] or not sa or not sb:
                continue
            j = len(sa & sb) / float(len(sa | sb))
            if j >= 0.3 and len(sa & sb) >= 4:
                for x, y in ((pa, pb), (pb, pa)):
                    out.setdefault(x["id"], []).append({"id": y["id"], "reviewer": by[y["review"]]["reviewer"], "label": y.get("label") or "",
                                                        "title": y.get("title") or y.get("text") or "", "score": j})
    for v in out.values():
        v.sort(key=lambda o: -o["score"])
    return out


def point_view(c, p, places, ev, sett, others, now=None):
    """The rebuttal side of one issue: the evidence in three groups, the questions, the challenge and its freshness."""
    repo = repo_only(c, p, places)
    reuse = reusable(c, p, {e.get("name") for e in ev if e.get("strong")})
    a = p.get("answer") or {}
    ch = p.get("challenge") or None
    if ch:
        ch = dict(ch, stale=ch.get("answer_key") != _akey(a.get("text")))
    return {"affected": [e for e in ev if e.get("strong")], "weak": [e for e in ev if not e.get("strong")], "repo": repo, "reuse": reuse,
            "questions": questions(c, p, places, ev, repo, reuse, sett, others, now), "challenge": ch,
            "chars": len(a.get("text") or "")}


def _akey(t):
    return hashlib.sha1((t or "").strip().encode("utf-8")).hexdigest()[:12]


# ------------------------------------------------------------------ LaTeX -> OpenReview Markdown
_NEWCMD = re.compile(r"\\(?:re)?newcommand\*?\s*\{?\\([A-Za-z]+)\}?\s*(?:\[(\d)\])?\s*(?:\[[^\]]*\])?\s*\{")
_DEF = re.compile(r"\\def\s*\\([A-Za-z]+)\s*\{")
_MATHOP = re.compile(r"\\DeclareMathOperator\*?\s*\{\\([A-Za-z]+)\}\s*\{([^}]*)\}")


def _balanced(s, i):
    """s[i] == '{' -> (inside, index after the closing brace) or (None, i)."""
    if i >= len(s) or s[i] != "{":
        return None, i
    d = 0
    for j in range(i, len(s)):
        ch = s[j]
        if ch == "\\":
            continue
        if ch == "{" and (j == 0 or s[j - 1] != "\\"):
            d += 1
        elif ch == "}" and (j == 0 or s[j - 1] != "\\"):
            d -= 1
            if d == 0:
                return s[i + 1:j], j + 1
    return None, i


def macros(P):
    """The paper's own macros: name -> (number of arguments, body). From \\newcommand, \\renewcommand, \\def, \\DeclareMathOperator."""
    if P is None:
        return {}
    if getattr(P, "_rb_macros", None) is not None:
        return P._rb_macros
    out = {}
    text = "\n".join(ln.code for ln in P.lines if "\\newcommand" in ln.code or "\\renewcommand" in ln.code or "\\def" in ln.code or "\\DeclareMathOperator" in ln.code)
    for m in _NEWCMD.finditer(text):
        body, _e = _balanced(text, m.end() - 1)
        if body is not None and len(body) <= 300:
            out[m.group(1)] = (int(m.group(2) or 0), body)
    for m in _DEF.finditer(text):
        body, _e = _balanced(text, m.end() - 1)
        if body is not None and len(body) <= 300 and "#" not in body:
            out[m.group(1)] = (0, body)
    for m in _MATHOP.finditer(text):
        out[m.group(1)] = (0, "\\operatorname{%s}" % m.group(2))
    P._rb_macros = out
    return out


KIND_WORD = {"table": "Table", "figure": "Figure", "equation": "Eq.", "section": "Section"}


def _labels(P):
    """label -> (kind, number) from the paper's own numbering."""
    if P is None:
        return {}
    if getattr(P, "_rb_labels", None) is not None:
        return P._rb_labels
    out = {}
    for lab, (k, _idx) in (getattr(P, "labels", None) or {}).items():
        u = P.units[k] if k is not None and k < len(P.units) else None
        if u is not None and u.get("number"):
            kind = u["kind"]
            if kind == "section" and u.get("in_appendix") and u.get("level") == 1:
                kind = "appendix"
            out[lab] = (kind, u["number"])
    P._rb_labels = out
    return out


def _author_year(e):
    au = e.get("author") or ""
    names = [x.strip() for x in re.split(r"\s+and\s+", au) if x.strip()]
    last = []
    for n in names:
        if n.lower() == "others":
            continue
        last.append(n.split(",")[0].strip() if "," in n else n.split()[-1])
    yr = e.get("year") or "n.d."
    if not last:
        who = _clean(e.get("title"), 40) or e["key"]
    elif len(last) == 1 and not (len(names) > 1):
        who = last[0]
    elif len(last) == 2 and len(names) == 2:
        who = "%s and %s" % (last[0], last[1])
    else:
        who = "%s et al." % last[0]
    return who, yr


def _join(a, b):
    """a then b, with a space where a command at the end of a would otherwise swallow a letter: \\max + F is \\max F, not \\maxF."""
    return a + (" " if b[:1].isalpha() and re.search(r"\\[A-Za-z]+$", a) else "") + b


def _expand(s, mac, changes, depth=0):
    """Write the paper's macros out (up to three levels deep)."""
    if not mac or depth > 3:
        return s
    names = sorted(mac, key=len, reverse=True)
    rx = re.compile(r"\\(%s)(?![A-Za-z])" % "|".join(re.escape(n) for n in names))
    out, i, hit = "", 0, False
    while True:
        m = rx.search(s, i)
        if not m:
            out = _join(out, s[i:])
            break
        out = _join(out, s[i:m.start()])
        n, body = mac[m.group(1)]
        j = m.end()
        args = []
        while len(args) < n:
            while j < len(s) and s[j] == " ":
                j += 1
            a, j2 = _balanced(s, j)
            if a is None:
                break
            args.append(a)
            j = j2
        if len(args) < n:
            out += m.group(0)
            i = m.end()
            continue
        b = ""
        for x in re.split(r"(#[1-9])", body):
            b = _join(b, args[int(x[1]) - 1] if re.fullmatch(r"#[1-9]", x) and int(x[1]) <= len(args) else x)
        out = _join(out, b)
        changes.append(("macro", "\\" + m.group(1), _clean(b, 60)))
        i, hit = j, True
    return _expand(out, mac, changes, depth + 1) if hit else out


_TEXT_CMDS = [("emph", "*%s*"), ("textit", "*%s*"), ("textbf", "**%s**"), ("texttt", "`%s`"), ("underline", "%s"), ("textsc", "%s"),
              ("textrm", "%s"), ("textsf", "%s"), ("mbox", "%s"), ("text", "%s"), ("url", "%s"), ("footnote", " (%s)")]
_MATH_SPLIT = re.compile(r"(\$\$.+?\$\$|(?<!\\)\$[^$\n]+?(?<!\\)\$|\\\(.+?\\\)|\\\[.+?\\\]|\\begin\{(equation|align|gather|multline)\*?\}.+?\\end\{\2\*?\})", re.S)


def _math_problems(body):
    """What would show as an error or as raw text on OpenReview: a command it does not know, braces that do not pair up."""
    known = reviewsmod._katex_names()
    out = [("math", "\\" + n) for n in dict.fromkeys(re.findall(r"(?<!\\)(?:\\\\)*\\([A-Za-z]+)", body)) if known and n not in known]
    bare = re.sub(r"\\.", "", body, flags=re.S)
    if bare.count("{") != bare.count("}"):
        out.append(("braces", _clean(body, 60)))
    return out


def _math(seg, mac, changes, escape, problems):
    if seg.startswith("$$"):
        body, disp = seg[2:-2], True
    elif seg.startswith("$"):
        body, disp = seg[1:-1], False
    elif seg.startswith("\\("):
        body, disp = seg[2:-2], False
    elif seg.startswith("\\["):
        body, disp = seg[2:-2], True
    else:
        env = re.match(r"\\begin\{(\w+)\*?\}", seg).group(1)
        inner = re.sub(r"^\\begin\{\w+\*?\}|\\end\{\w+\*?\}$", "", seg)
        inner = re.sub(r"\\label\{[^}]*\}", "", inner)
        body = inner if env == "equation" else "\\begin{aligned}%s\\end{aligned}" % inner
        disp = True
        changes.append(("math", "\\begin{%s}" % env, "$$ … $$"))
    body = _expand(body, mac, changes)
    problems += [x for x in _math_problems(body) if x not in problems]
    if escape:
        b2 = body.replace("\\", "\\\\").replace("_", "\\_").replace("*", "\\*")
        if b2 != body:
            changes.append(("escape", "backslashes and _ in math", "escaped for Markdown"))
        body = b2
    b3 = re.sub(r"\s*(?<!\\)<\s*", " < ", body)
    b3 = re.sub(r"\s*(?<![\\-])>\s*", " > ", b3)
    if b3 != body:
        changes.append(("spaces", "< or > in math", "spaces around it"))
    body = b3
    return ("$$%s$$" % body.strip()) if disp else ("$%s$" % body.strip())


def _text(seg, ctx, changes, problems):
    s = _expand(seg, ctx["macros"], changes)

    def cites(m):
        cmd, keys = m.group(1), [k.strip() for k in m.group(2).split(",") if k.strip()]
        bib = ctx["bib"]
        miss = [k for k in keys if k not in bib]
        if miss:
            for k in miss:
                problems.append(("cite", k))
            return m.group(0)
        ay = [_author_year(bib[k]) for k in keys]
        if cmd.startswith("citet") or cmd == "citeauthor":
            out = "; ".join("%s (%s)" % (w, y) for w, y in ay)
        else:
            out = "(" + "; ".join("%s, %s" % (w, y) for w, y in ay) + ")"
        changes.append(("cite", m.group(0), out))
        return out
    s = re.sub(r"\\(cite[a-zA-Z]*)\*?(?:\[[^\]]*\])*\{([^}]*)\}", cites, s)

    def refs(m):
        cmd, lab = m.group(1), m.group(2).strip()
        hit = ctx["labels"].get(lab)
        if hit is None:
            problems.append(("ref", lab))
            return m.group(0)
        kind, num = hit
        if cmd == "eqref":
            out = "(%s)" % num
        elif cmd in ("cref", "Cref", "autoref"):
            out = ("Appendix %s" % num) if kind == "appendix" else "%s %s" % (KIND_WORD.get(kind, kind.title()), num if kind != "equation" else "(%s)" % num)
        else:
            out = num
        changes.append(("ref", m.group(0), out))
        return out
    s = re.sub(r"\\(ref|eqref|cref|Cref|autoref)\{([^}]*)\}", refs, s)
    s = re.sub(r"\\href\{([^}]*)\}\{([^}]*)\}", lambda m: "[%s](%s)" % (m.group(2), m.group(1)), s)
    for _ in range(3):
        before = s
        for name, fmt in _TEXT_CMDS:
            def one(m, fmt=fmt, name=name):
                inner, j = _balanced(m.string, m.end() - 1)
                return None if inner is None else (fmt % inner, j)
            out, i = [], 0
            rx = re.compile(r"\\%s\s*\{" % name)
            while True:
                m = rx.search(s, i)
                if not m:
                    out.append(s[i:])
                    break
                r = one(m)
                if r is None:
                    out.append(s[i:m.end()])
                    i = m.end()
                    continue
                out.append(s[i:m.start()])
                out.append(r[0])
                changes.append(("text", "\\" + name + "{…}", fmt % "…"))
                i = r[1]
            s = "".join(out)
        if s == before:
            break
    lines, mode = [], []
    for ln in s.split("\n"):
        t = ln.strip()
        m = re.match(r"\\begin\{(itemize|enumerate|description)\}", t)
        if m:
            mode.append(m.group(1))
            changes.append(("list", "\\begin{%s}" % m.group(1), "Markdown list"))
            continue
        if re.match(r"\\end\{(itemize|enumerate|description)\}", t):
            if mode:
                mode.pop()
            continue
        if t.startswith("\\item"):
            rest = re.sub(r"^\\item\s*(?:\[([^\]]*)\])?\s*", lambda m: ("**%s** " % m.group(1)) if m.group(1) else "", t)
            lines.append(("1. " if mode and mode[-1] == "enumerate" else "- ") + rest)
            continue
        lines.append(ln)
    s = "\n".join(lines)
    for a, b in ((r"(?<=\w)---(?=\w)|(?<= )---(?= )", "—"), (r"(?<=\w)--(?=\w)", "–"), (r"``", "“"), (r"''", "”"), (r"\\%", "%"), (r"\\&", "&"), (r"\\#", "#"),
                 (r"(?<!\\)~", " "), (r"\\,", " "), (r"\\ ", " "), (r"\\@", ""), (r"\\noindent\s*", ""), (r"\\par\b\s*", "\n\n")):
        s = re.sub(a, b, s)
    s = re.sub(r"\\(?:smallskip|medskip|bigskip|newline|linebreak)\b\s*", "\n", s)
    for m in re.finditer(r"\\([A-Za-z]+)", s):
        if not re.match(r"cite|ref$|eqref|cref|Cref|autoref", m.group(1)):
            problems.append(("command", "\\" + m.group(1)))
    return s


def to_markdown(text, ctx):
    """One answer in the researcher's words -> (Markdown for OpenReview, changes, problems). The words stay; only form changes."""
    changes, problems = [], []
    out = []
    pos = 0
    for m in _MATH_SPLIT.finditer(text):
        out.append(_text(text[pos:m.start()], ctx, changes, problems))
        out.append(_math(m.group(0), ctx["macros"], changes, ctx.get("escape", True), problems))
        pos = m.end()
    out.append(_text(text[pos:], ctx, changes, problems))
    md = "".join(out)
    md = re.sub(r"[ \t]+\n", "\n", md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    return md, changes, problems


def _strip_cites(text, links, changes):
    def one(m):
        changes.append(("evidence", "[@…]", "" if links == "drop" else "(name)"))
        return "" if links == "drop" else " (%s)" % m.group(1).strip()
    t = re.sub(r"\s*\[@([^\]\n]{1,160})\]", one, text)
    return re.sub(r"\s+([.,;:])", r"\1", t)


_DEC = re.compile(r"(?<![\w.$\\])(-?\d+\.\d+)(?![\w.]*\d)|(?<![\w.])(\d+(?:\.\d+)?)\s*%")


def _numbers_in(md):
    md = re.sub(r"\$\$.+?\$\$|\$[^$\n]+\$", " ", md, flags=re.S)        # numbers in math are symbols' values; checked as text only
    return list(dict.fromkeys(m.group(1) or m.group(2) for m in _DEC.finditer(md)))


def _label(p):
    return p.get("label") or ("W" if p.get("part") == "weakness" else "Q" if p.get("part") == "question" else "") + str(p.get("n") or "")


class NumberPool(set):
    """The numbers the project holds, each with the places it was read from. The same digits can stand anywhere, so a number found
    here is a place to look at, never a proof."""

    def __init__(self, numbers=()):
        super().__init__(numbers)
        self.at = list(getattr(numbers, "at", ()))       # [(value, {src, repo, path, line, name, quote})]
        self._by = {}

    def put(self, value, place):
        self.add(value)
        self.at.append((value, place))

    def _hits(self, lit):
        """The places that hold this printed number, compared at its printed precision; a percentage may be a share."""
        dec = len(lit.partition(".")[2])
        if dec not in self._by:
            d = self._by[dec] = {}
            for i, (v, _p) in enumerate(self.at):
                for x in {"%.*f" % (dec, abs(v)), "%.*f" % (dec, abs(v * 100))}:
                    d.setdefault(x, []).append(i)
        return self._by[dec].get(lit, [])

    def where(self, nums, text):
        """For each number of one sentence, the likeliest place it comes from and how many other places hold it. The place that
        holds most of the sentence's numbers comes first, then the one that shares most words with the sentence, then the paper."""
        nums, words = list(dict.fromkeys(nums)), {w for w in re.findall(r"[a-z]{4,}", text.lower())}
        spots = {n: {} for n in nums}
        for n in nums:
            for i in self._hits(n):
                p = self.at[i][1]
                spots[n].setdefault((p.get("path"), p.get("line") or p["name"]), p)
        many = {}
        for d in spots.values():
            for k in d:
                many[k] = many.get(k, 0) + 1
        out = []
        for n in nums:
            d = spots[n]
            if not d:
                out.append({"n": n, "place": None, "others": 0})
                continue
            top = max(many[k] for k in d)
            best = max((k for k in d if many[k] == top), key=lambda k: (len(words & set(re.findall(r"[a-z]{4,}", (d[k]["name"] + " " + d[k]["quote"]).lower()))), d[k]["src"] == "paper"))
            out.append({"n": n, "place": d[best], "others": len(d) - 1})
        return out


def result_places(setup):
    """(value, place) for every cell of the result files Lemmata read into tables."""
    for x in (setup or {}).get("experiments") or []:
        repo, _s, path = (x["id"][5:] if str(x.get("id")).startswith("file:") else "").partition("/")
        for row in ((x.get("grid") or {}).get("rows")) or []:
            for col, v in (row.get("values") or {}).items():
                if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
                    yield float(v), {"src": "result", "repo": repo or None, "path": path or None, "line": None,
                                     "name": x.get("name") or path or x.get("id") or "result", "quote": "%s, %s: %.6g" % (row.get("label"), col, v)}


def number_pool(P, numbers):
    """Every number the project holds: its results, and what the paper prints."""
    pool = NumberPool(numbers or ())
    if P is not None:
        for ln in P.lines:
            for lit in texout.literals(ln.code):
                try:
                    pool.put(float(lit), {"src": "paper", "repo": "paper", "path": ln.path, "line": ln.no,
                                          "name": "%s:%d" % (ln.path.rsplit("/", 1)[-1], ln.no), "quote": _clean(ln.code, 160)})
                except ValueError:
                    pass
    return pool


def compile_all(store, P, bib_entries, numbers, project, todos_of, now=None):
    """Every reviewer's answers as OpenReview Markdown, split to the limit at issue boundaries, with the changes Lemmata made and
    the checks that need the researcher. Issues come in the page's order; an issue without an answer is left out and listed."""
    sett = settings(store)
    bib = {e["key"]: e for e in (bib_entries or []) if e.get("key")}
    ctx = {"macros": macros(P), "labels": _labels(P), "bib": bib, "escape": sett.get("escape", True)}
    pool = number_pool(P, numbers)
    limit = int(sett.get("limit") or LIMIT)
    changes, checks, blocks = {}, [], []

    def note_changes(ch):
        for kind, a, b in ch:
            k = (kind, a, b)
            changes[k] = changes.get(k, 0) + 1

    def checks_of(md_pr, p, r, label):
        for kind, x in md_pr:
            if kind == "cite":
                checks.append({"level": "err", "kind": "cite", "point": p and p["id"], "review": r and r["id"], "text": "%s: \\cite{%s} is not in your bibliography. Left as written." % (label, x)})
            elif kind == "ref":
                checks.append({"level": "warn", "kind": "ref", "point": p and p["id"], "review": r and r["id"], "text": "%s: no label %s in the paper. Left as written." % (label, x)})
            elif kind == "command":
                checks.append({"level": "warn", "kind": "command", "point": p and p["id"], "review": r and r["id"], "text": "%s: OpenReview shows %s as written (it is not math)." % (label, x)})
            elif kind == "math":
                checks.append({"level": "err", "kind": "math", "point": p and p["id"], "review": r and r["id"], "text": "%s: a formula uses %s, which OpenReview does not know. Write it out." % (label, x)})
            elif kind == "braces":
                checks.append({"level": "err", "kind": "math", "point": p and p["id"], "review": r and r["id"], "text": "%s: the { and } of the formula %s do not pair up." % (label, x)})

    gen = None
    if sett.get("general"):
        md, ch, pr = to_markdown(_strip_cites(sett["general"], sett["links"], []), ctx)
        note_changes(ch)
        checks_of(pr, None, None, "General comment")
        gen = {"markdown": md.strip(), "chars": len(md.strip())}
        if gen["chars"] > limit:
            checks.append({"level": "err", "kind": "length", "point": None, "review": None, "text": "The general comment is %d characters; the limit is %d." % (gen["chars"], limit)})
    for r in store["reviews"]:
        if (r.get("source") or "reviewer") != "reviewer":
            continue
        pts = [p for p in store["points"] if p["review"] == r["id"] and p["part"] not in ("summary", "strength") and not re.match(r"^\s*(rating|confidence)\b", p.get("text") or "", re.I)]
        pieces, missing = [], []
        for p in pts:
            if p.get("state") == "dismissed":
                continue
            label = _label(p)
            a = ((p.get("answer") or {}).get("text") or "").strip() or ((p.get("reply") or "").strip() if p.get("reply_ok") else "")
            if not a:
                if (p.get("reply") or "").strip():
                    checks.append({"level": "warn", "kind": "draft", "point": p["id"], "review": r["id"], "text": "%s: the reply is a draft you have not confirmed; left out." % label})
                else:
                    missing.append(label)
                continue
            ch = []
            body = _strip_cites(a, sett["links"], ch)
            md, ch2, pr = to_markdown(body, ctx)
            note_changes(ch + ch2)
            checks_of(pr, p, r, label)
            for x in (p.get("answer") or {}).get("unknown") or []:
                checks.append({"level": "warn", "kind": "evidence", "point": p["id"], "review": r["id"], "text": "%s: [@%s] names no evidence; it is removed from the reply." % (label, x)})
            unknown = [x for x in _numbers_in(md) if not texout.held(x, pool)]
            if unknown:
                checks.append({"level": "warn", "kind": "number", "point": p["id"], "review": r["id"],
                               "text": "%s: %s %s not in your results or the paper." % (label, ", ".join(unknown[:4]), "is" if len(unknown) == 1 else "are")})
            for t in (todos_of(p) or [])[:3]:
                said = to_markdown(t["text"], dict(ctx, escape=False))[0]
                checks.append({"level": "warn", "kind": "promise", "point": p["id"], "review": r["id"], "text": "%s: you promise “%s” but it is not a to-do yet." % (label, _clean(said, 140))})
            loose = sum(not s.get("task") for s in (p.get("plan") or {}).get("steps") or [])
            if loose:
                checks.append({"level": "warn", "kind": "promise", "point": p["id"], "review": r["id"], "text": "%s: %d to-do%s not in Tasks yet." % (label, loose, " is" if loose == 1 else "s are")})
            quote = _clean((p.get("parts") or [{"text": p.get("text")}])[0].get("text"), 300)
            head = "**%s. %s**" % (label, _clean(p.get("title") or "", 140)) if p.get("title") else "**%s.**" % label
            piece = "%s\n\n> %s\n\n%s" % (head, quote + ("…" if len(quote) >= 300 else ""), md.strip())
            if len(piece) > limit:
                checks.append({"level": "err", "kind": "length", "point": p["id"], "review": r["id"], "text": "%s alone is %d characters; the limit is %d. Shorten it." % (label, len(piece), limit)})
            pieces.append((p["id"], piece))
        op = (r.get("opening") or "").strip()
        if op:
            md, ch, pr = to_markdown(_strip_cites(op, sett["links"], []), ctx)
            note_changes(ch)
            checks_of(pr, None, r, r["reviewer"] + " opening")
            pieces.insert(0, (None, md.strip()))
        parts, cur = [], []
        for pid, piece in pieces:
            trial = "\n\n".join([x for _i, x in cur] + [piece])
            if cur and len(trial) + 12 > limit:
                parts.append(cur)
                cur = []
            cur.append((pid, piece))
        if cur:
            parts.append(cur)
        texts = ["\n\n".join(x for _i, x in g) for g in parts]
        if len(texts) > 1:
            texts = ["**(%d/%d)**\n\n%s" % (i + 1, len(texts), t) for i, t in enumerate(texts)]
        if missing:
            checks.append({"level": "warn", "kind": "missing", "point": None, "review": r["id"], "text": "%s: %s %s no answer yet; left out." % (r["reviewer"], ", ".join(missing), "has" if len(missing) == 1 else "have")})
        blocks.append({"review": r["id"], "reviewer": r["reviewer"], "parts": [{"markdown": t, "chars": len(t)} for t in texts],
                       "chars": sum(len(t) for t in texts), "answered": len(pieces) - (1 if op else 0), "issues": len([p for p in pts if p.get("state") != "dismissed"]),
                       "opening": op})
    L = ["# Rebuttal: %s" % project, ""]
    if gen:
        L += ["## General comment", "", gen["markdown"], ""]
    for b in blocks:
        for i, part in enumerate(b["parts"]):
            L += ["## %s%s" % (b["reviewer"], (" (part %d of %d)" % (i + 1, len(b["parts"]))) if len(b["parts"]) > 1 else ""), "", part["markdown"], ""]
    order = {"err": 0, "warn": 1}
    checks.sort(key=lambda x: order.get(x["level"], 2))
    words = {"macro": "Paper macro written out", "cite": "Citation as author and year", "ref": "Reference as its number", "text": "Text command as Markdown",
             "list": "List as Markdown", "math": "Equation environment as $$ … $$", "escape": "Math escaped for Markdown", "spaces": "Spaces around < and > in math",
             "evidence": "Evidence link removed" if sett["links"] == "drop" else "Evidence link as words"}
    ch_list = [{"kind": k[0], "what": words.get(k[0], k[0]), "from": k[1], "to": k[2], "n": n} for k, n in changes.items()]
    ch_list.sort(key=lambda x: (list(words).index(x["kind"]) if x["kind"] in words else 99, -x["n"]))
    return {"settings": sett, "general": gen, "blocks": blocks, "changes": ch_list[:60], "checks": checks[:80], "limit": limit,
            "markdown": "\n".join(L).rstrip() + "\n"}


# ------------------------------------------------------------------ Challenge my reply (your own Claude, questions only)
GUIDE = """How to challenge the researcher's rebuttal answers for Lemmata.

Below are issues from reviews of the researcher's paper, each with what the reviewer wrote and the researcher's own answer. Read
each answer as that reviewer would, with the paper and code at hand (Read/Grep when you have them). Then ask the follow-up
questions the reviewer could ask after reading it: a claim with no evidence, a promise with no date or scope, a number that does
not match, a part of the review the answer skips, an experiment that would not settle the question.

Questions only. Do not rewrite the answer, do not suggest wording, do not write a fix or a plan; the researcher writes every word.
Each question is one sentence ending with "?", at most 300 characters, with a short why. At most five per issue; none is fine.
Then call propose_challenge with:
{"points": [{"point": "<issue id>", "questions": [{"q": "<one question ending with ?>", "why": "<one sentence>"}]}]}
"""


def challenge_brief(store, ev_of, only=None):
    """What Claude reads: each answered issue (or one), what the reviewer wrote and the answer. Never the researcher's notes."""
    pts = []
    for p in store["points"]:
        a = ((p.get("answer") or {}).get("text") or "").strip()
        if not a or p["part"] in ("summary", "strength") or p.get("state") == "dismissed" or (only and p["id"] != only):
            continue
        r = next((x for x in store["reviews"] if x["id"] == p["review"]), {})
        pts.append({"id": p["id"], "reviewer": r.get("reviewer"), "label": _label(p), "title": p.get("title"), "they_ask": p.get("ask"),
                    "review_text": [{"label": x.get("label"), "text": x.get("text")} for x in (p.get("parts") or [{"label": _label(p), "text": p.get("text")}])],
                    "answer": a, "evidence": [{"name": e["name"], "where": "%s:%s" % (e.get("path"), e.get("line")) if e.get("path") else e.get("src"), "quote": e.get("quote")} for e in (ev_of(p) or [])[:12]]})
    return {"guide": GUIDE, "points": pts}


def propose_challenge(store, items, by, at):
    notes = []
    for it in items[:40]:
        if not isinstance(it, dict):
            notes.append("dropped an entry that is not an object")
            continue
        p = next((x for x in store["points"] if x["id"] == it.get("point")), None)
        if p is None or not ((p.get("answer") or {}).get("text") or "").strip():
            notes.append("dropped %s: no such issue with an answer" % it.get("point"))
            continue
        qs = []
        for q in (it.get("questions") or [])[:8]:
            t = _clean((q or {}).get("q") if isinstance(q, dict) else q, 400)
            if not t.endswith("?") or len(t) > 300 or len(t) < 8:
                notes.append("%s: dropped “%s”: a question is one sentence ending with ?, at most 300 characters" % (p["id"], t[:60]))
                continue
            if t.count("?") > 2 or re.match(r"^(?:we |our |here is|rewrite|replace|instead,? write)", t, re.I):
                notes.append("%s: dropped “%s”: questions only, never wording for the answer" % (p["id"], t[:60]))
                continue
            qs.append({"q": t, "why": _clean(q.get("why") if isinstance(q, dict) else "", 240)})
        qs = qs[:5]
        p["challenge"] = {"questions": qs, "by": by, "at": at, "answer_key": _akey((p.get("answer") or {}).get("text"))}
        notes.append("%s: %d question%s kept" % (p["id"], len(qs), "" if len(qs) == 1 else "s"))
    return notes
