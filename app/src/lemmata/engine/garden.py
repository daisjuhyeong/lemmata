"""The research garden (S43): how complete one research is, on three axes, and the plant that shows it.

Founder (chat 2026-12-11): "각 하나의 연구를 내가 키우는 화분처럼 특색있게 꾸미고 대쉬보드 현황처럼 얼마나 연구의 완성도가
있는지 확인하고 싶어 ... 논문의 작성 완성도, 실험 정도의 완성도, 그리고 설계 논리 및 novelty 완성도. 이거는 이미 github이나
여러 기업이나 연구실에서 기준을 설정을 했을 것 같아. 그것들을 참고해서 만들도록 해."

No new criteria are invented here. Every item is taken from a published checklist and links to it:
    writing      NeurIPS Paper Checklist (claims, limitations, theory), the venue roadmap the researcher confirmed (S40)
    experiments  Papers with Code ML Code Completeness Checklist (5 items), NeurIPS checklist (reproducibility, error bars,
                 compute), NeurIPS Evaluations & Datasets guidelines for benchmark papers
    design       DARPA Heilmeier Catechism, NeurIPS reviewer criteria (quality, clarity, significance, originality)
Each item says who checked it: Lemmata (from the files), or you (a mark). Novelty cannot be measured by rules: the design
axis scores whether each question is answered and backed, never whether the answer is good. That stays the researcher's.

The plant is data, not decoration: roots = design logic, stem and branches = experiments, leaves and flowers = writing.
Branches are the claims (or a survey's taxonomy categories); leaves are their experiments (or surveyed models).
Pure functions over a context the engine assembles (Engine.garden); marks are kept in garden.json in the project's hub dir.
"""
import fnmatch
import re

from .errors import BadRequest
from .survey import sha

STORE = "garden.json"
SCHEMA = "lemmata.garden/1"
AXES = ("writing", "experiments", "design")
AXIS_WORDS = {"writing": "Paper writing", "experiments": "Experiments", "design": "Design logic and novelty"}
STAGES = ("seed", "sprout", "leafing", "budding", "blooming")      # by the mean of the three axes: <15, <35, <60, <85, else

NEURIPS_CHECKLIST = "https://neurips.cc/public/guides/PaperChecklist"
NEURIPS_REVIEW = "https://neurips.cc/Conferences/2026/ReviewerGuidelines"
NEURIPS_ED = "https://neurips.cc/Conferences/2026/EvaluationsDatasetsReviewerGuidelines"
PWC = "https://github.com/paperswithcode/releasing-research-code"
PINEAU = "https://www.cs.mcgill.ca/~jpineau/ReproducibilityChecklist.pdf"
HEILMEIER = "https://www.darpa.mil/about/heilmeier-catechism"
CSUR = "https://dl.acm.org/journal/csur/author-guidelines"
KINDS = ("method", "benchmark", "survey")
REVIEW_ASPECTS = "https://arxiv.org/abs/2102.00176"     # ReviewAdvisor (Yuan, Liu, Neubig 2022), aspects from the ACL review form
AI_SCIENTIST = "https://arxiv.org/abs/2408.06292"       # the AI Scientist's automated reviewer: NeurIPS form, soundness/presentation/contribution

# Each axis is one sub-score of the NeurIPS review form, the form that automated reviewers such as the AI Scientist's fill in.
AXIS_REVIEW = {"writing": "Presentation", "experiments": "Soundness", "design": "Contribution"}
# Each item also answers one review aspect of the ACL review form as ReviewAdvisor annotates reviews, so the garden can say
# which aspects a reviewer would find thin.
ASPECTS = ("Motivation", "Originality", "Soundness", "Substance", "Replicability", "Meaningful comparison", "Clarity")
ASPECT = {
    "w_abstract": "Clarity", "w_intro": "Motivation", "w_related": "Meaningful comparison", "w_method": "Clarity", "w_taxonomy": "Clarity",
    "w_results": "Substance", "w_limits": "Soundness", "w_conclusion": "Clarity", "w_claims": "Soundness", "w_refs": "Clarity",
    "w_consistent": "Soundness", "w_venue": "Clarity",
    "x_deps": "Replicability", "x_train": "Replicability", "x_eval": "Replicability", "x_models": "Replicability", "x_readme": "Replicability",
    "x_linked": "Soundness", "x_numbers": "Soundness", "x_fresh": "Replicability", "x_error": "Soundness", "x_ablation": "Substance",
    "x_setup": "Replicability", "x_compute": "Replicability", "x_rerun": "Replicability", "x_baselines": "Meaningful comparison",
    "x_models_list": "Substance", "x_coverage": "Substance",
    "d_what": "Motivation", "d_today": "Meaningful comparison", "d_new": "Originality", "d_who": "Motivation", "d_risks": "Soundness",
    "d_checks": "Soundness", "d_closest": "Originality", "d_sound": "Soundness", "d_core": "Motivation",
}

