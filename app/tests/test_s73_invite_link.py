"""S73: one invite link that admits whoever opens it while sign-up is invite-only.

    PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p "test_s73_invite_link.py"
"""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_s56_github_app as app  # noqa: E402
from lemmata.hub import cli  # noqa: E402
from lemmata.hub.config import Config, DataDir  # noqa: E402

CODE = "a-test-invite-code-1234"


class InviteLinkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.GitHubAppTest.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        app.GitHubAppTest.tearDownClass.__func__(cls)

    def setUp(self):
        self.hub.cfg.update(signup="invite", allowed_users=[], invite_code=CODE, max_users=50)

    def person(self, name):
        token = "ghu_" + (name.upper() + "token") * 5
        self.fake.accounts[token] = {"login": name, "name": name, "avatar_url": ""}
        return token

    def web(self, token, query=""):
        _s, _b, hd = self.req("GET", "/api/hub/login/github" + query)
        self.assertNotIn("invite", hd["location"])         # the code never goes to GitHub
        u = urlsplit(self.fake.authorize(hd["location"], token))
        return self.req("GET", u.path + "?" + u.query, cookie=hd["set-cookie"].split(";")[0])[2]["location"]

    def device(self, token, body):
        self.fake.issue, self.fake.state = token, "pending"
        _s, r, _ = self.req("POST", "/api/hub/login/start", body)
        self.fake.approve()
        return self.req("GET", "/api/hub/login/poll?flow=" + r["flow"])

    def test_the_link_admits_a_stranger_who_can_then_return_without_it(self):
        t = self.person("frank")
        self.assertEqual(self.web(t), "/?login_error=not_invited")
        self.assertEqual(self.web(t, "?invite=" + CODE), "/")
        self.assertEqual(self.web(t), "/")
        self.hub.cfg.update(invite_code=None)               # ending the link does not lock out people who joined
        self.assertEqual(self.web(t), "/")

    def test_the_sign_in_code_path_takes_the_link_too(self):
        t = self.person("grace")
        self.assertEqual(self.device(t, {})[0], 403)
        self.assertEqual(self.device(t, {"invite": ["x"]})[0], 403)
        self.assertEqual(self.device(t, {"invite": CODE})[1]["state"], "ok")

    def test_wrong_ended_private_and_full_are_refused(self):
        t = self.person("heidi")
        for bad in ("wrong", "", "%ED%95%9C", CODE + "x"):
            self.assertEqual(self.web(t, "?invite=" + bad), "/?login_error=not_invited", bad)
        self.hub.cfg.update(max_users=1)
        self.assertEqual(self.web(t, "?invite=" + CODE), "/?login_error=site_full")
        self.hub.cfg.update(max_users=50, signup="owner")
        self.assertEqual(self.web(t, "?invite=" + CODE), "/?login_error=not_owner")
        self.hub.cfg.update(signup="invite", invite_code=None)
        for q in ("?invite=" + CODE, "?invite=", "?invite=None"):
            self.assertEqual(self.web(t, q), "/?login_error=not_invited", q)
        self.assertIsNone(self.hub.gh.stored("heidi"))

    def test_status_says_invited_without_giving_the_code_away(self):
        self.assertFalse(self.req("GET", "/api/hub/status")[1]["invited"])
        self.assertFalse(self.req("GET", "/api/hub/status?invite=nope")[1]["invited"])
        s, st, _ = self.req("GET", "/api/hub/status?invite=" + CODE)
        self.assertTrue(st["invited"])
        for st in (st, self.req("GET", "/api/hub/status", cookie=self.alice)[1]):
            self.assertNotIn(CODE, str(st))

    def test_the_command_makes_replaces_and_ends_the_link(self):
        from lemmata.cli import main
        d = Path(self.tmp.name) / "Cli"

        def run(*a):
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                main(["hub", "config", "--data", str(d)] + list(a))
            return err.getvalue(), Config(DataDir(str(d)).ensure()).load()["invite_code"]
        self.assertIn("only works on a public site", run("--invite-link", CODE)[0])
        run("--public-url", "https://" + app.PUBLIC)
        out, first = run("--invite-link", "new")
        self.assertIn("https://%s/?invite=%s" % (app.PUBLIC, first), out)
        self.assertNotIn("Restart", out)
        self.assertNotEqual(run("--invite-link", "new")[1], first)
        self.assertEqual(run("--invite-link", CODE)[1], CODE)
        self.assertIsNone(run("--invite-link", "off")[1])
        with self.assertRaises(SystemExit):
            run("--invite-link", "short")


if __name__ == "__main__":
    unittest.main()
