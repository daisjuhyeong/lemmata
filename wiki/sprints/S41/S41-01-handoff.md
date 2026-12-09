---
type: handoff
owner_agent: lead
status: merged into next (b0ee21e, founder chose "Merge PR 4 into next", 2026-12-09)
sources:
  - "../../decisions/ADR-015-claude-runs-on-the-hub.md"
last_reviewed: 2026-12-09
---
# S41-01: Research with Claude on Ready to submit?

## What was built
- `app/src/lemmata/research.py` (new): the prompt (ADR-014's guide plus the paper's facts, answer as JSON), `extract`,
  `ClaudeCode` (owner's `claude -p`, web tools only), `ApiKey` (anthropic SDK, claude-opus-5-5, web_search/web_fetch
  20260318, pause_turn resumed, refusal reported, `fallbacks: "default"`), `Keys` (per person, mode 600), and the
  background job (`venue_job.json`: running, done, failed with a reason).
- `server.py`: `POST /api/readiness/research` starts a run (409 with the reason when no Claude is available or a run is
  going); `GET /api/readiness` now carries `research` (backend, label, why, job). Locally it is your own Claude Code.
- `hub/routes.py`: the backend per signed-in person (owner: Claude Code, else own key; never the owner's plan for others);
  `GET/PUT/DELETE /api/hub/claude` for the key (never echoed); account deletion removes the key.
- Web: "Research with Claude" button with live status (polls every 5 s while running), copy prompt kept as the fallback;
  Account page section "Claude for research".

## Checks
- Python: 335 OK, 2 skipped (new `test_research.py`; `test_public.py` test_6: another person gets no Claude without a key
  even when Claude Code is installed, the key is never sent back, file mode 600, removal works).
- Browser (local, fake `claude` program): button, running state, proposal by "Claude Code (your plan)"; 420 and dark
  without sideways scroll, no console errors. [running](screenshots/ready-running.png), [proposed](screenshots/ready-proposed.png),
  [420](screenshots/ready-420-light.png), [dark](screenshots/ready-1360-dark.png).

## Not checked
- A real Claude Code run on the Mac mini under launchd (PATH and Keychain sign-in), and a real API key call.