# id, axis, label, basis (short name of the source), source url, check, kinds it applies to (None = all)
RUBRIC = [
    # --- writing: leaves and flowers
    ("w_abstract", "writing", "An abstract that states the problem and the result", "NeurIPS checklist 1 (Claims)", NEURIPS_CHECKLIST, ("tex_abstract",), None),
    ("w_intro", "writing", "An introduction section", "NeurIPS checklist 1 (Claims)", NEURIPS_CHECKLIST, ("tex_section", ["Introduction"]), None),
    ("w_related", "writing", "Related work, or earlier surveys, discussed", "NeurIPS reviewer criteria (Originality)", NEURIPS_REVIEW, ("tex_section", ["Related", "Background", "Prior work", "Previous surveys", "Existing surveys"]), None),
    ("w_method", "writing", "The method or the benchmark design described", "NeurIPS checklist 4 (Reproducibility)", NEURIPS_CHECKLIST, ("tex_section", ["Method", "Approach", "Model", "Framework", "Benchmark", "Metric", "Evaluation protocol", "Problem", "Preliminar"]), ("method", "benchmark")),
    ("w_taxonomy", "writing", "A taxonomy that organises the surveyed work", "ACM Computing Surveys author guidelines", CSUR, ("taxonomy",), ("survey",)),
    ("w_results", "writing", "A results or experiments section", "NeurIPS checklist 1 (Claims)", NEURIPS_CHECKLIST, ("tex_section", ["Experiment", "Result", "Evaluation", "Empirical", "Analysis", "Findings"]), ("method", "benchmark")),
    ("w_limits", "writing", "Limitations stated", "NeurIPS checklist 2 (Limitations)", NEURIPS_CHECKLIST, ("tex_section_or_text", ["Limitation", "Threats to validity"]), None),
    ("w_conclusion", "writing", "A conclusion, or open problems and future directions", "NeurIPS checklist 1 (Claims)", NEURIPS_CHECKLIST, ("tex_section", ["Conclusion", "Future", "Open problem", "Open challenge", "Discussion"]), None),
    ("w_claims", "writing", "Every claim in the paper backed by a finding", "NeurIPS checklist 1 (Claims)", NEURIPS_CHECKLIST, ("claims_backed",), None),
    ("w_refs", "writing", "Every reference exists and every citation resolves", "NeurIPS checklist 12 (Licenses and credit)", NEURIPS_CHECKLIST, ("no_findings", ["reference_unmatched", "undefined_cite"]), None),
    ("w_consistent", "writing", "Main text and appendix agree", "NeurIPS checklist 4 (Reproducibility)", NEURIPS_CHECKLIST, ("no_findings", ["main_appendix_mismatch", "undefined_ref", "unreferenced_float"]), None),
    ("w_venue", "writing", "The target venue's requirements met", "Venue roadmap you confirmed (Ready to submit?)", None, ("venue",), None),
    # --- experiments: stem and branches
    ("x_deps", "experiments", "Dependencies listed (requirements, environment)", "ML Code Completeness Checklist 1", PWC, ("code_files", ["requirements*.txt", "environment*.yml", "environment*.yaml", "pyproject.toml", "setup.py", "Pipfile", "conda*.yml", "uv.lock", "Dockerfile"]), ("method", "benchmark")),
    ("x_train", "experiments", "Code that runs the experiments", "ML Code Completeness Checklist 2", PWC, ("code_files", ["*train*.py", "*run*.py", "*main*.py", "*experiment*.py", "*bench*.py", "scripts/*", "*.sh", "*.ipynb"]), ("method", "benchmark")),
    ("x_eval", "experiments", "Evaluation code", "ML Code Completeness Checklist 3", PWC, ("code_files", ["*eval*.py", "*test*.py", "*metric*.py", "*score*.py", "*measure*.py"]), ("method", "benchmark")),
    ("x_models", "experiments", "Trained models, or outputs, available", "ML Code Completeness Checklist 4", PWC, ("code_or_readme", ["*.pt", "*.pth", "*.ckpt", "*.pkl", "*.joblib", "*.safetensors", "*.h5", "results/*", "outputs/*"], ["pretrained", "checkpoint", "weights", "download", "zenodo", "huggingface"]), ("method", "benchmark")),
    ("x_readme", "experiments", "README with a results table and the commands that make it", "ML Code Completeness Checklist 5", PWC, ("readme_table",), ("method", "benchmark")),
    ("x_linked", "experiments", "Every claim has an experiment behind it", "NeurIPS checklist 1 (Claims)", NEURIPS_CHECKLIST, ("claims_tested",), ("method", "benchmark")),
    ("x_numbers", "experiments", "Numbers in the paper match the result files", "ML Reproducibility Checklist (Pineau)", PINEAU, ("numbers",), ("method", "benchmark")),
    ("x_fresh", "experiments", "No result is older than the code or config it depends on", "ML Reproducibility Checklist (Pineau)", PINEAU, ("fresh",), ("method", "benchmark")),
    ("x_error", "experiments", "Error bars, seeds or significance reported", "NeurIPS checklist 7 (Statistical significance)", NEURIPS_CHECKLIST, ("tex_text", ["standard deviation", "std", "\\pm", "±", "confidence interval", "error bar", "seeds", "significan", "p-value", "averaged over"]), ("method", "benchmark")),
    ("x_ablation", "experiments", "Ablations or sensitivity analyses show what each part contributes", "ACL review form (Substance) · ReviewAdvisor", REVIEW_ASPECTS, ("tex_text", ["ablation", "ablate", "sensitivity analysis", "w/o "]), ("method", "benchmark")),
    ("x_setup", "experiments", "Datasets, splits and hyperparameters given", "NeurIPS checklist 6 (Experimental setting)", NEURIPS_CHECKLIST, ("tex_text", ["hyperparameter", "learning rate", "batch size", "split", "window size", "implementation detail", "experimental setting", "experimental setup"]), ("method", "benchmark")),
    ("x_compute", "experiments", "Compute used is stated", "NeurIPS checklist 8 (Compute resources)", NEURIPS_CHECKLIST, ("tex_text", ["GPU", "CPU", "A100", "V100", "H100", "RTX", "hours", "runtime", "compute"]), ("method", "benchmark")),
    ("x_rerun", "experiments", "Another team could re-run the benchmark (data access, docs)", "NeurIPS Evaluations & Datasets guidelines", NEURIPS_ED, ("tex_text", ["publicly available", "open source", "github.com", "datasheet", "data card", "croissant", "license", "available at"]), ("benchmark",)),
    ("x_baselines", "experiments", "Baselines listed with their paper and code", "NeurIPS reviewer criteria (Quality)", NEURIPS_REVIEW, ("baselines",), ("method", "benchmark")),
    ("x_models_list", "experiments", "The public list of surveyed models agrees with the paper", "ACM Computing Surveys author guidelines", CSUR, ("venue_item", "list"), ("survey",)),
    ("x_coverage", "experiments", "Recent work covered, several years backing each trend", "ACM Computing Surveys author guidelines", CSUR, ("venue_item", "trends"), ("survey",)),
    # --- design logic and novelty: roots (Heilmeier questions, then the reviewer criteria)
    ("d_what", "design", "What are you trying to do, without jargon?", "Heilmeier Catechism 1", HEILMEIER, ("problem",), None),
    ("d_today", "design", "How is it done today, and what are the limits?", "Heilmeier Catechism 2", HEILMEIER, ("tex_section", ["Related", "Background", "Prior work", "Previous surveys", "Existing surveys", "Motivation"]), None),
    ("d_new", "design", "What is new in your approach, and why will it work?", "Heilmeier Catechism 3 · NeurIPS Originality", HEILMEIER, ("tex_text", ["contribution", "we propose", "we introduce", "novel", "for the first time", "unlike", "in contrast to"]), None),
    ("d_who", "design", "Who cares? If you succeed, what difference does it make?", "Heilmeier Catechism 4 · NeurIPS Significance", HEILMEIER, ("you",), None),
    ("d_risks", "design", "What are the risks?", "Heilmeier Catechism 5", HEILMEIER, ("tex_section_or_text", ["Limitation", "Threats to validity", "Risk", "Failure"]), None),
    ("d_checks", "design", "How will you know you succeeded (the tests that decide each claim)?", "Heilmeier Catechism 8", HEILMEIER, ("hypotheses",), None),
    ("d_closest", "design", "The closest earlier work named, and how this differs", "NeurIPS reviewer criteria (Originality)", NEURIPS_REVIEW, ("you",), None),
    ("d_sound", "design", "Claims supported by theory or experiments", "NeurIPS reviewer criteria (Quality)", NEURIPS_REVIEW, ("claims_backed",), None),
    ("d_core", "design", "The core message confirmed by you", "Lemmata, hypothesis first (ADR-008)", None, ("core",), None),
]


