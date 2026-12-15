"""Related works (S55, reworked S65): the works the paper cites, each with the role it plays in this study, the researcher's
own tags and note, and the claims and experiments (branches and leaves) it feeds.

Founder (2026-12-15, after using it on alarm-analyzer): 139 works was "not true": synthetic datasets, scenarios and table
words came in from the code and result files. "The related work should be straightforward and clear ... organise the
necessary related works which is probably cited." "What is the line between used and experimented? From the benchmark
perspective this is vague." "The user should be able to ... add a tag or note ... how or why this related work is
mentioned in the study." For alarm-analyzer: existing metrics are the baselines, TSAD models are run to make results,
datasets get a short description, and fundamental time-series papers are background. "The related work should be
connected with the stem & branches." So (S65):
  * a related work is a work the paper cites. What the code or result files name but the paper does not cite is not a
    related work: it is listed once under "In your code, not cited" (cite it or ignore it). Without a paper source the
    code's works are shown instead, marked not cited.
  * C2 (markdown tables) reads only model / metric / dataset registries (a table in a models/, metrics/, datasets/ ...
    folder, or a row naming its upstream repository), and only names that look like names. Results, docs and synthetic
    data tables are no longer read for works.
  * experimented / used / referenced became roles that say how the work enters the study (ROLES); the role proposed
    depends on the study kind (method paper, benchmark or metric paper, survey).
  * the researcher sets the role, tags and a note; Lemmata never overwrites them.
  * each work links to the wiki's claim and experiment pages that name it.

Founder (2026-12-14): "the baselines (existing works or related works) are one of the most important parts of research. I want
to check the related works from Lemmata in a table or database style, categorise them as experimented or just referenced, and
have a clear understanding of why each paper was selected (this can be related to the reference section). Check the GitHub and
LaTeX code of the baselines used, and make a procedure that extracts baselines automatically."

The Baselines page (S30) only listed methods once a result file named them, so a submitted paper whose results are not in
files Lemmata can read showed "No baseline yet". This module reads the paper and the code instead. Rules only: nothing is run,
no model is called, no link is opened. Lemmata proposes a category for each work; the researcher confirms or corrects it, and
the reason they type wins over the reason Lemmata found.

The procedure (also shown on the page, PROCEDURE below):

  From the paper (LaTeX)
    P1  Every \\cite in the main text and appendix, joined to its .bib entry (title, authors, year, venue, link).
    P2  For each citation: the section it sits in, and the sentence around it.
    P3  A citation inside a table whose caption or cells hold results, and the row it labels  -> experimented
    P4  A citation in an experiments / evaluation / baselines section, in a sentence that compares or runs it -> experimented
    P5  A citation in a sentence about a dataset, benchmark, library or protocol -> used
    P6  Every other citation (related work, introduction, background)                                         -> referenced
  From the code (every code repository of the project)
    C1  Folders named "Name (Venue Year)" or "Name (library)", the usual way to vendor upstream code             -> experimented
    C2  Markdown tables whose first column names detectors, models, methods, baselines or metric families,
        with the upstream repository and commit when a cell says "owner/repo @ commit"                            -> experimented
  From the result files
    R1  Methods the result files compare (the Setup page's baselines)                                             -> experimented
  Joining
    J1  A code or result name is joined to a .bib entry when it equals the entry's short name (the title before ":"), is
        contained in its key (tuli2022tranad -> TranAD), or labels the table row where it is cited. What joins nothing
        stays as its own row, marked "not cited in the paper".
"""
import posixpath
import re
import time

from .claims import detex
from .errors import BadRequest
from .experiments import norm
from .latex import CITE_RE, SEC_RE

SCHEMA = "lemmata.related/2"
# Founder (2026-12-15, S66): "instead of having both compared against and run for results, use them as experiments, and make
# a side-tag to decide how it was used for the experiment. Think of it as the ingredients for experiment. This should include
# datasets as well." So compared / run / data are one role, experiment, and USES says how each ingredient enters it.
ROLES = ("experiment", "built_on", "background", "surveyed")
ROLE_WORD = {"experiment": "Experiment ingredients", "built_on": "Built on", "background": "Background", "surveyed": "Surveyed"}
ROLE_TEST = {"experiment": "Goes into your experiments: what you compare against, what you run, the data and metrics you use.",
             "built_on": "A definition, theory, protocol, library or code you adopt and build on.",
             "background": "Cited to set the problem, the motivation or the field.",
             "surveyed": "A work your survey places in its taxonomy."}
CATS = ROLES                                   # older callers
USES = ("baseline", "model", "dataset", "metric")
USE_WORD = {"baseline": "Baseline", "model": "Model run", "dataset": "Dataset", "metric": "Metric"}
USE_TEST = {"baseline": "What your paper argues it beats, replaces or improves on.",
            "model": "Run to produce the results you study, not something you compete with (e.g. detectors in a metric paper).",
            "dataset": "Data or a benchmark you evaluate on.",
            "metric": "A measure you score results with."}
OLD_ROLE = {"compared": "baseline", "run": "model", "data": None}     # S65 roles -> experiment + use (data: dataset or metric)


def as_role(role, kind=None):
    """(role, use) for a role name, also for an S65 role (compared / run / data)."""
    if role in OLD_ROLE:
        return "experiment", OLD_ROLE[role] or ("metric" if kind == "metric" else "dataset")
    return (role, None) if role in ROLES else (None, None)
KINDS = ("method", "metric", "dataset", "library", "survey")
MAX_TAGS, MAX_TAG, MAX_LINKS = 8, 30, 8
MAX_WORKS, MAX_CITES, MAX_CODE, MAX_MD_BYTES, MAX_WHY = 600, 6, 6, 200 * 1024, 600

