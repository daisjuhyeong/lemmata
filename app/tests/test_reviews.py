"""S49: Reviews. A pasted review split into points and matched to the paper; Claude's plan checked against the paper; points
become tasks only when accepted; replies count only when confirmed; the soundness checklist (contradiction, notation, flow)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lemmata.engine import reviews as R  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from test_survey import git  # noqa: E402

PAPER = r"""\documentclass{article}
\begin{document}
\begin{abstract}We detect alarms in streams with a window detector.\end{abstract}
\section{Introduction}
Our contributions are as follows:
\begin{itemize}
\item We propose a window detector for alarm streams that adapts its threshold online.
\item We release a public benchmark of industrial telescope alarm floods with labelled root causes.
\end{itemize}
The loss $\mathcal{L}$ is computed per window.
\section{Method}
Let $x$ be the input sequence. The detector scores each window.
\begin{equation}
s_t = \sum_{i} w_i x_{t-i} \label{eq:score}
\end{equation}
Here $\mathcal{L}$ is the training loss and $w$ is the window size.
Let $\alpha$ be the detection threshold. We denote the detection threshold by $\tau$.
Later, $x$ is the alarm rate of the plant.
\section{Results}
Our method is always faster than every baseline. In Table 1 our method is slower than the baseline on long windows.
\end{document}
"""

REVIEW = """Summary: The paper proposes a window detector for alarm floods.

Strengths:
- Clear motivation.

Weaknesses:
1. Equation (1) uses x for two different things; the notation is confusing.
2. The claim in Section 3 that the method is always faster is not supported.
3. Missing comparison with a stronger baseline; please add an ablation on window size.

Questions:
- How is the threshold chosen?

