"""S41: Claude runs the venue research (ADR-015): the owner's own Claude Code, or a person's own API key.

    PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p "test_research.py"
"""
import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from lemmata import research
from lemmata.engine.api import Engine
import test_taxcheck as _tx
from test_venue import NEURIPS


class Parts(unittest.TestCase):
    def test_extract(self):
        doc = {"venue": "KDD", "steps": []}
        self.assertEqual(research.extract(json.dumps(doc)), doc)
        self.assertEqual(research.extract("Here it is:\n```json\n%s\n```\nDone." % json.dumps(doc)), doc)
        self.assertEqual(research.extract(json.dumps({"profile": doc})), doc)
        self.assertEqual(research.extract('I read {a} and then ' + json.dumps(doc)), doc)
        for bad in ("no json", '{"x": 1}', None):
            with self.assertRaises(research.ResearchError):
                research.extract(bad)

    def test_prompt(self):
        t = research.prompt({"asked": {"venue": "NeurIPS 2026", "track": "Datasets and Benchmarks"}, "study": "bench", "checks": {}, "lemmata_checks": {}, "paper": {}})
        self.assertIn("NeurIPS 2026 (Datasets and Benchmarks)", t)
        self.assertIn("answer with ONLY the profile", t)
        self.assertNotIn("Then call propose_venue", t)

    def test_claude_code(self):
        seen = {}

        def run(cmd, **kw):
            seen.update(cmd=cmd, **kw)
            return NS(returncode=0, stdout=json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "{}", "total_cost_usd": 0.5, "num_turns": 4}), stderr="")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-x"}):
            text, use = research.ClaudeCode("/x/claude", runner=run).run("task")
        self.assertEqual((text, use["turns"]), ("{}", 4))
        self.assertEqual(seen["input"], "task")
        self.assertNotIn("ANTHROPIC_API_KEY", seen["env"])        # the plan's own sign-in, never a key
        self.assertIn("WebSearch,WebFetch", seen["cmd"])
        self.assertNotIn("Bash", " ".join(seen["cmd"]))
        for out in ("", json.dumps({"is_error": True, "result": "Not logged in"})):
            with self.assertRaises(research.ResearchError):
                research.ClaudeCode("/x/claude", runner=lambda *a, **k: NS(returncode=1, stdout=out, stderr="")).run("t")

        def slow(*a, **k):
            raise subprocess.TimeoutExpired("claude", 1)
        with self.assertRaises(research.ResearchError):
            research.ClaudeCode("/x/claude", runner=slow).run("t")

    def test_api_key(self):
        def msg(stop, text=""):
            return NS(stop_reason=stop, content=[NS(type="text", text=text)], usage=NS(input_tokens=10, output_tokens=5))
        replies, calls = [msg("pause_turn"), msg("end_turn", '{"venue": "KDD"}')], []

        class Stream:
            def __init__(self, **kw):
                calls.append(kw)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def get_final_message(self):
                return replies.pop(0)
        client = NS(beta=NS(messages=NS(stream=lambda **kw: Stream(**kw))))
        text, use = research.ApiKey("sk-ant-k", client=client).run("task")
        self.assertEqual((text, use["input_tokens"]), ('{"venue": "KDD"}', 20))
        self.assertEqual(len(calls[1]["messages"]), 2)                # the paused turn went back
        self.assertEqual(calls[0]["model"], "claude-opus-5-5")
        self.assertEqual({t["type"] for t in calls[0]["tools"]}, {"web_search_20260318", "web_fetch_20260318"})
        replies[:] = [msg("refusal")]
        with self.assertRaises(research.ResearchError):
            research.ApiKey("sk-ant-k", client=client).run("t")

        def boom(**kw):
            raise RuntimeError("401 bad key sk-ant-k-secret")
        with self.assertRaises(research.ResearchError) as e:
            research.ApiKey("sk-ant-k-secret", client=NS(beta=NS(messages=NS(stream=boom)))).run("t")
        self.assertNotIn("secret", str(e.exception))

    def test_keys(self):
        with tempfile.TemporaryDirectory() as d:
            k = research.Keys(Path(d) / "anthropic")
            self.assertIsNone(k.get("bob"))
            with self.assertRaises(research.ResearchError):
                k.save("bob", "sk-nope")
            with self.assertRaises(research.ResearchError):
                k.save("../x", "sk-ant-" + "a" * 30)
            k.save("Bob", "sk-ant-" + "a" * 30)
            self.assertEqual(k.get("bob"), "sk-ant-" + "a" * 30)
            self.assertIsNone(k.get("alice"))
            k.remove("bob")
            self.assertIsNone(k.get("bob"))