PROCEDURE = [
    ["What counts", "W1", "A related work is a work your paper cites (\\cite joined to its .bib entry). A work your code or result files name but the paper does not cite is listed once under In your code, not cited: cite it or ignore it."],
    ["Paper", "P1", "Every \\cite in the main text and appendix, joined to its .bib entry; for each, the section it sits in and the sentence around it."],
    ["Paper", "P3", "Cited inside a results table, or labelling one of its rows: it was run."],
    ["Paper", "P4", "Cited in an experiments, evaluation or baselines section, in a sentence that compares with it or runs it: it was run."],
    ["Paper", "P5", "Cited in a sentence about a dataset or benchmark (Data), or a library, protocol or definition you follow (Built on)."],
    ["Paper", "P6", "Every other citation (introduction, related work, background): Background."],
    ["Kind", "K1-K4", "What the work is (method, metric, dataset, library, survey), from the code folder it sits in or its title. With the study kind it sets the role and, for an experiment ingredient, how it is used: in a metric or benchmark paper the existing metrics are the Baselines (K1) and the detectors are Models run (K2); in a method paper the methods you run are Baselines, datasets are Datasets and the metrics are Metrics (K3); libraries are Built on (K4); in a survey, earlier surveys are Baselines and the rest Surveyed."],
    ["Code", "C1", "Folders named \"Name (Venue Year)\" or \"Name (library)\", the usual way to vendor upstream code: it was run."],
    ["Code", "C2", "Rows of a model, metric or dataset list (a table in a models/, metrics/, datasets/ ... folder, or a row naming its upstream repository). Result tables, notes and synthetic data are not read, and a cell must look like a name (no numbers, no lowercase words)."],
    ["Results", "R1", "Methods your result files compare (the baselines on Setup): it was run."],
    ["Joining", "J1", "A name from the code or the results joins a .bib entry when it equals the entry's short name (the title before the colon), is part of its key (tuli2022tranad is TranAD) or labels the table row where it is cited."],
    ["Branches", "B1", "A work links to the research wiki's claim and experiment pages that name it, so you see which branches and leaves each root feeds."],
]

