"""S41 (ADR-015): run the venue research with Claude from the Ready to submit? page, without the copy step.

Two ways, and only these (Anthropic's terms for apps built on Claude):
- ClaudeCode: the unmodified `claude` program on this machine, signed in with its owner's own Claude plan. Used only for
  the owner's projects (the hub owner, or the person running Lemmata locally). Lemmata never sees or keeps that sign-in.
- ApiKey: a person's own Anthropic API key, saved on the hub for that person only and billed to that key.
Another person's work never runs on the owner's plan. Whatever Claude proposes still goes through venue.clean (rules) and
waits for the researcher to confirm it."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .engine.venue import GUIDE

MODEL = "claude-opus-5-5"
JOB_STORE = "venue_job.json"
TIMEOUT = 20 * 60               # seconds a run may take
MAX_TURNS = 8                    # API: resumed (pause_turn) requests at most
KEY_RE = re.compile(r"^sk-ant-[A-Za-z0-9_\-]{20,200}$")
CLAUDE_PLACES = ("~/.local/bin/claude", "~/.claude/local/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude")


class ResearchError(Exception):
    pass


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ------------------------------------------------------------------ prompt and answer
def prompt(brief):
    """The task: the same guide an agent reads through MCP, with the paper's facts, and the answer as JSON instead of a tool call."""
    asked = brief.get("asked") or {}
    ctx = {k: brief.get(k) for k in ("asked", "study", "checks", "lemmata_checks", "paper")}
    if brief.get("confirmed"):
        ctx["confirmed_now"] = {k: brief["confirmed"].get(k) for k in ("venue", "track", "year")}
    return (GUIDE.split("\nThen call propose_venue")[0] +
            "\n\nThe researcher targets: %s%s.\n" % (asked.get("venue") or "(not named)", (" (" + asked["track"] + ")") if asked.get("track") else "") +
            "Facts about the paper and the checks Lemmata can run:\n" + json.dumps(ctx, ensure_ascii=False)[:60000] +
            "\n\nYou cannot call propose_venue here. When you have read the venue's pages, answer with ONLY the profile as one JSON "
            "object: {\"venue\": ..., \"track\": ..., \"year\": ..., \"deadline\": ..., \"sources\": [{\"url\", \"title\", \"says\"}], "
            "\"steps\": [{\"id\", \"title\", \"items\": [{\"id\", \"label\", \"requirement\", \"source\", \"check\"}]}]}. No text before or after it.")


def extract(text):
    """The profile object in Claude's answer (bare, fenced, or wrapped as {"profile": ...})."""
    if not isinstance(text, str) or "{" not in text:
        raise ResearchError("Claude answered without a profile.")
    cands = [m.group(1) for m in re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)] + [text]
    dec = json.JSONDecoder()
    best = None
    for c in cands:
        for m in re.finditer(r"\{", c):
            try:
                obj, _end = dec.raw_decode(c, m.start())
            except ValueError:
                continue
            if isinstance(obj, dict) and isinstance(obj.get("profile"), dict):
                obj = obj["profile"]
            if isinstance(obj, dict) and ("steps" in obj or "venue" in obj):
                if best is None or len(json.dumps(obj)) > len(json.dumps(best)):
                    best = obj
        if best is not None:
            return best
    raise ResearchError("Claude's answer had no readable profile.")


# ------------------------------------------------------------------ the two ways to run Claude
def find_claude(configured=None):
    """Path of the `claude` program, or None."""
    for p in ([configured] if configured else []) + [os.environ.get("LEMMATA_CLAUDE_BIN"), shutil.which("claude")] + [str(Path(x).expanduser()) for x in CLAUDE_PLACES]:
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return None


