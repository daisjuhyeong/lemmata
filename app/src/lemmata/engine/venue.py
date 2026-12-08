"""Ready for the venue you target? A venue profile, researched by your own agent, checked by rules (S40, ADR-014 proposed).

Founder (chat 2026-12-08): "For the is it ready for ACM computing surveys, I want this option to be made by the user so this
changes depending on the venue that the user is targeting. So, this can be are you ready for KDD? NeurIPS research track or
benchmark track? or much more, and the app Lemmata uses llm to search and defines this further."

The hub calls no language model (ADR-006). As with the project map (ADR-007) and the survey map (S37):
    1. the researcher names the venue and the track;
    2. their own agent (Claude Code, connected to Lemmata) reads the venue's call for papers, author guidelines and reviewer
       criteria on the web, and proposes a profile with MCP propose_venue: steps of items, each with the requirement in the
       venue's words, the URL it comes from, and how to check it (a rule from CHECKS below, or "you");
    3. rules check the profile: every item needs an https source, a known check with sensible parameters; the rest is dropped
       or turned into "you check", and the report says why;
    4. the researcher confirms it; from then on every scan evaluates it on the paper's LaTeX, by rules.
A ready-made profile (ACM Computing Surveys, S39) needs no agent.
"""
import re

from .errors import BadRequest
from .survey import phrase_re, plain, sha, strip_comment

STORE = "venue.json"
SCHEMA = "lemmata.venue/1"
MAX_STEPS, MAX_ITEMS, MAX_SOURCES = 10, 60, 20

# what a profile item may ask the rules to check: name -> (what it does, its parameters)
CHECKS = {
    "abstract_words": ("The abstract has at most `max` words.", {"max": int}),
    "abstract_no_first_person": ("The abstract does not use we, our, us, I or my.", {}),
    "abstract_no_cite": ("The abstract cites no paper.", {}),
    "documentclass": ("The main file uses this document class (`class`), optionally with one of `options`.", {"class": str, "options": list}),
    "package": ("The paper loads this LaTeX package (`package`), e.g. a venue's style file; optionally with one of `options` (e.g. final, preprint).", {"package": str, "options": list}),
    "command": ("A LaTeX command appears in the paper (`cmd`, without backslash), e.g. ccsdesc, keywords.", {"cmd": str}),
    "no_command": ("A LaTeX command does not appear (`cmd`), e.g. acks in an anonymous submission.", {"cmd": str}),
    "section": ("A section heading contains one of `any` (words or phrases), e.g. Limitations, Broader impact, Ethics.", {"any": list}),
    "text": ("The text says one of `any` somewhere (words or phrases), e.g. a code-availability or license statement.", {"any": list}),
    "bibstyle": ("The bibliography style is `style`.", {"style": str}),
    "anonymous": ("No author names in the submission: \\author holds Anonymous, or the class or package runs in anonymous or review mode.", {}),
    "pages": ("At most `max` pages (main text; Lemmata does not compile, so the researcher checks).", {"max": int}),
    "you": ("Only the researcher can check it (a form, a checklist outside the paper, a cover letter, the page count).", {}),
}
# Lemmata's own checks a profile may reuse: they come from the paper, the confirmed map and the existing pages
LEMMATA = {
    "refs": "Every reference exists and every citation has an entry (the reference check).",
    "labels": "Every figure and table is referenced, every reference points somewhere.",
    "ripple": "Survey: every change applied everywhere it appears (Changes to apply).",
    "taxonomy": "Survey: a confirmed taxonomy of your own.",
    "sound": "Survey: the taxonomy applied cleanly.",
    "figure": "Survey: the taxonomy drawn as a figure.",
    "table": "Survey: a summary table comparing five or more cited methods.",
    "list": "Survey: the public model list agrees with the paper.",
    "claims": "Survey: gaps, positions and limitations stated as claims.",
    "trends": "Survey: trends and findings backed by papers from several years.",
    "open": "A section on open problems or future directions.",
    "recent": "Survey: recent work covered (OpenAlex lookup).",
    "stale": "Survey: no category stops years ago without saying why.",
    "related": "A section or table on earlier surveys or related work.",
    "scope": "Survey: research questions stated.",
    "method": "Survey: how the papers were found and chosen.",
}

