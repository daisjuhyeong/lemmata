---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the project thread, 2026-12-12]
last_reviewed: 2026-12-12
---
# S51-01 Garden and table in one card; phases in plain words

**Ask (Juhyeong, 2026-12-12):** put the table right below the garden in the same box, so a click in one shows what it
is in the other; and replace the plant words (sprout, leafing...) with his five phases: ideation (the beginning),
developing (motivation thorough, idea fixed), drafting (experiments somewhat done, LaTeX / Overleaf writing started),
review (after submission), revision (not accepted).

**Done**
- The Garden / Table switch is gone; the table sits under the 3D garden inside the garden card. The garden card spans
  the full width; the calendar and On-going sit side by side below it.
- Picks are linked: a table row selects its plant (camera, drawer) and outlines its roots; a plant picked in the garden
  marks its row and fades the others; a root picked in the garden or the Roots table outlines the root, swells its knot
  and marks the research that grow from it. Hovering a row points at it in the garden. (`garden3d.highlight()`.)
- Phases: `hub/garden.py phase()` reads the phase from the submission state and the checklist (review / revision /
  accepted from submission; drafting when 2+ of the main paper parts and 2+ experiment items are there; developing when
  the core message is confirmed or 3 of 4 motivation questions are answered; else ideation). He can set it in the
  table's Phase column (`phase` action); "Auto: X" goes back to Lemmata's reading. The plant shapes still follow the
  checklist score. The submission state "drafting" now reads "Not submitted" so the two words do not clash.
- Wiki mirror shows the phase.

**Checked:** browser on the demo hub (row -> plant, plant -> row, root -> knot + rows, phase set and reset), no console
errors; full suite 361 passed, 2 skipped. Screenshots: [before](screenshots/before.png), [after](screenshots/after.png),
[row picks plant](screenshots/after-row-picks-plant.png), [root picks rows](screenshots/after-root-picks-rows.png).