def load(hub):
    d = hub.read_json(STORE, None)
    if not isinstance(d, dict) or not isinstance(d.get("marks"), dict):
        d = {"schema": SCHEMA, "marks": {}}
    return d


def mark(d, item, state, note=None, at=None):
    """You checked an item yourself (yes), decided it does not apply (na), or take the mark back (clear)."""
    ids = {r[0] for r in RUBRIC}
    if item not in ids:
        raise BadRequest("unknown item %r" % item)
    if state == "clear":
        d["marks"].pop(item, None)
    elif state in ("yes", "na"):
        if note is not None and (not isinstance(note, str) or len(note) > 500):
            raise BadRequest("note must be text of at most 500 characters")
        d["marks"][item] = {"state": state, "note": (note or "").strip() or None, "at": at}
    else:
        raise BadRequest("state must be yes, na or clear")
    return d


# ------------------------------------------------------------------ the checks
def _sections(files):
    out = []
    for f, t in files.items():
        for m in re.finditer(r"\\(?:sub)*section\*?\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", t):
            out.append({"title": m.group(1).strip(), "path": f, "line": t[:m.start()].count("\n") + 1})
    return out


def _text(files):
    return "\n".join(re.sub(r"(?<!\\)%.*", "", t) for t in files.values())


def _find_section(secs, words):
    for s in secs:
        if any(w.lower() in s["title"].lower() for w in words):
            return s
    return None


