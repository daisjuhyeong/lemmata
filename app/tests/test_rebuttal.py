"""S71: rebuttal mode on Feedback. Reviews as text files (OpenReview headings), private notes, questions Lemmata asks, evidence in
three groups (affected, writing to reuse, only in the repo), the OpenReview compiler and its checks, and Challenge my reply
(questions only, never the notes)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lemmata.engine import rebuttal as rb  # noqa: E402
from lemmata.engine import reviews as rv  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from lemmata.samples.make_feedback_demo import ISSUES, REVIEW, build  # noqa: E402

NOTES = "secret-note: don't claim the result before the run"
ANSWER = (r"We agree [@main.tex:28]. We will add plain F1 to the shared scorer [@eval_common.py] and re-run RQ2, reporting both in "
          r"Table~\ref{tab:rq2}. Scores are normalised per series before the threshold $\tau<0.5$ [@eval.yaml:5]. TempoNet's mean is 0.82, not 0.97.")


class Rebuttal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.e = Engine(build(Path(self.tmp.name) / "demo"))
        self.e.scan()
        d = self.e.add_review(REVIEW, "Reviewer kq7d", "reviewer")
        self.rid = d["reviews"][0]["id"]
        d = self.e.group_review(self.rid, ISSUES)
        self.pts = [p for p in d["reviews"][0]["points"] if p["part"] not in ("summary", "strength")]
        self.p = self.pts[0]

    def tearDown(self):
        self.tmp.cleanup()

    def point(self, d, pid):
        return next(p for r in d["reviews"] for p in r["points"] if p["id"] == pid)

    def test_evidence_groups_and_questions(self):
        R = self.p["rebuttal"]
        repo = {x["name"]: x for x in R["repo"]}
        self.assertIn("eval.yaml:5", repo)                                  # score_normalisation: minmax is only in the code
        self.assertIn("never says minmax", repo["eval.yaml:5"]["why"])
        self.assertFalse(any(x["quote"].startswith(("threshold", "seeds", "metric")) for x in R["repo"]))   # these are in the paper
        names = {x["name"] for x in R["reuse"]}
        self.assertIn("main.tex:28", names)                                 # "The main metric is point-adjusted F1 ..."
        self.assertFalse(names & {e["name"] for e in R["affected"]})       # each group says something new
        self.assertTrue(all(x["markdown"] and "\\" not in x["markdown"] for x in R["reuse"]))
        qs = " ".join(q["q"] for q in R["questions"])
        self.assertIn("They ask for an experiment", qs)
        self.assertIn("setting in the code is not in the paper", qs)
        self.assertIn("Which tables and figures", qs)

    def test_notes_are_private(self):
        d = self.e.set_feedback_notes(self.p["id"], NOTES)
        self.assertEqual(self.point(d, self.p["id"])["notes"], NOTES)
        self.e.set_feedback_answer(self.p["id"], ANSWER)
        self.assertNotIn("secret-note", json.dumps(self.e.trace_brief(1), ensure_ascii=False))
        self.assertNotIn("secret-note", json.dumps(self.e.reviews_brief(1), ensure_ascii=False))
        self.assertNotIn("secret-note", json.dumps(self.e.challenge_brief(), ensure_ascii=False))
        self.assertNotIn("secret-note", self.e.rebuttal()["markdown"])
        with self.assertRaises(Exception):
            self.e.set_feedback_notes(self.p["id"], "x" * (rb.MAX_NOTES + 1))

    def test_compile_for_openreview(self):
        d = self.e.set_feedback_answer(self.p["id"], ANSWER)
        self.assertEqual(self.point(d, self.p["id"])["answer"]["unknown"], [])      # repo and reuse evidence can be cited
        C = self.e.rebuttal()
        md = C["blocks"][0]["parts"][0]["markdown"]
        self.assertIn("**W1 · Q1. Does the ranking hold without point adjustment?**", md)
        self.assertIn("> The main conclusion rests on point-adjusted F1", md)
        self.assertIn("in Table 3.", md)                                     # \ref written out
        self.assertIn(r"$\\tau < 0.5$", md)                                  # escaped for Markdown, spaces round <
        self.assertNotIn("[@", md)                                           # evidence links dropped
        checks = " | ".join(x["text"] for x in C["checks"])
        self.assertIn("0.97", checks)                                        # a number in no result or the paper
        self.assertNotIn("0.82,", checks)
        self.assertIn("you promise", checks)                                 # "We will add ..." is not a to-do yet
        self.assertIn("W2 · Q2 has no answer yet", checks)
        self.e.feedback_todos(self.p["id"])
        self.assertNotIn("you promise", " | ".join(x["text"] for x in self.e.rebuttal()["checks"]))
        self.e.set_rebuttal({"links": "words", "escape": False, "review": self.rid, "opening": "Thank you for the review."})
        md = self.e.rebuttal()["blocks"][0]["parts"][0]["markdown"]
        self.assertTrue(md.startswith("Thank you for the review."))
        self.assertIn("(eval.yaml:5)", md)
        self.assertIn(r"$\tau < 0.5$", md)
        self.assertIn("## Reviewer kq7d", self.e.rebuttal()["markdown"])

    def test_split_at_issue_boundaries(self):
        self.e.set_feedback_answer(self.p["id"], "First answer. " * 40)
        self.e.set_feedback_answer(self.pts[1]["id"], "Second answer. " * 40)
        self.e.set_rebuttal({"limit": 900})
        b = self.e.rebuttal()["blocks"][0]
        self.assertEqual(len(b["parts"]), 2)
        self.assertTrue(b["parts"][0]["markdown"].startswith("**(1/2)**"))
        self.assertIn("W2 · Q2", b["parts"][1]["markdown"])
        self.assertNotIn("W2 · Q2", b["parts"][0]["markdown"])
        for bad in ({"limit": 10}, {"links": "html"}, {"closes": "next week"}, {"escape": "yes"}):
            with self.assertRaises(Exception):
                self.e.set_rebuttal(bad)

    def test_challenge_questions_only(self):
        self.e.set_feedback_notes(self.p["id"], NOTES)
        self.e.set_feedback_answer(self.p["id"], ANSWER)
        b = self.e.challenge_brief()
        self.assertEqual([x["id"] for x in b["points"]], [self.p["id"]])     # only answered issues
        self.assertIn("Questions only", b["guide"])
        n = self.e.propose_challenge([{"point": self.p["id"], "questions": [
            {"q": "Why re-run only RQ2 and not RQ1, which also uses the scorer?", "why": "eval_common.py feeds both."},
            {"q": "We will also report AUC.", "why": "not a question"},
            {"q": "Rewrite the second sentence as follows?", "why": "wording"}]}, {"point": "p999", "questions": []}])["notes"]
        self.assertTrue(any("1 question kept" in x for x in n), n)
        self.assertTrue(any("no such issue" in x for x in n), n)
        ch = self.point(self.e.reviews(), self.p["id"])["rebuttal"]["challenge"]
        self.assertEqual(len(ch["questions"]), 1)
        self.assertFalse(ch["stale"])
        self.assertEqual(self.point(self.e.reviews(), self.p["id"])["answer"]["text"], ANSWER)     # the answer is untouched
        self.e.set_feedback_answer(self.p["id"], ANSWER + " More.")
        self.assertTrue(self.point(self.e.reviews(), self.p["id"])["rebuttal"]["challenge"]["stale"])

    def test_similar_issues_across_reviewers(self):
        self.e.add_review(REVIEW.replace("Five detectors", "Several detectors"), "Reviewer m2xa", "reviewer")
        d = self.e.reviews()
        qs = [q for r in d["reviews"] if r["reviewer"] == "Reviewer m2xa" for p in r["points"] for q in (p.get("rebuttal") or {}).get("questions", [])]
        self.assertTrue(any("Reviewer kq7d asks something close" in q["q"] for q in qs), qs)


class Convert(unittest.TestCase):
    CTX = {"macros": {"ours": (0, "\\textsc{AlarmAnalyzer}"), "norm": (1, "\\lVert #1 \\rVert")},
           "labels": {"tab:rq1": ("table", "1"), "eq:score": ("equation", "4"), "sec:exp": ("section", "5"), "app:data": ("appendix", "C")},
           "bib": {"kim2020": {"key": "kim2020", "author": "Kim, Juhyeong and Lee, Sora and Park, Min", "year": 2020},
                   "huet2022": {"key": "huet2022", "author": "Alexis Huet and Jose Navarro", "year": 2022}},
           "escape": True}

    def test_text_and_math(self):
        md, ch, pr = rb.to_markdown(r"\ours\ is \emph{robust}, see \cref{tab:rq1}, \eqref{eq:score} and \autoref{app:data} \citep{kim2020,huet2022}; \citet{huet2022} disagree. $\norm{x}_2 > 1$", self.CTX)
        self.assertIn("AlarmAnalyzer is *robust*", md)
        self.assertIn("see Table 1, (4) and Appendix C", md)
        self.assertIn("(Kim et al., 2020; Huet and Navarro, 2022)", md)
        self.assertIn("Huet and Navarro (2022) disagree", md)
        self.assertIn(r"$\\lVert x \\rVert\_2 > 1$", md)
        self.assertEqual(pr, [])
        kinds = {c[0] for c in ch}
        self.assertTrue({"macro", "cite", "ref", "text", "escape"} <= kinds)

    def test_macro_after_a_command_keeps_the_formula(self):
        ctx = {"macros": {"Fone": (0, "F_{\\mathrm{one}}"), "eps": (0, "\\varepsilon"), "of": (1, "\\max#1"), "alg": (1, "#1\\alpha")}, "labels": {}, "bib": {}, "escape": False}
        md, _ch, pr = rb.to_markdown(r"$\max_\tau\Fone$, $\log\Fone+\eps x$, $\of{y}$, $\alg{2}b$, $2\Fone$", ctx)
        self.assertEqual(md, r"$\max_\tau F_{\mathrm{one}}$, $\log F_{\mathrm{one}}+\varepsilon x$, $\max y$, $2\alpha b$, $2F_{\mathrm{one}}$")
        self.assertEqual(pr, [])

    def test_formula_openreview_cannot_show_is_reported(self):
        _md, _ch, pr = rb.to_markdown(r"$\tauF$ and $\frac{1}{2$ and $\left\{ a \right\}\\ b$ and $\mathbb{R}\begin{aligned}x\end{aligned}$", dict(self.CTX, escape=True))
        self.assertEqual([k for k, _x in pr], ["math", "braces"])
        self.assertEqual(pr[0][1], "\\tauF")

    def test_problems_and_lists(self):
        md, ch, pr = rb.to_markdown("\\begin{itemize}\n\\item one \\cite{nobody}\n\\item see \\ref{tab:none} \\foo\n\\end{itemize}", self.CTX)
        self.assertIn("- one", md)
        self.assertIn(("cite", "nobody"), pr)
        self.assertIn(("ref", "tab:none"), pr)
        self.assertIn(("command", "\\foo"), pr)
        self.assertIn("\\cite{nobody}", md)                                  # left as written

    def test_openreview_headings(self):
        meta, parts = rv.split_review("Strengths And Weaknesses:\nThe method is clear but the evaluation misses streaming corpora entirely.\n"
                                      "Questions:\nWhy is the window 100?\nSoundness: 3: good\nRating: 6: weak accept")
        self.assertEqual([p for p, _t in parts], ["weakness", "question"])
        self.assertEqual(meta.get("rating"), "6: weak accept")


if __name__ == "__main__":
    unittest.main()
