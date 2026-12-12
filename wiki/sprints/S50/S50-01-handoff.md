---
type: handoff
owner_agent: lead
status: demo
sources: [founder request in the project thread, 2026-12-12]
last_reviewed: 2026-12-12
---
# S50-01 Garden as a table (demo)

**Ask (Juhyeong, 2026-12-12):** for when he wants to look at root information on its own, lay out his research as a
table, like a Notion database. Build a demo first and review it together.

**What is in the demo** (`web/hub/garden-table.js`, wired from `garden.js`, styles in `garden.css`):
- A Garden / Table switch in the garden card. Table takes the full width; the calendar moves below. The choice is remembered.
- Two tables over the same `GET /api/hub/garden` data, no new server code:
  - Research: name + title, type, stage, status (editable, uses the existing `submission` action and keeps venue/dates),
    completeness bar, roots (tags, full path on hover), next due, open-in links. Writing / Experiments / Design and
    Last activity are hidden properties.
  - Roots: the root tree (indented), its research, count, average completeness, next due, confirmed or suggested.
- Notion-like controls: click a header to sort, Group by (root / stage / status / type; roots by top-level root),
  text filter, Properties to show or hide columns. Clicking a research opens its drawer; clicking a root opens the
  Roots drawer on it.

**Open questions for review:** which columns he wants by default; whether roots in the table should be editable inline
(add/remove a research from a root) instead of through the Roots drawer; whether saved views are needed.

**Checked:** browser on the demo hub (sort, group, filter, roots tab, open drawer, back to garden), no console errors;
`test_garden.py` + `test_s18_ui.py` 28 passed.
Screenshots: [garden](screenshots/table_before.png), [research](screenshots/table_research.png),
[grouped by root](screenshots/table_grouped.png), [roots](screenshots/table_roots.png), [open](screenshots/table_open.png).