Rating: 4: borderline reject
Confidence: 3
"""


class Split(unittest.TestCase):
    def test_parts_meta_points(self):
        meta, pts = R.split_review(REVIEW)
        self.assertEqual(meta["rating"], "4: borderline reject")
        self.assertEqual(meta["confidence"], "3")
        parts = [p for p, _ in pts]
        self.assertEqual(parts, ["summary", "strength", "weakness", "weakness", "weakness", "question"])
        self.assertTrue(pts[2][1].startswith("Equation (1)"))

    def test_weak_meanings_do_not_make_a_conflict(self):      # persona run: rho_alm "highest" vs "small"
        self.assertTrue(R._weak_meaning("highest"))
        self.assertTrue(R._weak_meaning("small"))
        self.assertFalse(R._weak_meaning("alarm rate"))

    def test_paragraph_review_without_bullets(self):
        meta, pts = R.split_review("The method is interesting.\nBut the evaluation is thin and\nuses one dataset.\n\nThe writing is fine.")
        self.assertEqual(len(pts), 2)
        self.assertIn("one dataset", pts[0][1])


class EngineReviews(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".lemmata").mkdir()
        (self.root / ".lemmata" / "project.json").write_text(json.dumps({"schema": "lemmata.project/1", "name": "alarm", "repos": [
            {"id": "paper", "role": "paper", "path": "paper"}]}))
        self.paper = self.root / "paper"
        self.paper.mkdir()
        git(self.paper, "init", "-q")
        (self.paper / "main.tex").write_text(PAPER)
        git(self.paper, "add", "-A")
        git(self.paper, "commit", "-qm", "v1")
        self.e = Engine(self.root)
        self.e.scan()

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_match_propose_accept(self):
        e = self.e
        d = e.add_review(REVIEW, "Reviewer 2")
        rv = d["reviews"][0]
        self.assertEqual(rv["reviewer"], "Reviewer 2")
        self.assertEqual(rv["meta"]["rating"], "4: borderline reject")
        pts = {i + 1: p for i, p in enumerate(rv["points"])}
        self.assertEqual(pts[1]["state"], "dismissed")      # the summary and strengths need nothing
        self.assertEqual(pts[3]["state"], "open")
        self.assertTrue(any(t["kind"] == "equation" for t in pts[3]["targets"]), pts[3]["targets"])
        self.assertTrue(any(t["kind"] == "section" for t in pts[4]["targets"]), pts[4]["targets"])
        self.assertEqual(pts[5]["kind"], "experiment")
        self.assertEqual(pts[6]["kind"], "question")
        # the brief: open points and the paper with file:line
        b = e.reviews_brief(1)
        self.assertEqual(len(b["points"]), 4)
        self.assertIn("main.tex:", b["paper"])
        # Claude's plan: a quote that is not in the paper is dropped; disagree without a place is dropped
        p3, p4, p6 = pts[3]["id"], pts[4]["id"], pts[6]["id"]
        n = e.propose_review_plan([
            {"point": p3, "kind": "weakness", "action": "revise", "why": "x is reused", "reply": "We will rename the input to $u$.",
             "where": [{"path": "main.tex", "line": 18, "quote": "x is the alarm rate of the plant"}, {"path": "main.tex", "line": 2, "quote": "not in the paper at all"}]},
            {"point": p4, "kind": "misreading", "action": "disagree", "reply": "Table 1 says so.", "where": []},
            {"point": p6, "kind": "question", "action": "clarify", "reply": "The threshold is tuned on validation data.", "where": []},
            {"point": "p999", "kind": "question", "action": "clarify"}])["notes"]
        self.assertTrue(any("not in the paper" in x for x in n), n)
        self.assertTrue(any("dropped (%s)" % p4 in x for x in n), n)
        self.assertTrue(any("unknown point" in x for x in n), n)
        d = e.reviews()
        pts = {p["id"]: p for p in d["reviews"][0]["points"]}
        self.assertEqual(len(pts[p3]["proposal"]["where"]), 1)
        self.assertEqual(pts[p3]["proposal"]["where"][0]["line"], 18)
        self.assertIsNone(pts[p4]["proposal"])
        self.assertEqual(pts[p3]["state"], "open")          # a proposal changes nothing until the researcher accepts it
        self.assertEqual(e.tasks()["counts"]["open"], 0)
        # accept with the proposal: a task appears; its reply is a draft until confirmed
        e.set_review_point(p3, use_proposal=True)
        tk = e.tasks()
        self.assertEqual(tk["counts"]["open"], 1)
        self.assertIn("Reviewer 2", tk["tasks"][0]["text"])
        md = e.rebuttal()["markdown"]
        self.assertNotIn("rename the input", md)
        self.assertTrue(any("not confirmed" in x["text"] for x in e.rebuttal()["checks"]))      # S71: listed as a check, not in the file
        e.set_review_point(p3, reply_ok=True)
        self.assertIn("rename the input", e.rebuttal()["markdown"])
        # editing the reply makes it a draft again
        e.set_review_point(p3, reply="We rename the input sequence to $u$ throughout.")
        self.assertNotIn("$u$ throughout", e.rebuttal()["markdown"])
        # dismissing drops the task
        e.set_review_point(p3, state="dismissed")
        self.assertEqual(e.tasks()["counts"]["open"], 0)
        e.set_review_point(p3, state="accepted")
        self.assertEqual(e.tasks()["counts"]["open"], 1)
        with self.assertRaises(Exception):
            e.set_review_point(p4, use_proposal=True)       # no proposal survived
        with self.assertRaises(Exception):
            e.set_review_point(p4, action="telepathy")
        e.remove_review(rv["id"])
        self.assertEqual(e.reviews()["counts"]["points"], 0)

    def test_soundness(self):
        e = self.e
        S = e.reviews()["soundness"]
        items = {i["id"]: i for i in S["items"]}
        self.assertEqual(list(items), ["contradiction", "notation", "flow", "unfinished"])
        nt = items["notation"]["issues"]
        self.assertTrue(any(i["id"] == "n:conflict:x" for i in nt), nt)              # x: input sequence, alarm rate
        self.assertTrue(any(i["id"].startswith("n:synonym:") for i in nt), nt)        # alpha and tau, both the threshold
        self.assertEqual(items["contradiction"]["state"], "unread")                   # Claude has not read it yet
        flow = items["flow"]["issues"]
        self.assertFalse(any(i["id"] == "f:before:w" for i in flow), flow)            # said three lines after Eq. 1 ("where ..."): normal
        self.assertFalse(any(i["id"].startswith("f:promise") for i in flow), flow)     # S49-02: dropped, it fired on every paper the support finder misses
        # Claude's read: a contradiction needs two places that are in the paper
        notes = e.propose_soundness([
            {"kind": "contradiction", "text": "Always faster vs slower on long windows.",
             "where": [{"path": "main.tex", "line": 21, "quote": "always faster than every baseline"}, {"path": "main.tex", "line": 21, "quote": "slower than the baseline on long windows"}]},
            {"kind": "contradiction", "text": "Only one place.", "where": [{"path": "main.tex", "line": 21, "quote": "always faster"}]},
            {"kind": "flow", "text": "Made up.", "where": [{"path": "main.tex", "line": 3, "quote": "this sentence is not there"}]}])["notes"]
        self.assertTrue(notes[-1].startswith("kept 1 issue"), notes)
        S = e.reviews()["soundness"]
        c = next(i for i in S["items"] if i["id"] == "contradiction")
        self.assertEqual(len(c["issues"]), 1)
        self.assertEqual(c["issues"][0]["source"], "Claude")
        iid = c["issues"][0]["id"]
        e.mark_soundness(iid, "fixed")
        c = next(i for i in e.reviews()["soundness"]["items"] if i["id"] == "contradiction")
        self.assertEqual(c["state"], "done")
        # a fresh read with nothing found keeps the item done
        e.propose_soundness([])
        c = next(i for i in e.reviews()["soundness"]["items"] if i["id"] == "contradiction")
        self.assertEqual((c["state"], c["issues"]), ("done", []))
        with self.assertRaises(Exception):
            e.mark_soundness(iid, "maybe")


# S49-02: one case per kind the persona test found by hand in a real paper and the first rules missed (synthetic text)
PAPER2 = r"""\documentclass{article}
\usepackage{mystyle}
\newcommand{\rhoalm}{\rho_{\mathrm{alm}}}
\begin{document}
\begin{abstract}We compare 29 existing metrics on four corpora.\end{abstract}
\section{Introduction}
We study 29 metrics for alarms.
\section{Framework}\label{sec:fw}
Section~\ref{sec:props} states the properties and Section~\ref{sec:prop} proves them; Section~\ref{sec:aas} combines them.
\subsection{Properties}\label{sec:props}
A metric \(M\) scores a detector. The coupling is \(\rhoa = \coup(M)\) and also \(\rhoalm\).
\subsection{Propositions}\label{sec:prop}
\begin{equation}
F = \met(\mathcal{A}_j, \mathcal{P}_i) \label{def:f1}
\end{equation}
\subsection{Metrics}\label{sec:metrics}
Here \(\mathcal{A}_j\) and \(\mathcal{P}_i\) appear again. The score is 96defined over ranges.
\begin{equation}
G = \mathcal{A}_j + \bm{x} \label{def:f1}
\end{equation}
\subsection{AAS}\label{sec:aas}
The combined score.
\section{Experiment}
Of the 20 metrics in the hyperparameter study, half move. \todo{X} % TODO: why is HAI left out?
\end{document}
"""
STY = r"\newcommand{\coup}{\kappa}"


class SoundRules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / ".lemmata").mkdir()
        (root / ".lemmata" / "project.json").write_text(json.dumps({"schema": "lemmata.project/1", "name": "p2", "repos": [{"id": "paper", "role": "paper", "path": "paper"}]}))
        paper = root / "paper"
        paper.mkdir()
        git(paper, "init", "-q")
        (paper / "main.tex").write_text(PAPER2)
        (paper / "mystyle.sty").write_text(STY)
        git(paper, "add", "-A")
        git(paper, "commit", "-qm", "v1")
        self.e = Engine(root)
        self.e.scan()
        self.items = {i["id"]: i for i in self.e.reviews()["soundness"]["items"]}

    def tearDown(self):
        self.tmp.cleanup()

    def ids(self, item):
        return [i["id"] for i in self.items[item]["issues"]]

    def test_undefined_macros_but_not_package_or_sty_ones(self):
        ids = self.ids("notation")
        self.assertIn("n:macro:rhoa", ids)
        self.assertIn("n:macro:met", ids)
        self.assertNotIn("n:macro:coup", ids)          # defined in the paper's own .sty
        self.assertNotIn("n:macro:rhoalm", ids)        # defined in main.tex
        self.assertNotIn("n:macro:bm", ids)            # a package command
        self.assertNotIn("n:macro:PrecA", ids)         # \\providecommand (the persona run on the real paper: 17 false alarms)
        self.assertNotIn("n:macro:mathcal", ids)       # KaTeX knows it

    def test_symbols_never_defined(self):
        never = [i["id"] for i in self.items["notation"]["issues"] if i["id"].startswith("n:never:")]
        self.assertIn("n:never:\\mathcal{A}", never)      # one issue per symbol: a "Not a problem" mark stays put

    def test_counts_that_disagree(self):
        c = next(i for i in self.items["contradiction"]["issues"] if i["id"].startswith("k:count:metrics"))
        self.assertIn("29 (2 places)", c["text"])
        self.assertIn("20 (1 place)", c["text"])
        self.assertNotIn("5 (", c["text"])            # "a subset of 5 metrics" is a part, not a recount
        self.assertFalse(any(i["id"].startswith("k:count:corpora") for i in self.items["contradiction"]["issues"]))    # said once

    def test_roadmap_that_skips_a_subsection(self):
        r = next(i for i in self.items["flow"]["issues"] if i["id"].startswith("f:roadmap:"))
        self.assertIn("Metrics", r["text"])
        self.assertNotIn("Propositions", r["text"])

    def test_unfinished(self):
        ids = self.ids("unfinished")
        self.assertTrue(any(i.startswith("u:todo:") for i in ids), ids)
        self.assertTrue(any(i.startswith("u:todo-comment:") for i in ids), ids)
        self.assertIn("u:label:def:f1", ids)
        self.assertTrue(any("96defined" in i for i in ids), ids)
        self.assertEqual(self.items["unfinished"]["state"], "open")

    def test_closest_lines_for_a_point(self):
        d = self.e.add_review("Weaknesses:\n1. The hyperparameter study uses only twenty metrics, which contradicts the abstract.", "R1")
        p = d["reviews"][0]["points"][0]
        self.assertTrue(p["lines"], p)
        self.assertIn("hyperparameter", p["lines"][0]["quote"])


# S49-04: sentences shaped like the ones the real-paper run flagged wrongly (a name or a definition in the same sentence)
PAPER3 = r"""\documentclass{article}
\newcommand{\Pset}{\mathcal{P}}
\newcommand{\B}{\mathcal{B}}
\newcommand{\FA}{F_{\mathrm{alm}}}
\begin{document}
\section{Introduction}
Alarms matter.
\section{Preliminaries}
The prediction set is defined as $\Pset = \{P_1, P_2\}$ and $\Pset$ is used in every metric.
Then $\B = \{b_1, b_2\}$ is the set of alarm times, and $\B$ grows.
\section{Framework}
We report the F1 alarm $\FA$ for each detector.
We threshold $\iota$ at 0.3 for every metric.
Line one.
Line two.
Line three.
Line four.
Line five.
Line six.
Here $\FA$ is the correlation between ranks, and $\B$ is the alarm time of each range.
Let $\iota$ be the inversion index of the ranking.
The value $\rho$ is negative rather than because their scores move; $\rho$ is the alarm coupling.
\end{document}
"""


class SameSentence(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / ".lemmata").mkdir()
        (root / ".lemmata" / "project.json").write_text(json.dumps({"schema": "lemmata.project/1", "name": "p3", "repos": [{"id": "paper", "role": "paper", "path": "paper"}]}))
        paper = root / "paper"
        paper.mkdir()
        git(paper, "init", "-q")
        (paper / "main.tex").write_text(PAPER3)
        git(paper, "add", "-A")
        git(paper, "commit", "-qm", "v1")
        e = Engine(root)
        e.scan()
        self.items = {i["id"]: i for i in e.reviews()["soundness"]["items"]}

    def tearDown(self):
        self.tmp.cleanup()

    def test_named_in_the_same_sentence_is_not_used_before(self):
        flow = [i["id"] for i in self.items["flow"]["issues"]]
        self.assertNotIn("f:before:\\FA", flow)        # "the F1 alarm $\\FA$"
        self.assertNotIn("f:before:\\B", flow)         # "$\\B = ...$ is the set of alarm times"
        self.assertIn("f:before:\\iota", flow)         # "We threshold $\\iota$" names nothing

    def test_macros_are_not_symbols_never_defined(self):
        never = [i for i in self.items["notation"]["issues"] if i["id"].startswith("n:never:")]
        self.assertFalse(any("Pset" in i["text"] for i in never), never)

    def test_a_clause_is_not_a_second_meaning(self):
        self.assertFalse(any(i["id"] == "n:conflict:\\rho" for i in self.items["notation"]["issues"]), self.items["notation"]["issues"])


if __name__ == "__main__":
    unittest.main()
