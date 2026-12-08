---
type: adr
owner_agent: lead
status: accepted (founder, project thread 2026-12-08 17:26 UTC: 'Yes, accept and merge')
sources:
  - "founder in the project thread, 2026-12-08 17:14 UTC: 'For the is it ready for ACM computing surveys, I want this option to be made by the user so this changes depending on the venue that the user is targeting. So, this can be are you ready for KDD? NeurIPS research tract or benchmark track? or much more, and the app Lemmata uses llm to search and defines this further.'"
  - "ADR-006-public-multi-user-site.md (no model on the hub) ; ADR-007-project-map-two-phases.md (agent proposes, rules check, researcher confirms) ; ADR-013-survey-papers.md"
  - "../sprints/S39/S39-01-handoff.md (the CSUR roadmap and its sources)"
last_reviewed: 2026-12-08
---
# ADR-014: Ready for the venue you target: a profile your own agent researches, rules check, you confirm

Status: **accepted**, 2026-12-08 (the founder chose "Yes, accept and merge" in the project thread).

## Context
S39 built a roadmap to ACM Computing Surveys. Juhyeong wants the target to be his choice per project (KDD, NeurIPS main
or Datasets and Benchmarks track, and others), with a language model searching what each venue requires. ADR-006 says no
model runs on the hub.

## Decision
1. **The researcher names the venue and track; their own agent does the research.** On the Ready to submit? page they type
   the venue and track and copy a prompt into Claude Code. The agent calls MCP `venue_brief` (the guide, the checks
   available, what the paper holds), reads the venue's own pages on the web, and calls `propose_venue`. The hub calls no
   model; the search runs on the researcher's own plan (ADR-006 holds).
2. **A profile is steps of items; every item has the venue's words, an https source and a check.** A check is a rule
   Lemmata runs on the LaTeX (abstract length, first person, citations in the abstract, document class, style package and
   its options, a required command, a required section, a phrase in the text, bibliography style, anonymity), one of
   Lemmata's own checks (`lemmata:refs`, `lemmata:labels`, the survey checks of S39), or "you" (page count, forms,
   checklists outside the paper, the cover letter).
3. **Rules check the proposal before the researcher sees it.** An item without an https source is dropped; an unknown check
   or a malformed parameter becomes "you check"; the report says why. Nothing counts until the researcher confirms.
4. **Evaluated by rules at every scan**, with the same states as S39 (done, to do, you check, does not apply) and marks the
   researcher can set.
5. **Ready-made profiles need no agent.** ACM Computing Surveys (S39) is the first, and the default for a survey project
   until another venue is confirmed.
6. **Every kind of paper gets the page** (Survey group in the sidebar for a survey; Work group otherwise), one per project.

## Consequences
- The quality of a profile depends on the agent's reading; Lemmata guarantees only that each item points to a source and
  that the checks it runs are rules. The researcher reads the proposal before confirming.
- A venue changes its call every year; a confirmed profile names its year, and the researcher asks again for a new year.
- One venue per project. Several targets at once (a main and a fallback venue) would need a list; not now.
