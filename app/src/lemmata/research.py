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
import secrets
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
WIKI_TIMEOUT = 50 * 60          # S59: building a whole project's wiki reads many files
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
# S64 (2026-12-15: a hub update restarted the hub mid wiki build, and the job said "running" for 50 more minutes):
# a job runs in a thread of the process that started it, so a job another process started is over.
BOOT = secrets.token_hex(8)


def _alive(j):
    """A running job from an earlier process (or from before jobs carried this mark) was cut off: say so."""
    if isinstance(j, dict) and j.get("state") == "running" and j.get("boot") != BOOT:
        j = dict(j, state="failed", error="Interrupted: the hub restarted while Claude was working. Start it again.", interrupted=True)
    return j


def job(eng):
    j = eng.hub.read_json(JOB_STORE, None)
    return _alive(j) if isinstance(j, dict) else None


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
             "track": brief["asked"].get("track"), "started": now_iso(), "t": time.time(), "boot": BOOT}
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


# ================================================================== S42: the other proposal steps (ADR-015, extended)
# Claude works through Lemmata's own MCP tools for THIS project only: every read tool, plus the one proposal tool of the
# task. Proposals still go through the engine's rules and wait for the researcher to confirm, as when pasted by hand.
READ_TOOLS = ("explain", "findings", "node", "search", "claims", "timeline", "experiments", "setup", "todo", "trail", "sessions", "runs",
              "tasks", "notation", "project_brief", "project_map", "study", "key_numbers", "survey_brief", "venue_brief", "baselines",
              "latex", "hypotheses", "confound_brief", "experiment_brief", "review_points", "soundness_brief", "feedback_trace", "wiki_brief", "wiki_page", "challenge_brief", "topics_brief")
AUTONOMY = ("\n\nYou run inside Lemmata with no person watching: do not ask questions, and do not edit or run anything. Use the "
            "project name \"this\" in every Lemmata tool call. When you are done, answer with two or three sentences: what you "
            "proposed, and what the researcher should check before confirming it.")


def _p_survey(a):
    return ("Call survey_brief with page=1 and read every page until next_page is empty. Then, following the guide in survey_brief, "
            "re-organise the survey: its thesis, its research questions with their answers, its key claims (each with short exact quotes, "
            "the cite keys behind it and the taxonomy categories it is about) and its taxonomy (axes, categories with definitions, and the "
            "models in each). Submit it with propose_survey_map. If the checker drops anything, fix it and propose again.")


def _p_baselines(a):
    one = a.get("name")
    return ("Call baselines with brief=true, then fill in %s. Read the paper that introduced each baseline and its repository yourself, on "
            "the web. Give the paper's title, authors, year, venue, link and PDF link; the code link; the idea in one or two sentences of "
            "your own; where it falls short; and the numbers the paper reports on this project's datasets, with the table they are printed "
            "in. Leave out what you cannot find. Then call propose_baselines." % ("the card of " + one if one else "every baseline that is missing something"))


def _p_numbers(a):
    return ("Call key_numbers with brief=true, read the report and the result files, then propose_numbers. For a number the report quotes "
            "that no committed file stores, say so with \"gap\". Fix whatever the checker drops and propose again.")


def _p_map(a):
    return ("Call project_brief (every part), read the paper and code files it names, then propose_map. If this work extends the linked "
            "paper, set base (the original method) and goal (the new target). Fix whatever the checker drops and propose again.")


def _p_plan(a):
    return ("Plan the next experiment for the %s \"%s\": call experiment_brief with that target, open the scripts and settings it names, "
            "then call propose_experiments with up to three options, each as a structured spec in the format experiment_brief gives. "
            "Plan only." % (a.get("what") or "claim", a["target"]))


def _p_latex(a):
    rq = a.get("request")
    return (("Call Lemmata's latex tool with request=%s, write it from that brief only, and hand it in with submit_latex." % rq) if rq else
            "Call Lemmata's latex tool for the open requests, write each one from its brief only, and hand each in with submit_latex.") + \
        " Copy every number exactly."


def _p_reviews(a):
    return ("Call review_points with page=1 and read every page until next_page is empty; open the paper files themselves when you "
            "can. Then, following its guide, call propose_review_plan with a kind, an action, the places in the paper and a short reply "
            "draft for every open point. Fix whatever the checker drops and propose again.")


def _p_sound(a):
    return ("Call soundness_brief with page=1 and read every page until next_page is empty; open the paper files themselves when you "
            "can. Then, following its guide, report statements that contradict each other and places where the argument does not follow "
            "with propose_soundness (an empty list when you are not sure of any). Fix whatever the checker drops and propose again.")


