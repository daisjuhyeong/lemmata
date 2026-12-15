"""S62: a research's name opens its project page in one click, everywhere in Lemmata.

    PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p "test_s62_name_links.py"
"""
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "src" / "lemmata" / "web"


class NameLinksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.garden = (WEB / "hub" / "garden.js").read_text(encoding="utf-8")
        cls.table = (WEB / "hub" / "garden-table.js").read_text(encoding="utf-8")
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")

    def test_garden_chips_are_links_to_the_project_home(self):
        chips = self.garden[self.garden.index("function chips()"):self.garden.index("function focusOn(")]
        self.assertIn("projLink(r, 'g-chip'", chips)
        self.assertNotIn("onclick: () => focusOn", chips)
        self.assertIn("+ '#go=digest'", self.garden[self.garden.index("const projHref"):self.garden.index("function projLink")])

    def test_panel_title_ongoing_and_calendar_names_link_too(self):
        self.assertIn("projLink(r, 'd-title'", self.garden)
        self.assertIn("projLink(R(o.research), 'rs'", self.garden)
        self.assertIn("projLink(r, 'qv-proj'", self.garden)

    def test_table_name_is_a_link_and_the_row_still_opens_details(self):
        name = self.table[self.table.index("case 'name': {"):self.table.index("case 'kind':")]
        self.assertIn("h('a', { href:", name)
        self.assertIn("#go=digest", name)
        self.assertIn("if (ev.target.closest('select, a, button, input')) return; pick();", self.table)

    def test_project_name_in_the_breadcrumb_and_pot_goes_home(self):
        self.assertIn("h('a', { class: 'cr-p', href: '#go=digest'", self.app)
        self.assertIn("h('a', { class: 'pot-name', href: '#go=digest'", self.app)
        self.assertIn("'digest'", self.app[self.app.index("const GO_PAGES"):self.app.index("function goFromLink")])


if __name__ == "__main__":
    unittest.main()
