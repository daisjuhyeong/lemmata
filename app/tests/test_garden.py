"""S43: the research garden. Three-axis completeness from published checklists, the plant, roots, goals and the hub API.
Run: PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p 'test_garden.py'"""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lemmata.engine import garden as G  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from lemmata.engine.errors import BadRequest  # noqa: E402
from lemmata.hub import garden as GH  # noqa: E402

_spec = importlib.util.spec_from_file_location("make_sample", str(APP / "samples" / "make_sample.py"))
make_sample = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_sample)

PAPER = r"""\documentclass{article}
\begin{document}
\begin{abstract}We study online anomaly detection in data streams under concept drift. Our contribution is a method that adapts
to drift without labels and we show on twelve benchmark streams that it detects anomalies earlier than every baseline we compare
against, with a lower false alarm rate.\end{abstract}
\section{Introduction} We propose X. Unlike prior work it is online.
\section{Related Work} Earlier detectors.
\section{Method} The model.
\section{Experiments} Mean and standard deviation over five seeds on one A100 GPU. Hyperparameters: learning rate 1e-3.
\section{Limitations} Some.
\section{Conclusion} Done.
\end{document}
"""


def ctx(**kw):
    files = kw.pop("files", {"main.tex": PAPER})
    c = {"kind": "method", "files": files, "text": G._text(files), "sections": G._sections(files), "claims": [], "core": None, "leaves": {},
         "findings": [], "triage": {}, "code_files": [], "readme": "", "venue": None, "numbers": None, "baselines": None, "taxonomy": [],
         "problem": None, "hypotheses": []}
    c.update(kw)
    return c


class Rubric(unittest.TestCase):
    def test_every_item_cites_a_published_source_or_lemmata(self):
        for iid, axis, label, basis, src, chk, kinds in G.RUBRIC:
            self.assertIn(axis, G.AXES)
            self.assertTrue(basis)
            self.assertTrue(src is None or src.startswith("https://"), iid)
            self.assertTrue(kinds is None or set(kinds) <= set(G.KINDS), iid)
        self.assertEqual(len({r[0] for r in G.RUBRIC}), len(G.RUBRIC))

    def test_a_written_paper_scores_its_sections(self):
        ax = G.evaluate(ctx(), {})
        st = {i["id"]: i["state"] for a in ax.values() for i in a["items"]}
        for iid in ("w_abstract", "w_intro", "w_related", "w_method", "w_results", "w_limits", "w_conclusion", "x_error", "x_compute", "x_setup", "d_new", "d_risks"):
            self.assertEqual(st[iid], "done", iid)
        self.assertEqual(st["x_deps"], "open")      # no code repository
        self.assertEqual(st["d_who"], "you")
        self.assertNotIn("x_rerun", st)      # benchmark only
        self.assertNotIn("w_taxonomy", st)      # survey only

    def test_no_paper_is_open_not_a_crash(self):
        ax = G.evaluate(ctx(files={}), {})
        self.assertEqual(next(i for i in ax["writing"]["items"] if i["id"] == "w_intro")["state"], "open")
        self.assertEqual(ax["writing"]["score"], 0)

    def test_code_checklist(self):
        c = ctx(code_files=["requirements.txt", "train.py", "eval.py", "README.md"],
                readme="# X\n\n| model | F1 |\n|---|---|\n| ours | 0.9 |\n\n```\npython train.py\n```\n")
        st = {i["id"]: i["state"] for i in G.evaluate(c, {})["experiments"]["items"]}
        self.assertEqual([st[k] for k in ("x_deps", "x_train", "x_eval", "x_readme")], ["done"] * 4)
        self.assertEqual(st["x_models"], "open")
        c["readme"] += "\nDownload the pretrained weights from Zenodo.\n"
        self.assertEqual({i["id"]: i["state"] for i in G.evaluate(c, {})["experiments"]["items"]}["x_models"], "done")

    def test_claims_and_leaves(self):
        claims = [{"id": "c1", "stage": "finding", "state": "confirmed", "text": "a"}, {"id": "c2", "stage": "hypothesis", "state": "proposed", "text": "b"},
                  {"id": "c3", "stage": "hypothesis", "state": "rejected", "text": "gone"}]
        leaves = {"c1": [{"id": "x1", "name": "Table 1", "kind": "experiment", "state": "ok", "stale": True}]}
        c = ctx(claims=claims, leaves=leaves)
        items = {i["id"]: i for a in G.evaluate(c, {}).values() for i in a["items"]}
        self.assertEqual((items["w_claims"]["state"], items["w_claims"]["value"]), ("part", 0.5))
        self.assertEqual(items["x_linked"]["why"], "1 of 2 claims have an experiment.")
        self.assertEqual(items["x_fresh"]["state"], "part")
        p = G.plant(c)
        self.assertEqual([b["id"] for b in p["branches"]], ["c1", "c2"])      # a rejected claim grows no branch
        self.assertEqual(p["branches"][0]["leaves"][0]["name"], "Table 1")

    def test_survey_grows_its_taxonomy(self):
        c = ctx(kind="survey", taxonomy=[{"axis": "Model", "name": "Reconstruction", "models": ["USAD", "OmniAnomaly"]}, {"axis": "Model", "name": "Forecasting", "models": []}])
        p = G.plant(c)
        self.assertEqual([b["label"] for b in p["branches"]], ["Reconstruction", "Forecasting"])
        self.assertEqual([lf["name"] for lf in p["branches"][0]["leaves"]], ["USAD", "OmniAnomaly"])
        st = {i["id"]: i["state"] for a in G.evaluate(c, {}).values() for i in a["items"]}
        self.assertEqual(st["w_taxonomy"], "done")
        self.assertNotIn("x_train", st)

    def test_marks_win_and_are_said_to_be_yours(self):
        d = G.mark({"marks": {}}, "d_who", "yes", "Operators of streaming systems", "2026-12-11")
        items = {i["id"]: i for i in G.evaluate(ctx(), d["marks"])["design"]["items"]}
        self.assertEqual((items["d_who"]["state"], items["d_who"]["by"], items["d_who"]["why"]), ("done", "you", "Operators of streaming systems"))
        G.mark(d, "d_closest", "na")
        ax = G.evaluate(ctx(), d["marks"])["design"]
        self.assertNotIn("d_closest", [i["id"] for i in ax["items"] if i["state"] != "na"])
        self.assertEqual(ax["total"], len(ax["items"]) - 1)
        G.mark(d, "d_who", "clear")
        self.assertNotIn("d_who", d["marks"])
        for bad in (("nope", "yes"), ("d_who", "maybe")):
            with self.assertRaises(BadRequest):
                G.mark(d, *bad)

    def test_stage_and_concepts(self):
        ax = {a: {"score": s} for a, s in zip(G.AXES, (90, 90, 90))}
        self.assertEqual(G.stage(ax), ("blooming", 90))
        ax = {a: {"score": 0} for a in G.AXES}
        self.assertEqual(G.stage(ax)[0], "seed")
        ids = [c["id"] for c in G.concepts(ctx())]
        self.assertIn("anomaly-detection", ids)
        self.assertIn("concept-drift", ids)
        self.assertIn("data-streams", ids)