class ClaudeCode:
    """The owner's own Claude Code, run as a program (`claude -p`), with web search and fetch only."""
    name, label = "claude_code", "Claude Code (your plan)"

    def __init__(self, path, runner=subprocess.run):
        self.path, self.runner = path, runner

    def run(self, text):
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}   # the plan's own sign-in
        # an app opened from Finder or launchd has a bare PATH; an npm-installed claude needs node beside it
        env["PATH"] = os.pathsep.join([os.path.dirname(self.path), "/opt/homebrew/bin", "/usr/local/bin", env.get("PATH") or "/usr/bin:/bin"])
        cmd = [self.path, "-p", "--output-format", "json", "--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch,WebFetch",
               "--permission-mode", "dontAsk", "--strict-mcp-config", "--no-session-persistence", "--model", MODEL]
        with tempfile.TemporaryDirectory(prefix="lemmata-research-") as cwd:      # no repository, no CLAUDE.md, nothing to edit
            try:
                r = self.runner(cmd, input=text, capture_output=True, text=True, timeout=TIMEOUT, cwd=cwd, env=env)
            except subprocess.TimeoutExpired:
                raise ResearchError("Claude Code did not finish within %d minutes." % (TIMEOUT // 60))
            except OSError as e:
                raise ResearchError("Claude Code could not start: %s" % e)
        try:
            out = json.loads(r.stdout or "")
        except ValueError:
            out = None
        if not isinstance(out, dict):
            tail = (r.stderr or r.stdout or "").strip()[-300:]
            raise ResearchError("Claude Code gave no answer%s" % (": " + tail if tail else ". Is it signed in? Run `claude` once on this machine."))
        if out.get("is_error") or out.get("subtype") not in (None, "success"):
            raise ResearchError("Claude Code stopped: %s" % str(out.get("result") or out.get("subtype") or "error")[:300])
        return out.get("result") or "", {"cost_usd": out.get("total_cost_usd"), "turns": out.get("num_turns")}


class ApiKey:
    """A person's own Anthropic API key (billed to that key), with Anthropic's web search and fetch."""
    name, label = "api_key", "Claude API (your key)"

    def __init__(self, key, client=None):
        self.key, self.client = key, client

    def _client(self):
        if self.client is not None:
            return self.client
        try:
            import anthropic
        except ImportError:
            raise ResearchError("This server needs the anthropic package to use an API key: pip install 'anthropic>=1.1'.")
        return anthropic.Anthropic(api_key=self.key, max_retries=2, timeout=600.0)

    def run(self, text):
        client = self._client()
        tools = [{"type": "web_search_20260318", "name": "web_search", "max_uses": 15},
                 {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 15}]
        messages = [{"role": "user", "content": text}]
        usage = {"input_tokens": 0, "output_tokens": 0}
        msg = None
        try:
            for _ in range(MAX_TURNS):
                # streaming: a long research turn would otherwise hit request timeouts. fallbacks: a declined request is
                # re-run on Anthropic's recommended fallback model inside the same call.
                with client.beta.messages.stream(model=MODEL, max_tokens=32000, messages=messages, tools=tools,
                                                 output_config={"effort": "high"}, fallbacks="default",
                                                 betas=["server-side-fallback-2026-07-01"]) as stream:
                    msg = stream.get_final_message()
                u = getattr(msg, "usage", None)
                for k in usage:
                    usage[k] += int(getattr(u, k, 0) or 0)
                if msg.stop_reason == "pause_turn":       # a long server-tool turn: send it back so the server continues
                    messages.append({"role": "assistant", "content": msg.content})
                    continue
                break
        except ResearchError:
            raise
        except Exception as e:      # API errors: say which, never the key
            raise ResearchError("The Claude API refused or failed: %s" % scrub(str(e), self.key)[:300])
        if msg is None or msg.stop_reason == "pause_turn":
            raise ResearchError("Claude did not finish its research in %d turns." % MAX_TURNS)
        if msg.stop_reason == "refusal":
            raise ResearchError("Claude declined this request.")
        return "".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text"), usage


def scrub(s, *secrets):
    for x in secrets:
        if x:
            s = s.replace(x, "[key]")
    return re.sub(r"sk-ant-[A-Za-z0-9_\-]+", "[key]", s)


# ------------------------------------------------------------------ keys (one file per person, never shown again)
class Keys:
    def __init__(self, folder):
        self.folder = Path(folder)

    def _path(self, login):
        if not login or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", login):
            raise ResearchError("bad account")
        return self.folder / (login.lower() + ".json")

    def get(self, login):
        try:
            d = json.loads(self._path(login).read_text())
        except (OSError, ValueError, ResearchError):
            return None
        k = d.get("key") if isinstance(d, dict) else None
        return k if isinstance(k, str) and KEY_RE.match(k) else None

    def save(self, login, key):
        key = (key or "").strip() if isinstance(key, str) else ""
        if not KEY_RE.match(key):
            raise ResearchError("That is not an Anthropic API key (it starts with sk-ant-).")
        p = self._path(login)
        p.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(p.parent, 0o700)
        tmp = p.with_suffix(".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps({"key": key, "saved": now_iso()}) + "\n")
        os.replace(tmp, p)

    def remove(self, login):
        try:
            self._path(login).unlink()
        except (FileNotFoundError, ResearchError):
            pass


# ------------------------------------------------------------------ the job (one per project, in the background)
def job(eng):
    j = eng.hub.read_json(JOB_STORE, None)
    return j if isinstance(j, dict) else None


def start(app, backend):
    """Begin a run for the venue the researcher named. -> the job. Raises ResearchError when it cannot start."""
    eng = app.engine
    with app.lock:
        j = job(eng)
        if j and j.get("state") == "running" and time.time() - (j.get("t") or 0) < TIMEOUT + 120:
            raise ResearchError("Claude is already researching this venue.")
        brief = eng.venue_brief()
        if not (brief.get("asked") or {}).get("venue"):
            raise ResearchError("Name the venue first.")
        j = {"state": "running", "backend": backend.name, "label": backend.label, "venue": brief["asked"]["venue"],
             "track": brief["asked"].get("track"), "started": now_iso(), "t": time.time()}
        eng.hub.write_json(JOB_STORE, j)
    text = prompt(brief)

    def work():
        try:
            answer, usage = backend.run(text)
            doc = extract(answer)
            with app.lock:
                eng.propose_venue(doc, by=backend.label)
                eng.hub.write_json(JOB_STORE, dict(j, state="done", finished=now_iso(), usage=usage))
        except Exception as e:      # a bad profile (BadRequest from venue.clean) or a failed run: the page says why
            msg = str(e) if isinstance(e, ResearchError) else "%s: %s" % (type(e).__name__, e)
            with app.lock:
                eng.hub.write_json(JOB_STORE, dict(j, state="failed", finished=now_iso(), error=scrub(msg, getattr(backend, "key", None))[:400]))

    th = threading.Thread(target=work, name="lemmata-research", daemon=True)
    th.start()
    return j, th
