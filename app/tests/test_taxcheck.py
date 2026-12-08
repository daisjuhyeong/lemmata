"""S39: is a survey's taxonomy sound? Rules on the confirmed survey map, coverage by year, recent work you may have missed.

Units: model -> cite key, soundness rows (unplaced, twice, empty, single, not shown, outside, uncited), coverage by year,
the OpenAlex lookup with a stand-in for the network. Engine: the page's data, marks kept apart from the S37 marks, lookup
refused when online lookup is off.
"""
import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lemmata.engine import survey as S  # noqa: E402
from lemmata.engine import taxcheck as T  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from test_survey import MAIN, README, DATASET, SEC, git  # noqa: E402

BIB = """@inproceedings{yoon2022arcus, title={Adaptive Model Pooling for Online Deep Anomaly Detection}, year={2022}, doi={10.1/arcus}}
@article{zhu2024meter, title={METER: A Dynamic Concept Adaptation Framework}, year={2024}}
@article{new2025, title={A New Model}, year={2025}}
"""
MAP = {"thesis": "T.", "taxonomy": [
    {"id": "A1", "name": "Concept drift detection", "categories": [
        {"id": "A1.err", "name": "Error-based", "models": ["ARCUS", "NEWM"]},
        {"id": "A1.dist", "name": "Distribution-based", "models": ["METER", "ARCUS"]},
        {"id": "A1.none", "name": "Window-based", "models": []}]},
    {"id": "A2", "name": "Base model", "categories": [
        {"id": "A2.gen", "name": "Generative", "models": ["ARCUS"]},
        {"id": "A2.ae", "name": "AE", "models": ["METER"]}]}],
    "claims": [{"id": "C1", "kind": "finding", "text": "ARCUS is error-based.", "where": [{"path": "sec.tex", "quote": "is an error-based approach that adapts"}]},
               {"id": "C2", "kind": "finding", "text": "METER adapts.", "cites": ["zhu2024meter"], "where": [{"path": "sec.tex", "quote": "is an error-based detector as well"}]}]}


def places(text, path="sec.tex"):
    return S.places_of(path, text)