EXP_SEC = re.compile(r"experiment|evaluat|baseline|setup|set-up|result|benchmark|compar|implementation|empirical|study design", re.I)
REL_SEC = re.compile(r"related|background|prior|literature|preliminar", re.I)
COMPARE = re.compile(r"\bcompar\w*|\bbaselines?\b|\bcompetitors?\b|\bagainst\b|\boutperform\w*|\bstate[- ]of[- ]the[- ]art\b|\bwe (?:run|ran|evaluate|evaluated|re-?implement\w*|re-?train\w*|test|tested|benchmark\w*|fit|fitted|include|included)\b|\bdetectors?\b", re.I)
DATA_RE = re.compile(r"\bdatasets?\b|\bcorpus\b|\bcorpora\b|\barchive\b|\bbenchmark suite\b|\bsplits?\b|\bcollection\b", re.I)
BUILT_RE = re.compile(r"\blibrary\b|\btoolkit\b|\bimplementation(?:s)? (?:of|from)\b|\bfollowing\b|\bwe (?:adopt|adopted|follow|followed|borrow|build on|extend)\b|\bprotocol\b|\bdefinition\b|\bdefined (?:in|by)\b", re.I)
METRIC_RE = re.compile(r"\bmetrics?\b|\bmeasures?\b|\bscor(?:e|es|ing)\b|\bF1\b|\bAUC\b|\bprecision\b|\brecall\b|\bevaluation\b", re.I)
DATA_SEC = re.compile(r"dataset|\bdata\b|benchmark", re.I)
T_DATASET = re.compile(r"\bdatasets?\b|\bbenchmark(?:s|ing)?\b|\barchive\b|\bcorpus\b|\brepository\b|\bflawed\b", re.I)
T_METRIC = re.compile(r"\bmetrics?\b|\bmeasures?\b|\bevaluat\w*|\bprecision and recall\b|\bscor(?:e|ing)\b|\bF1\b|\bAUC\b|\baffiliation\b|\bvolume under\b", re.I)
T_SURVEY = re.compile(r"\bsurvey\b|\breview\b|\boverview\b|\btaxonomy\b", re.I)
USED = re.compile(r"\bdatasets?\b|\bcorpus\b|\bcorpora\b|\barchive\b|\bbenchmark suite\b|\blibrary\b|\btoolkit\b|\bimplementation(?:s)? (?:of|from)\b|\bfollowing\b|\bwe (?:use|used|adopt|adopted|follow|followed|borrow)\b|\bprotocol\b|\bsplits?\b", re.I)
RESULT_CAP = re.compile(r"result|performance|comparison|compared|score|accuracy|\bf1\b|auc|precision|recall|error|rank|\bbest\b|\bmean\b|average|\bvs\.?\b", re.I)
NUMCELL = re.compile(r"(?<![\w.])\d+\.\d+")
FOLDER_RE = re.compile(r"^(?P<name>[^()/]{2,60}?)\s*\((?P<tag>[^()/]{2,40})\)$")
VENUE_YEAR = re.compile(r"^(?P<venue>.*?)\s*(?P<year>(?:19|20)\d\d)$")
REPO_AT = re.compile(r"\b([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\s*@\s*([0-9a-f]{6,40})\b")
GH_URL = re.compile(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?(?=[/\s)>\]|`]|$)")
NAME_COLS = ("detector", "model", "method", "baseline", "algorithm", "approach")
FAMILY_COLS = ("family",)
KIND_DIRS = {"models": "method", "model": "method", "baselines": "method", "baseline": "method", "methods": "method", "detectors": "method",
             "algorithms": "method", "competitors": "method", "metrics": "metric", "measures": "metric", "datasets": "dataset", "data": "dataset"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".lemmata", "venv", ".venv", "site-packages", "dist", "build"}
LEAD_WORDS = {"we", "the", "this", "these", "that", "our", "in", "and", "or", "see", "e.g", "i.e", "following", "both", "also", "as", "by", "from", "with", "et", "al", "work", "works", "methods", "models", "detectors", "metrics", "datasets"}
NOT_A_NAME = {"", "-", "—", "none", "n/a", "this study", "ours", "total", "all", "average", "mean"}


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def load(hub):
    d = hub.read_json("related.json", None)
    if not isinstance(d, dict) or not str(d.get("schema", "")).startswith("lemmata.related/"):
        d = {}
    d.setdefault("schema", SCHEMA)
    d.setdefault("marks", {})
    return d


# ------------------------------------------------------------------ the paper
def short_name(title):
    """'TranAD: Deep Transformer Networks for ...' -> 'TranAD'. None when the title has no short name in front."""
    m = re.match(r"\s*([^:]{2,40}):\s", title or "")
    if not m:
        return None
    s = m.group(1).strip()
    words = s.split()
    if len(words) > 3:
        return None
    # a name, not a phrase: one word, or a word with a capital inside, a digit or a hyphen ("Anomaly Detection: A Survey" has none)
    return s if len(words) == 1 or any(re.search(r"[A-Z0-9-]", w[1:]) for w in words) else None


NAMED_RE = re.compile(r"((?:[^\s~]+[\s~]+){0,4})$")


def named_before(code, start):
    """The name written just before a citation: 'USAD~\\cite{..}', 'the TSB-AD benchmark suite~\\cite{..}' -> USAD, TSB-AD."""
    pre = detex(code[:start])[-80:]
    words = re.findall(r"[A-Za-z][\w\-\.%*]*", pre)[-4:]
    last = words[-1].rstrip(".") if words and re.search(r"[A-Za-z][\w\-]*\s*~?\s*$", pre) else None
    if last and re.match(r"^[A-Z][A-Za-z0-9\-]{2,}$", last) and last.lower() not in NOT_A_NAME and last.lower() not in LEAD_WORDS:
        return last                              # S65: 'Affiliation~\cite{..}' names it, even with no capital inside
    for w in reversed(words):
        w = w.rstrip(".")
        if len(w) >= 2 and (re.search(r"[A-Z]", w[1:]) or (re.search(r"\d|-", w) and re.search(r"[A-Z]", w))) and w.lower() not in NOT_A_NAME:
            return w
    return None


def _link(e):
    if e.get("doi"):
        return "https://doi.org/" + e["doi"]
    u = e.get("url") or ""
    if u.startswith("https://"):
        return u
    if u.startswith("http://"):
        return "https://" + u[7:]
    ep = e.get("eprint") or ""
    if re.match(r"^\d{4}\.\d{4,5}(v\d+)?$", ep):
        return "https://arxiv.org/abs/" + ep
    return None


def _authors(a):
    """'Tuli, Shreshth and Casale, Giuliano and Jennings, Nicholas R' -> 'Tuli, Casale, Jennings'."""
    if not a:
        return None
    names = [p.strip() for p in re.split(r"\s+and\s+", a) if p.strip()]
    fam = [(n.split(",")[0] if "," in n else n.split()[-1]).strip() for n in names]
    out = ", ".join(fam[:3])
    return out + (" et al." if len(fam) > 3 else "") if out else None


def _author_year(e):
    """'Huet, Alexis and ...' 2022 -> 'Huet et al. 2022': a readable name for a work with no short name."""
    a = _authors(e.get("author"))
    if not a:
        return None
    fam = a.split(",")[0].replace(" et al.", "").strip()
    return "%s%s%s" % (fam, " et al." if "," in a else "", (" " + str(e["year"])) if e.get("year") else "")


def _sentence(P, idx, key):
    """The sentence around one citation of key on line idx, with the citation shown as [key]."""
    owner = P.owner[idx]
    lo = idx
    ok = lambda j: P.owner[j] == owner and P.lines[j].code.strip() and not SEC_RE.search(P.lines[j].code)
    while lo > 0 and idx - lo < 4 and ok(lo - 1):
        lo -= 1
    hi = idx
    while hi + 1 < len(P.lines) and hi - idx < 4 and ok(hi + 1):
        hi += 1
    marks = []

    def sub(m, line_no):
        keys = [k.strip() for k in m.group(1).split(",") if k.strip()]
        i = len(marks)
        marks.append(keys)
        return " @@C%d%s@@ " % (i, "x" if line_no == idx and key in keys else "")

    raw = " ".join(CITE_RE.sub(lambda m, j=j: sub(m, j), SEC_RE.sub("", P.lines[j].code) if j == idx and SEC_RE.search(P.lines[j].code) else P.lines[j].code) for j in range(lo, hi + 1))
    text = detex(raw)
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\\@])", text)
    hit = next((p for p in parts if re.search(r"@@C\d+x@@", p)), text)
    hit = re.sub(r"@@C(\d+)x?@@", lambda m: "[" + ", ".join(marks[int(m.group(1))]) + "]", hit)
    hit = re.sub(r"\s+([,.;:)])", r"\1", re.sub(r"\s+", " ", hit)).strip()
    return hit[:320]


def _row_label(code):
    """The first cell of a table row: the name the row stands for."""
    if "&" not in code:
        return None
    cell = re.sub(r"\\(?:cite\w*|ref|label)\*?(?:\[[^\]]*\])*\{[^}]*\}", "", code.split("&", 1)[0])
    cell = detex(cell).strip(" ~\\")
    return cell[:60] or None


def _row_text(code):
    """A table row as text: 'PATE [ghorbani2024pate] · 0.81 · 0.22'."""
    t = CITE_RE.sub(lambda m: " [" + ", ".join(k.strip() for k in m.group(1).split(",")) + "] ", code)
    t = detex(re.sub(r"\\\\\s*(\\hline)?\s*$", "", t.strip()))
    return re.sub(r"\s+([,.;:)\]])", r"\1", re.sub(r"\s*&\s*", " \u00b7 ", t)).strip()[:240]


def _table_has_results(P, u):
    if RESULT_CAP.search(u.get("caption") or ""):
        return True
    body = " ".join(P.lines[i].code for i in range(u["begin"], u.get("end", u["begin"]) + 1))
    return len(NUMCELL.findall(body)) >= 4


def paper_cites(P, bib):
    """{bib key: {entry, cites: [...], signals, labels}} for every cited key, in order of first citation."""
    units = {u["key"]: u for u in P.units}
    by_key = {e["key"]: e for e in bib or []}
    top = [None] * len(P.lines)            # the level-1 section each line is under
    cur = None
    for i in range(len(P.lines)):
        k = P.owner[i]
        u = units.get(k)
        while u is not None and u["kind"] != "section" and u.get("parent"):
            u = units.get(u["parent"])
        if u is not None and u["kind"] == "section" and u.get("level") == 1:
            cur = u
        top[i] = cur
    named = {}
    for idx, ln in enumerate(P.lines):
        for m in CITE_RE.finditer(ln.code):
            keys = [k.strip() for k in m.group(1).split(",") if k.strip()]
            if len(keys) == 1:                      # "USAD~\cite{a}" names a; "methods~\cite{a,b}" names neither
                nm = named_before(ln.code, m.start())
                if nm:
                    named.setdefault(keys[0], [])
                    if nm not in named[keys[0]]:
                        named[keys[0]].append(nm)
    out = {}
    for key, idx in P.cites:
        if key not in by_key and key not in out:
            out[key] = {"entry": {"key": key}, "cites": [], "labels": [], "sig": set(), "missing_bib": True, "first": idx}
        w = out.get(key)
        if w is None:
            w = out[key] = {"entry": by_key[key], "cites": [], "labels": [], "sig": set(), "missing_bib": False, "first": idx}
        k = P.owner[idx]
        u = units.get(k)
        sec, flt = u, None
        if u is not None and u["kind"] in ("table", "figure", "equation"):
            flt, sec = u, units.get(u.get("parent"))
        tp = top[idx]
        titles = " ".join(t for t in ((sec or {}).get("title"), (tp or {}).get("title")) if t)
        sent = _row_text(P.lines[idx].code) if u is not None and u["kind"] == "table" and "&" in P.lines[idx].code else _sentence(P, idx, key)
        sig = set()
        label = None
        if flt is not None and flt["kind"] == "table":
            if _table_has_results(P, flt):
                sig.add("results_table")
            label = _row_label(P.lines[idx].code)
            if label and norm(label) not in {norm(x) for x in w["labels"]} and norm(label) not in NOT_A_NAME:
                w["labels"].append(label)
        if EXP_SEC.search(titles) and COMPARE.search(sent):
            sig.add("compare_in_experiments")
        if USED.search(sent):
            sig.add("used_sentence")
        if DATA_RE.search(sent) or DATA_SEC.search((sec or {}).get("title") or ""):
            sig.add("data_sentence")
        if BUILT_RE.search(sent):
            sig.add("built_sentence")
        if METRIC_RE.search(sent):
            sig.add("metric_sentence")
        if REL_SEC.search(titles):
            sig.add("related_section")
        if EXP_SEC.search(titles):
            sig.add("experiments_section")
        w["sig"] |= sig
        if len(w["cites"]) < MAX_CITES:
            w["cites"].append({"where": (flt or sec or {}).get("name") or "Front matter", "section": (sec or {}).get("name"), "table": flt.get("name") if flt and flt["kind"] == "table" else None,
                               "caption": (flt.get("caption") or "")[:160] if flt else None, "row": label, "path": P.lines[idx].path, "line": P.lines[idx].no, "repo": P.repo,
                               "text": sent, "appendix": P.appendix_idx is not None and idx > P.appendix_idx, "signals": sorted(sig)})
        w["n"] = w.get("n", 0) + 1
    for key, w in out.items():
        w["named"] = named.get(key, [])[:3]
    return out


# ------------------------------------------------------------------ the code
def looks_like_name(name):
    """A work's name from a table cell: 'IForest', 'TaPR', 'Range-based PR', 'AutoEncoder'. Not 'end', 'yes', '0.453',
    '24 + 10', 'realMEMTO' (a variant of ours), or a phrase (S65)."""
    s = (name or "").strip()
    if not s or len(s) > 40 or len(s.split()) > 4 or not re.match(r"[A-Za-z]", s):
        return False
    if re.search(r"[\u2026=+]|\.\.\.|\d+\.\d+", s):
        return False
    if not re.search(r"[A-Z]", s):            # every-lowercase cells are words ('end', 'random'), not names
        return False
    if re.match(r"^(?:real|synth|fake|my|our)[A-Z]", s) or "_" in s or re.fullmatch(r"[A-Z]\d{1,2}", s):
        return False                          # variants of a run ('real_TranAD', 'alarm_d0.10'), config ids ('R1')
    return True


VARIANT = re.compile(r"^(?:real|synth|synthetic|fake)[_\- ]?(?=[A-Z])")


def result_name(name):
    """A method name from the result files, as a work: 'real_TranAD' -> 'TranAD'; None for scenario ids and config names."""
    n = VARIANT.sub("", (name or "").strip())
    return n if looks_like_name(n) else None


def _tag(tag):
    m = VENUE_YEAR.match(tag.strip())
    if m:
        return {"venue": m.group("venue").strip() or None, "year": int(m.group("year"))}
    return {"venue": tag.strip(), "year": None}


def _md_cells(line):
    s = line.strip()
    if not (s.startswith("|") and s.endswith("|")):
        return None
    return [c.strip() for c in s.strip("|").split("|")]


def _plain(cell):
    return re.sub(r"\s+", " ", re.sub(r"[`*_]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", cell)).strip()


