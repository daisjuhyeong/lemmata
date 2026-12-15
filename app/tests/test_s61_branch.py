"""S61: the code branch can be switched from a project's Settings page, not only from the hypothesis-first Thesis view."""
import pathlib
import unittest

WEB = pathlib.Path(__file__).resolve().parents[1] / "src" / "lemmata" / "web"


class BranchPickerTest(unittest.TestCase):
    def setUp(self):
        self.js = (WEB / "research.js").read_text(encoding="utf-8")

    def test_settings_has_a_branch_row(self):
        settings = self.js[self.js.index("function pageSettings() {"):]
        self.assertIn("row('Code branch'", settings[:6000])
        self.assertIn("function stBranch()", self.js)

    def test_one_switch_for_both_places(self):
        self.assertIn("async function hfSwitchBranch(name)", self.js)
        self.assertIn("const sw = name => () => hfSwitchBranch(name);", self.js)
        self.assertEqual(self.js.count("/branch', { method: 'POST'"), 1)


if __name__ == "__main__":
    unittest.main()