class Units(unittest.TestCase):
    def test_model_keys_prefer_table_rows(self):
        k = T.model_keys(["ARCUS", "METER", "NEWM", "GHOST"], places(SEC))
        self.assertEqual(k, {"ARCUS": "yoon2022arcus", "METER": "zhu2024meter", "NEWM": "new2025"})

    def test_soundness_rows(self):
        m = json.loads(json.dumps(MAP))
        rows = T.soundness(m, places(SEC), surveyed=["ARCUS", "METER", "OLDM"])
        got = sorted((r["kind"], r.get("model") or r.get("category") or r.get("claim")) for r in rows)
        self.assertIn(("twice", "ARCUS"), got)                 # two categories of one axis
        self.assertIn(("unplaced", "NEWM"), got)               # on axis A1, not on A2
        self.assertIn(("empty", "Window-based"), got)
        self.assertNotIn(("not_shown", "AE"), got)             # AE is a cell of the summary table
        m["taxonomy"][1]["categories"].append({"id": "A2.x", "name": "Hypernetwork", "models": ["NEWM"]})
        self.assertIn(("not_shown", "Hypernetwork"), [(r["kind"], r.get("category")) for r in T.soundness(m, places(SEC))])
        self.assertIn(("outside", "OLDM"), got)
        self.assertIn(("uncited", "C1"), got)
        self.assertNotIn(("uncited", "C2"), got)
        self.assertTrue(all(r["status"] == "check" and len(r["key"]) == 12 for r in rows))
        self.assertEqual(len({r["key"] for r in rows}), len(rows))

    def test_coverage_and_stale(self):
        k = T.model_keys(["ARCUS", "METER", "NEWM"], places(SEC))
        cov = T.coverage(MAP, k, {"yoon2022arcus": 2022, "zhu2024meter": 2024, "new2025": 2025})
        a1 = cov[0]
        self.assertEqual(a1["years"], [2022, 2023, 2024, 2025])
        err = next(c for c in a1["categories"] if c["id"] == "A1.err")
        self.assertEqual((err["n"], err["by_year"], err["latest"]), (2, {"2022": 1, "2025": 1}, 2025))
        old = [{"id": "X", "name": "X", "categories": [{"id": "c", "name": "Old", "n": 4, "latest": 2019}]}]
        self.assertEqual([r["kind"] for r in T.coverage_rows(old, 2026)], ["stale"])

    def test_venue_rows_csur(self):
        long_abs = "\\begin{abstract}" + " ".join(["word"] * 120) + " i.e. US \\cite{x}\\end{abstract}"
        heads = places("\\section{Introduction}\nText.\n\\section{Related Surveys}\nMore.\n")
        rows = T.venue_rows({"main.tex": long_abs}, heads, {"claims": [
            {"id": "C1", "kind": "trend", "cites": ["a", "b"], "where": [{"path": "s.tex", "line": 3, "quote": "q"}]},
            {"id": "C2", "kind": "trend", "cites": ["a", "c"], "where": []}]}, {"a": 2020, "b": 2020, "c": 2023})
        self.assertEqual(sorted(r["kind"] for r in rows), ["abstract_cite", "abstract_long", "no_perspective", "trend_narrow"])
        self.assertEqual(next(r for r in rows if r["kind"] == "trend_narrow")["claim"], "C1")
        ok = T.venue_rows({"main.tex": "\\begin{abstract}This survey reviews methods.\\end{abstract}"}, places("\\section{Comparison with Existing Surveys}\n"),
                          {"claims": [{"id": "C1", "kind": "gap", "cites": []}]}, {})
        self.assertEqual(ok, [])

    def test_look_counts_shared_citers(self):
        bib = [{"key": "a", "title": "Paper A", "doi": "10.1/a"}, {"key": "b", "title": "Paper B", "doi": "10.1/b"},
               {"key": "c", "title": "Paper C", "doi": None}, {"key": "have", "title": "Already Cited", "doi": "10.9/have"}]
        citers = {"W1": ["W100", "W200", "W300"], "W2": ["W100", "W200", "W400"], "W3": ["W100", "W300", "W400"]}
        calls = []

        def get(url):
            calls.append(url)
            if "/works/doi:10.1/a" in url:
                return {"id": "https://openalex.org/W1"}
            if "/works/doi:10.9/have" in url:
                return {"id": None}
            if "/works/doi:10.1/b" in url:
                return {"id": "https://openalex.org/W2"}
            if "search=Paper+C" in url:
                return {"results": [{"id": "https://openalex.org/W3", "title": "Paper C"}]}
            if "search=" in url:
                return {"results": []}
            for w, cs in citers.items():
                if "cites%3A" + w + "%2C" in url:
                    return {"results": [{"id": "https://openalex.org/" + c, "title": {"W300": "Already Cited"}.get(c, "Citer " + c),
                                         "publication_year": 2026, "doi": "https://doi.org/10.9/have" if c == "W300" else None, "cited_by_count": 5} for c in cs]}
            raise AssertionError(url)
        rec = T.look(bib, {"entries": {}}, ["a"], datetime.date(2026, 12, 8), get=get, min_shared=2)
        self.assertEqual(rec["found"], 3)
        ids = [(r["id"], r["shared"]) for r in rec["rows"]]
        self.assertEqual(ids, [("W100", 3), ("W200", 2), ("W400", 2)])     # W300 is already in the bibliography
        self.assertTrue(all("from_publication_date%3A2025-06" in u for u in calls if "cites" in u))
        self.assertEqual(rec["failed"], 0)

        def broken(url):
            raise OSError("offline")
        rec = T.look(bib, {"entries": {}}, [], datetime.date(2026, 12, 8), get=broken)
        self.assertEqual((rec["found"], rec["rows"]), (0, []))
        self.assertGreater(rec["failed"], 0)


