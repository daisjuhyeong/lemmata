---
type: handoff
owner_agent: lead
status: draft
sources: [app/src/lemmata/web/hub/garden-land.js, app/src/lemmata/web/hub/garden-roots.js, app/src/lemmata/web/hub/garden3d.js]
last_reviewed: 2026-12-26
---
# S78-01 handoff: the garden stands in open land

Juhyeong asked that the ground of the garden not look empty, then for "just a vast land ... to show that there are my world and space for me to
work on my research". Of three versions he picked "Land all around" (2026-12-26).

## What changed
- `garden-land.js` (new): mown grass on every side, woods at the far edge, a few lone trees. The field widens with the number of plants.
- The overview looks from higher up and farther back. The land in front of the garden is closed; it opens to the roots while a plant is
  selected or a root is pointed at in the table or the Roots panel.
- While it is closed, root names are hidden and nothing underground can be clicked.
- The old lawn blades and wildflowers are gone. New data for the same number of plants keeps the land instead of building it again.

## Checked
- Real garden page on a test hub with five example plants: overview, selecting a plant, going back, zooming far out at a low angle.
- One and ten plants, day, golden hour and night. Rendered with software WebGL only, not on a real graphics card.
- `app/tests/test_s53_speed.py` (preload, and the closed land rule).

## Limits
- Root names no longer show in the overview.
- With ten plants in a narrow view the outermost names are cut at the edge.