class OnTheSample(unittest.TestCase):
    def test_engine_garden(self):
        with tempfile.TemporaryDirectory() as t:
            make_sample.build(Path(t))
            e = Engine(Path(t))
            g = e.garden()
            self.assertEqual(g["kind"], "method")
            self.assertEqual(set(g["axes"]), set(G.AXES))
            self.assertTrue(all(0 <= g["axes"][a]["score"] <= 100 for a in G.AXES))
            self.assertIn(g["stage"], G.STAGES)
            self.assertTrue(g["plant"]["branches"])
            g2 = e.garden_mark("d_who", "yes")
            self.assertEqual(next(i for i in g2["axes"]["design"]["items"] if i["id"] == "d_who")["by"], "you")
            self.assertGreater(g2["axes"]["design"]["score"], g["axes"]["design"]["score"])


class OneChecklist(unittest.TestCase):
    """Founder 2026-12-11: the checklist is the garden's; Ready to submit? supports it with the venue's items."""
    def _venue(self):
        items = [{"key": "a" * 12, "id": "class", "label": "Uses the acmsmall class", "check": "class", "state": "done", "why": "ok", "source": "https://x.org/a", "mark": None},
                 {"key": "b" * 12, "id": "forms", "label": "Copyright form", "check": "you", "state": "you", "why": "", "source": "https://x.org/b", "mark": None},
                 {"key": "c" * 12, "id": "refs", "label": "References resolve", "check": "lemmata:refs", "state": "open", "why": "", "source": "https://x.org/c", "mark": None}]
        return {"profile": {"venue": "ACM Computing Surveys", "track": "Long survey"},
                "roadmap": {"steps": [{"id": "s1", "title": "Format", "items": items}], "counts": {"done": 1, "open": 1, "you": 1, "na": 0, "total": 3}}}

    def test_venue_items_sit_under_their_one_item(self):
        axes = G.evaluate(ctx(venue=self._venue()), {})
        w = next(i for i in axes["writing"]["items"] if i["id"] == "w_venue")
        self.assertEqual(w["venue"], "ACM Computing Surveys \u00b7 Long survey")
        self.assertEqual([c["id"] for c in w["children"]], ["v:" + "a" * 12, "v:" + "b" * 12, "v:" + "c" * 12])
        self.assertEqual(w["children"][2]["same_as"], "w_refs")      # shown as the same item, not counted twice
        self.assertEqual(w["children"][1]["state"], "you")
        self.assertEqual(sum(1 for i in axes["writing"]["items"] if i["id"].startswith("v:")), 0)      # still one item in the score

    def test_no_venue_means_no_children(self):
        w = next(i for i in G.evaluate(ctx(), {})["writing"]["items"] if i["id"] == "w_venue")
        self.assertEqual(w["children"], [])
        self.assertEqual(w["state"], "open")

    def test_a_mark_in_the_garden_is_kept_by_ready_to_submit(self):
        with tempfile.TemporaryDirectory() as t:
            make_sample.build(Path(t))
            e = Engine(Path(t))
            e.venue_act("preset", preset="csur")
            w = next(i for i in e.garden()["axes"]["writing"]["items"] if i["id"] == "w_venue")
            mine = next(c for c in w["children"] if c["state"] in ("you", "open") and not c["same_as"])
            g = e.garden_mark(mine["id"], "yes")
            after = next(c for c in next(i for i in g["axes"]["writing"]["items"] if i["id"] == "w_venue")["children"] if c["id"] == mine["id"])
            self.assertEqual((after["state"], after["mark"], after["by"]), ("done", "yes", "you"))
            row = next(i for s in e.venue()["roadmap"]["steps"] for i in s["items"] if "v:" + i["key"] == mine["id"])
            self.assertEqual(row["mark"], "fixed")
            e.garden_mark(mine["id"], "clear")
            row = next(i for s in e.venue()["roadmap"]["steps"] for i in s["items"] if "v:" + i["key"] == mine["id"])
            self.assertIsNone(row["mark"])
            with self.assertRaises(BadRequest):
                e.garden_mark(mine["id"], "maybe")


