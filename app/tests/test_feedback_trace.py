"""S58: Feedback, traced. A professor's comment on the demo project: where it lands (writing, tables, experiments, code,
claims), the researcher's plan, Lemmata's check (not in the plan, what else moves, clashes), Claude's places checked against
the files, and progress after a commit."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lemmata.engine.api import Engine  # noqa: E402
from lemmata.samples.make_feedback_demo import PROFESSOR, build  # noqa: E402
from lemmata.samples.make_sample import commit  # noqa: E402

STEPS = [
    {"lane": "code", "text": "Add plain F1 (no point adjustment) next to point-adjusted F1 in the shared scorer", "places": ["l:code:metrics.py:27"]},
    {"lane": "experiments", "text": "Re-run RQ2 with both metrics", "places": ["n:file:code/results/rq2.csv"]},
    {"lane": "tables", "text": "Add plain-F1 columns to Table 3", "places": ["n:tex:tab:rq2"]},
    {"lane": "reply", "text": "Explain 0.5 with the RQ1 sweep", "places": []},
]


class FeedbackTrace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = build(Path(self.tmp.name) / "demo")
        self.e = Engine(self.root)
        self.e.scan()
        d = self.e.add_review(PROFESSOR, "Prof. Kim", "professor")
        self.rv = d["reviews"][0]
        self.p = self.rv["points"][0]

    def tearDown(self):
        self.tmp.cleanup()

    def places(self, p=None):
        return {x["id"]: x for L in (p or self.p)["trace"]["lanes"] for x in L["places"]}

    def test_where_it_lands(self):
        self.assertEqual(self.rv["source"], "professor")
        P = self.places()
        lanes = {x["lane"] for x in P.values()}
        self.assertEqual(lanes, {"writing", "tables", "experiments", "code", "claims"})
        self.assertIn("n:tex:tab:rq2", P)                          # RQ2 -> the table that answers it
        self.assertIn("n:file:code/results/rq2.csv", P)            # the table -> its result file
        self.assertIn("l:paper:main.tex:10", P)                    # the abstract quotes 0.82 from Table 3
        self.assertIn("Quotes 0.82", P["l:paper:main.tex:10"]["why"])
        self.assertIn("l:code:configs/eval.yaml:3", P)             # threshold: 0.5
        self.assertTrue(any(k.startswith("l:code:metrics.py") for k in P))   # point_adjust
        self.assertIn("c:rq:RQ2", P)
        self.assertNotIn("n:tex:sec:conclusion", P)                # "RQ2's conclusion" is not the Conclusion section

    def test_plan_check_accept_progress(self):
        with self.assertRaises(Exception):
            self.e.set_feedback_plan(self.p["id"], [{"lane": "telepathy", "text": "x"}])
        d = self.e.set_feedback_plan(self.p["id"], STEPS)
        p = d["reviews"][0]["points"][0]
        C = p["trace"]["check"]
        missed = {x["id"] for x in C["missed"]}
        self.assertIn("l:paper:main.tex:10", missed)               # the abstract number is not in the plan
        self.assertNotIn("n:tex:tab:rq2", missed)
        kinds = [x["kind"] for x in C["clashes"]]
        self.assertIn("shared", kinds)                             # metrics.py also feeds Table 2 (RQ1)
        self.assertTrue(any("Table 2" in x["text"] for x in C["clashes"] if x["kind"] == "shared"))
        self.assertIn("decision", kinds)                           # the earlier switch to point-adjusted F1
        self.assertIn("claim", kinds)
        mv = {m["step"]: m["rows"] for m in C["moves"]}
        s1 = p["plan"]["steps"][0]["id"]
        names = [r["name"] for r in mv[s1]]
        self.assertIn("Table 3", names)
        self.assertLess(names.index("results/rq2.csv"), names.index("Table 3"))      # in the order it is redone
        # leave a place as is: it leaves the "not in your plan" list
        d = self.e.leave_feedback_place(self.p["id"], "l:paper:main.tex:10", "the abstract keeps F1-PA")
        self.assertNotIn("l:paper:main.tex:10", {x["id"] for x in d["reviews"][0]["points"][0]["trace"]["check"]["missed"]})
        # accept: one task per step, in order
        d = self.e.accept_feedback_plan(self.p["id"])
        p = d["reviews"][0]["points"][0]
        self.assertEqual(p["state"], "accepted")
        tasks = self.e.tasks()["tasks"]
        self.assertEqual(len(tasks), 4)
        self.assertIn("step 1 of 4", tasks[0]["text"])
        prog = {x["step"]: x["state"] for x in p["trace"]["progress"]}
        self.assertEqual(prog[s1], "not yet")
        # the researcher changes the scorer and commits; after a scan step 1 shows it changed
        code = self.root / "code"
        commit(code, "add plain F1", "2026-12-15T11:00:00", {"metrics.py": (code / "metrics.py").read_text() + "\nBOTH = ('f1', 'f1_point_adjusted')\n"})
        self.e.scan()
        p = self.e.reviews()["reviews"][0]["points"][0]
        prog = {x["step"]: x for x in p["trace"]["progress"]}
        self.assertEqual(prog[s1]["state"], "changed")
        self.assertEqual(prog[s1]["changed"], ["metrics.py"])

    def test_claude_places_and_notes_are_checked(self):
        self.e.set_feedback_plan(self.p["id"], STEPS)
        b = self.e.trace_brief(1)
        self.assertIn("Do not write a plan", b["guide"])
        self.assertTrue(any(f.endswith("plot_rank.py") for f in b["code_files"]))
        self.assertEqual(b["points"][0]["plan"][0]["lane"], "code")
        n = self.e.propose_trace([{"point": self.p["id"],
            "places": [{"path": "code:plot_rank.py", "line": 8, "quote": "csv.DictReader(open(\"results/rq2.csv\"))", "lane": "code", "why": "Fig. 1 reads it."},
                       {"path": "main.tex", "line": 3, "quote": "not anywhere in the paper", "lane": "writing"}],
            "notes": [{"kind": "gap", "text": "The conclusion also claims stability."},
                      {"kind": "already_there", "text": "Table 2 already sweeps the threshold.", "where": [{"path": "main.tex", "line": 45, "quote": "Scores move by less than 0.05"}]},
                      {"kind": "risk", "text": "no evidence", "where": [{"path": "main.tex", "quote": "made up words here"}]}]},
            {"point": "p999", "places": []}])["notes"]
        self.assertTrue(any("is not in main.tex" in x for x in n), n)
        self.assertTrue(any("unknown point" in x for x in n), n)
        self.assertTrue(any("dropped note 3" in x for x in n), n)
        p = self.e.reviews()["reviews"][0]["points"][0]
        P = self.places(p)
        self.assertEqual(P["l:code:plot_rank.py:8"]["source"], "Claude")
        cl = [x for x in p["trace"]["check"]["clashes"] if x["kind"].startswith("claude:")]
        self.assertEqual(len(cl), 2)
        self.assertFalse(cl[0]["stale"])
        self.e.set_feedback_plan(self.p["id"], STEPS[:2])          # the plan changed after Claude read it
        p = self.e.reviews()["reviews"][0]["points"][0]
        self.assertTrue(all(x["stale"] for x in p["trace"]["check"]["clashes"] if x["kind"].startswith("claude:")))


if __name__ == "__main__":
    unittest.main()