class Fake:
    name, label = "api_key", "Claude API (your key)"

    def __init__(self, answer=None, err=None):
        self.answer, self.err = answer, err

    def run(self, text):
        if self.err:
            raise research.ResearchError(self.err)
        return self.answer, {}


class Job(_tx.EngineTaxonomy):
    def test_a_job_from_before_a_restart_is_over(self):
        # S64: a hub restart kills the job's thread; the next process must not say "already working" for 50 minutes
        e = Engine(self.root)
        e.scan()
        app = NS(engine=e, lock=threading.Lock())
        e.hub.write_json("agent_job_wiki.json", {"state": "running", "task": "wiki", "t": time.time(), "boot": "an-earlier-process"})
        j = research.task_job(e, "wiki")
        self.assertEqual(j["state"], "failed")
        self.assertTrue(j["interrupted"])
        e.hub.write_json("agent_job_wiki.json", {"state": "running", "task": "wiki", "t": time.time()})      # written before jobs carried the mark
        self.assertEqual(research.task_job(e, "wiki")["state"], "failed")
        e.hub.write_json("agent_job_wiki.json", {"state": "running", "task": "wiki", "t": time.time(), "boot": research.BOOT})
        self.assertEqual(research.task_job(e, "wiki")["state"], "running")      # this process's own job still runs

    def test_run_proposes_and_waits_for_confirm(self):
        e = Engine(self.root)
        e.scan()
        app = NS(engine=e, lock=threading.Lock())
        with self.assertRaises(research.ResearchError):
            research.start(app, Fake("{}"))                 # no venue named
        e.venue_act("ask", venue="NeurIPS", track="Datasets and Benchmarks")
        j, th = research.start(app, Fake("Done.\n```json\n%s\n```" % json.dumps(NEURIPS)))
        self.assertEqual(j["state"], "running")
        th.join(10)
        self.assertEqual(research.job(e)["state"], "done")
        d = e.venue()
        self.assertEqual((d["state"], d["proposed"]["venue"], d["proposed_by"]), ("default", "NeurIPS", "Claude API (your key)"))
        _j, th = research.start(app, Fake(err="Claude declined this request."))
        th.join(10)
        self.assertEqual((research.job(e)["state"], research.job(e)["error"]), ("failed", "Claude declined this request."))
        _j, th = research.start(app, Fake('{"venue": "X", "steps": [{"title": "t", "items": [{"label": "no source"}]}]}'))
        th.join(10)
        self.assertEqual(research.job(e)["state"], "failed")      # the rules dropped everything: nothing proposed
        self.assertIn("no item survived", research.job(e)["error"])


if __name__ == "__main__":
    unittest.main()


