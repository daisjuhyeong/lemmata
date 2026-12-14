"""A local fake GitHub for hub tests: device flow, /user, /user/repos and smart-HTTP git (via `git http-backend`).

Git requests must carry `Authorization: Basic base64(x-access-token:<token>)` or they get 401, so the hub's
per-command auth-header code path is exercised for real. Use one server as both github_api and github_web.
"""
import base64
import json
import os
import re
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

CLIENT_ID = "fake-client-id"
TOKEN = "gho_FAKETOKENfaketokenFAKETOKENfaketoken1234"
USER = {"login": "alice", "name": "Alice Researcher", "avatar_url": "http://example.invalid/a.png"}
def _find_backend():
    """git-http-backend lives in git's exec path: /usr/lib/git-core on Debian/Ubuntu,
    /Library/Developer/CommandLineTools/usr/libexec/git-core on macOS, elsewhere for Homebrew."""
    import shutil, subprocess
    try:
        exec_path = subprocess.run(["git", "--exec-path"], capture_output=True, text=True, check=True).stdout.strip()
        cand = os.path.join(exec_path, "git-http-backend")
        if os.path.exists(cand):
            return cand
    except Exception:
        pass
    return shutil.which("git-http-backend") or "/usr/lib/git-core/git-http-backend"


BACKEND = _find_backend()
GIT_ENV = {"GIT_AUTHOR_NAME": "Alice", "GIT_AUTHOR_EMAIL": "alice@example.com", "GIT_COMMITTER_NAME": "Alice",
           "GIT_COMMITTER_EMAIL": "alice@example.com"}


def _git(cwd, *args):
    env = dict(os.environ, **GIT_ENV)
    subprocess.run(["git", "-c", "init.defaultBranch=main"] + list(args), cwd=str(cwd), env=env, check=True,
                   capture_output=True, stdin=subprocess.DEVNULL)