def _match(files, pats):
    hits = []
    for f in files:
        name = f.rsplit("/", 1)[-1]
        if any(fnmatch.fnmatch(f.lower(), p.lower()) or fnmatch.fnmatch(name.lower(), p.lower()) for p in pats):
            hits.append(f)
    return hits


def _stage_counts(claims):
    live = [c for c in claims if c.get("state") != "rejected"]
    return live, sum(1 for c in live if c.get("stage") in ("finding", "refuted"))


def check(chk, ctx):
    """-> (state, why, where, value). state: done | part | open | you | na; value in [0, 1] for the score."""
    name = chk[0]
    files, secs = ctx["files"], ctx["sections"]
    if name.startswith("tex") and not files:
        return "open", "No paper is linked yet, so Lemmata cannot read it.", None, 0.0
    if name == "tex_abstract":
        m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", ctx["text"], re.S)
        n = len(re.findall(r"[A-Za-z][\w'-]*", m.group(1))) if m else 0
        return ("done", "An abstract of %d words." % n, None, 1.0) if n >= 30 else ("part", "The abstract has only %d words." % n, None, 0.5) if m else ("open", "No abstract environment found.", None, 0.0)
    if name in ("tex_section", "tex_section_or_text"):
        s = _find_section(secs, chk[1])
        if s:
            return "done", "Section \u201c%s\u201d." % s["title"], {"path": s["path"], "line": s["line"]}, 1.0
        if name == "tex_section_or_text":
            hit = next((w for w in chk[1] if w.lower() in ctx["text"].lower()), None)
            if hit:
                return "part", "Mentioned (\u201c%s\u201d) but no section of its own." % hit, None, 0.5
        return "open", "No section on %s." % " / ".join(chk[1][:3]).lower(), None, 0.0
    if name == "tex_text":
        low = ctx["text"].lower()
        hits = [w for w in chk[1] if w.lower() in low]
        return ("done", "The paper says %s." % ", ".join("\u201c%s\u201d" % h for h in hits[:3]), None, 1.0) if hits else ("open", "Nothing in the paper says %s." % ", ".join(chk[1][:3]), None, 0.0)
    if name == "claims_backed":
        live, done = _stage_counts(ctx["claims"])
        if not live:
            return "open", "No claims yet. Lemmata drafts them from the paper on the Claims page.", None, 0.0
        v = done / len(live)
        return ("done" if v == 1 else "part" if v else "open"), "%d of %d claims are findings." % (done, len(live)), None, v
    if name == "claims_tested":
        live = [c for c in ctx["claims"] if c.get("state") != "rejected"]
        if not live:
            return "open", "No claims yet.", None, 0.0
        n = sum(1 for c in live if ctx["leaves"].get(c["id"]))
        v = n / len(live)
        return ("done" if v == 1 else "part" if v else "open"), "%d of %d claims have an experiment." % (n, len(live)), None, v
    if name == "no_findings":
        bad = [f for f in ctx["findings"] if any(str(f.get("check") or f.get("id") or "").startswith(p) for p in chk[1]) and ctx.get("triage", {}).get(f.get("id")) != "ignored"]
        if not files:
            return "open", "No paper is linked yet.", None, 0.0
        return ("done", "No open finding.", None, 1.0) if not bad else ("open", "%d open: %s" % (len(bad), (bad[0].get("title") or bad[0].get("rule") or "")[:120]), None, 0.0)
    if name == "venue":
        v = ctx.get("venue") or {}
        rm = v.get("roadmap")
        if not rm:
            return "open", "No target venue yet. Name one on Ready to submit?", None, 0.0
        c = rm["counts"]
        tot = c["total"] - c.get("na", 0)
        val = (c["done"] / tot) if tot else 1.0
        return ("done" if val == 1 else "part" if val else "open"), "%s: %d of %d items done." % (v.get("profile", {}).get("venue") or "Venue", c["done"], tot), None, val
    if name == "venue_item":
        rm = (ctx.get("venue") or {}).get("roadmap")
        it = next((i for s in (rm or {}).get("steps", []) for i in s["items"] if i["id"] == chk[1] or i["check"] == "lemmata:" + chk[1]), None)
        if not it:
            return "open", "Lemmata has not checked this yet (Ready for CSUR?).", None, 0.0
        st = it["state"]
        return ({"done": "done", "na": "na"}.get(st, "open"), it.get("why") or "", None, 1.0 if st == "done" else 0.0)
    if name in ("code_files", "code_or_readme"):
        if not ctx["code_files"]:
            return "open", "No code repository is linked.", None, 0.0
        hits = _match(ctx["code_files"], chk[1])
        if hits:
            return "done", "%s%s." % (", ".join(hits[:3]), " and %d more" % (len(hits) - 3) if len(hits) > 3 else ""), {"path": hits[0], "repo": "code"}, 1.0
        if name == "code_or_readme":
            low = ctx["readme"].lower()
            w = next((w for w in chk[2] if w in low), None)
            if w:
                return "done", "The README mentions \u201c%s\u201d." % w, None, 1.0
        return "open", "No file like %s." % ", ".join(chk[1][:3]), None, 0.0
    if name == "readme_table":
        if not ctx["readme"]:
            return "open", "No README in the code repository.", None, 0.0
        table = bool(re.search(r"^\s*\|.*\|\s*$\n^\s*\|\s*:?-{3,}", ctx["readme"], re.M))
        cmd = bool(re.search(r"```|python |bash |\$ ", ctx["readme"]))
        if table and cmd:
            return "done", "A results table and the commands.", {"path": "README.md", "repo": "code"}, 1.0
        if table or cmd:
            return "part", "The README has %s but no %s." % (("a table", "commands") if table else ("commands", "results table")), {"path": "README.md", "repo": "code"}, 0.5
        return "open", "The README has no results table.", {"path": "README.md", "repo": "code"}, 0.0
    if name == "numbers":
        n = (ctx.get("numbers") or {}).get("counts") or {}
        tot = n.get("total") or 0
        if not tot:
            return "open", "Key numbers are not set up yet (Key numbers page).", None, 0.0
        v = (n.get("ok") or 0) / tot
        return ("done" if v == 1 else "part" if v else "open"), "%d of %d numbers match their files." % (n.get("ok") or 0, tot), None, v
    if name == "fresh":
        xs = [x for l in ctx["leaves"].values() for x in l if x.get("kind") == "experiment"]
        if not xs:
            return "open", "No experiments found yet.", None, 0.0
        stale = [x for x in xs if x.get("stale")]
        return ("done", "All %d results are newer than what they depend on." % len(xs), None, 1.0) if not stale else ("part", "%d of %d results are older than a change they depend on (%s)." % (len(stale), len(xs), stale[0]["name"]), None, 1 - len(stale) / len(xs))
    if name == "baselines":
        b = (ctx.get("baselines") or {}).get("counts") or {}
        tot = b.get("total") or 0
        if not tot:
            rc = (ctx.get("related") or {}).get("counts") or {}
            if rc.get("experimented"):          # S55: the paper or the code shows them even when no result file names them
                v = (rc["experimented"] - rc.get("experimented_unconfirmed", 0)) / rc["experimented"]
                return ("done" if v == 1 else "part"), "%d experiment ingredients (baselines, models, datasets, metrics) found in your paper and code; %d confirmed (Related works)." % (rc["experimented"], rc["experimented"] - rc.get("experimented_unconfirmed", 0)), None, max(v, 0.25)
            return "open", "No baselines listed yet (Related works page).", None, 0.0
        have = max(b.get("paper") or 0, b.get("code") or 0)
        v = min(1.0, have / tot)
        return ("done" if v == 1 else "part"), "%d baselines; %d with their paper, %d with code." % (tot, b.get("paper") or 0, b.get("code") or 0), None, max(v, 0.25)
    if name == "taxonomy":
        n = len(ctx.get("taxonomy") or [])
        return ("done", "A confirmed taxonomy of %d categories." % n, None, 1.0) if n else ("open", "No confirmed taxonomy yet (Survey map).", None, 0.0)
    if name == "problem":
        p = ctx.get("problem") or {}
        if p.get("confirmed"):
            return "done", "You confirmed the problem statement.", None, 1.0
        if p.get("proposed"):
            return "part", "A problem statement waits for you to confirm it.", None, 0.5
        core = ctx.get("core") or {}
        if core.get("abstract") or core.get("text"):
            return "part", "Only the paper's own title and abstract say it.", None, 0.5
        return "open", "No problem statement yet.", None, 0.0
    if name == "hypotheses":
        hs = [h for h in ctx.get("hypotheses") or [] if not h.get("archived")]
        if hs:
            with_test = sum(1 for h in hs if (h.get("criterion") or {}).get("rule") or h.get("sub_rules"))
            v = with_test / len(hs)
            return ("done" if v == 1 else "part"), "%d of %d hypotheses say what would decide them." % (with_test, len(hs)), None, max(v, 0.5)
        live = [c for c in ctx["claims"] if c.get("state") != "rejected"]
        if live:
            n = sum(1 for c in live if ctx["leaves"].get(c["id"]))
            return ("part" if n else "open"), "%d of %d claims have a test; no hypotheses written down." % (n, len(live)), None, 0.5 * n / len(live)
        return "open", "No hypotheses or claims yet.", None, 0.0
    if name == "core":
        core = ctx.get("core") or {}
        if core.get("state") == "confirmed":
            return "done", "Confirmed.", None, 1.0
        if core:
            return "part", "Drafted by Lemmata; confirm it on the Claims page.", None, 0.5
        return "open", "No core message yet.", None, 0.0
    if name == "you":
        return "you", "Only you can answer this. Mark it when you have.", None, 0.0
    raise ValueError(name)


