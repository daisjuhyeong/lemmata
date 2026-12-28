---
type: handoff
owner_agent: lead
status: draft
sources: [app/src/lemmata/engine/rebuttal.py, app/src/lemmata/engine/topics.py, app/src/lemmata/engine/trace.py, app/src/lemmata/engine/api.py, app/src/lemmata/mcp.py, app/src/lemmata/web/reviews.js]
last_reviewed: 2026-12-28
---
# S82-01 handoff: five wrong results in the rebuttal flow

A simulated researcher used Feedback for a whole rebuttal, with and without Claude. Five things gave a wrong result without saying so.
Juhyeong chose to fix these five first (2026-12-28).

## What changed
1. **Compile.** A paper macro after a command (`\max_\tau\Fone`) was joined to it (`\tauF`), which breaks the formula on OpenReview.
   `rebuttal._join` keeps them apart. New check: a formula with a command KaTeX does not know, or with unpaired braces, is under "Needs you".
2. **Read the review.** `feedback_trace` put every point on page 1, where an MCP answer is cut at 60,000 characters. `trace.brief` now gives
   the points as many pages as they need, then the paper. Files that a script only imports are counted, not listed.
3. **To-dos and Tasks.** After you accept an issue's to-dos they stay editable, and `trace.sync_tasks` writes each change to Tasks: added, changed,
   removed (its open task is dropped), ticked. A task dropped or done in Tasks shows so in Feedback. A to-do from before this change that has no
   task says "Not in Tasks yet", and the compile check names it. An issue counts as done when its tasks are settled, not when they are accepted.
4. **Proven.** Digits found somewhere in the project no longer prove a sentence. `rebuttal.NumberPool.where` gives the likeliest place of each number
   and how many others hold it; the sentence counts after you confirm. Numbers from a run you linked and cited evidence still count by themselves.
5. **"Ask Claude for reviewer replies" is gone.** Its drafts were never shown, and the page says Claude never writes your answer. The unused code of the old
   point cards went with it. The MCP tools `review_points` and `propose_review_plan` remain; the answer now says the page does not show them.

## Checked
- New tests in `test_rebuttal.py`, `test_topics.py`, `test_feedback_trace.py`.
- By hand in a browser, on a copy of a project with four real reviews: before and after for 3, 4 and 5; the brief went from cut to 3 pages with all points.

## Limits
- Topics that were "Proven" only because their digits were found ask for a confirmation now.
- A place is known for paper lines and cells of result tables; other recorded numbers say the file is not known.
- KaTeX stands in for OpenReview's MathJax; the two do not know exactly the same commands.
- Not run with a signed-in Claude Code.
