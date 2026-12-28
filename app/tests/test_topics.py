"""S74: the topic board. Shared topics across reviewers, coverage, the five checks, comparing replies, promises, and Claude's
proposal (never a position or reply; the researcher's own topics are never replaced)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lemmata import mcp, research  # noqa: E402
from lemmata.engine import rebuttal as rb  # noqa: E402
from lemmata.engine import reviews as rv  # noqa: E402
from lemmata.engine import texout  # noqa: E402
from lemmata.engine import topics as tp  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from lemmata.engine.errors import BadRequest, NotFound  # noqa: E402
from lemmata.samples.make_feedback_demo import ISSUES, REVIEW, build  # noqa: E402

REVIEW_B = """Weaknesses:
1. All scores use point adjustment, which is known to inflate results. Is TempoNet still first without it?

Questions:
1. Which detectors are in the comparison?
"""
A1 = ("Yes, the order holds without point adjustment. The detectors we compare are TempoNet, GraphAD, DiffuseTS, USAD and OmniAD. "
      "We will add plain F1 in Sec. 5.4 of the paper.")
B1 = "We thank the reviewer for this comment. We address it below.\n\n| Model | F1 |\n|---|---|\n| TempoNet | 0.8123 |\n| GraphAD | 0.7911 |\n| DiffuseTS | 0.7702 |\n| USAD | 0.7418 |\n\nTempoNet reaches 0.8123 on average."


class Rules(unittest.TestCase):
    def test_sentences_keep_abbreviations(self):
        self.assertEqual(tp.split_sentences("We will revise Sec. 5.4.2 (line 7). See Fig. 3, e.g. the left. Done."),
                         ["We will revise Sec. 5.4.2 (line 7).", "See Fig. 3, e.g. the left.", "Done."])
        t = rv.todos_from_answer({"answer": {"text": "We will state the subset in Sec. 5.5.2 and add a table to the appendix."}})
        self.assertIn("5.5.2 and add a table", t[0]["text"])

    def test_units_keep_a_table_whole(self):
        us = tp.units(B1)
        self.assertEqual([u["kind"] for u in us], ["sentence", "sentence", "table", "sentence"])
        self.assertEqual(us[2]["rows"][0], ["Model", "F1"])
        self.assertEqual(len(us[2]["rows"]), 5)


class Board(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.e = Engine(build(Path(self.tmp.name) / "demo"))
        self.e.scan()
        self.ra = self.e.add_review(REVIEW, "Reviewer A", "reviewer")["reviews"][-1]["id"]
        self.e.group_review(self.ra, ISSUES)
        self.rb = next(r["id"] for r in self.e.add_review(REVIEW_B, "Reviewer B", "reviewer")["reviews"] if r["reviewer"] == "Reviewer B")

    def tearDown(self):
        self.tmp.cleanup()

    def op(self, **b):
        B = self.e.set_topics(b)["board"]
        self.assertNotIn("error", B)
        return B

    def store(self):
        return rv.load(self.e.hub)

    def pid(self, review, part):
        return tp.parts_of(self.store())[(review, part)]["point"]["id"]

    def merged(self):
        """The two reviewers' point-adjustment comments in one topic."""
        B = self.op(op="start")
        a = next(t for t in B["topics"] if any(x["review"] == self.ra and x["part"] == "W1" for x in t["asks"]))
        b = next(t for t in B["topics"] if any(x["review"] == self.rb and x["part"] == "W1" for x in t["asks"]))
        B = self.op(op="merge", id=b["id"], into=a["id"])
        return B, a["id"]

    def test_a_found_number_waits_for_you(self):
        """The digits of a sentence may stand anywhere in the project: Lemmata shows where, the researcher says whether it is the one."""
        ln, lit = next((ln, lit) for ln in self.e._ensure()["G"].paper.lines for lit in texout.literals(ln.code) if len(lit.partition(".")[2]) >= 2)
        B, tid = self.merged()
        self.e.set_feedback_answer(self.pid(self.rb, "W1"), "We sweep the threshold up to %s in this study." % lit)
        row = self.topic(self.e.reviews()["board"], tid)["proof"][0]
        self.assertIsNone(row["label"])
        self.assertIn(row["suggest"], ("paper", "result"))
        self.assertEqual(row["at"][0]["n"], lit)
        place = row["at"][0]["place"]
        self.assertTrue(place["name"] and place["quote"])
        B = self.op(op="proof", point=row["point"], key=row["key"], label=row["suggest"])
        self.assertEqual(self.topic(B, tid)["proof"][0]["label"], row["suggest"])

    def test_places_prefer_the_line_with_all_the_numbers(self):
        pool = rb.NumberPool()
        pool.put(0.15, {"src": "paper", "path": "a.tex", "line": 1, "name": "a.tex:1", "quote": "the window is 0.15"})
        pool.put(-0.1512, {"src": "result", "path": "r.csv", "line": None, "name": "r.csv", "quote": "A, f1: -0.1512"})
        for v in (0.15, 0.80):
            pool.put(v, {"src": "paper", "path": "b.tex", "line": 9, "name": "b.tex:9", "quote": "from 0.15 to 0.80"})
        got = pool.where(["0.15", "0.80", "0.33"], "We sweep from 0.15 to 0.80")
        self.assertEqual([(x["place"] or {}).get("name") for x in got], ["b.tex:9", "b.tex:9", None])
        self.assertEqual([x["others"] for x in got], [2, 0, 0])

    def topic(self, B, tid):
        return next(t for t in B["topics"] if t["id"] == tid)

    def test_start_covers_every_comment_and_merge_joins_reviewers(self):
        B = self.e.reviews()["board"]
        self.assertEqual((B["coverage"]["placed"], B["coverage"]["total"]), (0, 6))
        B, tid = self.merged()
        self.assertEqual((B["coverage"]["placed"], B["coverage"]["missing"]), (6, []))
        t = self.topic(B, tid)
        self.assertEqual(t["reviewers"], ["Reviewer A", "Reviewer B"])
        self.assertEqual(t["at_check"], "understood")
        with self.assertRaises(BadRequest):
            self.op(op="start")

    def test_five_checks_in_order(self):
        B, tid = self.merged()
        for a in self.topic(B, tid)["asks"]:
            if a["review"] == self.rb:
                with self.assertRaises(BadRequest):         # nothing to confirm before it is restated
                    self.op(op="ask", id=tid, ask_id=a["id"], ok=True)
            self.op(op="ask", id=tid, ask_id=a["id"], ask="Is the order the same under plain F1?")
            B = self.op(op="ask", id=tid, ask_id=a["id"], ok=True)
        self.assertEqual(self.topic(B, tid)["at_check"], "position")
        self.op(op="topic", id=tid, stance="partly")
        B = self.op(op="topic", id=tid, position="PA inflates, but the order holds.")
        self.assertEqual(self.topic(B, tid)["at_check"], "answers")
        self.e.set_feedback_answer(self.pid(self.ra, "W1"), A1)
        self.e.set_feedback_answer(self.pid(self.rb, "W1"), B1)
        with self.assertRaises(BadRequest):
            self.op(op="ask", id=tid, ask_id=self.topic(B, tid)["asks"][0]["id"], sentence="Not in the reply.")
        for a in self.topic(B, tid)["asks"]:
            B = self.op(op="ask", id=tid, ask_id=a["id"], sentence="Yes, the order holds without point adjustment." if a["review"] == self.ra else "TempoNet reaches 0.8123 on average.")
        t = self.topic(B, tid)
        self.assertEqual(t["at_check"], "proven")
        self.assertEqual(t["checks"]["answers"]["slow"], [self.pid(self.rb, "W1")])     # opens with thanks, no verdict
        self.assertEqual(next(r for r in t["proof"] if r["text"].startswith("TempoNet reaches"))["why"], "its numbers are in the table of this reply")
        self.assertFalse(any("We will add" in r["text"] or "thank" in r["text"] for r in t["proof"]))
        need = [r for r in t["proof"] if not r["label"]]
        B = self.op(op="proof", point=need[0]["point"], key=need[0]["key"], label="run")
        for pid in {r["point"] for r in need[1:]}:                                        # the rest of a reply at once
            B = self.op(op="proof", point=pid, keys=[r["key"] for r in need[1:] if r["point"] == pid], label="result")
        self.assertIn("add it", self.topic(B, tid)["checks"]["proven"]["todo"])          # needs a run, and no run is listed
        B = self.op(op="run", id=tid, claim="Order holds under plain F1")
        rid = self.topic(B, tid)["runs"][0]["id"]
        with self.assertRaises(BadRequest):
            self.op(op="run", id=tid, run_id=rid, verdict="holds")                       # no result named
        with self.assertRaises(BadRequest):
            self.op(op="run", id=tid, run_id=rid, result="results/plain_f1.csv", verdict="exception")
        B = self.op(op="run", id=tid, run_id=rid, result="results/plain_f1.csv", verdict="exception", exception="USAD and GraphAD swap on SMD")
        t = self.topic(B, tid)
        self.assertEqual(t["exceptions"][0]["text"], "USAD and GraphAD swap on SMD")
        self.assertEqual(t["at_check"], "consistent")
        self.assertIn("OmniAD only in the reply to Reviewer A", B["differences"][0]["text"])
        B = self.op(op="seen", key=B["differences"][0]["key"])
        self.assertEqual(self.topic(B, tid)["status"], "Ready")
        # editing the reply takes the sentence away: the topic is not ready any more
        self.e.set_feedback_answer(self.pid(self.ra, "W1"), A1.replace("Yes, the order holds", "Mostly, the order holds"))
        t = self.topic(self.e.reviews()["board"], tid)
        self.assertEqual(t["at_check"], "answers")
        self.assertTrue(any(a["moved"] for a in t["asks"]))

    def test_promises_and_done_claims(self):
        self.merged()
        self.e.set_feedback_answer(self.pid(self.ra, "W1"), A1 + " We have restated Table 3 accordingly.")
        P = self.e.reviews()["board"]["promises"]
        self.assertEqual([(p["kind"], p["where"]) for p in P], [("will", ["Sec. 5.4"]), ("done", ["Table 3"])])
        t = next(t for t in self.op(op="seen", key=P[1]["key"])["topics"] if P[1]["key"] in t["claims_done"])
        self.assertEqual(t["checks"]["consistent"]["todo"], "some asks have no reply yet")

    def test_counts_that_differ(self):
        self.e.set_feedback_answer(self.pid(self.ra, "W1"), "The table covers 10 threshold-free metrics in total.")
        self.e.set_feedback_answer(self.pid(self.rb, "W1"), "We evaluate 9 threshold-free metrics here.")
        ds = self.e.reviews()["board"]["differences"]
        self.assertEqual([d["kind"] for d in ds], ["count"])

    def test_claude_proposal(self):
        B, tid = self.merged()
        self.op(op="topic", id=tid, position="secret-position")
        self.e.set_feedback_notes(self.pid(self.ra, "W1"), "secret-note")
        self.e.set_feedback_answer(self.pid(self.ra, "W1"), A1)
        self.e.set_feedback_answer(self.pid(self.rb, "W1"), B1)
        brief = json.dumps(self.e.topics_brief(), ensure_ascii=False)
        self.assertNotIn("secret-", brief)
        out = self.e.propose_topics([{"title": "Threshold", "significance": "high", "asks": [{"review": self.ra, "part": "W2", "ask": "Why 0.5?"}, {"review": self.ra, "part": "W9"}]},
                                     {"title": "Point adjustment", "asks": [{"review": self.ra, "part": "W1", "ask": "x"}]}],
                                    [{"a": {"point": self.pid(self.ra, "W1"), "quote": "the order holds without point adjustment"}, "b": {"point": self.pid(self.rb, "W1"), "quote": "TempoNet reaches 0.8123"}, "why": "One says so, one gives a mean."},
                                     {"a": {"point": self.pid(self.ra, "W1"), "quote": "invented quote"}, "b": {"point": self.pid(self.rb, "W1"), "quote": "TempoNet reaches 0.8123"}, "why": "no"}])
        self.assertTrue(any("does not exist" in n for n in out["notes"]))
        self.assertIn("1 differences kept", out["notes"])
        B = self.e.reviews()["board"]
        self.assertNotIn("Threshold", [t["title"] for t in B["topics"]])        # nothing changes until the researcher says so
        self.assertEqual([d["kind"] for d in B["differences"] if d["kind"] == "claude"], ["claude"])
        B = self.op(op="use_proposal")
        self.assertEqual(sorted(t["title"] for t in B["topics"]), sorted(["Threshold", self.topic(B, tid)["title"]]))
        self.assertEqual(self.topic(B, tid)["position"], "secret-position")     # worked on: kept
        t = next(t for t in B["topics"] if t["title"] == "Threshold")
        self.assertEqual((t["significance"], t["asks"][0]["ask"], t["asks"][0]["ok"]), ("high", "Why 0.5?", False))
        self.assertGreater(len(B["coverage"]["missing"]), 0)

    def test_removing_a_review_removes_its_asks(self):
        self.merged()
        B = self.e.remove_review(self.rb)["board"]
        self.assertEqual({a["review"] for t in B["topics"] for a in t["asks"]}, {self.ra})
        self.assertEqual(B["coverage"]["placed"], B["coverage"]["total"])

    # S75: runs from the log
    def log(self, i, **kw):
        r = {"run_id": "2026-12-20T10-00-%02d_ab" % i, "source": "terminal", "command": "python eval.py --metric f1", "metrics": {"f1": 0.8123},
             "artifacts": [{"path": "results/plain_f1.csv"}], "started": "2026-12-20T10:00:%02d+09:00" % i, "ended": "2026-12-20T10:05:%02d+09:00" % i, "exit_code": 0}
        r.update(kw)
        self.e.add_runs([r])
        return r["run_id"]

    def test_a_logged_run_fills_in_and_proves_its_numbers(self):
        B, tid = self.merged()
        self.e.set_feedback_answer(self.pid(self.ra, "W1"), "Without point adjustment TempoNet reaches 0.8123 on SMD.")
        rid = self.log(1)
        self.log(2, command="ls", metrics={}, artifacts=[])                         # not an experiment: not offered
        B = self.e.reviews()["board"]
        self.assertEqual([x["id"] for x in B["log"]], [rid])
        row = self.topic(B, tid)["proof"][0]
        self.assertEqual((row["label"], row["found"]["id"]), (None, rid))           # found, but the researcher links it
        B = self.op(op="run", id=tid, claim="Order holds under plain F1", link=rid)
        t = self.topic(B, tid)
        self.assertEqual((t["runs"][0]["result"], t["runs"][0]["log"][0]["metrics"]), ("results/plain_f1.csv", {"f1": 0.8123}))
        self.assertEqual((t["proof"][0]["label"], t["proof"][0]["why"]), ("result", "from your log: 0.8123 is the f1 of a linked run"))
        self.assertIsNone(t["runs"][0]["verdict"])                                  # the verdict stays the researcher's
        # the same command run again later is offered, and the mean of both is known
        r2 = self.log(9, metrics={"f1": 0.8001})
        self.assertEqual(self.topic(self.e.reviews()["board"], tid)["runs"][0]["newer"]["id"], r2)
        self.op(op="run", id=tid, run_id=t["runs"][0]["id"], link=r2)
        self.e.set_feedback_answer(self.pid(self.ra, "W1"), "Without point adjustment TempoNet reaches 0.8062 on average.")
        t = self.topic(self.e.reviews()["board"], tid)
        self.assertIsNone(t["runs"][0]["newer"])
        self.assertIn("mean f1 of 2 linked runs", t["proof"][0]["why"])
        # a number that is in no run stays unproven
        self.e.set_feedback_answer(self.pid(self.ra, "W1"), "TempoNet reaches 0.8062 and GraphAD 0.7345.")
        r = self.topic(self.e.reviews()["board"], tid)["proof"][0]
        self.assertEqual((r["label"], r["missing"]), (None, ["0.7345"]))

    def test_failed_or_unknown_runs_prove_nothing(self):
        B, tid = self.merged()
        self.e.set_feedback_answer(self.pid(self.ra, "W1"), "TempoNet reaches 0.8123 on SMD.")
        self.e.set_feedback_answer(self.pid(self.rb, "W1"), "Yes, it stays first.")
        rid = self.log(1, exit_code=1)
        t = self.topic(self.op(op="run", id=tid, claim="c", link=rid), tid)
        self.assertIsNone(t["proof"][0]["label"])
        self.op(op="proof", point=t["proof"][0]["point"], key=t["proof"][0]["key"], label="result")
        B = self.op(op="run", id=tid, run_id=t["runs"][0]["id"], verdict="holds")
        for r in [r for r in self.topic(B, tid)["proof"] if not r["label"]]:
            B = self.op(op="proof", point=r["point"], key=r["key"], label="paper")
        self.assertIn("linked run failed", self.topic(B, tid)["checks"]["proven"]["todo"])
        with self.assertRaises(NotFound):
            self.op(op="run", id=tid, claim="c", link="nope")
        B = self.op(op="run", id=tid, run_id=t["runs"][0]["id"], unlink=rid)
        self.assertEqual(self.topic(B, tid)["runs"][0]["log"], [])

    def test_short_numbers_are_not_searched(self):
        ix = tp.LogIndex([{"run_id": "a", "metrics": {"f1": 0.5, "auc": 0.913}, "state": "in github"}])
        self.assertIsNone(ix.holding(["0.5"]))
        self.assertEqual(ix.holding(["0.50", "91.3", "0.7345"])[1], 2)
        self.assertEqual(ix.holding(["0.913"])[0]["run_id"], "a")

    def test_tools_and_task(self):
        self.assertEqual(research.TASKS["topics"][1], "propose_topics")
        self.assertIn("topics_brief", research.READ_TOOLS)
        self.assertTrue({"topics_brief", "propose_topics"} <= {t["name"] for t in mcp.TOOLS})
        self.assertIn("never write a position", research.TASKS["topics"][3]({}))
        self.assertIn("'differences' only", research.TASKS["topics"][3]({"target": "differences"}))

    def test_bad_input(self):
        for b in ({}, {"op": "nope"}, {"op": "new", "title": " "}, {"op": "new", "title": 3}):
            with self.assertRaises(BadRequest):
                self.e.set_topics(b)


if __name__ == "__main__":
    unittest.main()