class EngineTaxonomy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".lemmata").mkdir()
        (self.root / ".lemmata" / "project.json").write_text(json.dumps({"schema": "lemmata.project/1", "name": "survey", "repos": [
            {"id": "paper", "role": "paper", "path": "paper"}, {"id": "code", "role": "code", "path": "code"}]}))
        self.paper, self.code = self.root / "paper", self.root / "code"
        self.paper.mkdir()
        self.code.mkdir()
        git(self.code, "init", "-q")
        (self.code / "README.md").write_text(README)
        (self.code / "Dataset.md").write_text(DATASET)
        git(self.code, "add", "-A")
        git(self.code, "commit", "-qm", "list")
        git(self.paper, "init", "-q")
        (self.paper / "main.tex").write_text(MAIN.replace("\\end{document}", "\\bibliography{refs}\n\\end{document}"))
        (self.paper / "sec.tex").write_text(SEC)
        (self.paper / "refs.bib").write_text(BIB)
        git(self.paper, "add", "-A")
        git(self.paper, "commit", "-qm", "v1")

    def tearDown(self):
        self.tmp.cleanup()

    def test_page_data_marks_and_lookup(self):
        e = Engine(self.root)
        e.scan()
        d = e.survey_taxonomy()
        self.assertEqual(d["state"], "no_map")
        self.assertEqual([r["kind"] for r in d["venue"]["rows"]], ["abstract_first_person", "no_related_surveys"])     # "We survey ..."
        e.propose_survey_map(json.loads(json.dumps(MAP)), "agent")
        e.survey_map_act("confirm")
        d = e.survey_taxonomy()
        self.assertEqual((d["state"], d["linked"], d["models"]), ("ok", 3, 3))
        kinds = {r["kind"] for r in d["rows"]}
        self.assertTrue({"twice", "unplaced", "empty", "uncited"} <= kinds, kinds)
        a1 = d["coverage"][0]
        self.assertEqual(a1["years"], [2022, 2023, 2024, 2025])
        n = d["counts"]["rows"]
        twice = next(r for r in d["rows"] if r["kind"] == "twice")
        d = e.survey_taxonomy_act("mark", row=twice["key"], state="leave")
        self.assertEqual(d["counts"]["rows"], n - 1)
        e.survey_act("confirm")                                 # confirming a version keeps the taxonomy marks
        self.assertEqual(e.survey_taxonomy()["counts"]["rows"], n - 1)
        with self.assertRaises(Exception):
            e.survey_taxonomy_act("look")                       # online lookup is off in tests
        with self.assertRaises(Exception):
            e.survey_taxonomy_act("explode")
        e.online = True
        d = e.survey_missed_look(get=lambda url: {"results": []} if "search=" in url else ({"id": None} if "/works/doi:" in url else {"results": []}))
        self.assertEqual((d["missed"]["rows"], d["counts"]["missed"]), ([], 0))
        self.assertTrue(d["missed"]["at"])

    def test_roadmap(self):
        e = Engine(self.root)
        e.scan()
        r = e.survey_roadmap()
        self.assertEqual([s["id"] for s in r["steps"]], ["fit", "cover", "classify", "perspective", "present", "consistent", "package"])
        items = {i["id"]: i for s in r["steps"] for i in s["items"]}
        self.assertEqual(items["template"]["state"], "open")          # acmart without acmsmall or manuscript
        self.assertEqual(items["abstract"]["state"], "open")          # "We survey ..."
        self.assertEqual(items["figure"]["state"], "done")            # the forest tree
        self.assertEqual(items["taxonomy"]["state"], "open")          # no map yet
        self.assertEqual(items["recent"]["state"], "you")             # online lookup off
        self.assertEqual(items["type"]["state"], "you")
        self.assertTrue(all(i["source"].startswith("https://") for i in items.values()))
        self.assertEqual(r["next"]["id"], "related")
        e.survey_taxonomy_act("mark", row=items["type"]["key"], state="fixed")
        e.survey_taxonomy_act("mark", row=items["related"]["key"], state="leave")
        items = {i["id"]: i for s in e.survey_roadmap()["steps"] for i in s["items"]}
        self.assertEqual((items["type"]["state"], items["related"]["state"]), ("done", "na"))
        (self.paper / "main.tex").write_text("\\documentclass[manuscript,review]{acmart}\n\\begin{document}\n\\begin{abstract}This survey reviews online methods.\\end{abstract}\n"
                                             "\\ccsdesc[500]{Computing methodologies}\n\\keywords{anomaly detection}\n\\input{sec}\n"
                                             "\\section{Open Problems and Future Directions}\nText.\n\\bibliographystyle{ACM-Reference-Format}\n\\bibliography{refs}\n\\end{document}\n")
        e.scan()
        items = {i["id"]: i for s in e.survey_roadmap()["steps"] for i in s["items"]}
        for k in ("template", "abstract", "indicators", "bibstyle", "open"):
            self.assertEqual(items[k]["state"], "done", (k, items[k]["why"]))

    def test_http_routes(self):
        from lemmata import server
        self.assertIn("/survey/taxonomy", Path(server.__file__).read_text())


if __name__ == "__main__":
    unittest.main()