class HubUnits(unittest.TestCase):
    ROWS = [{"id": "td", "name": "temporal_dependency", "concepts": [{"id": "data-streams", "name": "Data streams", "weight": 9}, {"id": "anomaly-detection", "name": "AD", "weight": 9}]},
            {"id": "odad", "name": "ODAD", "concepts": [{"id": "data-streams", "name": "Data streams", "weight": 20}, {"id": "anomaly-detection", "name": "AD", "weight": 9},
                                                         {"id": "concept-drift", "name": "Concept drift", "weight": 5}]},
            {"id": "mcd", "name": "mcd_extension", "concepts": [{"id": "concept-drift", "name": "Concept drift", "weight": 30}]}]

    def test_roots_are_suggested_until_confirmed_or_dismissed(self):
        g = GH.load(Path("/nonexistent"))
        s = {x["id"]: x for x in GH.suggest_roots(self.ROWS, g)}
        self.assertEqual(sorted(s), ["anomaly-detection", "concept-drift", "data-streams"])
        self.assertEqual(s["concept-drift"]["projects"], ["odad", "mcd"])
        self.assertEqual(s["concept-drift"]["parent"], "data-streams")
        g["roots"].append({"id": "data-streams", "name": "Data streams"})
        g["dismissed"].append("anomaly-detection")
        self.assertEqual([x["id"] for x in GH.suggest_roots(self.ROWS, g)], ["concept-drift"])

    def test_actions_and_files(self):
        class D:
            pass
        with tempfile.TemporaryDirectory() as t:
            data = D()
            data.root = Path(t)
            ids = {"td", "odad", "mcd"}
            GH.act(data, "me", "me", {"action": "root_confirm", "id": "data-streams", "name": "Data streams", "projects": ["td", "odad"]}, ids)
            GH.act(data, "me", "me", {"action": "root_confirm", "id": "concept-drift", "name": "Concept drift", "projects": ["odad", "mcd"], "parent": "data-streams"}, ids)
            GH.act(data, "me", "me", {"action": "goal_add", "research": "td", "title": "Experiment A", "start": "2026-12-14", "end": "2026-12-16"}, ids)
            GH.act(data, "me", "me", {"action": "ongoing_add", "research": "td", "title": "A's experiment", "target": "vscode", "url": "vscode://vscode-remote/ssh-remote+daissv2/home/x"}, ids)
            GH.act(data, "me", "me", {"action": "research", "research": "mcd", "color": "#112233", "links": {"claude": "https://claude.ai/code/session_x"}}, ids)
            g = GH.load(Path(t) / "garden")
            self.assertEqual([r["id"] for r in g["roots"]], ["data-streams", "concept-drift"])
            self.assertEqual(g["roots"][1]["parent"], "data-streams")
            self.assertEqual(g["goals"][0]["end"], "2026-12-16")
            self.assertEqual(g["projects"]["mcd"]["links"]["claude"], "https://claude.ai/code/session_x")
            self.assertIn("confirmed root", (Path(t) / "garden" / "log.md").read_text())
            bad = [{"action": "goal_add", "research": "zz", "title": "x", "start": "2026-01-01"},
                   {"action": "goal_add", "research": "td", "title": "x", "start": "12/14"},
                   {"action": "ongoing_add", "research": "td", "title": "x", "url": "javascript:alert(1)"},
                   {"action": "research", "research": "td", "color": "red"},
                   {"action": "root_confirm", "id": "Bad Id"},
                   {"action": "root_confirm", "id": "x", "parent": "nope"},
                   {"action": "root_edit", "id": "data-streams", "parent": "concept-drift"},
                   {"action": "explode"}]
            for b in bad:
                with self.assertRaises(GH.GardenError, msg=b):
                    GH.act(data, "me", "me", b, ids)
            self.assertIsNone(GH.load(Path(t) / "garden")["roots"][0].get("parent"))  # no loop was saved
            self.assertEqual(GH.folder(data, "bob", "me"), Path(t) / "garden" / "users" / "bob")

    def test_mirror_writes_an_obsidian_vault(self):
        with tempfile.TemporaryDirectory() as t:
            ax = {a: {"score": 50, "done": 1, "total": 2, "word": G.AXIS_WORDS[a], "items": [{"state": "done", "label": "L", "why": "W", "basis": "B"}]} for a in G.AXES}
            row = {"id": "td", "name": "temporal_dependency", "kind": "benchmark", "stage": "leafing", "core": "Streams are not time series.", "axes": ax,
                   "plant": {"branches": [{"label": "H1", "stage": "testing", "text": "t", "leaves": [{"name": "E1", "stale": False}]}]}}
            out = {"research": [row], "roots": [{"id": "data-streams", "name": "Data streams", "projects": ["td"], "parent": None}]}
            g = {"stages": {}}
            self.assertTrue(GH.mirror(Path(t), out, g))
            self.assertFalse(GH.mirror(Path(t), out, g))
            idx = (Path(t) / "index.md").read_text()
            self.assertIn("[[temporal_dependency]]", idx)
            self.assertIn("[[Data-streams]]", idx)
            page = (Path(t) / "research" / "temporal_dependency.md").read_text()
            self.assertIn("Roots: [[Data-streams]]", page)
            self.assertIn("- [x] L. W (B)", page)
            self.assertIn("[[temporal_dependency]]", (Path(t) / "roots" / "Data-streams.md").read_text())
            self.assertIn("planted as leafing", (Path(t) / "log.md").read_text())


