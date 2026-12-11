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
        side = self.app[self.app.index("const SIDE = ["):self.app.index("const SPOTS = {")]
        spots = self.app[self.app.index("const SPOTS = {"):self.app.index("const PART_ICON")]
        keys = set(re.findall(r"\['([a-z]+)', '[^']+'\]", side)) - {"search"}
        self.assertGreater(len(keys), 10)
        for k in keys:
            self.assertRegex(spots, r"\b%s: \['(plant|roots|stem|branch|leaves|crown|pot)'" % k, k)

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
