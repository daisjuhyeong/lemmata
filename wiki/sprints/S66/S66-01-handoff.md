---
type: handoff
owner_agent: claude
status: proposed
sources: [founder message 2026-12-15 10:14 UTC (thread "Design related works database")]
last_reviewed: 2026-12-15
---
# S66-01 handoff: related works as experiment ingredients

Founder (2026-12-15): "instead of having both compared against and run for results, use them as experiments, and make a
side-tag to decide how it was used for the experiment. Think of it as the ingredients for experiment. This should include
datasets as well."

## What changed
- `engine/related.py`: roles are now experiment / built_on / background / surveyed. An experiment row carries `use`
  (baseline / model / dataset / metric, `USES`, `USE_WORD`, `USE_TEST`) and `proposed_use`. `propose()` still names the S65
  roles; `as_role()` maps compared -> baseline, run -> model, data -> dataset or metric (by kind). S65 marks read on.
  `mark(..., use=)` sets only the side-tag (and makes the work an experiment ingredient); another role drops it.
  Counts: `experiment`, `use_<use>`; `experimented` = all experiment ingredients (garden).
- `api.py`, `server.py`: `POST /api/related {action: mark, id, role, use, ...}`.
- `web/research.js`, `app.css`: one "Experiment ingredients" group with sub-groups per use, a second select for the use.
- `engine/garden.py`: roots line counts experiment ingredients.
- Tests: `test_related.py` (10 tests). Full suite 458 passed, 2 skipped.

## Demo
Real alarm-analyzer seeds20 code + synthetic paper: 14 cited = 12 experiment ingredients (6 baseline metrics, 4 models run,
2 datasets) + 2 background. Screenshots: /mnt/project-files/related-s66/.
