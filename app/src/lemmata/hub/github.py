"""GitHub sign-in (device flow, and since S56 the web flow with a GitHub App), repo listing and per-command git auth.

The device flow needs no client secret. The web flow ("Sign in with GitHub" -> GitHub -> back to the site) needs the app's
client secret; it is set only on the hub machine (`lemmata hub github-app`) and kept in hub/github_client_secret (0600).
With a GitHub App (`github_app_slug` set) a sign-in reads only the repositories the person chose when installing the app,
with read-only access, instead of the OAuth `repo` scope (ADR-018)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets as _secrets
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .config import read_json, write_private

SCOPE = "repo read:user"
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")


class GitHubError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def scrub(text, *secrets_):
    """Remove tokens (and their base64 auth-header form) from any text before it is logged or returned."""
    text = str(text)
    for s in secrets_:
        if s:
            for form in (s, base64.b64encode(("x-access-token:%s" % s).encode()).decode(), base64.b64encode(("git:%s" % s).encode()).decode()):
                text = text.replace(form, "***")
    text = re.sub(r"(?i)(authorization:\s*(?:basic|bearer|token)\s+)\S+", r"\1***", text)
    text = re.sub(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})", "***", text)
    return text


def git_auth_header(token, user="x-access-token"):
    return "Authorization: Basic " + base64.b64encode(("%s:%s" % (user, token)).encode()).decode()


LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
SCOPE_PUBLIC = "read:user"          # sign in only; public repositories need no token scope
VARIANTS = ("claims", "inbox", "timeline", "ask")
REPO_CACHE_TTL = 120
MAX_FLOWS = 200
WEB_FLOW_TTL = 600                   # a "Sign in with GitHub" round trip must come back within ten minutes
SCOPE_APP = "app"                    # marks a GitHub App sign-in: access is what the app was granted, not an OAuth scope
REFRESH_EARLY = 600                  # renew a sign-in this many seconds before GitHub ends it


class GitHub:
    """GitHub sign-ins. The hub owner's sign-in lives in hub/github.json (as before); every other account in
    hub/users/<login>.json. Each account has its own token, so one person's sign-in never reads another's repos."""

    def __init__(self, data, cfg):
        self.data, self.cfg = data, cfg
        self.flows = {}      # flow id -> {"device_code","interval","expires","scope","expect"}
        self.web_flows = {}  # state -> {"verifier","redirect","expires","expect"} (S56 web flow)
        self._repos = {}     # login -> (time, [repo dicts])
        self._lock = threading.Lock()
        self._rlock = threading.RLock()   # one renewal of a sign-in at a time (a refresh token works once)

    # --- legacy single-flow attribute (tests and old callers)
    @property
    def pending(self):
        return self.flows.get("owner")

    @pending.setter
    def pending(self, v):
        if v is None:
            self.flows.pop("owner", None)
        else:
            self.flows["owner"] = v

    # --- accounts
    def _owner(self):
        return self.cfg.load().get("owner")

    def _is_owner(self, login):
        o = self._owner()
        return login is None or o is None or (o or "").lower() == (login or "").lower()

    def _path(self, login):
        if self._is_owner(login):
            return self.data.github_path
        if not LOGIN_RE.match(login or ""):
            raise GitHubError(400, "bad_request", "bad GitHub login")
        return self.data.hub / "users" / (login.lower() + ".json")

    def stored(self, login=None):
        d = read_json(self._path(login), None)
        return d if isinstance(d, dict) and d.get("token") else None

    def token(self, login=None):
        """The saved token. A sign-in that GitHub ends after a few hours is renewed here, shortly before it runs out."""
        s = self.stored(login)
        if not s:
            return None
        if s.get("refresh") and s.get("expires") and time.time() > s["expires"] - REFRESH_EARLY:
            self.refresh(login)
            s = self.stored(login) or s
        return s["token"]

    @staticmethod
    def _lifetime(r):
        """The expiry part of a token answer. GitHub sends it when the app is set to expiring tokens: the access token then
        lasts eight hours and comes with a refresh token. Empty for a token that does not expire."""
        try:
            if r.get("refresh_token") and r.get("expires_in"):
                now = time.time()
                return {"refresh": r["refresh_token"], "expires": now + int(r["expires_in"]),
                        "refresh_expires": now + int(r["refresh_token_expires_in"]) if r.get("refresh_token_expires_in") else None}
        except (TypeError, ValueError):
            pass
        return {}

    def refresh(self, login=None):
        """Trade the saved refresh token for a new token pair, without the person signing in again.
        -> True (renewed), False (GitHub refused: a new sign-in is needed), None (GitHub could not be asked; try later)."""
        with self._rlock:
            s = self.stored(login)
            if not s or not s.get("refresh"):
                return False
            if time.time() - (s.get("refreshed_at") or 0) < 30:      # another request renewed it a moment ago
                return True
            c = self.cfg.load()
            try:
                form = {"client_id": c["github_client_id"], "grant_type": "refresh_token", "refresh_token": s["refresh"]}
                if s.get("via") == "web":       # only a device-flow token renews without the client secret
                    sec = self.client_secret()
                    if not sec:
                        return False
                    form["client_secret"] = sec
                r = self._http("POST", c["github_web"].rstrip("/") + "/login/oauth/access_token", form)
            except GitHubError:
                return None
            if "access_token" not in r:
                if r.get("error") == "bad_refresh_token":                # used up, or unused for six months
                    self._patch(login, needs_reauth=True, refresh=None)
                    return False
                return None
            life = self._lifetime(r) or {"refresh": None, "expires": None, "refresh_expires": None}
            self._patch(login, token=r["access_token"], needs_reauth=False, refreshed_at=time.time(), refreshes=(s.get("refreshes") or 0) + 1, **life)
            return True

    def save(self, token, user, scope=None, login=None, life=None):
        login = login or user.get("login")
        old = read_json(self._path(login), None) or {}
        rec = {"token": token, "login": user.get("login"), "name": user.get("name"), "avatar_url": user.get("avatar_url"),
               "scope": scope or old.get("scope") or SCOPE, "created": old.get("created") or time.strftime("%Y-%m-%dT%H:%M:%S%z"),
               "variant": old.get("variant") or self._next_variant(), "view": old.get("view"), "needs_reauth": False,
               "signed_in": time.time(), "refreshes": 0}
        rec.update(life or {})
        write_private(self._path(login), json.dumps(rec, indent=1) + "\n")
        self._repos.pop((login or "").lower(), None)

    def _patch(self, login, **kw):
        d = read_json(self._path(login), None)
        if isinstance(d, dict):
            d.update(kw)
            write_private(self._path(login), json.dumps(d, indent=1) + "\n")

    def logout(self, login=None):
        try:
            self._path(login).unlink()
        except FileNotFoundError:
            pass
        self.pending = None
        self._repos.pop((login or self._owner() or "").lower(), None)

    def user_public(self, login=None):
        s = self.stored(login)
        if not s:
            return None
        return {"login": s.get("login"), "name": s.get("name"), "avatar_url": s.get("avatar_url"), "private_repos": "repo" in (s.get("scope") or SCOPE).split() or s.get("scope") == SCOPE_APP,
                "needs_reauth": bool(s.get("needs_reauth")), "variant": s.get("variant"), "view": s.get("view"),
                # S31: does GitHub end this sign-in by itself, and does the hub renew it? (answers "why must I sign in again")
                "expires": bool(s.get("expires")), "renews": bool(s.get("refresh")), "renewed": int(s.get("refreshes") or 0),
                "signed_in": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(s["signed_in"])) if s.get("signed_in") else None}

    def logins(self):
        out = []
        o = read_json(self.data.github_path, None)
        if isinstance(o, dict) and o.get("login"):
            out.append(o["login"])
        d = self.data.hub / "users"
        if d.is_dir():
            for f in sorted(d.glob("*.json")):
                u = read_json(f, None)
                if isinstance(u, dict) and u.get("login"):
                    out.append(u["login"])
        return out

    def _next_variant(self):
        """A/B assignment: the least-used start view so far (ties in a fixed order), so groups stay balanced."""
        n = dict.fromkeys(VARIANTS, 0)
        for f in [self.data.github_path] + (sorted((self.data.hub / "users").glob("*.json")) if (self.data.hub / "users").is_dir() else []):
            v = (read_json(f, None) or {}).get("variant")
            if v in n:
                n[v] += 1
        return min(VARIANTS, key=lambda v: n[v])

    def set_view(self, login, view):
        if view not in VARIANTS:
            raise GitHubError(400, "bad_request", "view must be one of %s" % ", ".join(VARIANTS))
        self._patch(login, view=view)

    # --- http
    def _http(self, method, url, form=None, token=None, timeout=20, login=False, _renew=True):
        data = urllib.parse.urlencode(form).encode() if form is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", "lemmata-hub")
        if token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            hd = e.headers or {}
            try:
                msg = (json.loads(e.read().decode("utf-8", "replace") or "{}").get("message") or "")[:200]
            except (ValueError, OSError):
                msg = ""
            if token and e.code == 401:
                if login is not False:
                    if _renew and self.refresh(login) is True:      # the token ran out; the hub renewed it, so ask again
                        return self._http(method, url, form=form, token=self.stored(login)["token"], timeout=timeout, login=login, _renew=False)
                    self._patch(login, needs_reauth=True)
                raise GitHubError(401, "github_token_invalid", "GitHub no longer accepts the saved sign-in. Reconnect GitHub to continue.")
            if token and e.code in (403, 429):
                limited = e.code == 429 or hd.get("X-RateLimit-Remaining") == "0" or hd.get("Retry-After") or "rate limit" in msg.lower()
                if limited:
                    wait = hd.get("Retry-After")
                    if not wait and hd.get("X-RateLimit-Reset", "").isdigit():
                        wait = str(max(0, int(hd["X-RateLimit-Reset"]) - int(time.time())))
                    mins = max(1, (int(wait) + 59) // 60) if wait and wait.isdigit() else None
                    raise GitHubError(429, "github_rate_limited", "GitHub is limiting requests right now. Try again in %s." %
                                      ("about %d minute%s" % (mins, "" if mins == 1 else "s") if mins else "a few minutes"))
                raise GitHubError(403, "github_forbidden", "GitHub refused this request%s Your sign-in is still valid." %
                                  (": %s." % scrub(msg, token).rstrip(".") if msg else "."))
            raise GitHubError(502, "github_error", "GitHub answered HTTP %d" % e.code)
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise GitHubError(502, "github_unreachable", "Could not reach GitHub: %s" % scrub(getattr(e, "reason", e), token))

    # --- S56: GitHub App and the web flow
    def client_secret(self):
        try:
            v = (self.data.hub / "github_client_secret").read_text(encoding="utf-8").strip()
        except OSError:
            return None
        return v or None

    def set_client_secret(self, value):
        p = self.data.hub / "github_client_secret"
        if not value:
            try:
                p.unlink()
            except FileNotFoundError:
                pass
            return
        write_private(p, value.strip() + "\n")

    def app_slug(self):
        v = self.cfg.load().get("github_app_slug")
        return v if isinstance(v, str) and re.match(r"^[a-z0-9][a-z0-9-]{0,62}$", v) else None

    def install_url(self):
        """Where a person chooses which repositories the GitHub App may read (None without an app)."""
        slug = self.app_slug()
        return "%s/apps/%s/installations/new" % (self.cfg.load()["github_web"].rstrip("/"), slug) if slug else None

    def web_ready(self):
        return bool(self.cfg.load().get("github_client_id")) and bool(self.client_secret())

    def web_start(self, redirect, expect=None, invite=None):
        """-> (state, the GitHub URL to send the browser to). PKCE (S256) plus a one-time state bound to the browser."""
        if not self.web_ready():
            raise GitHubError(404, "no_web_login", "This site has no GitHub App secret set. Use the sign-in code instead.")
        now = time.time()
        with self._lock:
            for k in [k for k, v in self.web_flows.items() if v["expires"] < now]:
                self.web_flows.pop(k, None)
            if len(self.web_flows) >= MAX_FLOWS:
                raise GitHubError(429, "busy", "Too many sign-ins are in progress. Try again in a minute.")
            state = _secrets.token_urlsafe(24)
            verifier = _secrets.token_urlsafe(48)
            self.web_flows[state] = {"verifier": verifier, "redirect": redirect, "expires": now + WEB_FLOW_TTL, "expect": expect, "invite": invite}
        c = self.cfg.load()
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        q = {"client_id": c["github_client_id"], "redirect_uri": redirect, "state": state,
             "code_challenge": challenge, "code_challenge_method": "S256", "allow_signup": "true"}
        if not self.app_slug():
            q["scope"] = SCOPE        # an OAuth app asks for scopes; a GitHub App's access is set by its installation
        if expect:
            q["login"] = expect
        return state, "%s/login/oauth/authorize?%s" % (c["github_web"].rstrip("/"), urllib.parse.urlencode(q))

    def web_finish(self, state, code):
        """Trade GitHub's one-time code for a token. -> {"login", "user"}. Raises GitHubError (403 when not admitted)."""
        with self._lock:
            p = self.web_flows.pop(state, None) if isinstance(state, str) else None
        if not p or time.time() > p["expires"]:
            raise GitHubError(400, "login_expired", "That sign-in link has expired. Start again.")
        if not isinstance(code, str) or not code or len(code) > 200:
            raise GitHubError(400, "bad_request", "GitHub did not send a sign-in code.")
        c = self.cfg.load()
        r = self._http("POST", c["github_web"].rstrip("/") + "/login/oauth/access_token",
                       {"client_id": c["github_client_id"], "client_secret": self.client_secret() or "", "code": code,
                        "redirect_uri": p["redirect"], "code_verifier": p["verifier"]})
        if "access_token" not in r:
            raise GitHubError(502, "github_error", "GitHub did not accept the sign-in: %s" % scrub(r.get("error_description") or r.get("error") or "no token"))
        token = r["access_token"]
        u = self._http("GET", c["github_api"].rstrip("/") + "/user", token=token)
        login = u.get("login") or ""
        if not LOGIN_RE.match(login):
            raise GitHubError(502, "github_error", "GitHub did not return a user name")
        if p.get("expect") and p["expect"].lower() != login.lower():
            raise GitHubError(403, "wrong_account", "You approved as %s, but this session belongs to %s." % (login, p["expect"]))
        self._admit(login, c, p.get("invite"))
        if not c.get("owner"):
            self.cfg.update(owner=login)
        life = self._lifetime(r)
        life["via"] = "web"
        self.save(token, u, scope=SCOPE_APP if self.app_slug() else (r.get("scope") or SCOPE).replace(",", " "), login=login, life=life)
        return {"login": login, "user": self.user_public(login)}

    def _app_repos(self, token, login):
        """Repositories this person reaches through the GitHub App: their installations, then each one's repositories."""
        api = self.cfg.load()["github_api"].rstrip("/")
        out = []
        inst = self._http("GET", "%s/user/installations?per_page=100" % api, token=token, login=login)
        for i in (inst.get("installations") or [])[:20] if isinstance(inst, dict) else []:
            iid = i.get("id")
            if not isinstance(iid, int):
                continue
            for page in range(1, 6):
                d = self._http("GET", "%s/user/installations/%d/repositories?per_page=100&page=%d" % (api, iid, page), token=token, login=login)
                items = d.get("repositories") if isinstance(d, dict) else None
                if not isinstance(items, list):
                    break
                out += items
                if len(items) < 100:
                    break
        seen, uniq = set(), []
        for r in out:
            if r.get("full_name") and r["full_name"] not in seen:
                seen.add(r["full_name"])
                uniq.append(r)
        return uniq

    # --- device flow
    def start(self, flow="owner", private=True, expect=None, invite=None):
        c = self.cfg.load()
        if not c.get("github_client_id"):
            raise GitHubError(409, "no_client_id", "No GitHub client id configured (lemmata hub config --github-client-id).")
        now = time.time()
        with self._lock:
            for k in [k for k, v in self.flows.items() if v["expires"] < now]:
                self.flows.pop(k, None)
            if len(self.flows) >= MAX_FLOWS and flow not in self.flows:
                raise GitHubError(429, "busy", "Too many sign-ins are in progress. Try again in a minute.")
        scope = SCOPE if private else SCOPE_PUBLIC
        r = self._http("POST", c["github_web"].rstrip("/") + "/login/device/code", {"client_id": c["github_client_id"], "scope": scope})
        if "device_code" not in r:
            raise GitHubError(502, "github_error", "GitHub did not return a device code: %s" % scrub(r.get("error_description") or r.get("error") or ""))
        self.flows[flow] = {"device_code": r["device_code"], "interval": int(r.get("interval", 5)), "expires": time.time() + int(r.get("expires_in", 900)),
                            "scope": scope, "expect": expect, "invite": invite}
        return {"user_code": r["user_code"], "verification_uri": r["verification_uri"],
                "expires_in": int(r.get("expires_in", 900)), "interval": int(r.get("interval", 5))}

    def invited(self, code):
        """True when `code` is the one in the owner's invite link (S73), and the site takes invited people at all."""
        c = self.cfg.load()
        want = c.get("invite_code")
        return bool(c.get("signup") == "invite" and isinstance(want, str) and want and isinstance(code, str)
                    and hmac.compare_digest(code.encode("utf-8"), want.encode("utf-8")))

    def _admit(self, login, c, invite=None):
        """Who may have an account. owner: only the hub owner (private hub). invite: owner + allowed_users + whoever came
        through the invite link. open: anyone. New accounts stop at max_users."""
        owner, mode = c.get("owner"), c.get("signup", "owner")
        if not owner or owner.lower() == login.lower():
            return
        if mode == "owner":
            raise GitHubError(403, "not_owner", "This hub belongs to GitHub user %s." % owner)
        if self.stored(login):
            return
        if mode == "invite" and login.lower() not in [u.lower() for u in c.get("allowed_users") or []] and not self.invited(invite):
            raise GitHubError(403, "not_invited", "This Lemmata site is invite-only. Ask %s to add your GitHub name (%s)." % (owner, login))
        if len(self.logins()) >= int(c.get("max_users", 50)):
            raise GitHubError(403, "site_full", "This Lemmata site has reached its user limit. Ask %s for a place." % owner)

    def poll(self, flow="owner"):
        """{"state": pending|ok|denied|expired|error, "user"?, "login"?}. Raises GitHubError(403) when the account is not admitted."""
        p = self.flows.get(flow)
        if not p:
            if flow == "owner" and self.stored():
                return {"state": "ok", "user": self.user_public(), "login": self.stored().get("login")}
            return {"state": "error", "message": "no sign-in in progress"}
        if time.time() > p["expires"]:
            self.flows.pop(flow, None)
            return {"state": "expired"}
        c = self.cfg.load()
        r = self._http("POST", c["github_web"].rstrip("/") + "/login/oauth/access_token",
                       {"client_id": c["github_client_id"], "device_code": p["device_code"],
                        "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        err = r.get("error")
        if err in ("authorization_pending", None) and "access_token" not in r:
            return {"state": "pending"}
        if err == "slow_down":
            p["interval"] = int(r.get("interval", p["interval"] + 5))
            return {"state": "pending", "interval": p["interval"]}
        if err == "access_denied":
            self.flows.pop(flow, None)
            return {"state": "denied"}
        if err == "expired_token":
            self.flows.pop(flow, None)
            return {"state": "expired"}
        if err or "access_token" not in r:
            self.flows.pop(flow, None)
            return {"state": "error", "message": scrub(r.get("error_description") or err or "unknown error")}
        token = r["access_token"]
        u = self._http("GET", c["github_api"].rstrip("/") + "/user", token=token)
        login = u.get("login") or ""
        self.flows.pop(flow, None)
        if not LOGIN_RE.match(login):
            return {"state": "error", "message": "GitHub did not return a user name"}
        if p.get("expect") and p["expect"].lower() != login.lower():
            raise GitHubError(403, "wrong_account", "You approved as %s, but this session belongs to %s. Sign in to GitHub as %s and try again."
                              % (login, p["expect"], p["expect"]))
        self._admit(login, c, p.get("invite"))
        if not c.get("owner"):
            self.cfg.update(owner=login)
        self.save(token, u, scope=SCOPE_APP if self.app_slug() else p.get("scope"), login=login, life=dict(self._lifetime(r), via="device"))
        return {"state": "ok", "user": self.user_public(login), "login": login}

    def check(self, login=None):
        """Ask GitHub whether the saved sign-in still works. -> True/False, or None when GitHub could not be asked."""
        token = self.token(login)
        if not token:
            return False
        try:
            self._http("GET", self.cfg.load()["github_api"].rstrip("/") + "/user", token=token, login=login)
        except GitHubError as e:
            return False if e.code == "github_token_invalid" else None
        if (self.stored(login) or {}).get("needs_reauth"):
            self._patch(login, needs_reauth=False)
        return True

    # --- repos
    def branches(self, repo, login=None):
        """Branch names of one repository, most recently pushed first (default branch marked). For the New project form."""
        token = self.token(login)
        if not token:
            raise GitHubError(409, "not_signed_in", "Sign in with GitHub first.")
        if not re.match(r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}$", repo or ""):
            raise GitHubError(400, "bad_request", "repo must be owner/name")
        api = self.cfg.load()["github_api"].rstrip("/")
        try:
            meta = self._http("GET", "%s/repos/%s" % (api, repo), token=token, login=login)
        except GitHubError as e:
            if e.message.endswith("HTTP 404"):
                raise GitHubError(404, "repo_not_found", "GitHub has no repository %s that you can read." % repo)
            raise
        default = (meta or {}).get("default_branch") if isinstance(meta, dict) else None
        out = []
        for page in range(1, 4):
            items = self._http("GET", "%s/repos/%s/branches?%s" % (api, repo, urllib.parse.urlencode({"per_page": 100, "page": page})), token=token, login=login)
            if not isinstance(items, list):
                break
            out += [{"name": b.get("name"), "sha": ((b.get("commit") or {}).get("sha") or "")[:7]} for b in items if b.get("name")]
            if len(items) < 100:
                break
        # newest first: one request per branch for its date would be slow, so ask for the last commit dates in one go
        dates = {}
        try:
            for c in out[:30]:
                d = self._http("GET", "%s/repos/%s/commits/%s" % (api, repo, urllib.parse.quote(c["name"], safe="")), token=token, login=login)
                dates[c["name"]] = (((d or {}).get("commit") or {}).get("committer") or {}).get("date") or ""
        except GitHubError:
            pass
        for c in out:
            c["date"] = dates.get(c["name"], "")
            c["default"] = c["name"] == default
        out.sort(key=lambda c: c["date"], reverse=True)
        return {"repo": repo, "default": default, "branches": out}

    def repos(self, q="", login=None, refresh=False):
        token = self.token(login)
        if not token:
            raise GitHubError(409, "not_signed_in", "Sign in with GitHub first.")
        key = (login or self._owner() or "").lower()
        hit = self._repos.get(key)
        if hit and not refresh and time.time() - hit[0] < REPO_CACHE_TTL:
            out = hit[1]
        else:
            api = self.cfg.load()["github_api"].rstrip("/")
            out = []
            if (self.stored(login) or {}).get("scope") == SCOPE_APP:
                out = self._app_repos(token, login)
            for page in range(1, 6) if (self.stored(login) or {}).get("scope") != SCOPE_APP else ():
                url = "%s/user/repos?%s" % (api, urllib.parse.urlencode({"affiliation": "owner,collaborator,organization_member",
                                                                          "sort": "pushed", "per_page": 100, "page": page}))
                items = self._http("GET", url, token=token, login=login)
                if not isinstance(items, list):
                    break
                out += items
                if len(items) < 100:
                    break
            self._repos[key] = (time.time(), out)
        q = (q or "").strip().lower()
        res = [{"full_name": r.get("full_name"), "private": bool(r.get("private")), "default_branch": r.get("default_branch"),
                "pushed_at": r.get("pushed_at"), "description": r.get("description")} for r in out if r.get("full_name")]
        if q:
            res = [r for r in res if q in r["full_name"].lower() or q in (r["description"] or "").lower()]
        res.sort(key=lambda r: r["pushed_at"] or "", reverse=True)
        out = {"repos": res}
        if (self.stored(login) or {}).get("scope") == SCOPE_APP:
            out["install_url"] = self.install_url()      # "Choose which repositories Lemmata can read" on GitHub
        return out
