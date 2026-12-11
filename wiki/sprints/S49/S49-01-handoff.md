---
type: handoff
owner_agent: lead
status: draft PR, waiting for the founder's review
sources:
  - "founder in the project thread, 2026-12-11 10:15 UTC: a page to paste feedback or a real reviewer's review and work out how it folds into the paper; checks on the core claims and formulas (contradictions, duplicated notation in equations, flow), each as a checklist"
  - "founder chose 'proceed as planned' on the plan card, 2026-12-11 10:17 UTC"
  - "ADR-015-claude-runs-on-the-hub.md, ADR-016-use-ai-not-depend-on-it.md"
last_reviewed: 2026-12-11
---
# S49-01: Reviews page (reviewer feedback -> plan, soundness checklist)

## What was built
- **Reviews** in the sidebar under Ready to submit? (`#go=reviews`). Branch `s49-reviews` on `s47-project-shell` (PR 8).
- Paste a review: rules split it by heading (Summary, Strengths, Weaknesses, Questions...) and bullet, number points per part
  (W1, Q1), read Rating/Confidence lines, and match each point to sections, **equations** (new "Eq. (3)" pattern in
  `process.REF_PATTERNS`, Tasks gets it too), tables, figures, files and claims. Summary and strengths start dismissed.
- Ask Claude for a plan (S42 run path, task `reviews`): `review_points` brief + `propose_review_plan`. Per point a kind,
  an action (revise / experiment / clarify / disagree / none), places with quotes and a reply draft. Quotes not in the paper
  are dropped; misreading/disagree need a place. A proposal changes nothing.
- Accept (as suggested or with your own action) -> a task in Tasks/Home/Trail; dismiss drops it. A reply counts for the
  rebuttal only after "I have read it: confirm"; editing it makes it a draft again (ADR-016 d3). `/api/rebuttal.md`.
- **Is the paper sound?** three checklist items: contradictions (rules: main/appendix mismatch, key-number mismatches;
  Claude: statement pairs, two verified places), notation (rules: one symbol several meanings, one meaning several
  symbols, plain vs bold), flow (rules: symbol used 3+ lines before it is defined, contribution with no support; Claude:
  breaks in the argument). Each issue marked fixed / not a problem. Task `soundness`: `soundness_brief` + `propose_soundness`.

## Checked
- `tests/test_reviews.py` (split, matching, plan checker, accept -> task, reply confirmation, rebuttal, soundness).
  Full suite: same 4 loader errors as before (missing optional modules); everything else passes.
- Browser on a demo paper (not the real alarm-analyzer paper), with Claude's proposals sent through `lemmata mcp-stdio`
  by hand: screenshots in `screenshots/`. Not run with the real Claude Code on the Mac mini.

## Open
- The garden checklist item "core claims and formulas sound" waits for PR 9 (one checklist) to merge.
- The notation rule misses a reuse when the second meaning is phrased "x is the ... rate per minute"; Claude catches it.