try:
    from test_hub import HubBase
except Exception:      # pragma: no cover
    HubBase = None

if HubBase is not None:
    class GardenHub(HubBase):
        def test_garden_api(self):
            self.signin()
            s, r = self.api("POST", "/api/hub/projects", {"code_repo": "alice/demo-code"})
            self.assertIn(s, (201, 409), r)
            pid = r.get("id") or self.api("GET", "/api/hub/projects")[1]["projects"][0]["id"]
            self.api("POST", "/api/hub/projects/%s/sync" % pid)
            s, g = self.api("GET", "/api/hub/garden")
            self.assertEqual(s, 200, g)
            row = next(x for x in g["research"] if x["id"] == pid)
            self.assertEqual(set(row["axes"]), set(G.AXES))
            self.assertEqual(row["links"]["github"], "https://github.com/alice/demo-code")
            self.assertTrue((self.data / "garden" / "index.md").is_file())
            s, g = self.api("POST", "/api/hub/garden", {"action": "goal_add", "research": pid, "title": "Draft intro", "start": "2026-12-14"})
            self.assertEqual(s, 200, g)
            self.assertEqual([e["title"] for e in g["calendar"] if e["kind"] == "goal"], ["Draft intro"])
            s, g = self.api("POST", "/api/hub/garden", {"action": "goal_add", "research": "not-mine", "title": "x", "start": "2026-12-14"})
            self.assertEqual(s, 400)
            s, g = self.api("POST", "/api/hub/garden/mark", {"research": pid, "item": "d_who", "state": "yes"})
            self.assertEqual(s, 200, g)
            row = next(x for x in g["research"] if x["id"] == pid)
            self.assertEqual(next(i for i in row["axes"]["design"]["items"] if i["id"] == "d_who")["state"], "done")
            self.assertEqual(self.api("POST", "/api/hub/garden/mark", {"research": pid, "item": "nope", "state": "yes"})[0], 400)

        def test_the_sign_says_your_name(self):
            """S85: the GitHub name until you choose another; an empty name goes back to it."""
            self.signin()
            s, g = self.api("GET", "/api/hub/garden")
            self.assertEqual(s, 200, g)
            first = g["sign"]
            self.assertTrue(first["name"])
            self.assertFalse(first["own"])
            s, g = self.api("POST", "/api/hub/garden", {"action": "sign", "name": "  주형   Lee "})
            self.assertEqual((s, g["sign"]), (200, {"name": "주형 Lee", "own": True}))
            self.assertEqual(self.api("GET", "/api/hub/garden")[1]["sign"]["name"], "주형 Lee")
            self.assertEqual(self.api("POST", "/api/hub/garden", {"action": "sign", "name": "x" * 41})[0], 400)
            s, g = self.api("POST", "/api/hub/garden", {"action": "sign", "name": None})
            self.assertEqual((s, g["sign"]), (200, first))

        def test_target_venue(self):
            """Set a research's target venue from the garden; its dates join the garden's calendar and the pot's row."""
            from unittest import mock
            from lemmata.engine import venues
            self.signin()
            s, r = self.api("POST", "/api/hub/projects", {"code_repo": "alice/demo-code"})
            pid = r.get("id") or self.api("GET", "/api/hub/projects")[1]["projects"][0]["id"]
            found = {"venue": "KDD", "full_name": "Knowledge Discovery and Data Mining", "year": 2099, "link": "https://kdd.example", "when": None, "place": None,
                     "source": "https://github.com/x", "deadlines": [{"kind": "abstract", "label": "Abstract", "date": "2099-02-01", "time": "23:59", "tz": "AoE", "utc": None},
                                                                   {"kind": "paper", "label": "Paper", "date": "2099-02-08", "time": "23:59", "tz": "AoE", "utc": None}]}
            with mock.patch.object(venues, "lookup", return_value=found):
                s, g = self.api("POST", "/api/hub/garden/venue", {"research": pid, "name": "kdd", "year": 2099})
            self.assertEqual(s, 200, g)
            row = next(x for x in g["research"] if x["id"] == pid)
            self.assertEqual(row["venue"]["key"], "KDD 2099")
            self.assertEqual(sorted(e["start"] for e in g["calendar"] if e["research"] == pid and e["kind"] == "deadline"), ["2099-02-01", "2099-02-08"])
            self.api("POST", "/api/hub/garden", {"action": "goal_add", "research": pid, "title": "Draft intro", "start": "2099-01-10"})
            s, p = self.api("GET", "/api/hub/garden/plant?id=" + pid)
            self.assertEqual((s, p["venue"]["key"]), (200, "KDD 2099"))
            self.assertIn("Draft intro", [e["title"] for e in p["events"]])
            self.assertEqual(self.api("POST", "/api/hub/garden/venue", {"research": "not-mine", "name": "kdd", "year": 2099})[0], 404)
            self.assertEqual(self.api("POST", "/api/hub/garden/venue", {"research": pid, "name": "kdd"})[0], 400)
            s, g = self.api("POST", "/api/hub/garden/venue", {"research": pid, "clear": True})
            row = next(x for x in g["research"] if x["id"] == pid)
            self.assertEqual((row["venue"], [e for e in g["calendar"] if e["research"] == pid and e["kind"] == "deadline"]), (None, []))

        def test_submission_flowers_and_fruits(self):
            """Juhyeong's choice: it flowers when submitted (and through rebuttal), bears fruit when accepted."""
            self.signin()
            s, r = self.api("POST", "/api/hub/projects", {"code_repo": "alice/demo-code"})
            pid = r.get("id") or self.api("GET", "/api/hub/projects")[1]["projects"][0]["id"]
            s, g = self.api("GET", "/api/hub/garden")
            row = next(x for x in g["research"] if x["id"] == pid)
            self.assertEqual(row["submission"]["state"], "drafting")
            self.assertNotIn(row["stage"], ("blooming", "fruiting"))
            self.assertTrue(row["aspects"] and all(a["aspect"] in G.ASPECTS for a in row["aspects"]))
            self.assertEqual(row["axes"]["experiments"]["review"], "Soundness")
            s, g = self.api("POST", "/api/hub/garden", {"action": "submission", "research": pid, "state": "rebuttal", "venue": "KDD 2027",
                                                        "date": "2026-11-20", "due": "2026-12-17", "due_label": "Rebuttal due"})
            self.assertEqual(s, 200, g)
            row = next(x for x in g["research"] if x["id"] == pid)
            self.assertEqual((row["stage"], row["submission"]["word"]), ("blooming", "Rebuttal"))
            self.assertIn(("Rebuttal due", "2026-12-17"), [(e["title"], e["start"]) for e in g["calendar"]])
            s, g = self.api("POST", "/api/hub/garden", {"action": "submission", "research": pid, "state": "accepted", "venue": "KDD 2027"})
            row = next(x for x in g["research"] if x["id"] == pid)
            self.assertEqual(row["stage"], "fruiting")
            self.assertNotIn("Rebuttal due", [e["title"] for e in g["calendar"]])
            self.assertIn("Accepted", (self.data / "garden" / "log.md").read_text())
            self.assertEqual(self.api("POST", "/api/hub/garden", {"action": "submission", "research": pid, "state": "won"})[0], 400)
            self.assertEqual(self.api("POST", "/api/hub/garden", {"action": "submission", "research": pid, "state": "submitted", "due": "soon"})[0], 400)
            self.api("POST", "/api/hub/garden", {"action": "submission", "research": pid, "state": "drafting"})

        def test_add_and_delete_a_root_with_research(self):
            self.signin()
            s, r = self.api("POST", "/api/hub/projects", {"code_repo": "alice/demo-code"})
            pid = r.get("id") or self.api("GET", "/api/hub/projects")[1]["projects"][0]["id"]
            s, g = self.api("POST", "/api/hub/garden", {"action": "root_new", "name": "Streams", "projects": [pid]})
            self.assertEqual(s, 200, g)
            top = next(x for x in g["roots"] if x["name"] == "Streams")
            s, g = self.api("POST", "/api/hub/garden", {"action": "root_new", "name": "Drift", "projects": [pid], "parent": top["id"]})
            sub = next(x for x in g["roots"] if x["name"] == "Drift")
            self.assertEqual((sub["parent"], sub["projects"]), (top["id"], [pid]))
            s, g = self.api("POST", "/api/hub/garden", {"action": "root_edit", "id": sub["id"], "projects": []})
            self.assertEqual(next(x for x in g["roots"] if x["id"] == sub["id"])["projects"], [])
            for x in (sub, top):
                s, g = self.api("POST", "/api/hub/garden", {"action": "root_remove", "id": x["id"]})
                self.assertEqual(s, 200, g)
            self.assertFalse([x for x in g["roots"] if x["name"] in ("Streams", "Drift")])

        def test_drag_a_root_to_another_level(self):
            """S72: dropping a root in the Arrange tree sends only its new parent; its own roots move with it, no loops."""
            self.signin()
            ids = {}
            for name, par in (("Anomaly", None), ("Streams", "Anomaly"), ("Drift", "Streams"), ("Metrics", "Anomaly")):
                s, g = self.api("POST", "/api/hub/garden", {"action": "root_new", "name": name, "projects": [], "parent": ids.get(par)})
                ids[name] = next(x for x in g["roots"] if x["name"] == name)["id"]
            par = lambda g, n: next(x for x in g["roots"] if x["id"] == ids[n])["parent"]
            s, g = self.api("POST", "/api/hub/garden", {"action": "root_edit", "id": ids["Streams"], "parent": ids["Metrics"]})
            self.assertEqual((s, par(g, "Streams"), par(g, "Drift")), (200, ids["Metrics"], ids["Streams"]))
            s, g = self.api("POST", "/api/hub/garden", {"action": "root_edit", "id": ids["Streams"], "parent": None})
            self.assertEqual((s, par(g, "Streams")), (200, None))
            self.assertEqual(self.api("POST", "/api/hub/garden", {"action": "root_edit", "id": ids["Streams"], "parent": ids["Drift"]})[0], 400)
            self.assertEqual(self.api("POST", "/api/hub/garden", {"action": "root_edit", "id": ids["Streams"], "parent": ids["Streams"]})[0], 400)
            for n in ("Drift", "Streams", "Metrics", "Anomaly"):
                self.api("POST", "/api/hub/garden", {"action": "root_remove", "id": ids[n]})

        def test_a_calendar_change_does_not_read_the_research_again(self):
            from unittest import mock
            self.signin()
            s, r = self.api("POST", "/api/hub/projects", {"code_repo": "alice/demo-code"})
            pid = r.get("id") or self.api("GET", "/api/hub/projects")[1]["projects"][0]["id"]
            GH._memo.clear(); GH._inflight.clear()
            self.api("GET", "/api/hub/garden")
            with mock.patch.object(GH, "_read_one", side_effect=AssertionError("read again")) as ro:
                s, g = self.api("POST", "/api/hub/garden", {"action": "goal_add", "research": pid, "title": "Fast", "start": "2026-12-16", "end": "2026-12-21"})
                self.assertEqual(s, 200, g)
                self.assertEqual(ro.call_count, 0)
            self.assertIn(("Fast", "2026-12-16", "2026-12-21"), [(e["title"], e["start"], e["end"]) for e in g["calendar"]])
            s, g = self.api("POST", "/api/hub/garden/mark", {"research": pid, "item": "d_who", "state": "yes"})
            self.assertEqual(s, 200, g)     # a mark reads that research again
            self.api("POST", "/api/hub/garden/mark", {"research": pid, "item": "d_who", "state": "clear"})
            gid = next(e["id"] for e in g["calendar"] if e["title"] == "Fast")
            self.assertEqual(self.api("POST", "/api/hub/garden", {"action": "goal_remove", "id": gid})[0], 200)

        def test_busy_research_waits_then_uses_last_copy(self):
            """A research whose lock is held (a sync) does not hold up the page: pending at first, the last copy later."""
            from lemmata.hub import garden as GH
            self.signin()
            s, r = self.api("POST", "/api/hub/projects", {"code_repo": "alice/demo-code"})
            pid = r.get("id") or self.api("GET", "/api/hub/projects")[1]["projects"][0]["id"]
            old = GH.BUDGET
            GH.BUDGET = 0.5
            try:
                mgr = self.hub.mgr
                mgr.app(pid).engine.hub.write_json(GH.CACHE, {})
                lock = mgr.app(pid).lock
                GH._inflight.clear(); GH._memo.clear()      # a read left by an earlier test would answer at once
                lock.acquire()
                try:
                    s, g = self.api("GET", "/api/hub/garden")
                    self.assertEqual(s, 200, g)
                    self.assertEqual([p["id"] for p in g["pending"]], [pid])
                    self.assertNotIn(pid, [x["id"] for x in g["research"]])
                finally:
                    lock.release()
                GH.BUDGET = 30
                s, g = self.api("GET", "/api/hub/garden")
                row = next(x for x in g["research"] if x["id"] == pid)
                self.assertIsNone(row["stale"])
                GH.BUDGET = 0.5
                lock.acquire()
                try:
                    GH._inflight.clear(); GH._memo.clear()
                    s, g = self.api("GET", "/api/hub/garden")
                    self.assertEqual(g["pending"], [])
                    self.assertTrue(next(x for x in g["research"] if x["id"] == pid)["stale"])
                finally:
                    lock.release()
            finally:
                GH.BUDGET = old


