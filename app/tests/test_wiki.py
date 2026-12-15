"""S59 tests: the research wiki (Karpathy's LLM-wiki pattern with hash-based stale detection).
Run: PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p 'test_wiki*.py'

A small made-up project (detectors "ToyDet" and "MockNet", not real models): a paper with an abstract, a setup section and a
results table; a code repository with a config and a result file; and a "NAS" folder outside both, added as a source location.
Claude is never called: pages are proposed by the test, as the researcher's Claude would through MCP."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "src"))

from lemmata import mcp, research  # noqa: E402
from lemmata.engine import wiki  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from lemmata.engine.errors import BadRequest, NotFound  # noqa: E402

TEX = r"""\documentclass{article}
\begin{document}
\begin{abstract}
ToyDet finds anomalies faster than MockNet on the toy benchmark.
\end{abstract}
\section{Setup}
\label{sec:setup}
We train ToyDet with a window of 64 steps and a learning rate of 0.001 on the toy benchmark.
\section{Results}
\begin{table}
\caption{F1 on the toy benchmark.}
\label{tab:main}
\begin{tabular}{lc}
Method & F1 \\
ToyDet & 0.91 \\
MockNet & 0.84 \\
\end{tabular}
\end{table}
\end{document}
"""
ENV = dict(os.environ, GIT_AUTHOR_NAME="j", GIT_AUTHOR_EMAIL="j@x", GIT_COMMITTER_NAME="j", GIT_COMMITTER_EMAIL="j@x")


def w(R, p, s):
    os.makedirs(os.path.dirname(os.path.join(R, p)), exist_ok=True)
    with open(os.path.join(R, p), "w") as f:
        f.write(s)


def commit(R, d, msg="x"):
    for a in (["add", "-A"], ["commit", "-qm", msg]):
        subprocess.run(["git", "-C", os.path.join(R, d)] + a, check=True, env=ENV, capture_output=True)


def make(R, nas):
    w(R, ".lemmata/project.json", json.dumps({"schema": "lemmata.project/1", "name": "toy", "repos": [{"id": "paper", "role": "paper", "path": "paper"}, {"id": "code", "role": "code", "path": "code"}]}))
    w(R, "paper/main.tex", TEX)
    w(R, "code/configs/main.yaml", "window: 64\nlr: 0.001\n")
    w(R, "code/train.py", "import yaml\n")
    w(R, "code/results/f1.csv", "method,f1\nToyDet,0.91\nMockNet,0.84\n")
    for d in ("paper", "code"):
        subprocess.run(["git", "init", "-q", os.path.join(R, d)], check=True, capture_output=True)
        commit(R, d)
    w(nas, "runs/run1/metrics.json", '{"f1": 0.91}\n')
    w(nas, "runs/run1/model.pt", "binary weights stand-in\n")
    w(nas, "notes/log.txt", "2026-12-01 switched window from 32 to 64\n")


class WikiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.R, self.nas = os.path.join(self.tmp, "proj"), os.path.join(self.tmp, "nas")
        make(self.R, self.nas)
        self.e = Engine(self.R)
        self.e.scan()
        self.e.set_wiki_location({"id": "nas", "path": self.nas, "role": "results", "exclude": ["*.pt"]})

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def src(self):
        return self.e._wiki_sources()[0]

    def exp_page(self, **kw):
        p = {"type": "experiment", "name": "main-results", "title": "Main results", "summary": "ToyDet vs MockNet on the toy benchmark",
             "body": "## Setup\nWindow 64 [src:file:code/configs/main.yaml]. The paper says \"a window of 64 steps and a learning rate of 0.001\" [src:tex:sec:setup].\n\n"
                     "## Result\nToyDet 0.91, MockNet 0.84 [src:tex:tab:main] [src:file:code/results/f1.csv]. Run log [src:loc:nas/runs/run1/metrics.json].",
             "sources": ["file:code/configs/main.yaml"]}
        p.update(kw)
        return p

    # ---------------------------------------------------------------- sources
    def test_manifest_covers_repos_paper_and_locations(self):
        s = self.src()
        self.assertIn("file:code/configs/main.yaml", s)
        self.assertIn("tex:tab:main", s)
        self.assertIn("tex:sec:setup", s)
        self.assertIn("loc:nas/runs/run1/metrics.json", s)
        self.assertIn("loc:nas/notes/log.txt", s)
        self.assertNotIn("loc:nas/runs/run1/model.pt", s)                            # excluded by pattern
        self.assertTrue(s["loc:nas/runs/run1/metrics.json"]["hash"].startswith("blob:"))
        self.assertIn("window of 64", wiki.source_text(s["tex:sec:setup"]))          # paper unit: its own lines only
        self.assertNotIn("MockNet & 0.84", wiki.source_text(s["tex:sec:setup"]))

    def test_view_before_anything_is_built(self):
        v = self.e.wiki()
        self.assertFalse(v["built"])
        self.assertEqual(v["counts"]["queue"], 1)                                     # "build it" is the one thing to do
        self.assertEqual(v["locations"][0]["id"], "nas")
        self.assertGreaterEqual(v["locations"][0]["files"], 2)

    # ---------------------------------------------------------------- proposals and the rules check
    def test_experiment_page_applies_and_claim_waits(self):
        claim = {"type": "claim", "name": "toydet-beats-mocknet", "title": "ToyDet beats MockNet", "body": "F1 0.91 vs 0.84 [src:tex:tab:main].", "sources": []}
        out = self.e.propose_wiki([self.exp_page(), claim], "agent")
        r = out["result"]
        self.assertEqual(r["applied"], ["experiments/main-results.md"])
        self.assertEqual([x["path"] for x in r["waiting"]], ["claims/toydet-beats-mocknet.md"])
        f = Path(self.R, ".lemmata", "wiki", "experiments", "main-results.md")
        meta, body = wiki.parse(f.read_text())
        self.assertEqual(meta["status"], "auto")
        cited = [s for s, _h in meta["sources"]]
        for sid in ("file:code/configs/main.yaml", "tex:sec:setup", "tex:tab:main", "file:code/results/f1.csv", "loc:nas/runs/run1/metrics.json"):
            self.assertIn(sid, cited)                                                 # inline citations join the sources list
        self.assertTrue(all(h for _s, h in meta["sources"]))
        idx = Path(self.R, ".lemmata", "wiki", "index.md").read_text()
        self.assertIn("[Main results](experiments/main-results.md)", idx)
        self.assertIn("ingest | experiments/main-results.md", Path(self.R, ".lemmata", "wiki", "log.md").read_text())
        self.assertTrue(Path(self.R, ".lemmata", "wiki", "SCHEMA.md").is_file())
        self.assertTrue(self.e.wiki()["history"])                                    # committed to the wiki's own git
        self.assertEqual(out["counts"]["pending"], 1)
        self.e.wiki_act("confirm", "claims/toydet-beats-mocknet.md", by="juhyeong")
        m2, _b = wiki.parse(Path(self.R, ".lemmata", "wiki", "claims", "toydet-beats-mocknet.md").read_text())
        self.assertEqual((m2["status"], m2["confirmed_by"]), ("confirmed", "juhyeong"))
        self.assertEqual(self.e.wiki()["counts"]["pending"], 0)

    def test_experiment_without_result_files_goes_back_on_the_list(self):
        # S62: results exist (code/results/f1.csv, the nas results folder) but the page names none of them
        self.e.propose_wiki([self.exp_page(fields={"id": "main", "tests": ["q1"], "paper": ["tab:main"], "planned": True})])
        v = self.e.wiki()
        self.assertEqual(v["unlinked"], ["experiments/main-results.md"])
        self.assertEqual(v["counts"]["unlinked"], 1)
        self.assertGreaterEqual(v["counts"]["queue"], 1)
        b = self.e.wiki_brief()
        self.assertEqual(b["unlinked"], ["experiments/main-results.md"])
        self.assertIn("name no result files", b["work"])
        self.e.propose_wiki([self.exp_page(fields={"id": "main", "tests": ["q1"], "files": ["results/f1.csv"]})])
        self.assertEqual(self.e.wiki()["unlinked"], [])
        self.e.propose_wiki([self.exp_page(fields={"id": "main", "planned": True, "no_results": "not run yet"})])
        self.assertEqual(self.e.wiki()["unlinked"], [])

    def test_fields_round_trip(self):
        f = {"id": "main", "files": ["results/f1.csv"], "metric": "f1", "tests": ["q1"], "paper": ["tab:main"]}
        self.e.propose_wiki([self.exp_page(fields=f)])
        d = self.e.wiki_page("experiments/main-results.md")
        self.assertEqual(d["page"]["fields"], f)
        self.e.wiki_act("seen", "experiments/main-results.md", by="j")                 # kept through a status change
        self.assertEqual(self.e.wiki_page("experiments/main-results.md")["page"]["fields"], f)
        r = self.e.propose_wiki([self.exp_page(fields="not an object")])["result"]
        self.assertIn("fields must be an object; removed", r["fixed"][0]["fixed"])
        self.assertIn("Fields", self.e.wiki_brief(1)["schema"])

    def test_bad_quote_and_unknown_ids(self):
        p = self.exp_page(body="The paper says \"a window of 128 steps was used throughout\" [src:tex:sec:setup] [src:file:nope.py].",
                          sources=["file:code/configs/main.yaml", "file:ghost.yaml"])
        r = self.e.propose_wiki([p])["result"]
        self.assertEqual(r["applied"], [])                                           # a problem keeps even an experiment page waiting
        self.assertIn("quote not found", r["waiting"][0]["why"])
        pend = wiki.load_pending(self.e.hub)["pages"]["experiments/main-results.md"]
        self.assertTrue(any("not in the catalogue" in x for x in pend["problems"]))
        self.assertTrue(any("ghost.yaml" in x for x in pend["dropped"]))
        r2 = self.e.propose_wiki([{"type": "method", "name": "x", "title": "X", "body": "no sources here", "sources": ["file:ghost"]}])["result"]
        self.assertTrue(r2["refused"])
        with self.assertRaises(BadRequest):
            self.e.propose_wiki([])
        r3 = self.e.propose_wiki([{"type": "bogus", "name": "x", "title": "X", "body": "b", "sources": []}])["result"]
        self.assertIn("type must be one of", r3["refused"][0])

    # ---------------------------------------------------------------- the update mechanism
    def test_change_marks_page_stale_and_rewrite_clears_it(self):
        self.e.propose_wiki([self.exp_page()])
        self.assertEqual(self.e.wiki()["counts"]["stale"], 0)
        w(self.R, "code/configs/main.yaml", "window: 128\nlr: 0.001\n")
        commit(self.R, "code", "window 128")
        self.e.scan()
        v = self.e.wiki()
        row = next(p for p in v["pages"] if p["path"] == "experiments/main-results.md")
        self.assertEqual(row["state"], "stale")
        self.assertEqual(row["changed"], ["file:code/configs/main.yaml"])
        self.assertGreaterEqual(v["counts"]["queue"], 1)
        b = self.e.wiki_brief(1)
        self.assertEqual(b["stale"][0]["changed"], ["file:code/configs/main.yaml"])
        self.assertIn("rewrite every stale page", b["work"])
        self.e.propose_wiki([self.exp_page(body="Window 128 [src:file:code/configs/main.yaml].")])
        row = next(p for p in self.e.wiki()["pages"] if p["path"] == "experiments/main-results.md")
        self.assertNotEqual(row["state"], "stale")

    def test_location_change_is_seen(self):
        self.e.propose_wiki([self.exp_page()])
        w(self.nas, "runs/run1/metrics.json", '{"f1": 0.93}\n')
        self.e._wiki_cache = None                                                     # the hub re-reads after its 2-minute cache
        row = next(p for p in self.e.wiki()["pages"] if p["path"] == "experiments/main-results.md")
        self.assertEqual(row["changed"], ["loc:nas/runs/run1/metrics.json"])

    def test_candidates_are_uncited_sources(self):
        self.e.propose_wiki([self.exp_page()])
        c = self.e.wiki()["candidates"]
        self.assertIn("loc:nas/notes/log.txt", c)
        self.assertNotIn("tex:tab:main", c)

    def test_edit_seen_reject_history_lint(self):
        self.e.propose_wiki([self.exp_page(body=self.exp_page()["body"] + "\n\nSee [the claim](../claims/none.md).")])
        self.assertEqual(self.e.wiki()["counts"]["unseen"], 1)
        self.e.wiki_act("seen", by="juhyeong")
        self.assertEqual(self.e.wiki()["counts"]["unseen"], 0)
        probs = self.e.wiki_lint()["problems"]
        self.assertTrue(any("does not exist" in p["problem"] for p in probs))
        self.e.wiki_act("edit", "experiments/main-results.md", body="My own words [src:tex:tab:main].", by="juhyeong")
        d = self.e.wiki_page("experiments/main-results.md")
        self.assertEqual(d["page"]["body"].strip(), "My own words [src:tex:tab:main].")
        self.assertGreaterEqual(len(d["history"]), 2)
        self.e.propose_wiki([{"type": "decision", "name": "window-64", "title": "Window 64", "body": "Switched [src:loc:nas/notes/log.txt].", "sources": []}])
        self.e.wiki_act("reject", "decisions/window-64.md")
        self.assertFalse(Path(self.R, ".lemmata", "wiki", "decisions", "window-64.md").exists())
        with self.assertRaises(NotFound):
            self.e.wiki_act("confirm", "decisions/window-64.md")
        with self.assertRaises(NotFound):
            self.e.wiki_page("nope.md")

    def test_brief_catalogue_pages(self):
        b1 = self.e.wiki_brief(1)
        self.assertIn("Page types", b1["schema"])
        self.assertIn("Build the wiki from scratch", b1["work"])
        self.assertEqual(b1["locations"][0]["folder"], str(Path(self.nas).resolve()))
        b2 = self.e.wiki_brief(2)
        ids = [c["id"] for c in b2["catalogue"]]
        self.assertIn("tex:tab:main", ids)
        row = next(c for c in b2["catalogue"] if c["id"] == "file:code/configs/main.yaml")
        self.assertTrue(row["path"].endswith("code/configs/main.yaml") and os.path.isabs(row["path"]))

    def test_locations_validation(self):
        with self.assertRaises(BadRequest):
            self.e.set_wiki_location({"id": "Bad Id", "path": "/x"})
        with self.assertRaises(BadRequest):
            self.e.set_wiki_location({"id": "rel", "path": "relative/folder"})
        with self.assertRaises(BadRequest):
            self.e.set_wiki_location({"id": "gpu", "kind": "ssh", "remote": "host:/data; rm -rf /"})
        d = self.e.set_wiki_location({"id": "gpu", "kind": "ssh", "remote": "me@gpu-server:/data/runs", "role": "results"})
        self.assertEqual([l["id"] for l in d["locations"]], ["gpu", "nas"])
        self.assertIn(str(Path(self.R, ".lemmata", "mirrors", "gpu")), self.e.wiki_dirs())
        v = self.e.wiki()
        self.assertTrue(any(x["location"] == "gpu" for x in v["warnings"]))         # not pulled yet: said, not hidden
        self.e.remove_wiki_location("gpu")
        with self.assertRaises(NotFound):
            self.e.remove_wiki_location("gpu")

    # ---------------------------------------------------------------- MCP and the Claude run
    def test_mcp_tools(self):
        class Ctx:
            write_lock = None

            def resolve(s, project):
                return "this", self.e
        ctx = Ctx()
        r = mcp._call_tool(ctx, "wiki_brief", {"project": "this"})
        self.assertFalse(r["isError"])
        self.assertIn("propose_wiki_pages", r["content"][0]["text"])
        r = mcp._call_tool(ctx, "propose_wiki_pages", {"project": "this", "pages": [self.exp_page()]})
        self.assertFalse(r["isError"], r["content"][0]["text"])
        self.assertIn("Applied (1): experiments/main-results.md", r["content"][0]["text"])
        r = mcp._call_tool(ctx, "wiki_page", {"project": "this", "path": "experiments/main-results.md"})
        self.assertIn("Main results", r["content"][0]["text"])
        self.assertIn("wiki_brief", research.READ_TOOLS)
        self.assertEqual(research.TASKS["wiki"][1], "propose_wiki_pages")
        self.assertIn("wiki_brief", research.task_prompt("wiki", {}))

    def test_claude_code_run_gets_location_folders(self):
        seen = {}

        class R:
            returncode = 0
            stdout = json.dumps({"result": "ok", "subtype": "success"})
            stderr = ""

        def runner(cmd, **kw):
            seen["cmd"], seen["timeout"] = cmd, kw.get("timeout")
            return R()

        class App:
            pass
        a = App()
        a.engine = self.e
        import threading
        a.lock = threading.RLock()
        cc = research.ClaudeCode("/bin/true", runner=runner)
        j, th = research.start_task(a, cc, "wiki", {}, "http://127.0.0.1:1/api/agent/mcp")
        th.join(10)
        self.assertIn("--add-dir", seen["cmd"])
        self.assertIn(str(Path(self.nas).resolve()), seen["cmd"])
        self.assertEqual(seen["timeout"], research.WIKI_TIMEOUT)
        self.assertEqual(research.task_job(self.e, "wiki")["state"], "failed")       # it proposed nothing


class HubWikiTest(unittest.TestCase):
    """Nightly run and ssh mirrors on the hub, with a fake Claude and a fake rsync."""

    def setUp(self):
        from lemmata.hub.config import Config, DataDir
        from lemmata.hub.projects import Manager as ProjectManager
        self.tmp = tempfile.mkdtemp()
        self.data = DataDir(os.path.join(self.tmp, "data")).ensure()
        cfg = Config(self.data)
        cfg.update(owner="juhyeong")
        R = str(self.data.projects / "p1")
        make(R, os.path.join(self.tmp, "nas"))
        m = json.loads(Path(R, ".lemmata", "project.json").read_text())
        Path(R, "project.json").write_text(json.dumps(dict(m, owner="juhyeong", name="toy")))

        class GH:
            def stored(self, u):
                return {}

            def token(self, *a):
                return None
        self.mgr = ProjectManager(self.data, cfg, GH())
        self.pid = "p1"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_nightly_only_after_build_and_once_a_day(self):
        calls = []
        night = datetime(2026, 12, 16, 3, 30).astimezone()
        orig = research.find_claude
        research.find_claude = lambda *_a: "/bin/true"
        try:
            self.assertFalse(self.mgr.maybe_nightly_wiki(self.pid, now=night, start=lambda *a: calls.append(a)))      # not built yet
            self.assertEqual(calls, [])
            e = self.mgr.app(self.pid).engine
            e.propose_wiki([{"type": "dataset", "name": "toy", "title": "Toy benchmark", "body": "Used in the results [src:tex:tab:main].", "sources": []}])
            m = self.mgr.meta(self.pid)
            m.pop("wiki_nightly_last", None)
            self.mgr._save_meta(self.pid, m)
            self.assertFalse(self.mgr.maybe_nightly_wiki(self.pid, now=datetime(2026, 12, 16, 1, 0).astimezone(), start=lambda *a: calls.append(a)))   # before 3 am
            self.assertTrue(self.mgr.maybe_nightly_wiki(self.pid, now=night, start=lambda *a: calls.append(a)))
            self.assertEqual(calls[0][2], "wiki")
            self.assertFalse(self.mgr.maybe_nightly_wiki(self.pid, now=night, start=lambda *a: calls.append(a)))      # once a day
            self.assertEqual(len(calls), 1)
        finally:
            research.find_claude = orig

    def test_nightly_never_for_other_peoples_projects(self):
        m = self.mgr.meta(self.pid)
        m["owner"] = "someone-else"
        self.mgr._save_meta(self.pid, m)
        self.assertFalse(self.mgr.maybe_nightly_wiki(self.pid, now=datetime(2026, 12, 16, 4, 0).astimezone(), start=lambda *a: self.fail("ran")))

    def test_ssh_location_is_pulled_read_only(self):
        from lemmata.engine import store
        hub = store.Hub(self.mgr.root(self.pid))
        wiki.set_location(hub, {"id": "gpu", "kind": "ssh", "remote": "me@gpu:/data/runs", "exclude": ["*.pt"]})
        seen = []

        class R:
            returncode = 0
            stderr = ""
        out = self.mgr._sync_locations(self.pid, runner=lambda cmd, **kw: seen.append(cmd) or R())
        self.assertEqual(out, {"gpu": "ok"})
        cmd = seen[0]
        self.assertEqual(cmd[0], "rsync")
        self.assertIn("--exclude=*.pt", cmd)
        self.assertEqual(cmd[-2:], ["me@gpu:/data/runs/", str(hub.path("mirrors", "gpu")) + "/"])
        self.assertIn("--", cmd)                                                      # the remote can never be read as an option

    def test_cli_location(self):
        from lemmata.hub import cli
        import argparse
        nas = os.path.join(self.tmp, "nas")
        args = argparse.Namespace(data=str(self.data.root), action="add", project="toy", id="nas", path=nas, remote=None, role="results",
                                  include=None, exclude=["*.pt"], note="NAS share")
        self.assertEqual(cli.cmd_location(args), 0)
        d = json.loads(Path(self.data.projects, "p1", ".lemmata", "locations.json").read_text())
        self.assertEqual(d["locations"][0]["path"], str(Path(nas).resolve()))
        with self.assertRaises(SystemExit):
            cli.cmd_location(argparse.Namespace(**dict(vars(args), project="nope")))


if __name__ == "__main__":
    unittest.main()


class GroundTest(unittest.TestCase):
    """S60: the wiki as the ground. The project map (and the claims built from it) is read from wiki pages."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.R = os.path.join(self.tmp, "proj")
        make(self.R, os.path.join(self.tmp, "nas"))
        self.e = Engine(self.R)
        self.e.scan()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def pages(self):
        ev = [{"path": "main.tex", "line": 4, "quote": "ToyDet finds anomalies faster"}]
        return [
            {"type": "overview", "name": "o", "title": "Toy study", "body": "ToyDet [src:thesis].", "sources": [],
             "fields": {"method": {"name": "ToyDet", "aliases": [], "evidence": ev}}},
            {"type": "claim", "name": "q1", "title": "RQ1 ToyDet is better", "body": "Faster than MockNet [src:thesis].", "sources": [],
             "fields": {"id": "q1", "kind": "question", "label": "RQ1", "text": "ToyDet finds anomalies faster than MockNet.", "evidence": ev}},
            {"type": "experiment", "name": "main", "title": "Main results", "body": "F1 [src:tex:tab:main] [src:file:code/results/f1.csv].", "sources": [],
             "fields": {"id": "main", "name": "Main results", "type": "main", "tests": ["q1"], "files": ["results/f1.csv"], "metric": "f1",
                        "method_column": "method", "paper": ["tab:main"]}},
        ]

    def test_map_comes_from_the_wiki(self):
        self.e.propose_wiki(self.pages())
        g = self.e.wiki()["ground"]
        self.assertTrue(g["active"])
        self.assertEqual((g["claim_pages"], g["experiment_pages"]), (0, 1))          # the claim page waits for the researcher
        self.e.wiki_act("confirm", "claims/q1.md", by="juhyeong")
        g = self.e.wiki()["ground"]
        self.assertTrue(g["map_from_wiki"])
        m = self.e.project_map()
        self.assertEqual(m["state"], "confirmed", m.get("report"))
        self.assertEqual([x["id"] for x in m["confirmed"]["experiments"]], ["main"])
        c = next(c for c in self.e.claims()["claims"] if c.get("wiki"))
        self.assertEqual(c["wiki"], "claims/q1.md")
        before = self.e.project_map()["confirmed_at"]
        self.e.wiki_act("seen", by="juhyeong")                                       # nothing in the map changed: no new confirm
        self.assertEqual(self.e.project_map()["confirmed_at"], before)

    def test_migrate_a_confirmed_map(self):
        p = self.pages()
        doc = {"method": p[0]["fields"]["method"], "questions": [p[1]["fields"]], "experiments": [p[2]["fields"]]}
        self.e.propose_map(doc, "agent")
        self.e.confirm_map("juhyeong")
        self.assertTrue(self.e.wiki()["ground"]["can_migrate"])
        r = self.e.wiki_act("migrate", by="juhyeong")["result"]
        self.assertEqual(sorted(r["applied"]), ["claims/q1.md", "experiments/main.md", "overview.md"])
        g = self.e.wiki()["ground"]
        self.assertTrue(g["map_from_wiki"])
        self.assertFalse(g["can_migrate"])
        meta, body = wiki.parse(Path(self.R, ".lemmata", "wiki", "claims", "q1.md").read_text())
        self.assertEqual((meta["status"], meta["fields"]["id"]), ("confirmed", "q1"))
        self.assertEqual([s for s, _h in meta["sources"]], ["thesis"])                 # the abstract holds the quoted line
        with self.assertRaises(BadRequest):
            self.e.wiki_migrate("juhyeong")