# Founder (2026-12-11): "체크리스트가 정원으로 했으면 좋겠어. ready to submit이 support해줄 수 있게." The garden's checklist is the
# one checklist. The venue roadmap of Ready to submit? (S40) is listed inside it, item by item, under "The target venue's
# requirements met"; it still counts as that one item (the share of venue items done), so a long venue profile does not
# outweigh the rest of the writing axis. A venue item that repeats a garden item is shown as the same, not counted twice.
VENUE_SAME = {"lemmata:refs": "w_refs", "lemmata:labels": "w_consistent", "lemmata:list": "x_models_list", "lemmata:trends": "x_coverage",
              "lemmata:open": "w_conclusion", "lemmata:related": "w_related", "lemmata:taxonomy": "w_taxonomy"}
VENUE_MARK = {"fixed": "yes", "leave": "na"}      # Ready to submit? keeps its own marks; the garden shows them in its words


def venue_items(ctx):
    """-> (venue name, [items]) from the roadmap of Ready to submit?, each marked through Ready's own store ("v:" + key)."""
    v = ctx.get("venue") or {}
    rm = v.get("roadmap")
    if not rm:
        return None, []
    prof = v.get("profile") or {}
    name = " \u00b7 ".join(x for x in (prof.get("venue"), prof.get("track")) if x) or "Your venue"
    out = []
    for s in rm.get("steps") or []:
        for it in s.get("items") or []:
            st = it.get("state") or "open"
            out.append({"id": "v:" + it["key"], "label": it.get("label") or it.get("id"), "step": s.get("title"), "state": st if st in ("done", "open", "you", "na") else "open",
                        "why": it.get("why") or "", "source": it.get("source"), "where": it.get("where"), "by": "you" if it.get("mark") else ("lemmata" if st != "you" else None),
                        "mark": VENUE_MARK.get(it.get("mark")), "same_as": VENUE_SAME.get(it.get("check"))})
    return name, out