class FakeGitHub:
    def __init__(self, user=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.user = dict(user or USER)
        self.token = TOKEN
        self.accounts = {}   # extra token -> user (S07 multi-user tests); self.token / self.user stay the default account
        self.issue = None    # token handed out by the next approved device flow (default: self.token)
        self.fail = None     # None | "rate" | "forbidden" | "revoked": how /user and /user/repos answer
        self.expiring = False  # True: the app is set to expiring tokens (8 hours, with a refresh token that works once)
        self.refresh = None    # the refresh token that works now
        self.refreshes = 0
        self.api_calls = 0
        self.repos = []  # /user/repos entries
        self.state = "pending"  # pending | approved | denied | expired
        self.secret = "fake_client_secret_0123456789abcdef"   # S56 web flow: the app's client secret
        self.codes = {}          # one-time code -> {"token", "challenge", "redirect"}
        self.app_repos = None    # S56: set of full names the GitHub App is installed on (None = no app)
        self.web_refresh = {}    # refresh token -> login (web-flow tokens need the client secret to renew)
        self.device_requests = []
        self.git_requests = []  # (path, auth ok)
        self.unauth_git = 0
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.srv.daemon_threads = True
        self.url = "http://127.0.0.1:%d" % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    # --- repos
    def add_repo(self, full_name, files, private=True, pushed_at="2026-11-01T00:00:00Z", description=""):
        owner, name = full_name.split("/")
        bare = self.root / "git" / owner / (name + ".git")
        work = self.root / "work" / owner / name
        bare.mkdir(parents=True)
        work.mkdir(parents=True)
        _git(bare, "init", "--bare", "-q")
        _git(work, "init", "-q")
        _git(work, "remote", "add", "origin", str(bare))
        self.repos.append({"full_name": full_name, "private": private, "default_branch": "main", "pushed_at": pushed_at,
                           "description": description})
        self.commit(full_name, files, "initial")

    def commit(self, full_name, files, msg):
        owner, name = full_name.split("/")
        work = self.root / "work" / owner / name
        for rel, text in files.items():
            p = work / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        _git(work, "add", "-A")
        _git(work, "commit", "-q", "-m", msg)
        _git(work, "push", "-q", "origin", "HEAD:refs/heads/main")

    def push_branch(self, full_name, branch, files, msg, when="2026-11-12T10:00:00+00:00"):
        """S22: a second branch with a later commit."""
        owner, name = full_name.split("/")
        work = self.root / "work" / owner / name
        _git(work, "checkout", "-q", "-B", branch)
        for rel, text in files.items():
            p = work / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        _git(work, "add", "-A")
        env = dict(os.environ, **GIT_ENV, GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when)
        subprocess.run(["git", "commit", "-q", "-m", msg], cwd=work, env=env, check=True, capture_output=True)
        _git(work, "push", "-q", "origin", "HEAD:refs/heads/" + branch)
        _git(work, "checkout", "-q", "main")

    def approve(self):
        self.state = "approved"

    def authorize(self, location, token=None):
        """S56: what github.com does when the person presses Authorize: a one-time code back to the redirect address."""
        from urllib.parse import parse_qs as _pq, urlsplit as _us, urlencode
        q = {k: v[-1] for k, v in _pq(_us(location).query).items()}
        assert q.get("client_id") == CLIENT_ID and q.get("code_challenge_method") == "S256", q
        code = "code_%d" % (len(self.codes) + 1)
        self.codes[code] = {"token": token or self.token, "challenge": q["code_challenge"], "redirect": q["redirect_uri"]}
        return q["redirect_uri"] + "?" + urlencode({"code": code, "state": q["state"]})

    # --- http
    def _handler(self):
        fake = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):
                pass

            def _reply(self, status, obj, headers=None):
                body = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _form(self):
                n = int(self.headers.get("Content-Length") or 0)
                return {k: v[-1] for k, v in parse_qs(self.rfile.read(n).decode()).items()}

            def _who(self):
                a = self.headers.get("Authorization") or ""
                tok = a[7:] if a.startswith("Bearer ") else None
                if tok == fake.token:
                    return fake.user
                return fake.accounts.get(tok)

            def _bearer_ok(self):
                return self._who() is not None

            def _failing(self):
                fake.api_calls += 1
                if fake.fail == "rate":
                    self._reply(403, {"message": "API rate limit exceeded for user"}, {"X-RateLimit-Remaining": "0", "Retry-After": "120"})
                elif fake.fail == "forbidden":
                    self._reply(403, {"message": "Resource protected by organization SAML enforcement"})
                elif fake.fail == "revoked":
                    self._reply(401, {"message": "Bad credentials"})
                else:
                    return False
                return True

            def do_POST(self):
                u = urlsplit(self.path)
                if u.path == "/login/device/code":
                    f = self._form()
                    fake.device_requests.append(f)
                    if f.get("client_id") != CLIENT_ID:
                        return self._reply(200, {"error": "incorrect_client_credentials"})
                    return self._reply(200, {"device_code": "devcode123", "user_code": "WDJB-MJHT",
                                             "verification_uri": fake.url + "/login/device", "expires_in": 900, "interval": 1})
                if u.path == "/login/oauth/access_token":
                    f = self._form()
                    if f.get("code"):      # S56 web flow: code + client secret + PKCE verifier
                        import hashlib as _h
                        c = fake.codes.pop(f["code"], None)
                        ok = c and f.get("client_id") == CLIENT_ID and f.get("client_secret") == fake.secret and f.get("redirect_uri") == c["redirect"] and \
                            base64.urlsafe_b64encode(_h.sha256((f.get("code_verifier") or "").encode()).digest()).decode().rstrip("=") == c["challenge"]
                        if not ok:
                            return self._reply(200, {"error": "bad_verification_code", "error_description": "The code passed is incorrect or expired."})
                        fake.web_refresh["ghr_web_" + c["token"][-6:]] = c["token"]
                        return self._reply(200, {"access_token": c["token"], "expires_in": 28800, "refresh_token": "ghr_web_" + c["token"][-6:],
                                                 "refresh_token_expires_in": 15897600, "token_type": "bearer", "scope": ""})
                    if f.get("grant_type") == "refresh_token" and f.get("refresh_token") in fake.web_refresh:
                        if f.get("client_secret") != fake.secret:
                            return self._reply(200, {"error": "incorrect_client_credentials"})
                        fake.refreshes += 1
                        return self._reply(200, {"access_token": fake.web_refresh[f["refresh_token"]], "expires_in": 28800,
                                                 "refresh_token": f["refresh_token"], "token_type": "bearer"})
                    if f.get("grant_type") == "refresh_token":      # S31: a refresh token works once and brings a new pair
                        if not fake.refresh or f.get("refresh_token") != fake.refresh or f.get("client_id") != CLIENT_ID:
                            return self._reply(200, {"error": "bad_refresh_token", "error_description": "The refresh token passed is incorrect or expired."})
                        fake.refreshes += 1
                        fake.token = "gho_renewed_%d" % fake.refreshes      # the old access token stops working
                        fake.refresh = "ghr_%d" % fake.refreshes
                        return self._reply(200, {"access_token": fake.token, "expires_in": 28800, "refresh_token": fake.refresh,
                                                 "refresh_token_expires_in": 15897600, "token_type": "bearer", "scope": "repo,read:user"})
                    if fake.state == "approved":
                        if fake.expiring:
                            fake.refresh = "ghr_0"
                            return self._reply(200, {"access_token": fake.issue or fake.token, "expires_in": 28800, "refresh_token": fake.refresh,
                                                     "refresh_token_expires_in": 15897600, "token_type": "bearer", "scope": "repo,read:user"})
                        return self._reply(200, {"access_token": fake.issue or fake.token, "token_type": "bearer", "scope": "repo,read:user"})
                    if fake.state == "denied":
                        return self._reply(200, {"error": "access_denied"})
                    if fake.state == "expired":
                        return self._reply(200, {"error": "expired_token"})
                    return self._reply(200, {"error": "authorization_pending"})
                if ".git/" in u.path:
                    return self._git()
                self._reply(404, {"message": "Not Found"})

            def do_GET(self):
                u = urlsplit(self.path)
                if u.path in ("/user", "/user/repos") and self._failing():
                    return
                if u.path == "/user":
                    return self._reply(200, self._who()) if self._bearer_ok() else self._reply(401, {"message": "Bad credentials"})
                if u.path == "/user/installations":      # S56: the GitHub App's installations this person can see
                    if not self._bearer_ok():
                        return self._reply(401, {"message": "Bad credentials"})
                    inst = [{"id": 1, "account": {"login": self._who()["login"]}}] if fake.app_repos is not None else []
                    return self._reply(200, {"total_count": len(inst), "installations": inst})
                if u.path == "/user/installations/1/repositories":
                    if not self._bearer_ok():
                        return self._reply(401, {"message": "Bad credentials"})
                    who = self._who()["login"]
                    mine = [r for r in fake.repos if r["full_name"] in (fake.app_repos or set()) and (r["full_name"].split("/")[0] == who or not r["private"])]
                    return self._reply(200, {"total_count": len(mine), "repositories": mine})
                if u.path == "/user/repos":
                    if not self._bearer_ok():
                        return self._reply(401, {"message": "Bad credentials"})
                    q = parse_qs(u.query)
                    page, per = int(q.get("page", ["1"])[0]), int(q.get("per_page", ["30"])[0])
                    mine = [r for r in fake.repos if r["full_name"].split("/")[0] == self._who()["login"] or not r["private"]]
                    return self._reply(200, mine[(page - 1) * per: page * per])
                m = re.match(r"^/repos/([^/]+)/([^/]+)(/branches|/commits/(.+))?$", u.path)
                if m and ".git" not in u.path:      # S22: repository, its branches, and a branch's last commit
                    if not self._bearer_ok():
                        return self._reply(401, {"message": "Bad credentials"})
                    full = m.group(1) + "/" + m.group(2)
                    meta = next((r for r in fake.repos if r["full_name"] == full), None)
                    bare = fake.root / "git" / m.group(1) / (m.group(2) + ".git")
                    if not meta or not bare.exists():
                        return self._reply(404, {"message": "Not Found"})
                    if not m.group(3):
                        return self._reply(200, meta)
                    heads = subprocess.run(["git", "for-each-ref", "--format=%(refname:short) %(objectname) %(committerdate:iso-strict)", "refs/heads"],
                                           cwd=bare, capture_output=True, text=True).stdout.split("\n")
                    rows = [h.split(" ") for h in heads if h.strip()]
                    if m.group(3) == "/branches":
                        return self._reply(200, [{"name": r[0], "commit": {"sha": r[1]}} for r in rows])
                    hit = next((r for r in rows if r[0] == unquote(m.group(4))), None)
                    return self._reply(200, {"sha": hit[1], "commit": {"committer": {"date": hit[2]}}}) if hit else self._reply(404, {"message": "No commit found"})
                if ".git/" in u.path:
                    return self._git()
                self._reply(404, {"message": "Not Found"})

            def _git(self):
                u = urlsplit(self.path)
                ok = any(self.headers.get("Authorization") == "Basic " + base64.b64encode(("x-access-token:%s" % t).encode()).decode()
                         for t in [fake.token] + list(fake.accounts))
                ok = ok and not getattr(fake, "git_deny", False)      # S29: GitHub answers the API but will not serve the repository
                fake.git_requests.append((u.path, ok))
                if not ok:
                    fake.unauth_git += 1
                    self.send_response(401)
                    self.send_header("WWW-Authenticate", 'Basic realm="fake"')
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                env = {"PATH": os.environ.get("PATH", ""), "GIT_PROJECT_ROOT": str(fake.root / "git"), "GIT_HTTP_EXPORT_ALL": "1",
                       "REQUEST_METHOD": self.command, "PATH_INFO": u.path, "QUERY_STRING": u.query,
                       "CONTENT_TYPE": self.headers.get("Content-Type", ""), "CONTENT_LENGTH": str(len(body)),
                       "REMOTE_USER": "x-access-token", "REMOTE_ADDR": "127.0.0.1"}
                if self.headers.get("Content-Encoding"):
                    env["HTTP_CONTENT_ENCODING"] = self.headers["Content-Encoding"]
                if self.headers.get("Git-Protocol"):
                    env["GIT_PROTOCOL"] = self.headers["Git-Protocol"]
                p = subprocess.run([BACKEND], input=body, env=env, capture_output=True)
                head, _, payload = p.stdout.partition(b"\r\n\r\n")
                status, headers = 200, []
                for line in head.decode("latin-1").split("\r\n"):
                    k, _, v = line.partition(":")
                    if k.lower() == "status":
                        status = int(v.strip().split()[0])
                    elif k:
                        headers.append((k, v.strip()))
                self.send_response(status)
                for k, v in headers:
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        return H