def _p_trace(a):
    return ("First group each review's parts into issues (see the guide's last section) and send them with propose_trace's 'issues'; "
            "then call feedback_trace with page=1 again (point ids change) and read every page until next_page is empty; open the code and settings files it lists "
            "and the paper files themselves, and read the research wiki pages listed under each point with wiki_page. Then, following "
            "its guide, call propose_trace with a verdict on each point's premises (from the wiki and the files behind it), the places the rules missed for each "
            "point and, where the researcher wrote a plan, notes on where that plan falls short. Do not write a plan or a fix. Fix "
            "whatever the checker drops and propose again.")


def _p_challenge(a):
    one = a.get("target")
    return ("Call challenge_brief%s and read the researcher's answers; open the paper and code files when you need to check a statement. "
            "Then, following its guide, call propose_challenge with the follow-up questions the reviewer could ask after reading each answer. "
            "Questions only: never rewrite the answer or suggest wording." % ((" with point=%s" % one) if one else ""))


def _p_topics(a):
    return ("Call topics_brief. Following its guide, " + ("compare the replies with each other and call propose_topics with 'differences' only. "
            if a.get("target") == "differences" else "sort every reviewer comment into topics, restate each ask in one plain sentence, and call propose_topics; add "
            "'differences' too when replies are listed. ") +
            "Open the paper or code only when a comment cannot be understood without it. Restate and compare only: never write a position, a "
            "reply or wording for one. Fix whatever the checker drops and propose again.")


def _p_wiki(a):
    return ("Keep this project's research wiki. Call wiki_brief with page=1, then every further page until next_page is empty. "
            "Open the files the stale pages and candidates point at (absolute paths; also the source location folders) and read them. "
            "Then do the work wiki_brief describes, following its SCHEMA exactly: every fact cited as [src:ID], quotes word for word, "
            "numbers copied. Submit pages with propose_wiki_pages in batches of up to 20. Fix whatever it refuses or flags and propose "
            "those pages again. Do not rewrite pages that are not stale.")


TASKS = {      # id -> (what the page calls it, proposal tool, needs the web, prompt, required argument)
    "survey_map": ("Survey claims and taxonomy", "propose_survey_map", False, _p_survey, None),
    "baselines": ("Baseline cards", "propose_baselines", True, _p_baselines, None),
    "numbers": ("Key numbers", "propose_numbers", False, _p_numbers, None),
    "map": ("Project map", "propose_map", False, _p_map, None),
    "plan": ("Next experiment", "propose_experiments", False, _p_plan, "target"),
    "latex": ("LaTeX", "submit_latex", False, _p_latex, None),
    "reviews": ("Plan for the reviews", "propose_review_plan", False, _p_reviews, None),        # S49
    "soundness": ("Contradictions and flow", "propose_soundness", False, _p_sound, None),       # S49
    "trace": ("Where the feedback lands", "propose_trace", False, _p_trace, None),               # S58
    "wiki": ("Research wiki", "propose_wiki_pages", False, _p_wiki, None),                     # S59
    "challenge": ("Questions on your reply", "propose_challenge", False, _p_challenge, None),     # S71
    "topics": ("Topics across reviewers", "propose_topics", False, _p_topics, None),             # S74
}


def task_prompt(task, arg):
    return TASKS[task][3](arg) + AUTONOMY


class _Locked:
    """Engine proxy: every call runs under the project's lock, as the HTTP routes do."""

    def __init__(self, app):
        self._app = app

    def __getattr__(self, name):
        attr = getattr(self._app.engine, name)
        if not callable(attr):
            return attr

        def call(*a, **kw):
            with self._app.lock:
                return attr(*a, **kw)
        return call


class JobCtx:
    """The MCP context of one run: one project, a fixed set of tools, and a count of proposals made."""

    def __init__(self, app, task, pid=None):
        self.app, self.task, self.pid = app, task, pid
        self.allowed = set(READ_TOOLS) | {TASKS[task][1]}
        self.write_lock = threading.RLock()
        self.device, self.user = "Claude", None
        self.wrote = 0

    def list_projects(self):
        with self.app.lock:
            return [{"id": "this", "name": self.app.engine.project()["name"]}]

    def resolve(self, project):
        return "this", _Locked(self.app)

    def sync(self, pid):
        raise ResearchError("not available here")

    def call(self, name, args):
        """One tool call -> (text, is_error). Only the allowed tools; a proposal that went through is counted."""
        from . import mcp
        if name not in self.allowed:
            return "Tool %s is not available in this run." % name, True
        args = dict(args or {}, project="this")
        res = mcp._call_tool(self, name, args)
        text = "\n".join(c.get("text", "") for c in res.get("content", []))
        if not res.get("isError") and name == TASKS[self.task][1]:
            self.wrote += 1
        return text, bool(res.get("isError"))