def evaluate(ctx, marks):
    """-> {axis: {score, done, total, items}}. A mark wins over the rule: yes counts as done (by you), na leaves it out."""
    kind = ctx["kind"] if ctx["kind"] in KINDS else "method"
    axes = {a: {"items": []} for a in AXES}
    for iid, axis, label, basis, src, chk, kinds in RUBRIC:
        if kinds and kind not in kinds:
            continue
        try:
            st, why, where, val = check(chk, ctx)
        except Exception as e:      # one broken check must not hide the garden
            st, why, where, val = "open", "Lemmata could not check this (%s)." % type(e).__name__, None, 0.0
        by = "lemmata" if st != "you" else None
        mk = marks.get(iid)
        if mk and mk["state"] == "yes":
            st, val, by = "done", 1.0, "you"
            why = mk.get("note") or why
        elif mk and mk["state"] == "na":
            st, by = "na", "you"
        row = {"id": iid, "label": label, "basis": basis, "source": src, "state": st, "why": why, "where": where,
               "value": round(val, 3), "by": by, "mark": mk["state"] if mk else None, "aspect": ASPECT.get(iid)}
        if chk[0] == "venue":
            row["venue"], row["children"] = venue_items(ctx)
        axes[axis]["items"].append(row)
    for a, d in axes.items():
        its = [i for i in d["items"] if i["state"] != "na"]
        d["total"] = len(its)
        d["done"] = sum(1 for i in its if i["state"] == "done")
        d["score"] = round(100 * sum(i["value"] for i in its) / len(its)) if its else 0
        d["word"] = AXIS_WORDS[a]
        d["review"] = AXIS_REVIEW[a]
        d["next"] = next(({"id": i["id"], "label": i["label"]} for i in its if i["state"] == "open"), None) or next(({"id": i["id"], "label": i["label"]} for i in its if i["state"] in ("part", "you")), None)
    return axes


