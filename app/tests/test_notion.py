"""S54: a Notion page followed read-only. Units: page links, property values, row and text differences, the copy's history.
Hub (fake GitHub and fake Notion on loopback): the secret is stored 0600 and never echoed, following a page reads it at once,
a sync commits only when Notion changed, the change reaches the Trail, /api/notion (with the places the paper names a row)
and the survey's list check, errors are reported without breaking the sync, and nothing is ever written to Notion."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_notion import TOKEN, FakeNotion, block  # noqa: E402
from lemmata.engine import notion as N  # noqa: E402
from lemmata.hub.notion import NotionError, parse_page, prop_text  # noqa: E402
from test_overleaf import Base  # noqa: E402
from test_hub import make_zip  # noqa: E402

PAGE = "a02df2d4-4d1a-4a34-b7a7-22897a5296cc"
SUB = "11111111-2222-3333-4444-555555555555"
DB = "66666666-7777-8888-9999-000000000000"
DS = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
DB2 = "12345678-1234-1234-1234-123456789abc"
DS2 = "87654321-4321-4321-4321-cba987654321"
R1, R2, R3 = ("%08d-0000-0000-0000-000000000000" % i for i in (1, 2, 3))
SCHEMA = {"Model": "title", "Category": "select", "Venue": "rich_text", "Year": "number", "Edited": "last_edited_time"}
TEX = r"""\documentclass{article}
\begin{document}
\section{Methods}
ALPHADET is a sample detector used only in this test.
BETADET is another sample detector.
\end{document}
"""


def rows(cat_alpha="Type A", beta_venue="VLDB", extra=False):
    out = [(R1, {"Model": "ALPHADET", "Category": cat_alpha, "Venue": "KDD", "Year": 2022}),
           (R2, {"Model": "BETADET", "Category": "Type B", "Venue": beta_venue, "Year": 2024})]
    if extra:
        out.append((R3, {"Model": "NEWM", "Category": "Type A", "Venue": "ICML", "Year": 2025}))
    return out


def blocks(note="Compress to 30 pages."):
    return [block("b1", "heading_2", "Taxonomy"),
            block("b2", "paragraph", "2x2 taxonomy: pattern learning model x concept drift detection."),
            block("b3", "to_do", note, checked=False),
            block("b4", "toggle", "Details", children=[block("b5", "bulleted_list_item", "signal q_tau is the interface")]),
            block(SUB, "child_page", None, title="Reading notes"),
            block(DB, "child_database", None, title="Models"),
            block(DB2, "child_database", None, title="Tasks")]


class Units(unittest.TestCase):
    def test_parse_page(self):
        for v in ("https://app.notion.com/p/Online-Deep-Anomaly-Detection-a02df2d44d1a4a34b7a722897a5296cc?source=copy_link",
                  "https://www.notion.so/team/Online-Deep-Anomaly-Detection-a02df2d44d1a4a34b7a722897a5296cc", "notion.so/a02df2d44d1a4a34b7a722897a5296cc",
                  "a02df2d44d1a4a34b7a722897a5296cc", PAGE, PAGE.upper(), "https://x.notion.site/Page-a02df2d44d1a4a34b7a722897a5296cc",
                  "https://www.notion.so/db-ffffffffffffffffffffffffffffffff?p=a02df2d44d1a4a34b7a722897a5296cc"):
            self.assertEqual(parse_page(v), PAGE, v)
        for v in (None, "", "abc", "https://evil.example/a02df2d44d1a4a34b7a722897a5296cc", "http://www.notion.so/a02df2d44d1a4a34b7a722897a5296cc",
                  "https://u:p@www.notion.so/a02df2d44d1a4a34b7a722897a5296cc", "https://www.notion.so.evil.example/a02df2d44d1a4a34b7a722897a5296cc",
                  "https://www.notion.so/no-id-here", "a02df2d44d1a4a34b7a722897a5296c"):
            with self.assertRaises(NotionError, msg=repr(v)):
                parse_page(v)

    def test_prop_text(self):
        self.assertEqual(prop_text({"type": "number", "number": 3.0}), "3")
        self.assertEqual(prop_text({"type": "multi_select", "multi_select": [{"name": "AE"}, {"name": "VAE"}]}), "AE, VAE")
        self.assertEqual(prop_text({"type": "checkbox", "checkbox": True}), "yes")
        self.assertEqual(prop_text({"type": "date", "date": {"start": "2026-12-01", "end": "2026-12-03"}}), "2026-12-01 → 2026-12-03")
        self.assertEqual(prop_text({"type": "formula", "formula": {"type": "string", "string": "online"}}), "online")
        self.assertEqual(prop_text({"type": "status", "status": {"name": "Reading"}}), "Reading")
        self.assertEqual(prop_text({"type": "relation", "relation": [{"id": "x"}, {"id": "y"}]}), "2 linked")
        self.assertEqual(prop_text({"type": "rich_text", "rich_text": [{"plain_text": "a\n  b"}]}), "a b")

    def test_rows_and_text_diff(self):
        a = {"title": "Models", "columns": ["Category"], "rows": {"1": {"title": "ALPHADET", "cells": {"Category": "Type A"}}, "2": {"title": "OLD", "cells": {}}}}
        b = {"title": "Models", "columns": ["Category", "Year"], "rows": {"1": {"title": "ALPHADET", "cells": {"Category": "Type B", "Year": "2022"}}, "3": {"title": "NEW", "cells": {}}}}
        d = N.rows_diff(a, b)
        self.assertEqual([r["title"] for r in d["added"]], ["NEW"])
        self.assertEqual([r["title"] for r in d["removed"]], ["OLD"])
        self.assertEqual(d["changed"][0]["fields"], [{"col": "Category", "old": "Type A", "new": "Type B"}])      # Year: a new column, said once
        self.assertEqual(d["columns_added"], ["Year"])
        self.assertEqual(N.summary_line([d], []), "Models: 1 added, 1 removed, 1 edited (Category), new column Year")
        self.assertEqual(N.text_diff("# P\n\nline one\nline two\n", "# P\nline one\nline 2\nline three\n"),
                         [{"old": "line two", "new": "line 2"}, {"old": None, "new": "line three"}])

    def test_list_files_only_model_tables(self):
        with tempfile.TemporaryDirectory() as d:
            t = Path(d) / "tables"
            t.mkdir()
            (t / "models-1.md").write_text("# Models\n\n| Model | Category |\n|---|---|\n| ALPHADET | Type A |\n")
            (t / "tasks-2.md").write_text("# Tasks\n\n| Name | Status |\n|---|---|\n| Write | Done |\n")
            self.assertEqual(list(N.list_files(Path(d), lambda p: p.read_text())), ["tables/models-1.md"])


class HubNotion(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.nt = FakeNotion()
        cls.hub.cfg.update(notion_api=cls.nt.url, notion_min_interval=0)

    @classmethod
    def tearDownClass(cls):
        cls.nt.close()
        super().tearDownClass()

    def setUp(self):
        self.drop_all()
        nt = self.nt
        nt.fail = None
        nt.pages.clear(), nt.children.clear(), nt.databases.clear(), nt.sources.clear(), nt.shared.clear()
        nt.add_page(PAGE, "Online Deep Anomaly Detection", blocks())
        nt.add_page(SUB, "Reading notes", [block("s1", "paragraph", "ALPHADET read on Monday.")], share=False)      # shared through its parent
        nt.add_table(DB, "Models", DS, SCHEMA, rows())
        nt.set_blocks(R1, [block("m1", "heading_3", "Pattern learning"), block("m2", "paragraph", "Sample summary: scores each point by reconstruction error.")])
        nt.set_blocks(R2, [block("m3", "paragraph", "Drift: compares feature distributions between windows.")])      # sample text, not a real model
        nt.add_table(DB2, "Tasks", DS2, {"Name": "title", "Status": "select"}, [("%08d-1111-1111-1111-111111111111" % 1, {"Name": "Write", "Status": "Doing"})])
        del nt.requests[:]
        self.api("DELETE", "/api/hub/notion/token")
        self.api("PUT", "/api/hub/notion/enabled", {"enabled": True})

    def project(self):
        pid = self.new_project()["id"]
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as f:
            f.write(make_zip({"main.tex": TEX}))
        try:
            self.hub.mgr.upload(pid, Path(f.name))
        finally:
            os.unlink(f.name)
        return pid

    def follow(self, pid, page=PAGE):
        return self.api("POST", "/api/hub/projects/%s/notion" % pid, {"page": page})

    def mirror_log(self, pid):
        return subprocess.run(["git", "log", "--format=%s"], cwd=str(self.data / "projects" / pid / "notion"), capture_output=True, text=True).stdout.splitlines()

    def test_token_store(self):
        path = self.data / "hub" / "notion.json"
        self.assertFalse(self.api("GET", "/api/hub/status")[1]["notion_configured"])
        old = os.umask(0)
        try:
            self.assertEqual(self.api("PUT", "/api/hub/notion/token", {"token": TOKEN}), (200, {"configured": True}))
        finally:
            os.umask(old)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        st = self.api("GET", "/api/hub/status")[1]
        self.assertTrue(st["notion_configured"])
        self.assertNotIn(TOKEN, json.dumps(st))
        for bad in (None, "", "a b", "x" * 400, 5):
            self.assertEqual(self.api("PUT", "/api/hub/notion/token", {"token": bad})[0], 400, bad)
        self.assertEqual(self.raw("PUT", "/api/hub/notion/token", b'{"token":"abc"}', {"Content-Type": "application/json"})[0], 401)
        self.assertEqual(self.api("DELETE", "/api/hub/notion/token"), (200, {"configured": False}))
        self.assertFalse(path.exists())

    def test_follow_sync_and_what_changed(self):
        pid = self.project()
        s, r = self.follow(pid)
        self.assertEqual((s, r["error"]["code"]), (409, "notion_token_missing"))
        self.api("PUT", "/api/hub/notion/token", {"token": TOKEN})
        s, r = self.follow(pid, "https://example.com/x")
        self.assertEqual(s, 400)
        s, r = self.follow(pid, "https://app.notion.com/p/Online-Deep-Anomaly-Detection-a02df2d44d1a4a34b7a722897a5296cc?source=copy_link")
        self.assertEqual(s, 200, r)
        self.assertEqual(r["notion"]["title"], "Online Deep Anomaly Detection")
        mirror = self.data / "projects" / pid / "notion"
        page = (mirror / "page.md").read_text()
        self.assertIn("## Taxonomy", page)
        self.assertIn("- [ ] Compress to 30 pages.", page)
        self.assertIn("  - signal q_tau is the interface", page)      # nested under the toggle
        self.assertIn("[table] Models", page)
        sub = list((mirror / "pages").iterdir())
        self.assertEqual(len(sub), 1)
        self.assertIn("ALPHADET read on Monday.", sub[0].read_text())
        tables = sorted(p.name for p in (mirror / "tables").iterdir())
        self.assertEqual(len(tables), 2)
        models = (mirror / "tables" / next(t for t in tables if t.startswith("models"))).read_text()
        self.assertIn("| Model | Category | Venue | Year |", models)          # last_edited_time is left out
        self.assertIn("| ALPHADET | Type A | KDD | 2022 |", models)
        self.hub.mgr._notion_thread.join(60)      # the page behind each row is copied just after
        self.assertEqual(self.mirror_log(pid), ["Copied the page behind each row of models, tasks", "Started following Online Deep Anomaly Detection in Notion"])
        self.assertFalse(self.api("GET", "/api/hub/projects/" + pid)[1]["notion"]["copying"])
        # each model's own page is copied in full
        mp = sorted(p for p in (mirror / "rows").rglob("*.md") if p.parent.name.startswith("models"))
        self.assertEqual([p.name[:5] for p in mp], ["alpha", "betad"])
        self.assertIn("Sample summary: scores each point by reconstruction error.", mp[0].read_text())
        self.assertIn("#### Pattern learning", mp[0].read_text())

        # a sync with nothing changed in Notion makes no commit, and reads no model page again
        n = len(self.nt.requests)
        self.hub.mgr.sync(pid)
        self.assertEqual(len(self.mirror_log(pid)), 2)
        self.assertFalse([p for m, p in self.nt.requests[n:] if R1 in p or R2 in p])

        # an edit inside one model's page only: that page is read again, the change is captured
        self.nt.set_blocks(R1, [block("m1", "heading_3", "Pattern learning"), block("m2", "paragraph", "Sample summary: scores each point by prediction error.")])
        n = len(self.nt.requests)
        self.hub.mgr.sync(pid)
        self.assertTrue([p for m, p in self.nt.requests[n:] if R1 in p])
        self.assertFalse([p for m, p in self.nt.requests[n:] if R2 in p])
        self.assertEqual(self.mirror_log(pid)[0], "ALPHADET: 1 line")
        pg = self.hub.mgr.app(pid).engine.notion()["changes"][0]["pages"][0]
        self.assertEqual((pg["title"], pg["row"]), ("ALPHADET", True))
        self.assertEqual(pg["lines"], [{"old": "Sample summary: scores each point by reconstruction error.", "new": "Sample summary: scores each point by prediction error."}])
        self.assertEqual([(m["path"], m["line"]) for m in pg["paper"]], [("main.tex", 4)])

        # small edits: a category, a venue, a new row, a ticked to-do
        self.nt.set_rows(DS, rows(cat_alpha="Type B", beta_venue="VLDB 2024", extra=True))
        self.nt.set_blocks(PAGE, blocks("Compress to 30 pages (done)."))
        self.nt.set_blocks(SUB, [block("s1", "paragraph", "ALPHADET read on Monday.")])
        r = self.hub.mgr.sync(pid)
        self.assertTrue(r["notion"]["changed"])
        msg = self.mirror_log(pid)[0]
        self.assertIn("Models: 1 added, 2 edited (Category, Venue)", msg)
        self.assertIn("Online Deep Anomaly Detection: 1 line", msg)

        eng = self.hub.mgr.app(pid).engine
        d = eng.notion()
        self.assertEqual(d["state"], "ok")
        newest = d["changes"][0]
        t = next(x for x in newest["tables"] if x["title"] == "Models")
        alpha = next(x for x in t["changed"] if x["title"] == "ALPHADET")
        self.assertEqual(alpha["fields"], [{"col": "Category", "old": "Type A", "new": "Type B"}])
        self.assertEqual([(m["path"], m["line"]) for m in alpha["paper"]], [("main.tex", 4)])      # where the paper names ALPHADET
        self.assertEqual([x["title"] for x in t["added"]], ["NEWM"])
        self.assertEqual(newest["pages"][0]["lines"], [{"old": "- [ ] Compress to 30 pages.", "new": "- [ ] Compress to 30 pages (done)."}])

        tr = eng.trail()
        notes = [e for e in tr["entries"] if e["kind"] == "notes"]
        self.assertEqual(len(notes), 4)
        self.assertIn("Models: 1 added", notes[0]["title"])
        self.assertEqual(notes[0]["detail"]["notion"]["tables"][0]["title"], "Models")

        # the survey's list check reads the Models table (first column "Model"), not the Tasks table (first column "Name")
        files, repo_of = eng._survey_lists(eng._ensure())
        self.assertEqual([k for k in files if k.startswith("notion/")], ["notion/tables/" + next(t for t in tables if t.startswith("models"))])

        # status on the project card; nothing was ever written to Notion
        st = self.api("GET", "/api/hub/projects/" + pid)[1]["notion"]
        self.assertEqual((st["title"], st["error"]), ("Online Deep Anomaly Detection", None))
        self.assertTrue(all(m in ("GET", "POST") for m, _ in self.nt.requests))
        self.assertTrue(all(p.endswith("/query") for m, p in self.nt.requests if m == "POST"))

        # stop following: the copy is kept on this computer, out of the way
        s, r = self.api("DELETE", "/api/hub/projects/%s/notion" % pid)
        self.assertEqual((s, r["notion"]), (200, None))
        self.assertFalse(mirror.exists())
        self.assertEqual(len([p for p in mirror.parent.iterdir() if p.name.startswith("notion.off-")]), 1)
        self.assertEqual(eng.notion()["state"], "none")

    def test_taxonomy_from_model_pages(self):
        """S57: the agent reads each model's Notion page after the paper; its basis phrases are checked against that page;
        the confirmed taxonomy shows, per model, its page, its phrases and what Notion's Category column says."""
        pid = self.project()
        self.api("PUT", "/api/hub/notion/token", {"token": TOKEN})
        self.assertEqual(self.follow(pid)[0], 200)
        self.hub.mgr._notion_thread.join(60)
        eng = self.hub.mgr.app(pid).engine
        b1 = eng.survey_brief(1)
        self.assertEqual(b1["notion_model_count"], 3)          # two models and one task row
        self.assertEqual(b1["notion_models"], [])
        last = eng.survey_brief(b1["pages"])
        self.assertIsNone(last["next_page"])
        self.assertIn("ALPHADET", [x["model"] for x in last["notion_models"]])
        self.assertIn('"basis"', last["guide"])
        a = next(x for x in last["notion_models"] if x["model"] == "ALPHADET")
        self.assertEqual(a["fields"]["Category"], "Type A")
        self.assertIn("scores each point by reconstruction error", a["text"])
        doc = {"thesis": "A sample survey.", "claims": [{"id": "C1", "text": "Sample detectors exist.", "kind": "finding",
                                                         "where": [{"path": "main.tex", "line": 4, "quote": "ALPHADET is a sample detector used only in this test"}]}],
               "taxonomy": [{"id": "A1", "name": "Base model", "categories": [
            {"id": "A1.a", "name": "Type A", "models": ["ALPHADET"], "basis": {"ALPHADET": ["scores each point by reconstruction error", "a phrase that is not on the page"]}},
            {"id": "A1.b", "name": "Type B", "models": ["BETADET"], "basis": {"BETADET": ["compares feature distributions between windows"]}}]}]}
        d = eng.propose_survey_map(doc, "agent")
        cats = d["proposed"]["taxonomy"][0]["categories"]
        self.assertEqual(cats[0]["basis"], {"ALPHADET": ["scores each point by reconstruction error"]})
        self.assertTrue(any("not found on the Notion page of ALPHADET" in r["why"] for r in d["report"]))
        d = eng.survey_map_act("confirm")
        rows = {r["model"]: r for r in d["notion"]["rows"]}
        self.assertEqual((rows["ALPHADET"]["state"], rows["BETADET"]["state"]), ("ok", "ok"))
        self.assertEqual(rows["ALPHADET"]["notion"], [{"column": "Category", "says": ["Type A"]}])
        self.assertEqual(d["notion"]["open"], 0)
        # Notion moves ALPHADET to Type B, and BETADET's page loses the phrase that placed it
        self.nt.set_rows(DS, rows_ := [(R1, {"Model": "ALPHADET", "Category": "Type B", "Venue": "KDD", "Year": 2022}),
                                       (R2, {"Model": "BETADET", "Category": "Type B", "Venue": "VLDB", "Year": 2024})])
        self.nt.set_blocks(R2, [block("m3", "paragraph", "Drift: rewritten summary.")])
        self.hub.mgr.sync(pid)
        d = eng.survey_map()
        rows = {r["model"]: r for r in d["notion"]["rows"]}
        self.assertEqual(rows["ALPHADET"]["state"], "notion_differs")
        self.assertIn("Notion's Category says Type B", rows["ALPHADET"]["why"])
        self.assertEqual(rows["BETADET"]["state"], "basis_changed")
        self.assertEqual(rows["BETADET"]["basis"], [{"quote": "compares feature distributions between windows", "found": False}])
        self.assertEqual(d["notion"]["open"], 2)
        eng.survey_act("mark", row=rows["ALPHADET"]["key"], state="leave")
        self.assertEqual(eng.survey_map()["notion"]["open"], 1)

    def test_errors_are_reported_not_raised(self):
        pid = self.project()
        self.api("PUT", "/api/hub/notion/token", {"token": TOKEN})
        self.nt.shared.discard(PAGE)
        s, r = self.follow(pid)
        self.assertEqual((s, r["error"]["code"]), (404, "notion_not_shared"))
        self.assertIn("Connections", r["error"]["message"])
        self.assertFalse((self.data / "projects" / pid / "notion").exists())
        self.nt.shared.add(PAGE)
        self.assertEqual(self.follow(pid)[0], 200)
        self.hub.mgr._notion_thread.join(60)
        self.api("PUT", "/api/hub/notion/token", {"token": "ntn_wrong"})
        r = self.hub.mgr.sync(pid)       # the code and paper sync still succeed
        self.assertEqual(r["notion"]["error"]["code"], "notion_auth_failed")
        st = self.api("GET", "/api/hub/projects/" + pid)[1]["notion"]
        self.assertEqual(st["error"]["code"], "notion_auth_failed")
        self.assertNotIn("ntn_wrong", json.dumps(st))
        self.api("PUT", "/api/hub/notion/token", {"token": TOKEN})
        self.hub.mgr.sync(pid)
        self.assertIsNone(self.api("GET", "/api/hub/projects/" + pid)[1]["notion"]["error"])

    def test_switched_off_and_throttled(self):
        pid = self.project()
        self.api("PUT", "/api/hub/notion/token", {"token": TOKEN})
        self.assertEqual(self.follow(pid)[0], 200)
        self.hub.mgr._notion_thread.join(60)
        self.hub.cfg.update(notion_min_interval=3600)
        n = len(self.nt.requests)
        self.assertEqual(self.hub.mgr.sync(pid)["notion"].get("skipped"), "rate_limited")
        self.assertEqual(len(self.nt.requests), n)
        self.hub.cfg.update(notion_min_interval=0)
        self.api("PUT", "/api/hub/notion/enabled", {"enabled": False})
        self.assertEqual(self.hub.mgr.sync(pid)["notion"].get("skipped"), "feature_disabled")
        self.assertEqual(len(self.nt.requests), n)
        self.assertEqual(self.follow(pid)[1]["error"]["code"], "feature_disabled")


if __name__ == "__main__":
    unittest.main()