TOKENS = {}      # one-time bearer token of a running Claude Code job -> its JobCtx (the MCP endpoint below)


def mcp_endpoint(raw, token, pid=None):
    """Lemmata's MCP for a running job: only that job's project and tools. -> (status, body) or None (unknown token)."""
    from . import mcp
    ctx = TOKENS.get(token or "")
    if ctx is None or (pid is not None and ctx.pid != pid):
        return None
    try:
        req = json.loads(raw)
    except ValueError:
        return mcp.handle(raw, ctx)
    if isinstance(req, dict) and req.get("method") == "tools/call":
        p = req.get("params") or {}
        name = p.get("name")
        if name not in ctx.allowed:
            return 200, json.dumps({"jsonrpc": "2.0", "id": req.get("id"), "result": {"content": [{"type": "text", "text": "Tool %s is not available in this run." % name}], "isError": True}})
        p["arguments"] = dict(p.get("arguments") or {}, project="this")
        status, body = mcp.handle(req, ctx)
        if body and name == TASKS[ctx.task][1] and '"isError":false' in body:
            ctx.wrote += 1
        return status, body
    status, body = mcp.handle(req, ctx)
    if isinstance(req, dict) and req.get("method") == "tools/list" and body:
        d = json.loads(body)
        d["result"]["tools"] = [t for t in d["result"]["tools"] if t["name"] in ctx.allowed]
        body = json.dumps(d, ensure_ascii=False)
    return status, body


def _api_tools(ctx):
    from . import mcp
    out = []
    for t in mcp._tool_list():
        if t["name"] in ctx.allowed:
            sch = json.loads(json.dumps(t["inputSchema"]))
            sch.get("properties", {}).pop("project", None)
            if "required" in sch:
                sch["required"] = [r for r in sch["required"] if r != "project"]
            out.append({"name": t["name"], "description": (t.get("description") or "")[:4000], "input_schema": sch})
    return out