class Care(unittest.TestCase):
    def test_adding_waters_editing_prunes(self):
        evs = [{"kind": "commit", "repo": "p", "time": "2026-12-10T10:00:00Z", "subject": "intro", "files": [{"path": "main.tex", "status": "M"}]},
               {"kind": "commit", "repo": "c", "time": "2026-12-09T10:00:00Z", "subject": "new exp", "files": [{"path": "exp2.py", "status": "A"}]},
               {"kind": "run", "repo": "c", "time": "2026-12-11T09:00:00Z", "subject": "run 3", "files": []},
               {"kind": "worktree", "repo": "c", "time": "2026-12-11T10:00:00Z", "files": []}]
        out = G.care(evs, {"p": "paper", "c": "code"})
        self.assertEqual([(c["act"], c["what"]) for c in out], [("water", "Ran an experiment"), ("prune", "Edited the paper"), ("water", "Added code or results")])


class DueSoon(unittest.TestCase):
    def test_star_rule(self):
        ev = [{"research": "a", "title": "Rebuttal", "start": "2026-12-17", "end": "2026-12-17", "kind": "deadline", "editable": False},
              {"research": "a", "title": "Exp A", "start": "2026-12-01", "end": "2026-12-09", "kind": "goal", "editable": True},
              {"research": "a", "title": "Done one", "start": "2026-12-12", "end": "2026-12-12", "kind": "goal", "editable": True, "done": True},
              {"research": "a", "title": "Far", "start": "2026-12-12", "end": "2026-12-30", "kind": "goal", "editable": True},
              {"research": "b", "title": "Other", "start": "2026-12-12", "end": "2026-12-12", "kind": "goal", "editable": True}]
        al = GH.due_soon(ev, "a", "2026-12-11")
        self.assertEqual([(x["title"], x["days"], x["overdue"]) for x in al["items"]], [("Exp A", -2, True), ("Rebuttal", 6, False)])
        self.assertTrue(al["urgent"])
        self.assertIsNone(GH.due_soon(ev[3:4], "a", "2026-12-11"))


