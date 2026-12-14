"""S56: one-click "Sign in with GitHub" through a GitHub App (web flow, PKCE, state bound to the browser), read-only
repositories the person chose, renewal with the client secret, and the `lemmata hub github-app` command.

    PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p "test_s56_github_app.py"
"""
import argparse
import io
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

os.environ["NO_PROXY"] = "127.0.0.1,localhost"
os.environ["no_proxy"] = "127.0.0.1,localhost"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_github import CLIENT_ID, FakeGitHub  # noqa: E402
from lemmata.hub import projects  # noqa: E402
from lemmata.hub.routes import Hub, make_hub_server  # noqa: E402
import test_public as tp  # noqa: E402

projects.ALLOWED_PROTOCOLS = ["http", "https"]
PUBLIC = tp.PUBLIC
CAROL = "ghu_CAROLtokenCAROLtokenCAROLtokenCAROL1234"
DAVE = "ghu_DAVEtokenDAVEtokenDAVEtokenDAVEtoken12345"


class GitHubAppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = FakeGitHub()
        cls.fake.accounts[CAROL] = {"login": "carol", "name": "Carol", "avatar_url": ""}
        cls.fake.accounts[DAVE] = {"login": "dave", "name": "Dave", "avatar_url": ""}
        cls.fake.add_repo("carol/lab", {"paper/main.tex": tp.TEX, "results/acc.csv": "m,acc\nours,0.91\n"})
        cls.fake.add_repo("carol/other", {"README.md": "# other\n"})
        cls.fake.app_repos = {"carol/lab"}      # carol installed the app on one repository only
        cls.tmp = tempfile.TemporaryDirectory()
        hub = Hub(Path(cls.tmp.name) / "Lemmata", port=0, detect_tailscale=False)
        hub.cfg.update(github_client_id=CLIENT_ID, github_api=cls.fake.url, github_web=cls.fake.url,
                       public_url="https://" + PUBLIC, signup="open", github_app_slug="lemmata")
        hub.gh.set_client_secret(cls.fake.secret)
        cls.hub = Hub(Path(cls.tmp.name) / "Lemmata", port=0, detect_tailscale=False)
        cls.srv = make_hub_server(cls.hub, host="127.0.0.1", port=0)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        tp.PublicTest.port, tp.PublicTest.fake = cls.port, cls.fake
        cls.req, cls.login = tp.PublicTest.req, tp.PublicTest.login
        cls.alice = cls.login(None)      # the owner signed in first (sign-in code still works)

    @classmethod
    def tearDownClass(cls):
        from lemmata.engine import tree
        tree.GIT_ENV_EXTRA.clear()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.fake.close()
        cls.tmp.cleanup()

    def web_login(self, token, cookie_ok=True):
        """-> (status, Location, session cookie or None) after the full round trip."""
        s, _b, hd = self.req("GET", "/api/hub/login/github")
        self.assertEqual(s, 302)
        loc = hd["location"]
        self.assertTrue(loc.startswith(self.fake.url + "/login/oauth/authorize?"), loc)
        self.assertNotIn("scope=", loc)                      # a GitHub App asks for no OAuth scope
        state_ck = hd["set-cookie"].split(";")[0]
        self.assertIn("Secure", hd["set-cookie"])
        back = self.fake.authorize(loc, token)
        u = urlsplit(back)
        self.assertEqual(u.netloc, PUBLIC)
        self.assertEqual(u.path, "/api/hub/login/callback")
        s, _b, hd = self.req("GET", u.path + "?" + u.query, cookie=state_ck if cookie_ok else None)
        ck = hd.get("set-cookie") or ""        # the last Set-Cookie line: the session (the state cookie is cleared first)
        ck = ck.split(";")[0] if ck and "lemmata_gh_state" not in ck else None
        return s, hd.get("location"), ck

    def test_1_status_offers_one_click_sign_in_and_hides_the_secret(self):
        s, st, _ = self.req("GET", "/api/hub/status")
        self.assertTrue(st["github_web_login"])
        self.assertEqual(st["github_app_install"], self.fake.url + "/apps/lemmata/installations/new")
        self.assertNotIn(self.fake.secret, str(st))
        f = self.hub.data.hub / "github_client_secret"
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        # the private address has no web sign-in (GitHub can only send people back to the public address)
        self.assertEqual(self.req("GET", "/api/hub/login/github", host="127.0.0.1")[0], 404)
        self.assertFalse(self.req("GET", "/api/hub/status", host="127.0.0.1")[1]["github_web_login"])

    def test_2_round_trip_signs_in_and_lists_only_chosen_repositories(self):
        s, loc, ck = self.web_login(CAROL)
        self.assertEqual((s, loc), (302, "/"))
        self.assertTrue(ck, ck)
        s, st, _ = self.req("GET", "/api/hub/status", cookie=ck)
        self.assertEqual((st["user"]["login"], st["user"]["private_repos"], st["is_admin"]), ("carol", True, False))
        s, r, _ = self.req("GET", "/api/hub/github/repos", cookie=ck)
        self.assertEqual(s, 200, r)
        self.assertEqual([x["full_name"] for x in r["repos"]], ["carol/lab"])   # not carol/other: the app was not given it
        self.assertEqual(r["install_url"], self.fake.url + "/apps/lemmata/installations/new")
        s, p, _ = self.req("POST", "/api/hub/projects", {"code_repo": "carol/lab", "paper_repo": "carol/lab", "paper_subdir": "paper"}, cookie=ck)
        self.assertEqual(s, 201, p)
        self.assertEqual(p["owner"], "carol")
        self.assertEqual(self.req("GET", "/api/hub/projects", cookie=self.alice)[1]["projects"], [])
        type(self).carol = ck

    def test_3_a_callback_without_its_browser_or_twice_is_refused(self):
        s, loc, ck = self.web_login(DAVE, cookie_ok=False)       # a link someone else started (login CSRF)
        self.assertEqual((s, loc, ck), (302, "/?login_error=expired", None))
        # the same code and state again
        s, _b, hd = self.req("GET", "/api/hub/login/github")
        st_ck = hd["set-cookie"].split(";")[0]
        u = urlsplit(self.fake.authorize(hd["location"], DAVE))
        self.assertEqual(self.req("GET", u.path + "?" + u.query, cookie=st_ck)[2]["location"], "/")
        self.assertEqual(self.req("GET", u.path + "?" + u.query, cookie=st_ck)[2]["location"], "/?login_error=login_expired")
        # pressed Cancel on GitHub
        s, _b, hd = self.req("GET", "/api/hub/login/github")
        state = dict(x.split("=", 1) for x in urlsplit(hd["location"]).query.split("&"))["state"]
        self.assertEqual(self.req("GET", "/api/hub/login/callback?error=access_denied&state=" + state, cookie=hd["set-cookie"].split(";")[0])[2]["location"],
                         "/?login_error=denied")

    def test_4_invite_only_turns_strangers_away_after_github(self):
        self.hub.cfg.update(signup="invite", allowed_users=[])
        try:
            self.fake.accounts["ghu_EVEtokenEVEtokenEVEtokenEVEtokenEVE123"] = {"login": "eve", "name": "Eve", "avatar_url": ""}
            s, loc, ck = self.web_login("ghu_EVEtokenEVEtokenEVEtokenEVEtokenEVE123")
            self.assertEqual((loc, ck), ("/?login_error=not_invited", None))
            self.assertIsNone(self.hub.gh.stored("eve"))
        finally:
            self.hub.cfg.update(signup="open")

    def test_5_a_web_sign_in_renews_with_the_client_secret(self):
        self.hub.gh._patch("carol", expires=time.time() - 5, refreshed_at=0)
        before = self.fake.refreshes
        self.assertEqual(self.hub.gh.token("carol"), CAROL)
        self.assertEqual(self.fake.refreshes, before + 1)
        self.assertEqual(self.hub.gh.stored("carol")["via"], "web")

    def test_6_the_command_sets_the_app_and_reads_the_secret_from_stdin(self):
        from lemmata.hub import cli
        from lemmata.hub.config import Config, DataDir, DEFAULT_CLIENT_ID
        d = Path(self.tmp.name) / "Other"
        args = argparse.Namespace(data=str(d), client_id="Iv23liABCDEFGHIJ1234", slug="lemmata", off=False)
        with mock.patch.object(sys, "stdin", io.StringIO("0123456789abcdef0123456789abcdef01234567\n")), mock.patch("sys.stdout", io.StringIO()), mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(cli.cmd_github_app(args), 0)
        c = Config(DataDir(str(d)).ensure()).load()
        self.assertEqual((c["github_client_id"], c["github_app_slug"]), ("Iv23liABCDEFGHIJ1234", "lemmata"))
        self.assertNotIn("0123456789abcdef", str(c))
        self.assertEqual(((d / "hub" / "github_client_secret").stat().st_mode & 0o777), 0o600)
        with mock.patch.object(sys, "stdin", io.StringIO("short\n")), self.assertRaises(SystemExit):
            cli.cmd_github_app(args)
        args.off = True
        with mock.patch("sys.stdout", io.StringIO()):
            cli.cmd_github_app(args)
        c = Config(DataDir(str(d)).ensure()).load()
        self.assertEqual((c["github_client_id"], c["github_app_slug"]), (DEFAULT_CLIENT_ID, None))
        self.assertFalse((d / "hub" / "github_client_secret").exists())


if __name__ == "__main__":
    unittest.main()
