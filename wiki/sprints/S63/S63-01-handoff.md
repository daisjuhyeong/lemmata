---
type: handoff
owner_agent: lead
status: draft
sources: [wiki/sprints/S62/S62-01-handoff.md, wiki/decisions/ADR-016-use-ai-not-depend-on-it.md]
last_reviewed: 2026-12-16
---
# S63-01 handoff: Feedback redesigned in three stages per issue

Juhyeong (16 Dec, with his WWW 2026 review): first organise what the questions ask; then write my idea linked to the
evidence Lemmata suggests; then plan to-dos (experiments, fixes, explanations). Redesign the whole page.

## What changed
- Splitting: one concern per line (reviews pasted without bullets were one lump); confidence/attestation lines are meta.
- Issues: a point now has `parts` (W2, Q3 ...), `title`, `ask`, `ikind` (justify / experiment / correctness / clarify / fix).
  `reviews.group()` regroups parts into issues; the owner's Claude sends groups via `propose_trace(issues=...)`; the
  researcher can move parts and edit title/ask/kind. Rules alone: one issue per part, title = first sentence.
- Answer: `set_answer` stores the researcher's text; `[@name]` cites evidence (`trace.evidence`: premise quotes, strong
  places, wiki pages, weak last), unknown names flagged; "use as reply" puts it in the rebuttal draft.
- To-dos: `todos_from_answer` turns each "we will ..." sentence into a plan step (rules only, places from its citations).
- UI (reviews.js): stepper 1 What they ask / 2 Your answer / 3 To-dos, issue list on the left; stage 3 shows the S62 check.
- Routes /reviews/group, /reviews/answer, /reviews/todos; MCP propose_trace takes `issues`.

## Checked
Full suite 460 OK (2 skipped); FeedbackIssues tests. Screenshots on the demo review (make_feedback_demo.REVIEW).
