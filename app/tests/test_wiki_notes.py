"""S72 tests: Markdown notes the researcher adds in Lemmata become sources of the research wiki.
Run: PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p 'test_wiki_notes*.py'

Same made-up project as test_wiki.py (ToyDet / MockNet, not real models). Claude is never called: pages are proposed by
the test, as the researcher's Claude would through MCP after reading the notes."""
import json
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
from lemmata.engine import wiki  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from lemmata.engine.errors import BadRequest, NotFound  # noqa: E402

NOTE = """# Meeting 2026-12-20

- We keep the window at 64 because 32 missed long anomalies.
- Open: MockNet may need its own tuned learning rate.
"""


class NotesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.R, self.nas = os.path.join(self.tmp, "proj"), os.path.join(self.tmp, "nas")
        make(self.R, self.nas)
        self.e = Engine(self.R)
        self.e.scan()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def add(self, name="Meeting 2026-12-20.md", text=NOTE):
        return self.e.wiki_notes_act("add", name, text)

    def test_note_becomes_a_source_and_waits_to_be_read(self):
        v = self.add()
        self.assertEqual(v["result"]["file"], "meeting-2026-12-20.md")
        self.assertTrue(Path(self.R, ".lemmata", "notes", "meeting-2026-12-20.md").is_file())
        src = self.e._wiki_sources()[0]
        self.assertIn("loc:notes/meeting-2026-12-20.md", src)
        n = v["notes"][0]
        self.assertEqual((n["title"], n["state"], n["name"]), ("Meeting 2026-12-20", "new", "Meeting 2026-12-20.md"))
        self.assertEqual(v["counts"]["notes_unread"], 1)
        self.assertNotIn("notes", [l["id"] for l in v["locations"]])                  # shown as "Your notes", not as a folder
        b = self.e.wiki_brief(1)
        self.assertIn("meeting-2026-12-20.md", b["work"])
        self.assertEqual(b["notes"][0]["id"], "loc:notes/meeting-2026-12-20.md")
        self.assertIn(str(Path(self.R, ".lemmata", "notes")), self.e.wiki_dirs())      # Claude Code may read the folder

    def test_folded_into_pages_then_replaced_then_removed(self):
        self.add()
        page = {"type": "decision", "name": "window-64", "title": "Window 64",
                "body": "The window stays at 64 because \"32 missed long anomalies\" [src:loc:notes/meeting-2026-12-20.md].", "sources": []}
        r = self.e.propose_wiki([page], "agent")["result"]
        self.assertEqual([x["path"] for x in r["waiting"]], ["decisions/window-64.md"])  # decisions still wait for the researcher
        n = self.e.wiki()["notes"][0]
        self.assertEqual((n["state"], n["pages"][0]["waiting"]), ("waiting", True))
        self.assertNotIn("meeting-2026-12-20.md", self.e.wiki_brief(1)["work"])        # read; not asked again
        self.e.wiki_act("confirm", "decisions/window-64.md", by="you")
        v = self.e.wiki()
        n = v["notes"][0]
        self.assertEqual(n["state"], "read")
        self.assertEqual(n["pages"][0]["path"], "decisions/window-64.md")
        self.assertEqual(v["counts"]["notes_unread"], 0)
        v = self.add(text=NOTE + "- Decided: report F1 and PR-AUC.\n")                 # same name replaces it
        self.assertEqual(len(v["notes"]), 1)
        self.assertEqual(v["notes"][0]["state"], "changed")
        row = next(p for p in v["pages"] if p["path"] == "decisions/window-64.md")
        self.assertEqual(row["state"], "stale")
        self.assertIn("meeting-2026-12-20.md", self.e.wiki_brief(1)["work"])
        v = self.e.wiki_notes_act("remove", "meeting-2026-12-20.md")
        self.assertEqual(v["notes"], [])
        row = next(p for p in v["pages"] if p["path"] == "decisions/window-64.md")
        self.assertEqual(row["missing"], ["loc:notes/meeting-2026-12-20.md"])

    def test_quotes_are_checked_against_the_note(self):
        self.add()
        page = {"type": "note", "name": "meeting", "title": "Meeting", "body": "The team said \"we will drop MockNet entirely next week\" [src:loc:notes/meeting-2026-12-20.md].", "sources": []}
        r = self.e.propose_wiki([page], "agent")["result"]
        self.assertTrue(r["waiting"] and "quote not found" in r["waiting"][0]["why"])

    def test_names_and_limits(self):
        self.assertEqual(wiki.note_file("../../etc/Passwd"), "passwd.md")
        self.assertEqual(wiki.note_file("C:\\notes\\Idea #2.markdown"), "idea-2.markdown")
        self.assertEqual(wiki.note_file("plain.txt"), "plain.txt")
        self.assertEqual(wiki.note_file("draft.docx"), "draft.md")
        with self.assertRaises(BadRequest):
            self.add(text="   ")
        with self.assertRaises(BadRequest):
            self.add(text="x" * (wiki.MAX_NOTE_BYTES + 1))
        with self.assertRaises(BadRequest):
            self.add(text="a\x00b")
        with self.assertRaises(NotFound):
            self.e.wiki_notes_act("remove", "nothing.md")
        with self.assertRaises(BadRequest):
            self.e.wiki_notes_act("rename", "x.md")
        with self.assertRaises(BadRequest):
            self.e.set_wiki_location({"id": "notes", "path": self.nas})                # the id is kept for these notes


if __name__ == "__main__":
    unittest.main()