def code_works(repos, trees):
    """[{name, aliases, kind, venue, year, url, commit, paths, notes}] found in the code repositories (C1, C2)."""
    found = {}

    def add(name, repo, path, kind=None, venue=None, year=None, url=None, commit=None, note=None, rule=None, aliases=()):
        n = norm(name)
        if not n or name.strip().lower() in NOT_A_NAME or len(n) < 2:
            return
        if rule == "C2" and not looks_like_name(name):
            return
        w = found.get(n)
        if w is None and len(n) >= 5:                 # "Range-based" and the folder "Range-based PR" are one work
            n = next((k for k in found if len(k) >= 5 and (k.startswith(n) or n.startswith(k))), n)
            w = found.get(n)
        if w is None:
            w = found[n] = {"name": name.strip(), "aliases": [], "kind": kind, "venue": venue, "year": year, "url": url, "commit": commit, "where": [], "rules": []}
        for a in aliases:
            if norm(a) and norm(a) != n and a not in w["aliases"]:
                w["aliases"].append(a)
        for k, v in (("kind", kind), ("venue", venue), ("year", year), ("url", url), ("commit", commit)):
            if v and not w.get(k):
                w[k] = v
        if rule and rule not in w["rules"]:
            w["rules"].append(rule)
        if len(w["where"]) < MAX_CODE and not any(x["path"] == path and x["repo"] == repo for x in w["where"]):
            w["where"].append({"repo": repo, "path": path, "note": note, "rule": rule})

    for r in repos:
        if r.get("role") == "paper" or r["id"] not in trees:
            continue
        tr = trees[r["id"]]
        try:
            files = list(tr.list_files())
        except Exception:
            continue
        dirs = {}
        for f in files:
            parts = f.split("/")
            if any(p in SKIP_DIRS for p in parts):
                continue
            for d in range(1, min(len(parts), 5)):
                dirs.setdefault("/".join(parts[:d]), None)
        folder_url = {}
        for d in sorted(dirs):
            base = posixpath.basename(d)
            m = FOLDER_RE.match(base)
            if not m or posixpath.dirname(d) and FOLDER_RE.match(posixpath.basename(posixpath.dirname(d))):
                continue
            t = _tag(m.group("tag"))
            parent = posixpath.basename(posixpath.dirname(d)).lower()
            kind = KIND_DIRS.get(parent)
            if t["venue"] and t["venue"].lower() in ("library", "lib", "package", "toolkit"):
                kind, t = "library", {"venue": None, "year": None}
            add(m.group("name"), r["id"], d + "/", kind=kind, venue=t["venue"], year=t["year"], note="upstream code in its own folder", rule="C1")
            folder_url[base.lower()] = m.group("name")
        for f in files:
            if not f.lower().endswith(".md") or f.count("/") > 3 or any(p in SKIP_DIRS for p in f.split("/")):
                continue
            try:
                if tr.size(f) > MAX_MD_BYTES:
                    continue
                text = tr.read(f).decode("utf-8", "replace")
            except Exception:
                continue
            parent = posixpath.basename(posixpath.dirname(f)).lower()
            registry = parent in KIND_DIRS          # S65: a models/ metrics/ datasets/ ... list, not a result table or a note
            header = None
            for no, line in enumerate(text.splitlines(), 1):
                cells = _md_cells(line)
                if cells is None:
                    header = None
                    continue
                if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    continue
                if header is None:
                    header = [_plain(c).lower() for c in cells]
                    continue
                low = [c.lower() for c in cells]
                ni = next((i for i, h in enumerate(header) if h.startswith(NAME_COLS)), None)
                fi = next((i for i, h in enumerate(header) if h.startswith(FAMILY_COLS)), None)
                if ni is None and fi is None:
                    continue
                rowtxt = " | ".join(_plain(c) for c in cells)
                url = commit = None
                m = REPO_AT.search(" ".join(cells))
                if m:
                    url, commit = "https://github.com/" + m.group(1), m.group(2)[:12]
                else:
                    g = GH_URL.search(" ".join(cells))
                    if g:
                        url = "https://github.com/" + g.group(1)
                if not registry and not url:       # S65: tables in results/, docs/, experiments/, synthetic data ... hold scores and scenarios, not works
                    continue
                folder = next((folder_url[x] for c in low for x in folder_url if x in c), None)
                kind = KIND_DIRS.get(parent) or ("metric" if fi is not None and ni is None else "method")
                where = "%s:%d" % (f, no)
                if fi is not None and (ni is None or header[fi] == "family"):
                    fam = _plain(cells[fi]) if fi < len(cells) else ""
                    fam_al = [x.strip() for x in re.split(r"/|\(|\)", fam) if x.strip()]      # "VUS / R-AUC", "TiSAT (SPD)"
                    fam = fam_al[0] if fam_al else fam
                    mi = next((i for i, h in enumerate(header) if "paper name" in h or h.startswith("metric")), None)
                    member = _plain(cells[mi]).split("(")[0].strip() if mi is not None and mi < len(cells) else None
                    add(fam, r["id"], where, kind=kind, url=url, commit=commit, note=rowtxt[:200], rule="C2", aliases=fam_al[1:] + ([member] if member else []))
                    continue
                names = [_plain(x) for x in re.split(r",|;|\band\b", _plain(cells[ni]))]
                if folder and url:                           # the row says where the vendored folder came from
                    add(folder, r["id"], where, url=url, commit=commit, note=rowtxt[:200], rule="C1")
                one = len([x for x in names if x]) == 1      # a row naming several methods points at a library, not at each method's own code
                for nm in names:
                    if nm and len(nm) <= 60:
                        add(nm, r["id"], where, kind=kind, url=url if one else None, commit=commit if one else None, note=rowtxt[:200], rule="C2")
    return list(found.values())[:MAX_WORKS]