GUIDE = """You are proposing a venue profile for Lemmata: what the target venue and track require and value, as a roadmap the
researcher follows to a ready submission. The hub runs no AI; you do the research, rules check what you propose, the
researcher confirms.

1. Read the venue's own pages for THIS year's call and THIS track: call for papers, author / submission guidelines,
   formatting instructions and style files, reviewer guidelines or review form, paper checklist, ethics and code / data
   policies. Prefer the venue's own site over blogs; say in `says` what each source states.
2. Write steps in the order a researcher works (fit the venue, the content it values, the format, anonymity, the
   checklist and forms, the submission package). Each item:
     {"id": "short-id", "label": "what to do, in plain words", "requirement": "the venue's words, quoted or closely paraphrased",
      "source": "https://... the page it comes from", "check": {"name": "<one of the checks below>", ...parameters}}
   Use a rule check wherever the LaTeX can show it (abstract length, document class or style package, anonymity,
   required sections such as Limitations, a required command such as \\ccsdesc). Use {"name": "lemmata:<id>"} to reuse one of
   Lemmata's own checks. Use {"name": "you"} only where nothing in the LaTeX can show it (page count, OpenReview forms,
   a checklist filled outside the paper, the cover letter).
3. Mark what is a written rule of the venue and what is common reviewer practice: put the latter in `requirement` as
   "Not a written rule: ...". Do not invent requirements; leave an item out rather than guess.
4. Give `venue`, `track`, `year`, `deadline` (ISO date if the call states it) and the `sources` you read.
Then call propose_venue with {"profile": {...}}. Tell the researcher to confirm it on the Ready to submit? page."""


def _s(v, n):
    return " ".join(v.split())[:n] if isinstance(v, str) and v.strip() else None


def _url(v):
    v = _s(v, 400)
    return v if v and re.match(r"https://[^\s/]+\.[^\s]+", v) else None


def _ident(v, fallback):
    v = str(v or "").strip()
    return v[:40] if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._\-]{0,39}", v) else fallback


def clean_check(c, note, where):
    """-> a checked {name, ...params}; unknown or malformed checks become {"name": "you"} with a note."""
    if isinstance(c, str):
        c = {"name": c}
    if not isinstance(c, dict) or not isinstance(c.get("name"), str):
        note("note", where, "no check given; the researcher checks it")
        return {"name": "you"}
    name = c["name"].strip()
    if name.startswith("lemmata:"):
        if name[8:] in LEMMATA:
            return {"name": name}
        note("note", where, "unknown Lemmata check %r (known: %s); the researcher checks it" % (name, ", ".join(sorted(LEMMATA))))
        return {"name": "you"}
    if name not in CHECKS:
        note("note", where, "unknown check %r; the researcher checks it" % name[:40])
        return {"name": "you"}
    out = {"name": name}
    for k, typ in CHECKS[name][1].items():
        v = c.get(k)
        if v is None:
            if k == "options":
                continue
            note("note", where, "check %s needs %r; the researcher checks it" % (name, k))
            return {"name": "you"}
        if typ is int:
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v < 10000:
                note("note", where, "%s.%s must be a positive number" % (name, k))
                return {"name": "you"}
            out[k] = int(v)
        elif typ is str:
            v = _s(v, 60) if isinstance(v, str) else None
            if not v or not re.fullmatch(r"[A-Za-z0-9_.\-]+", v.lstrip("\\")):
                note("note", where, "%s.%s must be a plain name" % (name, k))
                return {"name": "you"}
            out[k] = v.lstrip("\\")
        else:
            vs = [_s(x, 60) for x in (v if isinstance(v, list) else [v]) if isinstance(x, str) and _s(x, 60)][:12]
            if not vs:
                note("note", where, "%s.%s must be a list of words" % (name, k))
                return {"name": "you"}
            out[k] = vs
    return out


