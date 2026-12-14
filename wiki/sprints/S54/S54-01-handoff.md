---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the Claude Duet thread, 2026-12-12; go-ahead "연결해서 만들기", 2026-12-14]
last_reviewed: 2026-12-14
---
# S54-01 How the score is made, a % switch, and plants that follow the phase

**Ask (Juhyeong, 2026-12-12):** a separate page in Lemmata like "How is the score evaluated?"; a button to choose
whether to see the percentage; at ideation just a seed with a pile of dirt, in developing a little branch with little
leaves that line up with the claims and the thesis, in drafting show how the writing helps the plant. Progress should
line up with the plant without confusing the researcher.

**Done**
- `/score.html` (web/hub/score.{html,js,css}): three steps (item 1 / part 0–1 / open 0, n/a left out; axis = mean × 100;
  completeness = mean of the three axes), a worked example (method paper, 59 / 46 / 61 → 55%), the full checklist per
  axis with its source and who checks it, the six phases with their picture and the rule Lemmata uses, and the limits.
  The checklist comes from a new `GET /api/hub/rubric` (session needed) that returns `engine/garden.py catalogue()`,
  built from the same RUBRIC that scores a project, so the page cannot drift from the numbers.
  Stage pictures are SVG assets in web/img/stage/ (outside hub/, so the tokens-only colour rule for UI files is untouched).
- `% shown / % hidden` switch (web/hub/pct.js) in the garden card header, also on the score page and in ⌘K. One choice
  for the hub (localStorage `lemmata.garden.pct`). Off hides: the number in each plant label, Completeness and the axis
  columns of the table (and Avg. completeness in Roots), the ring's centre number, the axis and aspect numbers in the
  drawer, the tooltip numbers and palette hints. Rings and item counts stay, so the checklist is still usable.
- Plants follow `row.phase` (garden3d.js growPlant), never the score; the size no longer scales with completeness.
  ideation: a seed half-buried in a small mound of soil, no roots. developing: a short stem (the core message) with one
  small leaf per claim on a twig (pale = hypothesis with no test, grey = refuted), two seed leaves at the tip, labels
  per claim when focused. drafting: the species form at a set size, plus a page of the paper leaning on the rim and
  watering the soil; its lines and drops, like the leaves, grow with the writing score. review: flower. revision: a bud
  again with a few yellowed leaves. accepted: flower and fruit. The crown now follows the phase too, so a phase the
  researcher sets by hand shows the matching plant.
- Garden legend and the drawer note now explain the phases and link to the score page.

**Checked:** full suite 371 passed, 2 skipped (new: catalogue = RUBRIC, page and switch wired, rubric API). growPlant run
headless in node for 3 kinds × 6 phases × 2 scores: no errors, same size at score 10 and 80, the drops fall from over
the soil to the soil. **Not checked in a browser:** no browser was available in this session, so the 3D look and the
page layout need a look on the demo hub before merging.

**Open:** slide 16 of the 3차 발표 still shows the old score thresholds (wording for it is in the project files,
presentation/16장_새_문구.md).