# ------------------------------------------------------------------ joining
def _bib_aliases(w):
    e = w["entry"]
    al = [e["key"]]
    sn = short_name(e.get("title"))
    if sn:
        al.append(sn)
    al += w.get("labels") or []
    al += w.get("named") or []
    return al


def _join(name, aliases, works, index):
    """The bib key a code / result name belongs to, or None. index: {norm alias: key}."""
    cands = [name] + list(aliases or [])
    for c in cands:
        k = index.get(norm(c))
        if k:
            return k
    for c in cands:
        n = norm(c)
        if len(n) < 4:
            continue
        hits = [k for k in works if n in norm(k)]
        if len(hits) == 1:
            return hits[0]
    for c in cands:                              # 'Range-based PR' (a folder) and 'Range-based' (named in the paper)
        n = norm(c)
        if len(n) < 6:
            continue
        hits = {k for a, k in index.items() if len(a) >= 6 and (n.startswith(a) or a.startswith(n)) and not k.startswith("code:")}
        if len(hits) == 1:
            return hits.pop()
    for c in cands:
        if len(norm(c)) < 4 or not re.search(r"[A-Z]", c):
            continue
        pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(c) + r"(?![A-Za-z0-9])")
        hits = [k for k, w in works.items() if pat.search(w.get("title") or "")]
        if len(hits) == 1:
            return hits[0]
    return None


