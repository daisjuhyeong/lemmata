---
type: handoff
owner_agent: claude
status: draft
sources: []
last_reviewed: 2026-12-15
---
# S63-01 handoff: garden read on projects with many committed result files

Juhyeong (2026-12-15): alarm-analyzer on seeds20 (2,018 files, 1,388 committed results) took 5-14 min to open; the
garden read holds the project lock. Profile on a copy: the Experiments document was built 6 times per garden read
(cached only with a confirmed map), and each build re-read every old version of ~3,100 result files from git.
- `api._exp_doc` caches with or without a confirmed map (key adds sync.json).
- `experiments.at_rev`: what is read out of a commit (one file's table, a map group's table, a config diff) is kept,
  keyed by repo folder + commit + path; commits never change. Cap 50,000 entries.
- Synthetic project (300 result files x 8 commits): garden 279 s -> 29 s first, 2 s after a rescan.
- Not done: the cache is in memory, so the first read after a hub restart is still the 29 s kind; the garden read
  still holds the project lock while it runs.
