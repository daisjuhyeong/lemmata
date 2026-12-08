---
type: handoff
owner_agent: lead
status: built on branch s40-venue-readiness (from next at 7b9dc15); ADR-014 accepted by Juhyeong 2026-12-08; merged into next on his choice
sources:
  - "founder in the project thread, 2026-12-08 17:14 UTC, quoted in ../../decisions/ADR-014-venue-readiness.md"
  - "../S39/S39-01-handoff.md"
last_reviewed: 2026-12-08
---
# S40-01 handoff: Ready to submit? for the venue you target

## What changed
- `engine/venue.py` (new): the profile format, `clean()` (every item needs an https source; unknown checks become "you
  check"), the rule checks (abstract_words, abstract_no_first_person, abstract_no_cite, documentclass, package, command,
  no_command, section, text, bibstyle, anonymous, pages, you), Lemmata's own checks (`lemmata:*`), the ACM Computing Surveys
  ready-made profile (its items reuse the S39 checks), `evaluate()`.
- `engine/api.py`: `venue()`, `venue_brief()`, `propose_venue()`, `venue_act(ask|preset|confirm|discard|forget|mark)`.
- `server.py`: `GET /api/readiness`, `GET /api/readiness/brief`, `POST /api/readiness` (`/api/venue` was already the
  deadline lookup, so the new routes are called readiness).
- `mcp.py`: `venue_brief`, `propose_venue`.
- Website: the S39 page becomes **Ready to submit?** for every kind of paper (Survey group for a survey, Work group
  otherwise). A venue and track field with **Copy prompt for Claude Code**, the ready-made CSUR profile, a proposal panel
  with Confirm and Discard and what the checker said, and the roadmap. Home's line names the venue.
- A survey with no venue confirmed keeps the CSUR roadmap of S39 as its default.

## Checked
- Python: 325 tests OK, 2 skipped (`tests/test_venue.py` new; `test_mcp` tool list updated).
- Chrome headless on the fixture survey with a proposed NeurIPS Datasets and Benchmarks profile: 1360 and 420 px, light and
  dark, no console errors, no sideways scroll. [1360](screenshots/ready-1360-light.png), [420](screenshots/ready-420-light.png), [dark](screenshots/ready-1360-dark.png).

## Not checked
- A real agent researching a real venue (KDD, NeurIPS) through the MCP tools; the hub; the real ODAD paper.

## Open questions for Juhyeong
1. ADR-014 (proposed): the agent researches, rules check, you confirm. Yes?
2. One venue per project, or a main and a fallback venue?