def guess_kind(w):
    """method / metric / dataset / library / survey, from the code folder it sits in, else from its title. None when unclear."""
    t = w.get("title") or ""
    if w.get("kind") == "method" and re.search(r"\bbenchmark\b|\bdatasets?\b", t, re.I):
        return "dataset"                      # a benchmark paper vendored under models/ (TSB-AD) is data, not a detector
    if w.get("kind"):
        return w["kind"]
    if T_SURVEY.search(t):
        return "survey"
    if T_DATASET.search(t):
        return "dataset"
    if T_METRIC.search(t):
        return "metric"
    if w.get("measured"):
        return "method"
    return None


def propose(w, study="method"):
    """The role Lemmata proposes for one work, and the rule behind it. study: method / benchmark / survey (S65). It still names
    the S65 roles (compared / run / data); build() turns them into experiment + use with as_role() (S66)."""
    sig, kind, code = w["sig"], w.get("kind"), (w["code"][0]["rule"] if w.get("code") else None)
    ran = bool(w.get("measured") or code or "results_table" in sig or "compare_in_experiments" in sig)
    if study == "survey":
        if kind == "survey":
            return "compared", "K1"
        if kind == "dataset" or "data_sentence" in sig and "experiments_section" in sig:
            return "data", "K3"
        if sig and sig <= {"related_section"} or not w.get("cited"):
            return ("background", "P6") if w.get("cited") else ("surveyed", "K0")
        return "surveyed", "K0"
    if kind == "dataset" or ("data_sentence" in sig and kind not in ("method", "metric")):
        return "data", "K3" if kind == "dataset" else "P5"
    if kind == "library" or ("built_sentence" in sig and not ran):
        return "built_on", "K4" if kind == "library" else "P5"
    if study == "benchmark":
        if kind == "metric" or ("metric_sentence" in sig and not code and kind != "method"):
            return "compared", "K1"               # a metric paper's baselines are the metrics it argues about
        if ran or kind == "method":
            return "run", "K2"                    # detectors a metric or benchmark paper runs to have something to score
        return "background", "P6"
    if w.get("measured"):
        return "compared", "R1"
    if "results_table" in sig and kind != "metric":
        return "compared", "P3"
    if code and kind != "metric":
        return "compared", code
    if "compare_in_experiments" in sig and kind != "metric":
        return "compared", "P4"
    if kind == "metric":
        return "data", "K3"                       # a method paper scores with it
    if "used_sentence" in sig:
        return "built_on", "P5"
    return "background", "P6"


def _reasons(w):
    """Why the work is in the paper, from the evidence, strongest first. Each: {rule, text, cite index or None}."""
    out = []
    if w["measured"]:
        out.append({"rule": "R1", "text": "Your result files compare it (" + ", ".join(w["measured"][:3]) + ")."})
    for i, c in enumerate(w["cites"]):
        if "results_table" in c["signals"]:
            out.append({"rule": "P3", "text": "Cited in %s%s." % (c["table"] or c["where"], (" as the row \u201c%s\u201d" % c["row"]) if c.get("row") else ""), "cite": i})
            break
    for x in w["code"][:2]:
        at = (" (%s @ %s)" % (x["url"].replace("https://github.com/", ""), x["commit"])) if x.get("url") and x.get("commit") else ""
        if x["rule"] == "C2":
            out.append({"rule": "C2", "text": "Listed in your code's table %s%s: %s" % (x["path"], at, x.get("note") or "")})
        else:
            out.append({"rule": x["rule"], "text": "Run from your code: %s%s." % (x["path"], at)})
    for rule, s in (("P4", "compare_in_experiments"), ("P5", "used_sentence"), ("P6", "related_section")):
        for i, c in enumerate(w["cites"]):
            if s in c["signals"]:
                out.append({"rule": rule, "text": "%s: \u201c%s\u201d" % (c["where"], c["text"]), "cite": i})
                break
    if not out and w["cites"]:
        c = w["cites"][0]
        out.append({"rule": "P6", "text": "%s: \u201c%s\u201d" % (c["where"], c["text"]), "cite": 0})
    return out


