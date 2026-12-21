---
type: handoff
owner_agent: lead
status: draft
sources: [wiki/sprints/S63/S63-01-handoff.md, wiki/decisions/ADR-016-use-ai-not-depend-on-it.md, https://docs.openreview.net/reference/openreview-tex/common-issues-with-latex-code-display, https://docs.openreview.net/reference/default-forms/default-comment-form]
last_reviewed: 2026-12-21
---
# S71-01 handoff: rebuttal mode on Feedback

Juhyeong (21 Dec): Lemmata should take reviews as text files and compile to Markdown with LaTeX for OpenReview, correcting it;
per comment show which parts are affected, which existing writing can be reused, and details that are in GitHub but not in
the paper. "Thinking assistant, not doing it for me"; free notes. Design doc approved as "build it inside Feedback".

## What changed
- `engine/rebuttal.py` (new): settings (venue, closes, limit 5000, evidence links drop/words, math escape, general comment,
  per-reviewer opening), private notes per issue, evidence groups (`repo_only`: config/argparse/constant settings near the
  issue that no paper line states; `reusable`: paper sentences sharing rare words with the question, not already affected),
  rule questions (tables, claims, premise conflicts, uncited paper places, experiment asked, repo-only settings, reuse,
  close issue of another reviewer), the OpenReview compiler (`to_markdown`, `compile_all`) and Challenge (brief, propose).
- Compiler: paper macros expanded; \cite -> author-year from the .bib; \ref/\cref/\eqref -> numbers from the paper's own
  numbering; text commands and lists -> Markdown; math: backslashes, `_`, `*` escaped, spaces around < and >; [@...] dropped
  or kept as words. Checks: unknown cite key (err), unknown label, leftover text command, number not in results or paper,
  "we will" with no to-do, unconfirmed old reply, issue over the limit; replies split at issue boundaries "(1/2)".
- `reviews.py`: OpenReview/ACL headings ("Strengths And Weaknesses", "Summary Of Weaknesses"); new issues reset notes.
- API/routes: `/reviews/notes`, `/reviews/rebuttal`; `/rebuttal.md` now the compiled file. MCP `challenge_brief`,
  `propose_challenge` (questions ending with ?, no rewrites); research task `challenge`.
- UI: file input (one .txt/.md per reviewer, source reviewer); stage 2 = notes pad, questions, reply with character count,
  Challenge, evidence in three groups; "Compile for OpenReview" section (settings, tabs per reviewer + general, preview and
  Markdown, needs-you list, what changed, copy, download).
- Demo config gains `score_normalisation: minmax` (a setting the paper does not state).

## Checked
Full suite (see PR); tests/test_rebuttal.py 9 tests. Screenshots from tests/shots_s71_rebuttal.py on the demo review.
Not checked: OpenReview's real preview of the escaped math (setting `escape` exists to turn it off), a real Claude run of
Challenge, his alarm-analyzer paper on the Mac mini.
