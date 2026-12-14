---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the project thread, 2026-12-14, "in the individual pages, I have summarized the details of the models, which is very very important for taxonomy building", "For the survey, I want to know how the taxonomy was organized.", founder choice "Build it from model pages" on the proposal card, 2026-12-14]
last_reviewed: 2026-12-14
---
# S57-01 The survey's taxonomy from the author's Notion model pages

**Ask:** show how the taxonomy is organised from his per-model Notion pages (S54 keeps a local copy of them).

**Done**
- The survey brief (survey_brief, MCP and "Read the survey with Claude") adds the Notion model pages after the paper's pages,
  with the row's fields; the guide asks the agent to give, per model, 1 to 3 exact phrases from its page ("basis").
- propose_survey_map keeps a phrase only if it is on that model's Notion page (else "dropped" in the checker report).
- Thesis (survey): each category lists "Why, from your Notion pages"; a new section "How the taxonomy is built from your
  Notion pages" lists every placement with its phrases and flags: Notion differs (a Notion column whose values name the
  axis's categories says another one), page changed (a phrase is gone), no reason yet, no Notion page; plus models with a
  page that the taxonomy does not place. Leave as is uses the survey marks. Rules only (engine/notiontax.py).

**Checked:** `test_notion.py` (9) and the full suite, 418 passed. Browser on a local hub with fake Notion and made-up
detectors (no real ODAD model): [before](screenshots/tax-before.png), [after Notion changed](screenshots/tax-after.png),
[Thesis categories](screenshots/tax-thesis.png). Not yet run on his real pages (Notion integration not set up yet).