def build(P, bib, repos, trees, setup, store, study=None, pages=None):
    """The Related works page. P: the parsed paper or None; bib: its .bib entries; setup: the Setup document (R1)."""
    pc = paper_cites(P, bib) if P is not None else {}
    works = {}
    index = {}
    for key, w in pc.items():
        e = w["entry"]
        strong = short_name(e.get("title")) or (w["named"][0] if w["named"] else None) or (w["labels"][0] if w["labels"] else None)
        works[key] = {"id": "bib:" + key, "key": key, "name": strong or _author_year(e) or key, "name_weak": not strong, "title": e.get("title"),
                      "authors": _authors(e.get("author")), "year": e.get("year"), "venue": e.get("venue"), "link": _link(e), "bib_line": e.get("line"), "bib_path": e.get("path"),
                      "missing_bib": w["missing_bib"], "cites": w["cites"], "n_cites": w.get("n", 0), "sig": set(w["sig"]), "labels": w["labels"], "code": [], "measured": [],
                      "kind": None, "first": w["first"], "cited": True}
        for a in _bib_aliases(w):
            index.setdefault(norm(a), key)
    extra = {}

    def attach(name, aliases, fill):
        k = _join(name, aliases, works, index)
        if k is None:
            n = norm(name)
            if len(n) >= 5:                    # 'Sub-Adjacent' from the results and the folder 'Sub-Adjacent Transformer' are one work
                n = next((x[5:] for x in extra if len(x) >= 10 and (x[5:].startswith(n) or n.startswith(x[5:]))), n)
            k = "code:" + n
            if k not in extra:
                extra[k] = {"id": k, "key": None, "name": name, "title": None, "authors": None, "year": None, "venue": None, "link": None, "missing_bib": False,
                            "cites": [], "n_cites": 0, "sig": set(), "labels": [], "code": [], "measured": [], "kind": None, "first": 10 ** 9, "cited": False}
            for a in [name] + list(aliases or []):
                index.setdefault(norm(a), k)
            w = extra[k]
        else:
            w = works.get(k) or extra[k]
        fill(w)

    for cw in code_works(repos or [], trees or {}):
        def fill(w, cw=cw):
            for x in cw["where"]:
                if len(w["code"]) < MAX_CODE:
                    w["code"].append({"repo": x["repo"], "path": x["path"], "note": x.get("note"), "url": cw.get("url"), "commit": cw.get("commit"), "rule": x.get("rule") or "C1"})
            w["kind"] = w["kind"] or cw.get("kind")
            if w.get("name_weak"):              # "Huet et al. 2022" reads better as the folder's name, "Affiliation"
                w["aka"] = w.get("aka") or []
                w["aka"].append(w["name"])
                w["name"], w["name_weak"] = cw["name"], False
            if not w.get("cited"):
                w["venue"] = w["venue"] or cw.get("venue")
                w["year"] = w["year"] or cw.get("year")
                if cw.get("url") and not w.get("link"):
                    w["link"] = cw["url"]
            w.setdefault("aka", [])
            for a in [cw["name"]] + cw["aliases"]:
                if norm(a) != norm(w["name"]) and a not in w["aka"]:
                    w["aka"].append(a)
            w["repo_url"] = w.get("repo_url") or cw.get("url")
        attach(cw["name"], cw["aliases"], fill)

    exp_names = {x["id"]: x["name"] for x in (setup or {}).get("experiments") or []}
    for it in (setup or {}).get("items") or []:
        if it.get("kind") != "method" or it.get("role") not in ("base", "baseline", "compared"):
            continue
        rname = result_name(it.get("name"))
        if rname is None:                      # S65: 'alarm_d0.10', 'early', 'R1' are scenarios and configs, not works
            continue
        xs = list(dict.fromkeys(u["x"] for u in it.get("uses") or []))
        cites = [c["key"] for c in ((it.get("paper") or {}).get("cites") or [])]

        def fill(w, it=it, xs=xs):
            for x in xs:
                nm = exp_names.get(x) or x
                if nm not in w["measured"]:
                    w["measured"].append(nm)
            if not xs and "your result files" not in w["measured"]:
                w["measured"].append("your result files")
            w["kind"] = w["kind"] or "method"
        k = cites[0] if len(cites) == 1 and cites[0] in works else None
        if k:
            fill(works[k])
        else:
            attach(rname, [a for a in (it.get("aliases") or []) if result_name(a)], fill)

    rows, uncited = [], []
    marks = store.get("marks") or {}
    sk = study if study in ("method", "benchmark", "survey") else "method"
    for w in list(works.values()) + list(extra.values()):
        w["kind"] = guess_kind(w)
        role, rule = propose(w, sk)
        m = marks.get(w["id"]) or {}
        if P is not None and not w["cited"]:        # S65: not cited -> not a related work; one check line instead
            uncited.append({"id": w["id"], "name": w["name"], "kind": w["kind"], "aka": w.get("aka") or [], "code": w["code"][:2], "measured": w["measured"][:3],
                            "link": w.get("link") or w.get("repo_url"), "ignored": bool(m.get("ignored")), "note": m.get("note")})
            continue
        reasons = _reasons(w)
        prole, puse = as_role(role, w["kind"])
        mrole, muse = as_role(m.get("role"), w["kind"])
        if m.get("use") in USES and mrole == "experiment":
            muse = m["use"]
        role = prole
        use = (muse or puse) if (mrole or prole) == "experiment" else None
        note = m.get("note") or m.get("why")       # S55 kept a "why"; it reads on as the note
        w.update(sig=sorted(w["sig"]), proposed=role, rule=rule, role=mrole or role, confirmed=bool(mrole), corrected=bool(mrole) and (mrole != role or bool(muse) and muse != puse),
                 use=use, proposed_use=puse, note=note, tags=list(m.get("tags") or []), reasons=reasons, why_auto=reasons[0]["text"] if reasons else None,
                 mark_by=m.get("by"), mark_at=m.get("at"), aka=w.get("aka") or [], repo_url=w.get("repo_url"), links=[])
        w["category"], w["why"] = w["role"], note     # older readers (garden, snapshots)
        rows.append(w)
    link_pages(rows, pages or [])
    order = {c: i for i, c in enumerate(ROLES)}
    uorder = {u: i for i, u in enumerate(USES)}
    rows.sort(key=lambda r: (order[r["role"]], uorder.get(r.get("use"), 9), r["first"], r["name"].lower()))
    rows = rows[:MAX_WORKS]
    uncited.sort(key=lambda u: (u["ignored"], u["name"].lower()))
    counts = {c: sum(1 for r in rows if r["role"] == c) for c in ROLES}
    for u in USES:
        counts["use_" + u] = sum(1 for r in rows if r["role"] == "experiment" and r["use"] == u)
    ran = [r for r in rows if r["role"] == "experiment"]
    counts.update(total=len(rows), confirmed=sum(1 for r in rows if r["confirmed"]), corrected=sum(1 for r in rows if r["corrected"]),
                  not_cited=sum(1 for r in rows if not r["cited"]), uncited=sum(1 for u in uncited if not u["ignored"]), uncited_ignored=sum(1 for u in uncited if u["ignored"]),
                  with_note=sum(1 for r in rows if r["note"]), with_why=sum(1 for r in rows if r["note"]), missing_bib=sum(1 for r in rows if r["missing_bib"]),
                  linked=sum(1 for r in rows if r["links"]), experimented=len(ran), experimented_unconfirmed=sum(1 for r in ran if not r["confirmed"]))
    tags = sorted({t for r in rows for t in r["tags"]}, key=str.lower)
    sources = {"paper": P is not None, "bib": len(bib or []), "cited_keys": len(pc), "code_repos": sum(1 for r in repos or [] if r.get("role") != "paper" and r["id"] in (trees or {})),
               "results": bool((setup or {}).get("items")), "wiki_pages": len(pages or [])}
    return {"schema": SCHEMA, "study": study, "rows": rows, "uncited": uncited[:MAX_WORKS], "counts": counts, "sources": sources, "procedure": PROCEDURE,
            "roles": list(ROLES), "role_word": ROLE_WORD, "role_test": ROLE_TEST, "uses": list(USES), "use_word": USE_WORD, "use_test": USE_TEST, "categories": list(ROLES), "tags": tags}


