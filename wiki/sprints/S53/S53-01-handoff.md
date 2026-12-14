---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the project thread, 2026-12-14, https://github.com/ccfddl/ccf-deadlines]
last_reviewed: 2026-12-14
---
# S53-01 Target venue and due dates on the project calendar

**Ask (Juhyeong, 2026-12-14):** line up the project's "This month" calendar (what was done) with the due dates, and set a
target venue per research so that clicking it shows the venue's due dates.

**Done**
- A target venue per research (name + year). Lemmata looks it up in the open ccf-deadlines data (the same plain lookup
  as S25, engine/venues.py, no model) and stores its abstract, paper and notification dates in the project's
  `deadlines.json`, under `target`. A new target replaces the old target's dates; a venue the data does not know (a
  journal) is kept by name with the reason there are no dates. Routes: `POST /api/venue/target` (project) and
  `POST /api/hub/garden/venue` (garden).
- Garden panel (click a plant or a table row), Overview tab: a "Target venue" box with each date, its D-count, the venue
  page and the data source; "Set target venue" / "Change" / "Clear target". The submission form takes the venue as default.
- Project Home "This month" and the Trail: a target venue line with the same form; the month grid and the Ahead list now
  also show the garden calendar's goals and milestones for this research (hub/plant.py `events`), so both calendars
  show the same due dates. Garden items link back to the garden instead of a Remove button.

**Checked:** 369 passed, 2 skipped (new: target venue in test_map.py, garden route in test_garden.py); browser on a demo
hub with a real ICML 2027 lookup, no page errors. Screenshots: [garden before](screenshots/before-garden-panel.png),
[garden after](screenshots/after-garden-panel.png), [calendar before](screenshots/before-project-calendar.png),
[calendar after](screenshots/after-project-calendar.png), [trail after](screenshots/after-trail.png).

**Open:** the community data can be late or wrong, so each date links to its source; NeurIPS 2027 is not listed yet.