class Lifecycle(unittest.TestCase):
    def test_stages(self):
        from lemmata.hub.garden import lifecycle
        base = lambda st: {"stage": st}
        self.assertEqual(lifecycle(base("blooming"), None)["stage"], "budding")
        self.assertTrue(lifecycle(base("blooming"), None)["ready"])
        self.assertEqual(lifecycle(base("leafing"), {"state": "submitted"})["stage"], "blooming")
        self.assertEqual(lifecycle(base("sprout"), {"state": "accepted"})["stage"], "fruiting")
        self.assertEqual(lifecycle(base("leafing"), {"state": "rejected"})["stage"], "leafing")
        self.assertEqual(lifecycle(base("leafing"), {"state": "nonsense"})["submission"]["state"], "drafting")

    def test_phases_in_the_founders_words(self):
        def row(done=(), part=(), sub=None):
            items = [{"id": k, "state": "done" if k in done else "part" if k in part else "open"}
                     for k in ("d_what", "d_today", "d_new", "d_who", "d_core", "w_abstract", "w_intro", "w_method", "w_results",
                               "x_train", "x_eval", "x_readme", "x_linked")]
            return GH.lifecycle({"stage": "leafing", "axes": {"all": {"items": items}}}, sub)
        self.assertEqual(GH.phase(row())["phase"], "ideation")
        self.assertEqual(GH.phase(row(done=("d_what", "d_today", "d_new")))["phase"], "developing")
        self.assertEqual(GH.phase(row(done=("d_core",)))["phase"], "developing")
        self.assertEqual(GH.phase(row(done=("d_core", "x_train", "x_eval"), part=("w_intro", "w_method")))["phase"], "drafting")
        self.assertEqual(GH.phase(row(sub={"state": "rebuttal"}))["phase"], "review")
        self.assertEqual(GH.phase(row(sub={"state": "rejected"}))["phase"], "revision")
        r = GH.phase(row(), "drafting")                    # the researcher's choice wins, and says what Lemmata read
        self.assertEqual((r["phase"], r["phase_auto"], r["phase_word"]), ("drafting", "ideation", "Drafting"))
        self.assertIn("Set by you", r["phase_why"])
        self.assertEqual(GH.phase(row(), "nonsense")["phase"], "ideation")
        # the very beginning is a seed on the dirt, not a plant, whatever the checklist score (founder, 2026-12-15)
        r = GH.phase(dict(row(), stage="sprout", ready=True))
        self.assertEqual((r["phase"], r["stage"], r["ready"]), ("ideation", "seed", False))
        self.assertEqual(GH.phase(dict(row(done=("d_core",)), stage="sprout"))["stage"], "sprout")
        self.assertEqual(GH.phase(dict(row(done=("d_core",)), stage="leafing"), "ideation")["stage"], "seed")      # set by the researcher

    def test_phase_action(self):
        class D:
            pass
        with tempfile.TemporaryDirectory() as t:
            data = D(); data.root = Path(t)
            GH.act(data, "me", "me", {"action": "phase", "research": "td", "phase": "review"}, {"td"})
            self.assertEqual(GH.load(Path(t) / "garden")["projects"]["td"]["phase"], "review")
            GH.act(data, "me", "me", {"action": "phase", "research": "td", "phase": None}, {"td"})
            self.assertNotIn("phase", GH.load(Path(t) / "garden")["projects"]["td"])
            with self.assertRaises(GH.GardenError):
                GH.act(data, "me", "me", {"action": "phase", "research": "td", "phase": "sprout"}, {"td"})


if __name__ == "__main__":
    unittest.main()
