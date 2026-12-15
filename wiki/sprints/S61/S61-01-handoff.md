---
type: handoff
owner_agent: claude
status: draft
sources: []
last_reviewed: 2026-12-15
---
# S61-01 handoff: branch picker in Settings

Juhyeong (2026-12-15) could not find where to switch alarm-analyzer from main to seeds20: the only control was the
"Tracking ..." bar in the hypothesis-first Thesis view, shown only when GitHub lists the branches.
- Settings > Project gets a "Code branch" row (select of the repo's branches, default marked) on a hub.
- One switch function (`hfSwitchBranch`) serves both places; the hub's POST /projects/<id>/branch is unchanged.
- Test: tests/test_s61_branch.py. UI token tests pass.
