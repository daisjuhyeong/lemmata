---
type: handoff
owner_agent: lead
status: built on s48-one-checklist, PR into s43-garden
sources:
  - "founder in the project thread, 2026-12-11 09:42 UTC: '체크리스트가 정원으로 했으면 좋겠어. ready to submit이 support해줄 수 있게.'"
  - "feature review 2026-12-11: https://claude.ai/artifact/PP4ie7RN9X6XaQqnuEFmMW"
last_reviewed: 2026-12-11
---
# S48-01: one checklist, the garden's; Ready to submit? supports it

## What was built
- `engine/garden.py`: the item "The target venue's requirements met" now carries the venue's items from Ready to submit?
  (`venue`, `children`), each with its state, why, step and the venue's https source. They still count as that one item
  (the share done), so a long venue profile does not outweigh the rest of the writing axis. A venue item that repeats a
  garden item (references, labels, open problems, related work, taxonomy, model list, trends) is named as the same
  (`same_as`) and not counted twice.
- `engine/api.py` `garden_mark`: an item `v:<key>` is marked in Ready to submit?'s own store (yes = fixed, na = leave,
  clear = open), so a mark made in the garden shows on Ready to submit? and the other way round.
- `web/hub/garden.js` and `garden.css`: the drawer's Checklist shows the venue's items under that item, with the same
  buttons, a link to Ready to submit?, and the list of venue items already in the checklist.
- ADR-016: the product line is "Use AI, not depend on it" (founder, 2026-12-11).

## Checks
- Python 365 OK, 2 skipped (three new tests in `test_garden.py`, class OneChecklist).

## Not done here
- The project sidebar and shell are PR 8's (s47-project-shell). Ready to submit? itself is unchanged.