def clean(doc):
    """Check a proposed profile. -> (profile, report). Items without an https source are dropped."""
    if not isinstance(doc, dict):
        raise BadRequest("the profile must be an object; see venue_brief for the format")
    report = []

    def note(level, where, why):
        report.append({"level": level, "where": where, "why": why})

    venue = _s(doc.get("venue"), 120)
    if not venue:
        raise BadRequest("the profile needs a venue name")
    out = {"schema": SCHEMA, "venue": venue, "track": _s(doc.get("track"), 120), "year": doc.get("year") if isinstance(doc.get("year"), int) else None,
           "deadline": _s(doc.get("deadline"), 30) if isinstance(doc.get("deadline"), str) and re.match(r"\d{4}-\d\d-\d\d", doc.get("deadline")) else None,
           "sources": [], "steps": []}
    for k, src in enumerate((doc.get("sources") or [])[:MAX_SOURCES] if isinstance(doc.get("sources"), list) else []):
        u = _url((src or {}).get("url") if isinstance(src, dict) else src)
        if not u:
            note("dropped", "sources[%d]" % k, "a source needs an https URL")
            continue
        out["sources"].append({"url": u, "title": _s((src or {}).get("title") if isinstance(src, dict) else None, 160) or u, "says": _s(src.get("says") if isinstance(src, dict) else None, 900)})
    ids, n = set(), 0
    for si, st in enumerate((doc.get("steps") or [])[:MAX_STEPS] if isinstance(doc.get("steps"), list) else []):
        if not isinstance(st, dict) or not _s(st.get("title"), 80):
            note("dropped", "steps[%d]" % si, "a step needs a title")
            continue
        sid = _ident(st.get("id"), "S%d" % (si + 1))
        step = {"id": sid, "title": _s(st.get("title"), 80), "items": []}
        for ii, it in enumerate(st.get("items") or [] if isinstance(st.get("items"), list) else []):
            where = "%s.items[%d]" % (sid, ii)
            if n >= MAX_ITEMS:
                note("dropped", where, "at most %d items" % MAX_ITEMS)
                break
            if not isinstance(it, dict) or not _s(it.get("label"), 200):
                note("dropped", where, "an item needs a label")
                continue
            src = _url(it.get("source"))
            if not src:
                note("dropped", where, "no https source for %r: a requirement Lemmata cannot point to is left out" % _s(it.get("label"), 60))
                continue
            iid = _ident(it.get("id"), "%s.%d" % (sid, ii + 1))
            while iid in ids:
                iid += "'"
            ids.add(iid)
            step["items"].append({"id": iid, "label": _s(it.get("label"), 200), "requirement": _s(it.get("requirement"), 600), "source": src,
                                  "check": clean_check(it.get("check"), note, iid)})
            n += 1
        if step["items"]:
            out["steps"].append(step)
    if not out["steps"]:
        raise BadRequest("no item survived checking; every item needs a label and an https source. %s" % "; ".join("%s: %s" % (r["where"], r["why"]) for r in report[:5]))
    return out, report


# ------------------------------------------------------------------ ready-made profiles
def csur_profile():
    """ACM Computing Surveys (S39): the same items, each reusing Lemmata's check of the same name."""
    from . import csur
    rm = csur.roadmap({}, [], None, {}, {}, [], [], {})
    steps = []
    for s in rm["steps"]:
        steps.append({"id": s["id"], "title": s["title"], "items": [{"id": i["id"], "label": i["label"], "requirement": None, "source": i["source"],
                                                                  "check": {"name": "csur:" + i["id"]}} for i in s["items"]]})
    return {"schema": SCHEMA, "venue": "ACM Computing Surveys", "track": "Long survey", "year": None, "deadline": None, "sources": csur.SOURCES, "steps": steps, "preset": "csur"}


PRESETS = {"csur": csur_profile}


