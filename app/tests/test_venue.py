"""S40: ready for the venue you target. A profile your own agent researches, rules check, you confirm; evaluated by rules."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lemmata.engine import survey as S  # noqa: E402
from lemmata.engine import venue as V  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from test_taxcheck import EngineTaxonomy  # noqa: E402

NEURIPS = {"venue": "NeurIPS", "track": "Datasets and Benchmarks", "year": 2026, "deadline": "2026-05-15",
           "sources": [{"url": "https://neurips.cc/Conferences/2026/CallForDatasetsBenchmarks", "title": "Call for D&B", "says": "..."}, {"url": "not a url"}],
           "steps": [
               {"id": "format", "title": "Format", "items": [
                   {"id": "style", "label": "Use the NeurIPS style", "source": "https://neurips.cc/x", "check": {"name": "package", "package": "neurips_2026"}},
                   {"id": "pages", "label": "At most 9 pages", "source": "https://neurips.cc/x", "check": {"name": "pages", "max": 9}},
                   {"id": "anon", "label": "Anonymous", "source": "https://neurips.cc/x", "check": {"name": "anonymous"}},
                   {"id": "abs", "label": "Short abstract", "source": "https://neurips.cc/x", "check": {"name": "abstract_words", "max": 5}},
                   {"id": "nosrc", "label": "Something without a source", "check": {"name": "you"}},
                   {"id": "weird", "label": "A check that does not exist", "source": "https://neurips.cc/x", "check": {"name": "telepathy"}},
                   {"id": "bad", "label": "Bad parameter", "source": "https://neurips.cc/x", "check": {"name": "abstract_words", "max": "nine"}}]},
               {"id": "content", "title": "Content", "items": [
                   {"id": "lim", "label": "Discuss limitations", "source": "https://neurips.cc/y", "check": {"name": "section", "any": ["Limitations"]}},
                   {"id": "refs", "label": "References resolve", "source": "https://neurips.cc/y", "check": {"name": "lemmata:refs"}},
                   {"id": "doc", "label": "Dataset documentation", "source": "https://neurips.cc/y", "check": {"name": "text", "any": ["datasheet", "data card"]}}]}]}

PAPER = r"""\documentclass{article}
\usepackage[preprint]{neurips_2026}
\author{Jane Doe}
\begin{document}
\begin{abstract}We introduce a benchmark for drift.\end{abstract}
\section{Introduction} Text with a datasheet.
\section{Limitations} Some.
\end{document}
"""


class Units(unittest.TestCase):
    def test_clean(self):
        p, rep = V.clean(json.loads(json.dumps(NEURIPS)))
        ids = [i["id"] for s in p["steps"] for i in s["items"]]
        self.assertNotIn("nosrc", ids)
        self.assertEqual(len(p["sources"]), 1)
        checks = {i["id"]: i["check"] for s in p["steps"] for i in s["items"]}
        self.assertEqual(checks["weird"], {"name": "you"})
        self.assertEqual(checks["bad"], {"name": "you"})
        self.assertEqual(checks["style"], {"name": "package", "package": "neurips_2026"})
        self.assertTrue(any(r["level"] == "dropped" and r["where"].endswith("[4]") for r in rep))
        with self.assertRaises(Exception):
            V.clean({"venue": "X", "steps": [{"title": "t", "items": [{"label": "no source"}]}]})
        with self.assertRaises(Exception):
            V.clean({"steps": []})

    def test_rules_on_the_paper(self):
        files = {"main.tex": PAPER}
        places = S.places_of("main.tex", PAPER)
        p, _ = V.clean(json.loads(json.dumps(NEURIPS)))
        rm = V.evaluate(p, files, places, {"refs": {"state": "done", "why": "ok", "key": "k"}}, {})
        st = {i["id"]: (i["state"], i["why"]) for s in rm["steps"] for i in s["items"]}
        self.assertEqual(st["style"][0], "done")
        self.assertEqual(st["pages"][0], "you")
        self.assertEqual(st["anon"][0], "open")                 # preprint shows the authors
        self.assertEqual(st["abs"][0], "open")                  # 7 words > 5
        self.assertEqual(st["lim"][0], "done")
        self.assertEqual(st["doc"][0], "done")
        self.assertEqual(st["refs"], ("done", "ok"))
        anon = PAPER.replace("[preprint]", "")
        rm = V.evaluate(p, {"main.tex": anon}, S.places_of("main.tex", anon), {}, {})
        self.assertEqual(next(i for s in rm["steps"] for i in s["items"] if i["id"] == "anon")["state"], "done")
        self.assertEqual(next(i for s in rm["steps"] for i in s["items"] if i["id"] == "refs")["state"], "na")

    def test_csur_preset_reuses_the_csur_items(self):
        p = V.csur_profile()
        self.assertEqual(sum(len(s["items"]) for s in p["steps"]), 24)
        self.assertTrue(all(i["check"]["name"].startswith("csur:") for s in p["steps"] for i in s["items"]))


class EngineVenue(EngineTaxonomy):
    def test_survey_default_then_own_profile(self):
        e = Engine(self.root)
        e.scan()
        d = e.venue()
        self.assertEqual((d["state"], d["profile"]["venue"]), ("default", "ACM Computing Surveys"))
        self.assertEqual(d["roadmap"]["counts"]["total"], 24)
        e.venue_act("ask", venue="KDD", track="Research track")
        b = e.venue_brief()
        self.assertEqual(b["asked"]["venue"], "KDD")
        self.assertIn("abstract_words", b["checks"])
        self.assertEqual(b["paper"]["documentclass"], "acmart")
        d = e.propose_venue(json.loads(json.dumps(NEURIPS)), "agent")
        self.assertEqual(d["state"], "default")                  # a proposal waits
        self.assertEqual(d["proposed"]["venue"], "NeurIPS")
        d = e.venue_act("confirm")
        self.assertEqual((d["state"], d["profile"]["track"]), ("confirmed", "Datasets and Benchmarks"))
        it = next(i for s in d["roadmap"]["steps"] for i in s["items"] if i["id"] == "pages")
        d = e.venue_act("mark", row=it["key"], state="fixed")
        self.assertEqual(next(i for s in d["roadmap"]["steps"] for i in s["items"] if i["id"] == "pages")["state"], "done")
        d = e.venue_act("preset", preset="csur")
        self.assertEqual(d["profile"]["venue"], "ACM Computing Surveys")
        self.assertEqual(e.venue_act("forget")["state"], "default")
        for bad in (("preset", {"preset": "nope"}), ("confirm", {}), ("explode", {}), ("ask", {})):
            with self.assertRaises(Exception):
                e.venue_act(bad[0], **bad[1])

    def test_mcp_tools(self):
        from lemmata import mcp
        tools = {t["name"]: t for t in mcp.TOOLS}
        ctx = mcp.LocalCtx(self.root)

        def call(name, args):
            _st, r = mcp.handle(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}), ctx)
            r = json.loads(r)
            self.assertNotIn("error", r, r)
            return r["result"]["content"][0]["text"]
        self.assertIn("propose_venue", call("venue_brief", {"project": "local"}))
        self.assertIn("Proposed: NeurIPS (Datasets and Benchmarks)", call("propose_venue", {"project": "local", "profile": NEURIPS}))
        self.assertTrue(tools["venue_brief"]["annotations"]["readOnlyHint"])

    # the inherited tests run again here; keep them cheap by skipping
    def test_page_data_marks_and_lookup(self):
        pass

    def test_roadmap(self):
        pass

    def test_http_routes(self):
        from lemmata import server
        self.assertIn('"/readiness"', Path(server.__file__).read_text())


if __name__ == "__main__":
    unittest.main()
