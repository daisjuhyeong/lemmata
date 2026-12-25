"""S76 tests: the survey atlas, one taxonomy from the paper table (.csv), the Markdown wiki and the model list.
Run: PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p 'test_atlas*.py'

Every detector here is made up (AlphaDet, BetaNet ...), not a real model."""
import shutil
import sys
import tempfile
import unittest
import os
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "src"))
sys.path.insert(0, str(APP / "tests"))

from test_wiki import make  # noqa: E402
from lemmata.engine import atlas  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from lemmata.engine.errors import BadRequest  # noqa: E402

CSV = """\ufeffModel,Paper Name,Year,Base Model,Drift detection,Score,Delete
AlphaDet,Alpha paper,2021,Generative,Error-based,Reconstruction error,No
BetaNet,"Beta, a paper",2022,Generative,Distribution-based,Reconstruction error,No
GammaFlow,Gamma paper,2023,Approximative,No detection,Distance,No
DeltaTree,Delta paper,2020,Shallow,No detection,Distance,No
ADJUSTS,New paper,2025,Generative,Distribution-based,Reconstruction error,No
ZetaTree,Zeta paper,2025,Shallow,No detection,Distance,No
EtaNet,Eta paper,2025,,,,No
OldNet,Old paper,2019,Generative,Error-based,Distance,Yes
"""
WIKI = """# Toy survey

## Concepts

### Distribution-based detection

- **Members (1).** BetaNet.
- Only BetaNet tests on the latent space.
- The threshold adjusts itself over time.

### Error-based detection

- **Members (1).** AlphaDet.
- Only AlphaDet tests the residual.

### Update

- BetaNet is the only model with a structural update.

## Models

### AlphaDet

- **Position.** Generative · Error-based · Reconstruction

The first detector.

### BetaNet

- **Position.** Generative · Distribution-based · Reconstruction

### GammaFlow

- **Position.** Approximative · No detection · Reconstruction

## Comparison

| Model | Base Model | Drift detection | Score |
|---|---|---|---|
| AlphaDet | Generative | Error-based | Reconstruction |
| BetaNet | Generative | Distribution-based | Reconstruction |
| GammaFlow | Approximative | None | Distance |
| DeltaTree | Shallow | None | Distance |

## Open questions

- **AlphaDet venue.** The venue is missing, see L120 to 122.
"""
PAGE = "# New pages\n\n### ADJUSTS\n\n- **Position.** Generative · Distribution-based · Reconstruction\n"


def names(rows):
    return [r["model"] for r in rows]


class AtlasTest(unittest.TestCase):
    def setUp(self):
        self.d = atlas.build({"wiki.md": WIKI, "table.csv": CSV})
        self.m = {m["name"]: m for m in self.d["models"]}

    def test_axes_and_models_from_both_sources(self):
        d = self.d
        self.assertEqual((d["state"], [a["name"] for a in d["axes"]]), ("ok", ["Base Model", "Drift detection", "Score"]))
        self.assertEqual([(s["name"], s["models"], s["pages"], s["reference"]) for s in sorted(d["sources"], key=lambda s: s["name"])], [("table.csv", 7, 0, True), ("wiki.md", 4, 3, False)])
        a = self.m["AlphaDet"]
        self.assertEqual((a["paper"], a["year"], a["in"]), ("Alpha paper", 2021, ["table.csv", "wiki.md"]))
        self.assertIn("The first detector.", a["pages"][0]["body"])
        self.assertTrue(self.m["OldNet"]["excluded"])                                 # the table's Delete column
        self.assertEqual({v["name"]: v["n"] for v in d["axes"][0]["values"]}, {"Generative": 3, "Shallow": 2, "Approximative": 1})

    def test_what_the_notes_lack(self):
        self.assertEqual([(r["model"], r["need"]) for r in self.d["unwritten"]], [("ADJUSTS", "page"), ("ZetaTree", "row")])
        self.assertEqual([(r["model"], r["all"]) for r in self.d["unplaced"]], [("EtaNet", True)])

    def test_two_spellings_are_one_value_and_a_real_difference_is_shown_with_its_line(self):
        self.assertEqual({n["axis"] for n in self.d["naming"]}, {"Score", "Drift detection"})
        self.assertEqual([(r["model"], r["axis"]) for r in self.d["differs"]], [("GammaFlow", "Score")])
        says = self.d["differs"][0]["says"]
        line = next(i for i, x in enumerate(WIKI.split("\n"), 1) if "Approximative · No" in x)
        self.assertIn(("wiki.md", line), [(s["source"], s["line"]) for s in says])

    def test_sentences_and_counts_a_new_model_may_change(self):
        r = {x["text"]: x for x in self.d["recheck"]}
        self.assertEqual([(c["was"], c["now"]) for c in r["Members (1). BetaNet."]["counts"]], [(1, 2)])
        self.assertEqual(r["Only BetaNet tests on the latent space."]["new"], ["ADJUSTS"])
        self.assertEqual(r["BetaNet is the only model with a structural update."]["new"], ["ADJUSTS"])
        self.assertEqual(len(r), 3)                                                   # nothing joined the error-based ones
        self.assertEqual(self.m["ADJUSTS"]["mentions"], [])                           # "adjusts" the verb is not the model

    def test_a_page_in_another_file_does_not_hide_the_old_wikis_sentences(self):
        d = atlas.build({"wiki.md": WIKI, "table.csv": CSV, "new.md": PAGE})
        self.assertEqual(names(d["unwritten"]), ["ZetaTree"])
        self.assertEqual([r["text"] for r in d["recheck"]], [r["text"] for r in self.d["recheck"]])

    def test_the_researchers_own_flags(self):
        f = self.d["flags"][0]
        self.assertEqual((f["title"], f["models"], f["places"]), ("AlphaDet venue", ["AlphaDet"], ["L120 to 122"]))

    def test_nothing_to_line_up(self):
        for notes in ({}, {"a.md": "# Notes\n\nNo table here."}, {"a.csv": "x,y\n1,2\n"}, {"a.csv": ""}):
            d = atlas.build(notes)
            self.assertEqual((d["state"], d["models"], atlas.counts(d)["open"]), ("none", [], 0))


class EngineAtlasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        make(os.path.join(self.tmp, "proj"), os.path.join(self.tmp, "nas"))
        self.e = Engine(os.path.join(self.tmp, "proj"))
        self.e.scan()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_dropped_files_then_marks_that_last(self):
        self.assertEqual(self.e.survey_atlas()["state"], "none")
        self.e.wiki_notes_act("add", "Toy wiki.md", WIKI)
        self.e.wiki_notes_act("add", "Table.csv", CSV)
        d = self.e.survey_atlas()
        self.assertEqual((d["state"], d["counts"]["unwritten"]), ("ok", 2))
        key = d["differs"][0]["key"]
        d = self.e.survey_atlas_act("mark", key, "leave")
        self.assertEqual((d["differs"][0]["mark"], d["counts"]["differs"]), ("leave", 0))
        self.assertEqual(self.e.survey_atlas()["counts"]["differs"], 0)
        self.assertEqual(self.e.survey_atlas_act("mark", key, "open")["counts"]["differs"], 1)
        with self.assertRaises(BadRequest):
            self.e.survey_atlas_act("rewrite")


if __name__ == "__main__":
    unittest.main()