# ------------------------------------------------------------------ evaluating a profile on the paper
ABSTRACT_RE = re.compile(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", re.S)
FIRST_PERSON = re.compile(r"\b([Ww]e|[Oo]urs?|[Uu]s|I|[Mm]y)\b")


def _code(files):
    return {f: "\n".join(strip_comment(l) for l in t.split("\n")) for f, t in files.items()}


def _loc(code, f, off):
    return {"path": f, "line": code[f][:off].count("\n") + 1}


def rule(check, files, places):
    """-> (state, why, where) for one rule check on the paper's LaTeX."""
    name = check["name"]
    code = _code(files)
    allc = "\n".join(code.values())
    if not files:
        return "you", "No paper is linked, so Lemmata cannot read it.", None
    if name == "you":
        return "you", "Only you can check this.", None
    if name == "pages":
        return "you", "At most %d pages. Lemmata does not compile the paper; check the PDF." % check["max"], None
    if name.startswith("abstract"):
        for f in sorted(code):
            a = ABSTRACT_RE.search(code[f])
            if a:
                txt = " ".join(plain(a.group(1)).split())
                where = _loc(code, f, a.start())
                if name == "abstract_words":
                    n = len(re.findall(r"[A-Za-z0-9][\w'-]*", txt))
                    return ("done", "%d words (at most %d)." % (n, check["max"]), where) if n <= check["max"] else ("open", "%d words; at most %d." % (n, check["max"]), where)
                if name == "abstract_no_first_person":
                    fp = sorted({w.lower() for w in FIRST_PERSON.findall(txt)})
                    return ("open", "The abstract uses %s." % ", ".join(fp), where) if fp else ("done", "No first person.", where)
                if name == "abstract_no_cite":
                    return ("open", "The abstract cites a paper.", where) if re.search(r"\\cite", a.group(1)) else ("done", "No citation.", where)
        return "open", "No abstract environment found.", None
    if name == "documentclass":
        m = re.search(r"\\documentclass\s*(\[[^\]]*\])?\s*\{([^}]*)\}", allc)
        if not m or m.group(2).strip() != check["class"]:
            return "open", "The document class is %s, not %s." % (m.group(2).strip() if m else "not found", check["class"]), None
        opts = [o.strip() for o in (m.group(1) or "").strip("[]").split(",") if o.strip()]
        if check.get("options") and not set(opts) & set(check["options"]):
            return "open", "%s without %s." % (check["class"], " or ".join(check["options"])), None
        return "done", "\\documentclass%s{%s}." % (m.group(1) or "", check["class"]), None
    if name == "package":
        return _package(check, allc)
    if name == "command":
        return _command(check, code, present=True)
    if name == "no_command":
        return _command(check, code, present=False)
    if name == "section":
        heads = [p for p in places if p["kind"] == "heading"]
        hit = next((p for p in heads for w in check["any"] if phrase_re(w).search(p["plain"])), None)
        return ("done", "Section: %s." % hit["plain"][:80], {"path": hit["path"], "line": hit["line"]}) if hit else \
            ("open", "No section heading contains %s." % " or ".join("“%s”" % w for w in check["any"][:4]), None)
    if name == "text":
        hit = next((p for p in places if p["kind"] in ("text", "heading", "row") for w in check["any"] if phrase_re(w).search(p["plain"])), None)
        return ("done", "Found at %s:%s." % (hit["path"], hit["line"]), {"path": hit["path"], "line": hit["line"]}) if hit else \
            ("open", "The text never says %s." % " or ".join("“%s”" % w for w in check["any"][:4]), None)
    if name == "bibstyle":
        m = re.search(r"\\bibliographystyle\s*\{([^}]*)\}", allc)
        return ("done", "%s." % check["style"], None) if m and m.group(1).strip() == check["style"] else \
            ("open", "The bibliography style is %s, not %s." % (m.group(1).strip() if m else "not set", check["style"]), None)
    if name == "anonymous":
        cls = re.search(r"\\documentclass\s*(\[[^\]]*\])?", allc)
        pk = [m.group(1) or "" for m in re.finditer(r"\\usepackage\s*(\[[^\]]*\])?\s*\{[^}]*\}", allc)]
        modes = " ".join([(cls.group(1) or "") if cls else ""] + pk)
        if re.search(r"\b(anonymous|review|submission|blind)\b", modes):
            return "done", "The class or style runs in an anonymous or review mode.", None
        auth = re.findall(r"\\author\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", allc)
        if not auth or all(re.search(r"anonym", a, re.I) for a in auth):
            return "done", "No author name in \\author.", None
        if re.search(r"\\usepackage\s*(\[[^\]]*\])?\s*\{neurips_\d+\}", allc) and not re.search(r"\\usepackage\s*\[[^\]]*(final|preprint)", allc):
            return "done", "The NeurIPS style hides authors unless final or preprint is set.", None
        return "open", "\\author names %s, and no anonymous or review mode is set." % _s(plain(auth[0]), 60), None
    if name.startswith("lemmata:") or name.startswith("csur:"):
        return None
    return "you", "Only you can check this.", None


def _package(check, allc):
    for m in re.finditer(r"\\usepackage\s*(\[[^\]]*\])?\s*\{([^}]*)\}", allc):
        pkgs = [p.strip() for p in m.group(2).split(",")]
        want = check["package"]
        if want in pkgs:
            opts = [o.strip() for o in (m.group(1) or "").strip("[]").split(",") if o.strip()]
            if check.get("options") and not set(opts) & set(check["options"]):
                return "open", "%s is loaded without %s." % (want, " or ".join(check["options"])), None
            return "done", "\\usepackage%s{%s}." % (m.group(1) or "", want), None
    return "open", "The paper does not load %s." % check["package"], None


def _command(check, code, present):
    cmd = check["cmd"]
    for f in sorted(code):
        m = re.search(r"\\%s(?![A-Za-z])" % re.escape(cmd), code[f])
        if m:
            where = _loc(code, f, m.start())
            return ("done", "\\%s is there." % cmd, where) if present else ("open", "\\%s is in the paper." % cmd, where)
    return ("open", "\\%s not found." % cmd, None) if present else ("done", "No \\%s." % cmd, None)


def evaluate(profile, files, places, lemmata_items, marks):
    """-> the roadmap for the confirmed profile: steps of items with state, why, where and source.
    lemmata_items: {id: item} from csur.roadmap (Lemmata's own checks); marks: {key: {state}}."""
    steps = []
    for s in profile["steps"]:
        its = []
        for it in s["items"]:
            c = it["check"]
            key = sha("venue", profile["venue"], profile.get("track") or "", it["id"])
            row = {"key": key, "id": it["id"], "label": it["label"], "requirement": it.get("requirement"), "source": it["source"], "check": c["name"], "rows": [], "where": None}
            got = rule(c, files, places)
            if got is None:
                lid = c["name"].split(":", 1)[1]
                li = lemmata_items.get(lid)
                if li:
                    row.update(state=li["state"], why=li["why"], rows=li.get("rows") or [], key=li["key"] if c["name"].startswith("csur:") else key)
                else:
                    row.update(state="na", why="Does not apply to this project (Lemmata's %s check needs %s)." % (lid, "a survey" if lid not in ("refs", "labels", "open", "related") else "a paper"))
            else:
                row["state"], row["why"], row["where"] = got
            mk = (marks or {}).get(row["key"])
            row["mark"] = mk["state"] if mk else None
            if row["mark"] == "fixed":
                row["state"] = "done"
            elif row["mark"] == "leave":
                row["state"] = "na"
            its.append(row)
        steps.append({"id": s["id"], "title": s["title"], "items": its, "done": sum(1 for i in its if i["state"] in ("done", "na")), "total": len(its)})
    allits = [i for s in steps for i in s["items"]]
    cnt = {k: sum(1 for i in allits if i["state"] == k) for k in ("done", "open", "you", "na")}
    nxt = next((i for i in allits if i["state"] == "open"), None) or next((i for i in allits if i["state"] == "you"), None)
    return {"steps": steps, "counts": dict(cnt, total=len(allits)), "next": {"id": nxt["id"], "label": nxt["label"]} if nxt else None}


def load(hub):
    d = hub.read_json(STORE, None)
    if not isinstance(d, dict):
        d = {}
    for k in ("proposed", "proposed_by", "proposed_at", "report", "confirmed", "confirmed_at", "asked"):
        d.setdefault(k, None)
    d["schema"] = SCHEMA
    return d
