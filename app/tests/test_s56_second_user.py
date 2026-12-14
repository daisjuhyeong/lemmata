"""S56: a second person on the public site sees nothing of the owner's research, on every page built after S07.

Public mode (S07, test_public.py) was tested before the garden, calendar, Reviews, Related works, venue and Notion pages
existed. This signs in as the owner (alice) and as another GitHub account (bob), gives each a project, and checks that
bob cannot read or change alice's project through any route, the garden, the MCP server or the owner-only features.

    PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p "test_s56_second_user.py"
"""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

os.environ["NO_PROXY"] = "127.0.0.1,localhost"
os.environ["no_proxy"] = "127.0.0.1,localhost"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_github import CLIENT_ID, FakeGitHub  # noqa: E402
from lemmata.hub import projects  # noqa: E402
from lemmata.hub.routes import Hub, make_hub_server  # noqa: E402
import test_public as tp  # noqa: E402  (same request helper and paper)

projects.ALLOWED_PROTOCOLS = ["http", "https"]
PUBLIC = tp.PUBLIC
BOB_TOKEN = tp.BOB_TOKEN

# every GET route of a project page (server.py `gets` plus the other GET handlers)
PROJECT_GETS = ["/project", "/graph", "/findings", "/alarms", "/checkpoints", "/triage", "/claims", "/timeline", "/ledger",
                "/tasks", "/reviews", "/tree", "/notation", "/experiments", "/setup", "/todo", "/map", "/brief", "/runs",
                "/plans", "/bench", "/hypothesis", "/study", "/survey", "/readiness", "/agent", "/numbers", "/baselines",
                "/related", "/latex", "/notion", "/events", "/since", "/trail", "/calendar", "/calendar.ics", "/deadlines",
                "/claims.md", "/rebuttal.md", "/export", "/file?path=paper/main.tex", "/raw?path=paper/main.tex"]
# the write routes of the pages added since S07
PROJECT_POSTS = {"/reviews": {"text": "R1: the bound is loose."}, "/reviews/remove": {"id": "x"}, "/reviews/sound": {"id": "x"},
                 "/reviews/point": {"id": "x"}, "/related": {"action": "accept_all"}, "/venue/target": {"name": "KDD", "year": 2026},
                 "/venue": {"action": "ask", "venue": "KDD 2026"}, "/calendar": {"action": "add", "title": "x", "date": "2026-12-20"},
                 "/notation": {"action": "ignore", "id": "x"}, "/note": {"text": "x"}, "/feedback": {"text": "x"},
                 "/claims/add": {"text": "x"}, "/scan": {}, "/readiness/research": {}, "/agent/run": {"step": "venue"}}


class SecondUserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = FakeGitHub()
        cls.fake.accounts[BOB_TOKEN] = {"login": "bob", "name": "Bob", "avatar_url": ""}
        cls.fake.add_repo("alice/secret", {"paper/main.tex": tp.TEX, "results/acc.csv": "m,acc\nours,0.91\n"})
        cls.fake.add_repo("bob/work", {"paper/main.tex": tp.TEX, "results/acc.csv": "m,acc\nours,0.91\n"})
        cls.tmp = tempfile.TemporaryDirectory()
        hub = Hub(Path(cls.tmp.name) / "Lemmata", port=0, detect_tailscale=False)
        hub.cfg.update(github_client_id=CLIENT_ID, github_api=cls.fake.url, github_web=cls.fake.url,
                       public_url="https://" + PUBLIC, signup="open")
        cls.hub = Hub(Path(cls.tmp.name) / "Lemmata", port=0, detect_tailscale=False)
        cls.srv = make_hub_server(cls.hub, host="127.0.0.1", port=0)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        tp.PublicTest.port, tp.PublicTest.fake = cls.port, cls.fake      # reuse test_public's request and sign-in helpers
        cls.req, cls.login = tp.PublicTest.req, tp.PublicTest.login
        cls.alice = cls.login(None)      # first sign-in: the hub owner
        cls.bob = cls.login(BOB_TOKEN)
        s, a, _ = cls.req("POST", "/api/hub/projects", {"code_repo": "alice/secret", "paper_repo": "alice/secret", "paper_subdir": "paper"}, cookie=cls.alice)
        assert s == 201, a
        s, b, _ = cls.req("POST", "/api/hub/projects", {"code_repo": "bob/work", "paper_repo": "bob/work", "paper_subdir": "paper"}, cookie=cls.bob)
        assert s == 201, b
        cls.apid, cls.bpid = a["id"], b["id"]

    @classmethod
    def tearDownClass(cls):
        from lemmata.engine import tree
        tree.GIT_ENV_EXTRA.clear()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.fake.close()
        cls.tmp.cleanup()

    def test_1_every_project_route_of_the_owner_is_not_found_for_another_account(self):
        for r in PROJECT_GETS:
            s, d, _ = self.req("GET", "/p/%s/api%s" % (self.apid, r), cookie=self.bob)
            self.assertEqual(s, 404, r)
            self.assertNotIn("alice", json.dumps(d) if not isinstance(d, bytes) else d.decode("utf-8", "replace"), r)
        for r, body in PROJECT_POSTS.items():
            self.assertEqual(self.req("POST", "/p/%s/api%s" % (self.apid, r), body, cookie=self.bob)[0], 404, r)
        for sub in ("", "/digest", "/branch", "/notion"):
            self.assertEqual(self.req("GET", "/api/hub/projects/%s%s" % (self.apid, sub), cookie=self.bob)[0], 404, sub)
        for sub, body in (("/sync", {}), ("/paper", {}), ("/branch", {"branch": "main"}), ("/notion", {"url": "https://www.notion.so/x"})):
            self.assertEqual(self.req("POST", "/api/hub/projects/%s%s" % (self.apid, sub), body, cookie=self.bob)[0], 404, sub)
        self.assertEqual(self.req("GET", "/p/%s/" % self.apid, cookie=self.bob)[0], 404)
        # and the owner still reads her own pages (a 404 above is not a broken route)
        for r in ("/project", "/reviews", "/related", "/calendar", "/trail"):
            self.assertEqual(self.req("GET", "/p/%s/api%s" % (self.apid, r), cookie=self.alice)[0], 200, r)

    def test_2_the_garden_shows_each_person_only_their_research(self):
        s, gb, _ = self.req("GET", "/api/hub/garden", cookie=self.bob)
        self.assertEqual(s, 200, gb)
        self.assertEqual([r["id"] for r in gb["research"]], [self.bpid])
        self.assertTrue(all(e.get("research") in (None, self.bpid) for e in gb["calendar"]), gb["calendar"])
        self.assertNotIn("folder", gb)          # the hub's own disk path is the owner's business
        s, ga, _ = self.req("GET", "/api/hub/garden", cookie=self.alice)
        self.assertEqual([r["id"] for r in ga["research"]], [self.apid])
        self.assertIn("folder", ga)
        self.assertEqual(self.req("GET", "/api/hub/garden/plant?id=" + self.apid, cookie=self.bob)[0], 404)
        self.assertEqual(self.req("GET", "/api/hub/garden/plant?id=" + self.bpid, cookie=self.bob)[0], 200)
        for path, body in (("/api/hub/garden/mark", {"research": self.apid, "item": "x", "state": "done"}),
                           ("/api/hub/garden/venue", {"research": self.apid, "name": "KDD", "year": 2026})):
            self.assertEqual(self.req("POST", path, body, cookie=self.bob)[0], 404, path)
        for body in ({"action": "research", "research": self.apid, "color": "#112233"},
                     {"action": "phase", "research": self.apid, "phase": "writing"}):
            self.assertEqual(self.req("POST", "/api/hub/garden", body, cookie=self.bob)[0], 400, body)
        # a goal bob adds lives in his own garden only
        s, _d, _ = self.req("POST", "/api/hub/garden", {"action": "goal", "title": "Bob's goal", "date": "2026-12-30"}, cookie=self.bob)
        if s == 200:
            self.assertNotIn("Bob's goal", json.dumps(self.req("GET", "/api/hub/garden", cookie=self.alice)[1]))

    def test_3_mcp_and_tokens_reach_only_the_persons_projects(self):
        fake_mcp = sys.modules.pop("lemmata.mcp", None)
        import lemmata
        if hasattr(lemmata, "mcp"):
            delattr(lemmata, "mcp")
        self.addCleanup(lambda: fake_mcp is not None and sys.modules.__setitem__("lemmata.mcp", fake_mcp))
        s, t, _ = self.req("POST", "/api/hub/tokens", {"name": "VS Code"}, cookie=self.bob)
        self.assertEqual(s, 201, t)
        auth = {"Authorization": "Bearer " + t["token"]}

        def call(name, args):
            body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
            return self.req("POST", "/mcp", body, headers=auth)

        s, r, _ = call("list_projects", {})
        self.assertEqual(s, 200, r)
        self.assertIn(self.bpid, json.dumps(r))
        self.assertNotIn(self.apid, json.dumps(r))
        for ref in (self.apid, "alice/secret", "secret"):
            s, r, _ = call("claims", {"project": ref})
            self.assertNotIn("contrib:1", json.dumps(r), ref)
        # the same token on the project pages: the owner's project is not found
        self.assertEqual(self.req("GET", "/p/%s/api/project" % self.apid, headers=auth)[0], 404)
        self.assertEqual(self.req("GET", "/p/%s/api/project" % self.bpid, headers=auth)[0], 200)
        # bob's token list does not show alice's devices
        s, d, _ = self.req("GET", "/api/hub/tokens", cookie=self.bob)
        self.assertEqual([x["name"] for x in d["tokens"]], ["VS Code"])

    def test_4_owner_only_features_are_not_found_for_another_account(self):
        for path in ("/api/hub/overleaf/enabled", "/api/hub/overleaf/token", "/api/hub/notion/enabled", "/api/hub/notion/token", "/api/hub/admin/ab"):
            self.assertEqual(self.req("GET", path, cookie=self.bob)[0], 404, path)
        self.assertEqual(self.req("POST", "/api/hub/notion/enabled", {"enabled": True}, cookie=self.bob)[0], 404)
        s, st, _ = self.req("GET", "/api/hub/status", cookie=self.bob)
        self.assertFalse(st["is_admin"])
        self.assertIsNone(st.get("owner"))
        self.assertNotIn("alice", json.dumps(st))

    def test_5_pairing_codes_and_paired_devices_do_not_work_on_the_public_address(self):
        self.assertEqual(self.req("POST", "/api/hub/pair", {"code": "000000", "device": "d"})[0], 404)
        token, _did = self.hub.auth.new_device("Old Mac")      # a device paired on the private address (acts as the owner)
        s, _d, _ = self.req("GET", "/api/hub/projects", headers={"Authorization": "Bearer " + token})
        self.assertEqual(s, 401)
        s, d, _ = self.req("GET", "/api/hub/projects", headers={"Authorization": "Bearer " + token}, host="127.0.0.1")
        self.assertEqual((s, [p["id"] for p in d["projects"]]), (200, [self.apid]))


if __name__ == "__main__":
    unittest.main()