# ------------------------------------------------------------------ roots -> stem and branches (S65)
def link_pages(rows, pages):
    """Each work's links to the wiki's claim and experiment pages that name it (its key, its name or another name of it)."""
    if not pages:
        return
    texts = []
    for pg in pages:
        t = (pg.get("type") or "")
        if t not in ("claim", "experiment", "overview"):
            continue
        texts.append((pg, (pg.get("title") or "") + "\n" + (pg.get("body") or "")))
    for r in rows:
        names = {r["name"]} | set(r.get("aka") or []) | set(r.get("labels") or [])
        pats = []
        for n in names:
            n = (n or "").strip()
            if len(n) < 3 or not re.search(r"[A-Z0-9]", n) or re.search(r" et al\.", n):
                continue
            pats.append(re.compile(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])"))
        if r.get("key"):
            pats.append(re.compile(r"(?<![A-Za-z0-9])" + re.escape(r["key"]) + r"(?![A-Za-z0-9])"))
        meas = {norm(x) for x in r.get("measured") or []}
        for pg, text in texts:
            hit = any(p.search(text) for p in pats) or (pg["type"] == "experiment" and norm(pg.get("title") or "") in meas)
            if hit and len(r["links"]) < MAX_LINKS:
                r["links"].append({"path": pg["path"], "type": pg["type"], "title": pg.get("title") or pg["path"]})
        r["links"].sort(key=lambda x: ({"overview": 0, "claim": 1, "experiment": 2}.get(x["type"], 3), x["title"].lower()))


# ------------------------------------------------------------------ the researcher's marks
def mark(store, wid, role=None, note=None, tags=None, ignored=None, by="you", clear=False, use=None):
    """The researcher's role, tags and note for one work (or ignored=True for a work in the code the paper does not cite).
    clear=True forgets everything (Lemmata's proposal shows again). Lemmata never writes these itself."""
    if not isinstance(wid, str) or not re.match(r"^(bib|code):", wid) or len(wid) > 200:
        raise BadRequest("id must name a work")
    marks = store.setdefault("marks", {})
    if clear:
        marks.pop(wid, None)
        return store
    m = dict(marks.get(wid) or {})
    if "category" in m and "role" not in m:        # an S55 mark: its category meant something else; keep only its reason
        m.pop("category", None)
    if role is not None:
        r2, u2 = as_role(role)
        if r2 is None:
            raise BadRequest("role must be one of " + ", ".join(ROLES))
        m["role"] = r2
        if r2 != "experiment":
            m.pop("use", None)
        elif u2 and use is None and role != "data":
            m["use"] = u2
    if use is not None:
        if use not in USES and use != "":
            raise BadRequest("use must be one of " + ", ".join(USES))
        if use:
            m["use"] = use
            m["role"] = "experiment"
        else:
            m.pop("use", None)
    if note is not None:
        if not isinstance(note, str):
            raise BadRequest("note must be text")
        note = " ".join(note.split())[:MAX_WHY]
        m.pop("why", None)
        if note:
            m["note"] = note
        else:
            m.pop("note", None)
    if tags is not None:
        if isinstance(tags, str):
            tags = tags.split(",")
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise BadRequest("tags must be a list of words")
        out = []
        for t in tags:
            t = " ".join(t.split()).strip("#")[:MAX_TAG]
            if t and t.lower() not in [x.lower() for x in out]:
                out.append(t)
        if out:
            m["tags"] = out[:MAX_TAGS]
        else:
            m.pop("tags", None)
    if ignored is not None:
        if ignored:
            m["ignored"] = True
        else:
            m.pop("ignored", None)
    if not any(k in m for k in ("role", "use", "note", "why", "tags", "ignored")):
        marks.pop(wid, None)
        return store
    m.update(by=by, at=now_iso())
    marks[wid] = m
    return store


def confirm_all(store, view, by="you"):
    """Accept Lemmata's proposed role for every work not marked yet."""
    marks = store.setdefault("marks", {})
    for r in view["rows"]:
        m = dict(marks.get(r["id"]) or {})
        if not m.get("role"):
            m.pop("category", None)
            m.update(role=r["proposed"], by=by, at=now_iso())
            if r["proposed"] == "experiment" and r.get("proposed_use") and not m.get("use"):
                m["use"] = r["proposed_use"]
            marks[r["id"]] = m
    return store
