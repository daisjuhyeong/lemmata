---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the project thread, 2026-12-14, "is it possible to align it with Notion to capture changes in the notion for little details?", "https://developers.notion.com/reference/rate-limits", "https://developers.notion.com/guides/get-started/upgrade-guide-2025-09-03"]
last_reviewed: 2026-12-14
---
# S54-01 Follow a Notion page read-only (ODAD survey)

**Ask (Juhyeong, 2026-12-14):** keep Lemmata aligned with the Notion page he uses for the ODAD survey, so small changes
made in Notion are captured. He chose "Build the Notion mirror" on the proposal card.

**Done**
- Hub: the owner pastes a Notion internal-integration secret (hub/notion.json, 0600, never echoed, scrubbed from errors)
  and links one Notion page to a project from its card (+ Follow a Notion page). Owner's own projects only; off by default
  (`notion_enabled`, switched on from the card like Overleaf).
- Each sync (at most every `notion_min_interval`, 300 s) reads the page, its sub-pages (two levels) and its tables through
  the Notion API (`Notion-Version` 2025-09-03, data sources) and writes them as text into `projects/<id>/notion/`, a small git
  repository on this computer, committing only when something changed. The client only sends GET and the read-only table
  query; any other call is refused in code. Errors (secret refused, page not shared, rate limit) are shown on the card and
  never break the code/paper sync.
- What changed reaches: the Trail (a Notion lane on "What happened when", a Notion filter), Changes to apply for a survey
  ("Changed in Notion": rows added, removed, edited field by field, page lines, and where the paper names each changed row),
  and the survey's list check (a Notion table whose first column is Model, Method or Dataset counts like the GitHub list).
- Stopping keeps the copy (renamed `notion.off-<time>`). Rules only, no model (ADR-006).

**Follow-up (Juhyeong, 2026-12-14):** "in the individual pages, I have summarized the details of the models, which is
very very important for taxonomy building". The page behind every table row is now copied in full to
`rows/<table>/<row>.md`; only rows whose `last_edited_time` changed are read again. Following a page returns after the quick
copy (page, sub-pages, table rows) and the row pages are copied right after in the background (the card says so). A model
page edit shows under Changed in Notion with where the paper names that model. [Screenshot](screenshots/after-model-page-edit.png).

**Not done / limits:** Notion's API gives no per-keystroke history or per-block author, so changes are seen at sync
granularity. Comments, files and images (only their names) are not copied. Webhooks need a public HTTPS address; not used.
Free-text notes are linked to the paper only by exact row names.

**Checked:** `test_notion.py` (8, fake Notion on loopback) + `test_overleaf.py`, `test_survey.py`, `test_hub.py`: 82 passed.
Browser on a local hub with fake GitHub and fake Notion, no console errors. Screenshots: [card before](screenshots/before-card.png),
[follow form](screenshots/card-follow-form.png), [card after](screenshots/after-card.png), [Changed in Notion](screenshots/after-changes-page.png),
[model list](screenshots/after-model-list.png), [Trail](screenshots/after-trail.png).
Not yet run against his real Notion page (the connector in the project thread could not open it; see the PR).
