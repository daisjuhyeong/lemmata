---
type: task-card
owner_agent: lead
status: review
sources: [project thread "Drag roots to change their level" (Juhyeong, 2026-12-21)]
last_reviewed: 2026-12-21
---
# Task: drag roots to change their level
- Goal: Juhyeong asked to move a root to another level by dragging it, instead of clicking a row in each root's card and pressing Save.
- Acceptance criteria: drag a confirmed root onto another root (goes under it) or onto Top level; saves on drop; Undo in the toast;
  a root cannot be dropped on itself or its own branches; a click is not a drag; Escape cancels; works with mouse, pen and touch.
- Done when: QA sees it in the hub preview and the garden tests pass.

## Handoff note
- What changed: Roots panel has a new "Arrange your roots" tree (shown when there are 2+ confirmed roots). Frontend only
  (`garden.js` arrangeRoots, `garden.css`); it sends the existing `root_edit` with only `parent`. New test
  `test_drag_a_root_to_another_level` covers parent-only moves and the loop guard.
- Open questions: sibling order is not stored, so dropping between rows to reorder is not offered. Suggested roots are not in the
  tree until confirmed. The click-and-Save tree inside each card is kept (keyboard path).
- Links: screenshots/before.png, screenshots/1-dragging.png, screenshots/2-dropped.png, screenshots/3-not-allowed.png
