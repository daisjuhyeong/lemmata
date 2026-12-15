"""S47: the greenhouse shell around the project pages (sidebar by plant part, the pot, the project cards).

    PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p "test_s47_shell.py"
"""
import re
import unittest
from pathlib import Path

from lemmata.hub import plant

WEB = Path(__file__).resolve().parent.parent / "src" / "lemmata" / "web"


class ShellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")

    def test_every_sidebar_page_has_a_spot_on_the_plant(self):
        side = self.app[self.app.index("const SIDE = ["):self.app.index("const MERGED_INTO")]
        spots = self.app[self.app.index("const SPOTS = {"):self.app.index("const PART_ICON")]
        keys = set(re.findall(r"\['([a-z]+)', '[^']+'\]", side)) - {"search"}
        self.assertGreater(len(keys), 10)
        for k in keys:
            self.assertRegex(spots, r"\b%s: \['(plant|roots|stem|branch|leaves|crown|pot)'" % k, k)

    def test_seven_pages_in_the_sidebar_and_nothing_lost(self):
        main = self.app[self.app.index("const SIDE = ["):self.app.index("const SIDE_MORE")]
        more = self.app[self.app.index("const SIDE_MORE"):self.app.index("const MERGED_INTO")]
        self.assertEqual(len(re.findall(r"\['[a-z]+', '[^']+'\]", main)), 9)      # seven (S47-02) + Reviews (S49) + Roots > Related works (S55, the Baselines page renamed); the wiki (S60) is the ground: no page of its own, pages open in a side panel
        self.assertIn("['baselines', 'Related works']", main)
        self.assertNotIn("'wiki'", more)
        for k in ("graph", "numbers", "checks", "notation", "changes", "timeline", "tasks", "ask"):
            self.assertIn("'%s'" % k, more)      # merged pages stay reachable until their content has moved

    def test_pages_load_the_shell_and_the_vs_code_tab_does_not_get_it(self):
        self.assertIn('href="shell.css"', (WEB / "index.html").read_text(encoding="utf-8"))
        self.assertIn('href="hubshell.css"', (WEB / "hub" / "index.html").read_text(encoding="utf-8"))
        self.assertIn("if (!window.LEMMATA_EMBED) app.classList.add('gh')", self.app)
        css = (WEB / "shell.css").read_text(encoding="utf-8")
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        for rule in re.findall(r"(?:^|[{};])\s*([^{};@]+)\{", css):
            for sel in rule.split(","):
                sel = sel.strip()
                if not sel.startswith(("#app", ".", "from", "to", "50%", "#pot")):
                    self.fail("selector outside the shell: " + sel)

    def test_the_pot_draws_the_gardens_plant(self):
        js = (WEB / "hub" / "pot3d.js").read_text(encoding="utf-8")
        self.assertIn("import { growPlant } from './garden3d.js'", js)
        self.assertIn("export function growPlant(", (WEB / "hub" / "garden3d.js").read_text(encoding="utf-8"))
        self.assertIn("prefers-reduced-motion", js)


class PlantRouteUnit(unittest.TestCase):
    def test_unknown_project_is_none(self):
        class Mgr:
            def ids(self, user=None):
                return ["a"]
        self.assertIsNone(plant.one(Mgr(), "u", "u", None, "b"))


if __name__ == "__main__":
    unittest.main()


class DueStar(unittest.TestCase):
    def test_pot_uses_the_gardens_due_soon(self):
        src = (Path(plant.__file__)).read_text(encoding="utf-8")
        self.assertIn("gardenhub.due_soon(", src)
        self.assertFalse(hasattr(plant, "due_soon"))        # one rule for the garden and the pot
        js = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("const A = P.alert;", js)
        from lemmata.hub import garden as gardenhub
        row = {"id": "p", "name": "p", "color": "#000", "deadlines": [{"date": "2026-12-30", "title": "Far"}, {"date": "2026-12-15", "title": "Rebuttal"}]}
        a = gardenhub.due_soon(gardenhub.calendar([row], {"goals": []}), "p", "2026-12-11")
        self.assertEqual((a["first"]["title"], a["first"]["days"], a["urgent"]), ("Rebuttal", 4, False))


class GrowthRecord(unittest.TestCase):
    def test_strip_has_the_four_lanes_and_drives_the_pot(self):
        js = (WEB / "record.js").read_text(encoding="utf-8")
        self.assertIn("[['paper', 'Paper'], ['code', 'Code'], ['runs', 'Runs'], ['talk', 'Feedback and decisions']]", js)
        self.assertIn("POT.ctl.highlight(", js)
        self.assertIn("POT.ctl.atDate(", js)
        pot = (WEB / "hub" / "pot3d.js").read_text(encoding="utf-8")
        self.assertIn("focus, resize, highlight, atDate,", pot)
        self.assertNotIn("MeshBasicMaterial", pot)      # the vendored three.js subset does not export it
        self.assertIn('<script src="record.js"></script>', (WEB / "index.html").read_text(encoding="utf-8"))
