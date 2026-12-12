---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the project thread, 2026-12-12]
last_reviewed: 2026-12-12
---
# S52-01 Garden and table side by side

**Ask (Juhyeong, 2026-12-12):** put the garden and the table side by side instead of top and bottom.

**Done**
- Garden on the left, table on the right, in the same card (stacked under 1100px).
- The table starts with Research, Phase, Completeness, Roots, Next due; Type, Status, axis scores, Last activity and
  Open in are under Properties.
- The research and roots details now open over the table column, not over the garden, so the picked plant stays in
  view in the middle of the garden. Closing the details shows the table again with the row marked.

**Checked:** browser on the demo hub (row -> plant + details, plant -> row, root -> knot + rows), no console errors;
`test_garden.py` + `test_s18_ui.py` 30 passed. Screenshots: [before](screenshots/before.png), [after](screenshots/after.png),
[row opens details](screenshots/after-row-opens-details.png), [root](screenshots/after-root.png).