def _agent_cc(self, text, ctx, mcp_url, token, web):
    # files or the web, never both in one run: what a run reads from the project cannot be sent out to a web page
    tools = ["WebSearch", "WebFetch"] if web else ["Read", "Grep", "Glob"]
    allow = tools + ["mcp__lemmata__" + n for n in sorted(ctx.allowed)]
    extra = [] if web else [d for d in getattr(ctx, "extra_dirs", []) if d and os.path.isdir(d)]      # S59: source locations, read only
    conf = json.dumps({"mcpServers": {"lemmata": {"type": "http", "url": mcp_url, "headers": {"Authorization": "Bearer " + token}}}})
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    env["PATH"] = os.pathsep.join([os.path.dirname(self.path), "/opt/homebrew/bin", "/usr/local/bin", env.get("PATH") or "/usr/bin:/bin"])
    cmd = [self.path, "-p", "--output-format", "json", "--tools", ",".join(tools), "--allowedTools", ",".join(allow),
           "--permission-mode", "dontAsk", "--mcp-config", conf, "--strict-mcp-config", "--setting-sources", "user",
           "--no-session-persistence", "--model", MODEL] + [x for d in extra for x in ("--add-dir", d)]
    root = str(getattr(ctx.app.engine, "root", "") or tempfile.gettempdir())
    try:
        r = self.runner(cmd, input=text, capture_output=True, text=True, timeout=getattr(ctx, "timeout", TIMEOUT), cwd=root, env=env)
    except subprocess.TimeoutExpired:
        raise ResearchError("Claude Code did not finish within %d minutes." % (getattr(ctx, "timeout", TIMEOUT) // 60))
    except OSError as e:
        raise ResearchError("Claude Code could not start: %s" % e)
    try:
        out = json.loads(r.stdout or "")
    except ValueError:
        out = None
    if not isinstance(out, dict):
        tail = scrub((r.stderr or r.stdout or "").strip()[-300:], token)
        raise ResearchError("Claude Code gave no answer%s" % (": " + tail if tail else ". Is it signed in? Run `claude` once on this machine."))
    if out.get("is_error") or out.get("subtype") not in (None, "success"):
        raise ResearchError("Claude Code stopped: %s" % scrub(str(out.get("result") or out.get("subtype") or "error"), token)[:300])
    return out.get("result") or "", {"cost_usd": out.get("total_cost_usd"), "turns": out.get("num_turns")}


def _agent_api(self, text, ctx, web):
    client = self._client()
    tools = _api_tools(ctx) + ([{"type": "web_search_20260318", "name": "web_search", "max_uses": 20},
                                {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": 20}] if web else [])
    messages = [{"role": "user", "content": text}]
    usage = {"input_tokens": 0, "output_tokens": 0}
    msg = None
    try:
        for _ in range(AGENT_TURNS):
            with client.beta.messages.stream(model=MODEL, max_tokens=32000, messages=messages, tools=tools, output_config={"effort": "high"},
                                             fallbacks="default", betas=["server-side-fallback-2026-07-01"]) as stream:
                msg = stream.get_final_message()
            u = getattr(msg, "usage", None)
            for k in usage:
                usage[k] += int(getattr(u, k, 0) or 0)
            if msg.stop_reason == "refusal":
                raise ResearchError("Claude declined this request.")
            if msg.stop_reason == "pause_turn":
                messages.append({"role": "assistant", "content": msg.content})
                continue
            calls = [b for b in msg.content if getattr(b, "type", "") == "tool_use"]
            if not calls:
                break
            if msg.stop_reason == "max_tokens":
                raise ResearchError("Claude's answer was cut off; try again.")
            messages.append({"role": "assistant", "content": msg.content})
            results = []
            for b in calls:
                if not isinstance(b.input, dict):
                    out, err = "The tool input was not a JSON object; send it again.", True
                else:
                    out, err = ctx.call(b.name, b.input)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out[:60000], "is_error": err})
            messages.append({"role": "user", "content": results})
        else:
            raise ResearchError("Claude did not finish in %d turns." % AGENT_TURNS)
    except ResearchError:
        raise
    except Exception as e:
        raise ResearchError("The Claude API refused or failed: %s" % scrub(str(e), self.key)[:300])
    return "".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text"), usage


AGENT_TURNS = 80
ClaudeCode.agent = _agent_cc
ApiKey.agent = _agent_api


def task_job(eng, task):
    j = eng.hub.read_json("agent_job_%s.json" % task, None)
    return _alive(j) if isinstance(j, dict) else None


def jobs(eng):
    return {t: task_job(eng, t) for t in TASKS}


def start_task(app, backend, task, arg, mcp_url=None, pid=None):
    """Begin one proposal step in the background. -> (job, thread)."""
    if task not in TASKS:
        raise ResearchError("unknown task; one of %s" % ", ".join(TASKS))
    title, tool, web, _p, need = TASKS[task]
    arg = {k: " ".join(v.split())[:200] for k, v in (arg or {}).items() if k in ("name", "target", "what", "request") and isinstance(v, str) and v.strip()}
    if need and not arg.get(need):
        raise ResearchError("%s needs a %s." % (title, need))
    eng, store = app.engine, "agent_job_%s.json" % task
    with app.lock:
        j = task_job(eng, task)
        if j and j.get("state") == "running" and time.time() - (j.get("t") or 0) < (WIKI_TIMEOUT if task == "wiki" else TIMEOUT) + 120:
            raise ResearchError("Claude is already working on this.")
        j = {"state": "running", "task": task, "title": title, "arg": arg, "backend": backend.name, "label": backend.label,
             "started": now_iso(), "t": time.time(), "boot": BOOT}
        eng.hub.write_json(store, j)
    ctx = JobCtx(app, task, pid)
    if task == "wiki" and getattr(eng, "wiki_dirs", None):
        ctx.timeout = WIKI_TIMEOUT
        with app.lock:
            ctx.extra_dirs = eng.wiki_dirs()
    text = task_prompt(task, arg)
    token = secrets.token_urlsafe(32)
    if backend.name == "claude_code":
        if not mcp_url:
            raise ResearchError("no address for Lemmata's tools")
        TOKENS[token] = ctx

    def work():
        try:
            if backend.name == "claude_code":
                summary, usage = backend.agent(text, ctx, mcp_url, token, web)
            else:
                summary, usage = backend.agent(text, ctx, web)
            end = dict(j, finished=now_iso(), usage=usage, summary=scrub(summary or "", token, getattr(backend, "key", None))[:1200])
            if ctx.wrote:
                end["state"] = "done"
            else:
                end.update(state="failed", error="Claude finished without proposing anything. " + end["summary"][:300])
        except Exception as e:
            msg = str(e) if isinstance(e, ResearchError) else "%s: %s" % (type(e).__name__, e)
            end = dict(j, state="failed", finished=now_iso(), error=scrub(msg, token, getattr(backend, "key", None))[:400])
        finally:
            TOKENS.pop(token, None)
        with app.lock:
            eng.hub.write_json(store, end)

    th = threading.Thread(target=work, name="lemmata-agent-" + task, daemon=True)
    th.start()
    return j, th
