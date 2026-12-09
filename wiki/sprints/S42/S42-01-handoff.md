---
type: handoff
owner_agent: lead
status: built on s42-claude-steps, PR into next
sources:
  - "../../decisions/ADR-015-claude-runs-on-the-hub.md (Extended 2026-12-09)"
  - "founder in the project thread, 2026-12-09: 'for most of the works in Lemmata, I want to use the subsciption usage accounts to make it better'; card choice 'All six, in the order listed'"
last_reviewed: 2026-12-09
---
# S42-01: Claude runs Lemmata's proposal steps

## What was built
- `research.py`: TASKS (survey_map, baselines, numbers, map, plan, latex) with the same prompts as the copy buttons;
  `JobCtx` (one project, read tools plus the step's proposal tool, proposals counted); `mcp_endpoint` (Lemmata's MCP for a
  running Claude Code job, one-time bearer token, filtered tool list); `ClaudeCode.agent` (`claude -p` with
  `--mcp-config`, `--strict-mcp-config`, `--setting-sources user`, cwd the project) and `ApiKey.agent` (tool loop, client
  tools from Lemmata's MCP list, web tools only for baselines); `start_task` with a job per step (`agent_job_<step>.json`);
  a run that proposes nothing ends as failed with Claude's own words.
- `server.py`: `GET /api/agent` (who runs Claude, the jobs), `POST /api/agent/run` {task, arg}, `POST /api/agent/mcp`.
  `hub/routes.py`: the MCP route for a job before the session check (the token is the key), `self.pid` for the address.
- Web: "… with Claude" buttons beside the copy buttons on Claims and taxonomy, Baselines (all and per card), Key numbers,
  the project map, Plan the next experiment, and LaTeX; a running line, polling every 5 s, the page reloads when a run ends.

## Checks
- Python 340 OK, 2 skipped. New tests: a fake Claude Code calls Lemmata's tools over HTTP with the token (a tool outside
  the step is refused, the proposal waits for confirm, the token ends with the run, an unknown token gets 401); an API-key
  run proposes through the tool loop; a run that proposes nothing fails; web tools only for baselines.
- Browser with a fake `claude`: Read the survey with Claude, running line, proposal shown; 420 px no sideways scroll; no
  console errors. [running](screenshots/svmap-running.png), [proposed](screenshots/svmap-proposed.png).

## Not checked
- A real Claude Code or API-key run; the Mac mini hub; the desktop app's sidecar.
