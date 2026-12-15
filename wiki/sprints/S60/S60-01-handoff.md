---
type: handoff
owner_agent: claude
status: draft
sources: [wiki/decisions/ADR-019-research-wiki.md]
last_reviewed: 2026-12-15
---
# S60-01 handoff: the wiki as Lemmata's ground

Juhyeong (2026-12-15) asked that the research wiki be the ground the project pages are built on,
not a separate page, and to compare both versions side by side (PR 24 = separate page, this = ground).

- `engine/wiki.py`: `map_doc` builds the project map from overview, claim and experiment page fields;
  `migrate_pages` turns an existing confirmed map into wiki pages; `apply_confirmed`.
- `engine/api.py`: after every wiki proposal or confirm, `_wiki_sync_map` feeds the map from the wiki
  (skipped when unchanged); `wiki()` returns `ground`; claims carry `wiki` page links; action `migrate`.
- UI: Wiki pages moved to More; Home gets "What Lemmata knows" card; Thesis/Setup/Experiments show a
  banner (map from wiki / bring the map into the wiki); claim cards link their wiki page.
- Tests: `test_wiki.py` GroundTest (19 wiki tests pass), shell + UI token tests pass. Full suite not re-run.
- Open: rule facts (graph, hashes, runs, key numbers, checks) stay raw by design; ADR-019 to be extended
  after Juhyeong compares the two previews.