def care(events, roles, limit=12):
    """Recent work as garden care, newest first (the founder's idea, 2026-12-11): adding something waters the plant (an
    experiment run, a commit that adds files, new text in the paper), changing what is there prunes it (a commit that only
    edits or deletes)."""
    out = []
    for ev in sorted((e for e in events or [] if e.get("kind") in ("commit", "run")), key=lambda e: e.get("time") or "", reverse=True):
        role = roles.get(ev.get("repo")) or "code"
        st = {f.get("status") for f in ev.get("files") or []}
        if ev["kind"] == "run":
            act, what = "water", "Ran an experiment"
        elif "A" in st:
            act, what = "water", "Added to the paper" if role == "paper" else "Added code or results"
        else:
            act, what = "prune", "Edited the paper" if role == "paper" else "Edited the code"
        out.append({"act": act, "what": what, "subject": (ev.get("subject") or "")[:120], "time": ev.get("time") or "", "repo": role,
                    "files": len(ev.get("files") or [])})
        if len(out) >= limit:
            break
    return out


def aspects(axes):
    """-> [{aspect, done, total, score}]: the checklist regrouped by the review aspects a reviewer writes about."""
    out = []
    for asp in ASPECTS:
        its = [i for a in AXES for i in axes[a]["items"] if i.get("aspect") == asp and i["state"] != "na"]
        if its:
            out.append({"aspect": asp, "done": sum(1 for i in its if i["state"] == "done"), "total": len(its),
                        "score": round(100 * sum(i["value"] for i in its) / len(its))})
    return out


