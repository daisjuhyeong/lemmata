---
type: handoff
owner_agent: lead
status: built on s47-garden-care, PR into next
sources:
  - "founder in the project thread, 2026-12-11: calendar editing does not work well, redo it after Google Calendar; a star on the plant when a due date nears; before/after screenshots"
last_reviewed: 2026-12-11
---
# S47-01: garden calendar like Google Calendar, due-date stars, labels that do not overlap

## What was built
- Calendar (week and month, `web/hub/garden.js`): press a goal and drag it to other days (it moves live, across week
  rows in the month); drag its left or right end to change start or end; a click opens a quick view (Edit, Mark done,
  Delete); press and drag across empty days, or click one, to add a goal; Delete or Backspace removes the focused goal;
  every move, resize, edit and delete shows a toast with Undo.
- Due soon: `hub/garden.py due_soon` (also used by the project pages' pot, redesign thread): open items within 7 days
  (deadline on its day, goal on its last day) and goals past their end not done; urgent = overdue or within 2 days.
  The plant gets a 3D star and a star in its label; the drawer shows "Coming up".
- Labels: plant, branch and root labels no longer cover each other (plants move up, roots down; a suggested root or
  branch label without room hides until the view changes).

## Checks
- Python 359 OK, 2 skipped (new: due_soon rule). Browser on the demo hub: month drag across weeks, undo, resize,
  quick view, drag-create, week view, stars; no console errors. Screenshots: [before month](screenshots/before-month.png),
  [dragging](screenshots/after-month-dragging.png), [quick view](screenshots/after-quickview.png),
  [before garden](screenshots/before-garden.png), [stars](screenshots/after-garden-stars.png), [coming up](screenshots/after-coming-up.png).

## Follow-up (2026-12-12): place a root in the tree of your roots
- Founder asked to see the existing hierarchy when choosing where a root goes, instead of a flat "Under X" list.
- The Roots drawer now shows the confirmed roots as a nested tree (Top level first). Click a row to place the root under it;
  a ghost "+ name" row shows where it will sit and follows what you type. Suggested roots appear greyed (confirm them first);
  on an existing root, the root itself and everything under it are greyed so it cannot go under its own branch.
- Server: root_confirm/root_edit refuse a parent that would make a loop (test in test_garden.py).
- Checked in the browser on the demo hub: adding "Drift detectors" under Concept drift saved parent concept-drift;
  no console errors. Screenshots: [before](screenshots/tree_before.png), [after](screenshots/tree_after.png).
