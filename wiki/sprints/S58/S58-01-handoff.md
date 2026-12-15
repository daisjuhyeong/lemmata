---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the project thread, 2026-12-15, design doc https://claude.ai/artifact/99qKnnk4znm3aigfKh2UMK]
last_reviewed: 2026-12-15
---
# S58-01 Feedback page: from a comment to every place it touches

**Ask (Juhyeong, 2026-12-15):** an LLM-assisted search over the whole research whenever a professor or anyone else gives
feedback. A separate page that combines Reviews, where Lemmata identifies where a change may be needed (code, experiment,
writing, LaTeX tables...). The researcher plans the changes; Lemmata confines the plan against the research so far. A demo.

**Decision taken while building (recommended on a decision card, his answer pending):** the researcher plans; Lemmata maps
first (facts from the graph, not advice) and checks after. Claude never writes the plan (ADR-016).

**Done**
- Sidebar "Reviews" is now "Feedback" (same page key `reviews`, same store). A paste says where it comes from: professor,
  lab meeting, co-author, reviewer, myself. Reviewer-only parts (Claude's reply drafts, rebuttal) show only for reviewers.
- `engine/trace.py`, per point:
  1. Where it lands, in five lanes (writing, tables and figures, experiments, code and settings, claims). Rules: what the
     comment names (RQ2 -> the tables that answer it), the closest paper lines, paper sentences that state a number the
     comment states ("threshold ... 0.5"), code and settings lines naming the same things (point adjusted -> point_adjust,
     `threshold: 0.5`), then the graph (table -> result file -> run/script -> settings; other tables and figures reading the
     same result), sentences quoting a table's numbers (the abstract's 0.82), sentences referring to it, claims resting on it.
  2. Your plan: steps (code / experiment / table / writing / reply only), each naming the places it changes.
  3. Check: not in your plan (or "leave as is"); what else moves per step, downstream in redo order, covered or not;
     clashes: a shared file feeding a table the comment is not about, an earlier decision commit on the same thing,
     claims and key numbers that rest on what changes, Claude's notes (gap / already there / risk; marked stale when the
     plan changed after Claude read it).
  4. Accept: one task per step, in order; each step's files fingerprinted; after a scan a step shows "changed since the
     plan" / "not yet" / "done" / "answer in words".
- Claude through MCP (ADR-015): `feedback_trace` (brief: points, rules' places, plans, code file list, paper pages) and
  `propose_trace` (places + notes; every quote checked in the paper or that code file, otherwise dropped). Research task
  `trace` ("Ask Claude to read the code and check your plans").
- Demo project `samples/make_feedback_demo.py` (made up, detector rankings; not his paper) and `tests/shots_s58_feedback.py`.
- Tests: `tests/test_feedback_trace.py` (3), `test_mcp` tool list updated.

**Screenshots:** `screenshots/` (before: Reviews page matched "RQ2's conclusion" to the Conclusion section and nothing else).

**Not done / follow-ups:** not run with real Claude Code yet (the demo's Claude places were sent by hand through the same
call); not run on the alarm-analyzer paper (its LaTeX lives only on the Mac mini); "leave as is" has no note field in the UI
yet; soundness checklist placement (stay here or move to Ready to submit?) is his choice.
