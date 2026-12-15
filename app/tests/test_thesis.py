"""S67: Is the thesis backed? One verdict per confirmed claim from three checks (results, related works, the paper itself),
suggestions that wait for the researcher, and Claude's claim check (kept only when its places are in the paper)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lemmata.engine.api import Engine  # noqa: E402
from lemmata.engine.errors import BadRequest  # noqa: E402
from lemmata.samples.make_thesis_demo import THESIS, build, decide  # noqa: E402
from lemmata import mcp  # noqa: E402


def by_id(T):
    return {c["id"]: c for c in T["claims"]}


class Thesis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.e = Engine(build(Path(self.tmp.name) / "demo"))
        self.e.scan()

    def tearDown(self):
        self.tmp.cleanup()

    def test_nothing_counts_until_confirmed(self):
        T = self.e.thesis()
        self.assertEqual(T["claims"], [])                              # every drafted claim waits for the researcher
        self.assertEqual({s["id"] for s in T["suggested"]}, {"core", "contrib:1", "contrib:2", "rq:RQ1", "rq:RQ2"})
        self.assertEqual(T["check"]["read_at"], None)

    def test_verdicts_reasons_and_decisions(self):
        T = decide(self.e)
        self.assertEqual(T["thesis"]["text"], THESIS)
        self.assertEqual([s["id"] for s in T["suggested"]], ["contrib:2"])
        C = by_id(T)
        c1 = C["contrib:1"]
        self.assertEqual((c1["verdict"], c1["rule"]), ("weak", "V1"))
        self.assertEqual({k: v["state"] for k, v in c1["lenses"].items()}, {"results": "ok", "related": "bad", "paper": "bad"})
        self.assertIn("four of five", c1["reason"])                    # the paper outranks the related works as the reason
        self.assertEqual(T["claims"][0]["id"], "contrib:1")            # weak claims come first
        self.assertEqual((C["rq:RQ2"]["verdict"], C["rq:RQ2"]["lenses"]["related"]["state"]), ("backed", "ok"))
        r1 = C["rq:RQ1"]
        self.assertEqual((r1["verdict"], r1["lenses"]["related"]["state"]), ("backed", "look"))   # proposed: not counted yet
        self.assertEqual(T["counts"]["to_check"], 1)
        # the researcher answers the opposition and marks the paper fixed: the claim is backed
        with self.assertRaises(BadRequest):
            self.e.mark_claim_check("r:contrib:1|doe2024pa|opposes", "answered")          # an answer needs words
        self.e.mark_claim_check("r:contrib:1|doe2024pa|opposes", "answered", "We also report plain F1 in Table 5.")
        pid = next(i["id"] for i in c1["lenses"]["paper"]["items"] if i["source"] == "Claude")
        T = self.e.mark_claim_check(pid, "fixed")
        c1 = by_id(T)["contrib:1"]
        self.assertEqual((c1["verdict"], c1["lenses"]["related"]["word"]), ("backed", "answered"))
        with self.assertRaises(BadRequest):
            self.e.mark_claim_check(pid, "confirmed")                  # paper items are fixed or fine, not confirmed
        # a fresh check keeps the researcher's decisions by id
        from lemmata.engine import verdict as verdictmod
        items = [{k: v for k, v in x.items() if k not in ("id", "by", "at")} for x in verdictmod.load(self.e.hub)["items"]]
        self.e.propose_claim_check(items)
        c1 = by_id(self.e.thesis())["contrib:1"]
        self.assertEqual(c1["verdict"], "backed")

    def test_claude_check_is_checked(self):
        decide(self.e)
        good = {"claim": "rq:RQ2", "kind": "paper", "text": "x", "where": [{"path": "main.tex", "line": 10, "quote": "ranks first on four of five datasets"},
                                                                           {"path": "main.tex", "line": 1, "quote": "TempoNet & 0.86 & 0.81"}]}
        bad = [{"claim": "nope", "kind": "paper", "text": "x", "where": good["where"]},
               {"claim": "rq:RQ2", "kind": "paper", "text": "x", "where": good["where"][:1]},
               {"claim": "rq:RQ2", "kind": "paper", "text": "x", "where": [good["where"][0], {"path": "main.tex", "line": 3, "quote": "words that are not in the paper at all"}]},
               {"claim": "rq:RQ2", "kind": "related", "relation": "opposes", "work": "nobody2020", "text": "x", "quote": "something they said"},
               {"claim": "rq:RQ2", "kind": "related", "relation": "likes", "work": "doe2024pa", "text": "x", "quote": "something they said"},
               {"claim": "rq:RQ2", "kind": "related", "relation": "opposes", "work": "doe2024pa", "text": "x", "quote": ""}]
        notes = self.e.propose_claim_check([good] + bad)["notes"]
        self.assertEqual(notes[-1], "kept 1 item")
        self.assertEqual(len([n for n in notes if n.startswith("dropped item")]), 6)
        T = self.e.thesis()
        self.assertEqual(by_id(T)["rq:RQ2"]["verdict"], "weak")         # a paper mismatch counts at once: both quotes are in the paper
        self.assertEqual(by_id(T)["contrib:1"]["lenses"]["related"]["state"], "ok")     # the last check replaced the earlier one
        with self.assertRaises(BadRequest):
            self.e.propose_claim_check("not a list")

    def test_brief_and_mcp(self):
        decide(self.e)
        b = self.e.claim_check_brief(1)
        self.assertIn("propose_claim_check", b["guide"])
        self.assertEqual({c["id"] for c in b["claims"]}, {"contrib:1", "rq:RQ1", "rq:RQ2"})
        self.assertEqual({w["key"] for w in b["works"]}, {"doe2024pa", "lee2021bench"})
        self.assertIn("main.tex:", b["paper"])
        names = {t["name"] for t in mcp.TOOLS}
        self.assertTrue({"claim_check_brief", "propose_claim_check"} <= names)
        from lemmata import research
        self.assertIn("claim_check_brief", research.READ_TOOLS)
        self.assertEqual(research.TASKS["claimcheck"][1], "propose_claim_check")


class SurveyThesis(unittest.TestCase):
    def setUp(self):
        import test_survey as ts
        self.ts = ts
        self.case = ts.EngineSurvey()
        self.case.setUp()

    def tearDown(self):
        self.case.tearDown()

    def test_survey_claims_get_the_same_three_checks(self):
        e = Engine(self.case.root)
        e.scan()
        doc = {"thesis": "Drift detectors fall in two families.", "taxonomy": [{"id": "A1", "name": "Concept drift detection", "categories": [
            {"id": "A1.err", "name": "Error-based", "models": ["ARCUS"]}, {"id": "A1.dist", "name": "Distribution-based", "models": ["METER"]}]}],
               "claims": [{"id": "C1", "text": "ARCUS is error-based.", "cites": ["yoon2022arcus"], "taxonomy": ["A1.err"],
                           "where": [{"path": "sec.tex", "quote": "is an error-based approach that adapts"}]}]}
        e.propose_survey_map(doc, "agent")
        T = e.thesis()
        self.assertEqual((T["study"], T["claims"], [s["id"] for s in T["suggested"]]), ("survey", [], ["survey_map"]))
        e.survey_map_act("confirm")
        T = e.thesis()
        self.assertEqual(T["thesis"]["text"], "Drift detectors fall in two families.")
        self.assertEqual(T["lens_words"]["results"], "Cited works")
        c = T["claims"][0]
        self.assertEqual(c["lenses"]["results"]["state"], "ok")
        self.assertEqual(c["lenses"]["paper"]["state"], "bad")          # the paper calls METER error-based, against the taxonomy
        self.assertEqual(c["verdict"], "weak")


if __name__ == "__main__":
    unittest.main()
