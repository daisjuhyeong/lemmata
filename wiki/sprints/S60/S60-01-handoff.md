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

## S60-02 (same PR): no wiki page
Juhyeong (2026-12-15 06:15 UTC): a separate wiki page does not fit Lemmata; the wiki is the background.
- Wiki removed from the sidebar and More; an old saved wiki tab lands on Home.
- Home card: what this research is (overview + Update wiki), waiting for you (+ Confirm all), what changed, every page (folded) and source folders.
- Any wiki page opens in a side panel (`#wk-panel`, Esc/Close) from Home, claim cards and banners.
- Full suite: 436 passed, 2 skipped. Features doc: https://claude.ai/artifact/Uge1b22b4a1KxUieMKGkys

## S62 (follow-up): experiment pages must name their result files
Juhyeong (2026-12-15): with the GPU results connected, Claim 4 still said "No results yet". Cause: the alarm-analyzer
experiment pages had empty `files`, and an update only rewrites stale pages. New rule `wiki.unlinked`: an experiment page
with no `files` (and no `no_results` reason) while the project has result files goes back on the work list; the brief
tells Claude to use results READMEs, which may number folders differently from the paper. Open: files in a connected
location (NAS/ssh mirror) are wiki sources but not graph nodes, so map patterns only match files in the code repository.
