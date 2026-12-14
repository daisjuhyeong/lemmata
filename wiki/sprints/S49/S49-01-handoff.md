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

## S49-02: rules from the persona test (2026-12-11)
The persona test read the founder's alarm-analyzer LaTeX by hand and found 15+ sure problems; the first rules caught one
(the `w` reuse). Source: the persona report doc, section "논문 점검 체크리스트" (https://claude.ai/artifact/RejimJz8YPnwEcVgxNMTNZ).
Added, each with a synthetic test case in `tests/test_reviews.py` (`SoundRules`):
- notation: commands used in math that neither the paper, its own .sty/.cls/.tex files, KaTeX nor common packages define
  (`\rhoa`, `\coup`, `\met` kind); symbols used again and again with no stated meaning, as one issue.
- contradiction: the same thing counted differently ("29 metrics" vs "20 metrics").
- flow: a section's opening roadmap that lists its subsections but leaves one out (4.3 Metrics kind).
- new item "Nothing is left unfinished": `\todo{..}`, TODO/FIXME in comments, a `\label` defined twice, a number glued to a word.
- false positives cut: "contribution not backed" dropped (it fired whenever the support finder missed); "used before
  defined" ignores the abstract and introduction.
- each reviewer point shows the paper lines that share the most words with it (labelled as shared words, not a reading).
- the paste box folds into "+ Paste another review" once a review exists; "Touches" opens the lines of that section.
Not checked on the real paper: it is not in the GitHub repository (only code), so the persona run on the Mac mini preview
is the regression check. Still for Claude, not rules: "first to" novelty overlap, "only X and Y" self-contradictions,
claims stated more strongly than their table.