class Tasks(_tx.EngineTaxonomy):
    """S42: the proposal steps run by Claude through Lemmata's own tools, for this project only."""

    def _server(self):
        from lemmata.server import bind
        e = Engine(self.root)
        e.scan()
        srv = bind(e, port=19100)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return e, srv

    def _post(self, srv, path, body, headers=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=30)
        h = {"Content-Type": "application/json", "Host": "127.0.0.1:%d" % srv.server_address[1]}
        h.update(headers or {})
        c.request("POST", path, body=json.dumps(body), headers=h)
        r = c.getresponse()
        out = r.status, json.loads(r.read() or b"null")
        c.close()
        return out

    def test_claude_code_uses_lemmata_tools_over_http(self):
        e, srv = self._server()
        seen = {}

        def fake_claude(cmd, **kw):        # what Claude Code does: list the tools, read the brief, propose
            conf = json.loads(cmd[cmd.index("--mcp-config") + 1])["mcpServers"]["lemmata"]
            seen.update(cmd=cmd, cwd=kw["cwd"])
            url = conf["url"].replace("http://127.0.0.1:%d" % srv.server_address[1], "")
            call = lambda m, p: self._post(srv, url, {"jsonrpc": "2.0", "id": 1, "method": m, "params": p}, conf["headers"])
            st, tl = call("tools/list", {})
            seen["tools"] = {t["name"] for t in tl["result"]["tools"]}
            seen["blocked"] = call("tools/call", {"name": "set_triage", "arguments": {"node": "x", "state": "ok"}})[1]["result"]["isError"]
            seen["brief"] = call("tools/call", {"name": "survey_brief", "arguments": {"page": 1}})[1]["result"]["isError"]
            r = call("tools/call", {"name": "propose_survey_map", "arguments": {"map": json.loads(json.dumps(_tx.MAP))}})[1]
            seen["proposed"] = r["result"]["isError"]
            return NS(returncode=0, stdout=json.dumps({"subtype": "success", "is_error": False, "result": "Proposed the map."}), stderr="")
        cc = research.ClaudeCode("/x/claude", runner=fake_claude)
        app = srv.app
        _j, th = research.start_task(app, cc, "survey_map", {}, "http://127.0.0.1:%d/api/agent/mcp" % srv.server_address[1])
        th.join(20)
        j = research.task_job(e, "survey_map")
        self.assertEqual(j["state"], "done", j)
        self.assertEqual((seen["blocked"], seen["brief"], seen["proposed"]), (True, False, False))
        self.assertIn("propose_survey_map", seen["tools"])
        self.assertNotIn("set_triage", seen["tools"])
        self.assertNotIn("propose_map", seen["tools"])
        self.assertIn("Read,Grep,Glob", seen["cmd"])                      # files, and no web in the same run
        self.assertNotIn("WebFetch", " ".join(seen["cmd"]))
        self.assertEqual(seen["cwd"], str(self.root))
        self.assertIsNotNone(e.survey_map()["proposed"])                   # waits for the researcher to confirm
        self.assertEqual(research.TOKENS, {})                              # the token ended with the run
        st, d = self._post(srv, "/api/agent/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, {"Authorization": "Bearer nope"})
        self.assertEqual(st, 401)

    def test_api_key_and_failures(self):
        e = Engine(self.root)
        e.scan()
        app = NS(engine=e, lock=threading.Lock())
        replies = []

        class Stream:
            def __init__(self, **kw):
                self.kw = kw

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def get_final_message(self):
                return replies.pop(0)
        sent = []
        client = NS(beta=NS(messages=NS(stream=lambda **kw: (sent.append(kw), Stream(**kw))[1])))
        use = NS(input_tokens=1, output_tokens=1)
        replies[:] = [NS(stop_reason="tool_use", usage=use, content=[NS(type="tool_use", id="t1", name="propose_survey_map", input={"map": json.loads(json.dumps(_tx.MAP))})]),
                      NS(stop_reason="end_turn", usage=use, content=[NS(type="text", text="Done.")])]
        _j, th = research.start_task(app, research.ApiKey("sk-ant-k", client=client), "survey_map", {})
        th.join(20)
        self.assertEqual(research.task_job(e, "survey_map")["state"], "done")
        names = {t["name"] for t in sent[0]["tools"]}
        self.assertIn("propose_survey_map", names)
        self.assertNotIn("web_search", names)
        self.assertNotIn("project", json.dumps(next(t for t in sent[0]["tools"] if t["name"] == "survey_brief")["input_schema"]))
        self.assertEqual(sent[1]["messages"][-1]["content"][0]["is_error"], False)
        replies[:] = [NS(stop_reason="end_turn", usage=use, content=[NS(type="text", text="I could not.")])]
        _j, th = research.start_task(app, research.ApiKey("sk-ant-k", client=client), "baselines", {})
        th.join(20)
        j = research.task_job(e, "baselines")
        self.assertEqual(j["state"], "failed")                             # nothing proposed: said so
        self.assertIn("without proposing", j["error"])
        self.assertIn("web_search", {t["name"] for t in sent[-1]["tools"]})
        with self.assertRaises(research.ResearchError):
            research.start_task(app, research.ApiKey("k", client=client), "plan", {})      # needs a target
        with self.assertRaises(research.ResearchError):
            research.start_task(app, research.ApiKey("k", client=client), "nope", {})