def stage(axes):
    mean = sum(axes[a]["score"] for a in AXES) / len(AXES)
    for i, cut in enumerate((15, 35, 60, 85)):
        if mean < cut:
            return STAGES[i], round(mean)
    return STAGES[-1], round(mean)


def plant(ctx):
    """Branches and leaves: claims and their experiments; a survey with a confirmed taxonomy grows its categories instead."""
    branches = []
    if ctx["kind"] == "survey" and ctx.get("taxonomy"):
        for c in ctx["taxonomy"][:24]:
            branches.append({"id": "tax:" + sha(c["axis"], c["name"])[:10], "label": c["name"], "text": "%s \u00b7 %s" % (c["axis"], c["name"]), "kind": "category",
                             "stage": "finding" if c["models"] else "hypothesis",
                             "leaves": [{"id": "m:" + sha(c["name"], m)[:10], "name": m, "kind": "model", "state": "ok", "stale": False} for m in c["models"][:40]]})
    else:
        for c in ctx["claims"]:
            if c.get("state") == "rejected":
                continue
            branches.append({"id": c["id"], "label": c.get("short") or c.get("label") or c["id"], "text": c.get("text") or "", "kind": "claim",
                             "stage": c.get("stage") or "hypothesis", "state": c.get("state"), "leaves": ctx["leaves"].get(c["id"], [])[:40]})
    if not branches:      # no claims or taxonomy yet: the paper's own sections grow as young branches, so the plant shows its shape
        for s in [s for s in ctx["sections"] if s["title"] and not re.match(r"(?i)(appendix|acknowledg|reference)", s["title"])][:10]:
            branches.append({"id": "sec:" + sha(s["path"], s["title"])[:10], "label": s["title"][:28], "text": "Section: %s" % s["title"], "kind": "section",
                             "stage": "hypothesis", "leaves": []})
    return {"branches": branches[:24], "sections": [s["title"] for s in ctx["sections"] if s["title"]][:30]}


def build(ctx, marks):
    axes = evaluate(ctx, marks)
    stg, mean = stage(axes)
    core = ctx.get("core") or {}
    return {"schema": SCHEMA, "kind": ctx["kind"], "title": core.get("title") or core.get("text"), "core": core.get("text"), "core_state": core.get("state"),
            "axes": axes, "aspects": aspects(axes), "stage": stg, "score": mean, "plant": plant(ctx), "concepts": concepts(ctx)}


# ------------------------------------------------------------------ shared roots: concepts the hub can match across projects
CONCEPTS = {
    "anomaly-detection": ("Anomaly detection", ["anomaly detection", "anomal", "outlier", "novelty detection"]),
    "time-series": ("Time series", ["time series", "time-series", "temporal", "sequence"]),
    "data-streams": ("Data streams and online learning", ["data stream", "streaming", "online learning", "online detection", "online anomaly"]),
    "concept-drift": ("Concept drift", ["concept drift", "distribution shift", "drift detection", "drift adaptation"]),
    "temporal-dependency": ("Temporal dependency", ["temporal dependency", "temporal dependence", "autocorrelation", "long-range dependenc"]),
    "evaluation-metrics": ("Evaluation metrics", ["evaluation metric", "tsad metric", "range-based", "point-adjust", "point adjust", "vus-", "affiliation metric"]),
    "deep-learning": ("Deep learning", ["deep learning", "neural network", "transformer", "autoencoder", "lstm"]),
    "benchmarking": ("Benchmarking", ["benchmark"]),
    "survey": ("Surveys and taxonomies", ["survey", "taxonomy"]),
}


def concepts(ctx):
    """Which known concepts this research talks about, by how often the paper's title, abstract, claims and sections name them."""
    core = ctx.get("core") or {}
    m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", ctx["text"], re.S)
    head = " ".join([core.get("title") or "", core.get("text") or "", core.get("abstract") or "", m.group(1) if m else ""] + [c.get("text") or "" for c in ctx["claims"]] + [s["title"] for s in ctx["sections"]]).lower()
    body = ctx["text"].lower()[:400000]
    out = []
    for cid, (name, words) in CONCEPTS.items():
        h = sum(head.count(w) for w in words)
        b = sum(body.count(w) for w in words)
        weight = 3 * h + min(b, 30)
        if h or b >= 3:
            out.append({"id": cid, "name": name, "weight": weight})
    out.sort(key=lambda c: -c["weight"])
    return out
