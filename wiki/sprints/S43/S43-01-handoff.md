---
type: handoff
owner_agent: lead
status: built on s43-garden, PR into next
sources:
  - "founder in the project thread, 2026-12-11: sketch 'Welcome Back, Let Lemmata assist you!' (garden left, calendar right, On-going below); completeness in three parts (paper writing, experiments, design logic/novelty) from existing criteria; 3D plants, roots shared by related research; Karpathy's structure"
  - "founder answers 2026-12-11: shared roots = Lemmata suggests, founder confirms; mcd_extension under data streams, linked to ODAD; Claude links may open a Claude Code web session"
  - "https://neurips.cc/public/guides/PaperChecklist"
  - "https://neurips.cc/Conferences/2026/ReviewerGuidelines"
  - "https://github.com/paperswithcode/releasing-research-code"
  - "https://www.cs.mcgill.ca/~jpineau/ReproducibilityChecklist.pdf"
  - "https://www.darpa.mil/about/heilmeier-catechism"
  - "https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f"
last_reviewed: 2026-12-11
---
# S43-01: the research garden (S43 data, S44 3D, S45 calendar and On-going, S46 desktop)

## What was built
- S43 `engine/garden.py`: a rubric of published checklist items on three axes (writing, experiments, design logic and
  novelty), each with its source URL and a rule over Lemmata's own data; items it cannot judge are "you" (the owner marks
  yes / not applicable). Score per axis, stage seed → blooming, the plant (branches = claims or taxonomy, leaves =
  experiments or models), shared concepts. `hub/garden.py`: one garden per person (owner: `~/Lemmata/garden/`, others:
  `garden/users/<login>/`), suggested roots (concepts shared by two or more research) that the owner confirms, goals,
  On-going items, links; mirrored as markdown after Karpathy's LLM Wiki (`index.md`, `research/*.md`, `roots/*.md`,
  append-only `log.md`). Routes `GET/POST /api/hub/garden`, `POST /api/hub/garden/mark`.
- S44 `web/hub/garden.{html,css,js}`, `garden3d.js` and a vendored three.js r187 bundle (only the classes used, licence
  and sha256 in `web/vendor/README.md`): a plant per research (tree / fern / cactus by paper kind), pot in the research
  colour, roots under cut-away soil, shared roots below; drag, zoom, pinch, click a plant for its drawer (overview rings,
  checklist with sources, claims or taxonomy, settings).
- S45: week / month calendar of deadlines and goals (drag to create, move, resize); On-going list (keys 1–9) opening
  Lemmata, VS Code, GitHub, Overleaf, Claude; ⌘K palette. The hub home now opens the garden (`?projects=1` for the list).
- S46: the desktop app hands `vscode:`, `vscode-insiders:`, `cursor:`, `claude:` links to macOS (`server.rs`); the page
  keeps the last garden and shows it if the hub stops answering after load. Garden colours live in `tokens.css`.

## Checks
- Python 352 OK, 2 skipped (new `test_garden.py`). `cargo check` for the desktop shell passes.
- Browser on a fake GitHub hub with four research: 1440 px light and dark, 420 px; drawer, checklist, roots, week and
  month, drag move, palette; no console errors. [home](screenshots/home.png), [plant](screenshots/plant.png),
  [roots](screenshots/roots.png).

## Limits
- A hub that is fully down still shows the launcher's error (the desktop app loads hub pages from the hub).
- The local-only desktop mode (one project, no hub) has no garden.
- The VS Code version is a later side project.

## Follow-up (2026-12-11, after the founder's preview)
- The page no longer waits on a slow research: each one is read on a worker, the page shows what is ready in 12 s,
  the last copy (`garden_last.json`) or "Still reading" for the rest and asks again; reads over 3 s are logged.
- Grounding the score (founder asked for prior work and paper-writing / reviewing agents): each axis is one sub-score
  of the NeurIPS review form that the AI Scientist's automated reviewer fills in (writing = Presentation, experiments =
  Soundness, design = Contribution; https://arxiv.org/abs/2408.06292), and each item is tagged with an ACL review-form
  aspect as ReviewAdvisor annotates reviews (Motivation, Originality, Soundness, Substance, Replicability, Meaningful
  comparison, Clarity; https://arxiv.org/abs/2102.00176). New item: ablations or sensitivity analyses (Substance).
  The drawer shows the aspects, with the thin ones outlined. [aspects](screenshots/aspects.png)
- Submission (founder's card choice "flower at submission, fruit at acceptance"): drafting grows up to budding ("Ready to
  submit" when the score would bloom); submitted and rebuttal bloom, with the next date on the calendar; accepted bears
  fruit; rejected goes back to budding. Set in the drawer's Overview. [garden](screenshots/submission.png)
- Python 355 OK, 2 skipped.
- Care (founder's idea): recent commits and runs become care. A run, or a commit that adds files, waters the plant;
  a commit that only edits or deletes prunes it (`engine/garden.py care`). On opening the garden, work done since the
  last visit plays once (drops fall, or clippings fall). The drawer lists the recent care. [watering](screenshots/watering.png)
- Motion: the garden sways and turns for 5 s after something happens (load, click, drag, zoom, care), eases out, then
  stops drawing (no frames while still; checked in the browser).
- Roots: add a root with its research, put research in or take it out of any root, delete suggested or own roots.
- Speed (founder found the calendar slow on real data): a garden change (goal, root, on-going, colour) no longer reads
  every research again; the hub answers from the last read in memory (valid while the project's last sync is unchanged;
  a checklist mark drops it). Calendar changes show at once and are put back if the hub refuses. One layout read per
  week view instead of one per event. Drop to redraw: about 0.1 s on the demo hub.
- Month view: a goal over several days is one bar, continued on the next row when the week changes. [month](screenshots/month.png)
