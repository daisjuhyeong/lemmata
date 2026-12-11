---
type: handoff
owner_agent: lead
status: built on s47-project-shell (on top of s43-garden), PR into s43-garden
sources:
  - "founder in the project thread, 2026-12-11: the project pages do not align with the garden home; redesign them from scratch; keep my plant/pot on the right; show on each page where in the plant I am (for fun)"
  - "founder, 2026-12-11: '바로 수정을 하도록 해' (build it now, no wait on the plan)"
  - "plan: https://claude.ai/artifact/9eUq49PiMVJTaL4m4fS6Dh"
last_reviewed: 2026-12-11
---
# S47-01: the greenhouse shell (project pages and project list in the garden's look)

## What was built
- `web/shell.css` (all rules under `#app.gh`, which the website and desktop set and the VS Code tab does not): the garden's
  glass header with a breadcrumb (Garden / project, in the research colour) and a Search ⌘K pill; the sidebar and the page
  as rounded cards with the garden's shadows; claim cards, buttons and titles in the garden's type.
- `app.js` shell only: the sidebar is grouped by plant part, the garden's three axes: Roots (Graph, Baselines), Stem and
  branches (Thesis, Setup, Key numbers, Growth), Leaves and flowers (Review, Checks, Notation, LaTeX, Changes), Garden shed
  (Tasks, Ask, Trail, Search). Page keys, NAV and NAV_OF are unchanged. `SIDE` and `SPOTS` are the only lists to edit when
  the feature review merges or drops pages. ⌘K / Ctrl K opens search on the website.
- The pot (`web/hub/pot3d.js`, uses `growPlant` exported from `garden3d.js`): the research's own plant on the right, slowly
  turning, drag to turn, click a branch to open its claim. Each page turns the camera to its part and marks it ("You are
  here"); a claim selected on Thesis marks its own branch. The three axis bars light the current axis. Hide it to a small
  button (remembered). Still when the computer asks for less motion; not drawn while off screen.
- `GET /api/hub/garden/plant?id=` (`hub/plant.py`): one research's garden row (4 s fresh read, else the garden's last copy).
- Project list (`hub/hub.js`, `hub/hubshell.css`): a grid of cards, each with a still picture of its plant (one WebGL
  context for all), stage, three axis bars, status, and the references setting in the card's foot. Header links to Garden.
- Widths: below 1360 px the columns narrow; below 1180 the pot steps aside (the sidebar still marks the part); below
  1000 the band with tabs returns, as before.

## Checks
- Python: the three tests that failed after the change (export inlines `shell.css`; sidebar dot test moved to the new
  renderLeft) pass; new `test_s47_shell.py` (4). Full run before the fixes: 356 ran, those 3 failed.
- Browser (real hub + fake GitHub, four projects from the sample): 1600 light and dark, 1280, 420 px; no console errors.
  [thesis branch](screenshots/thesis-branch.png), [roots](screenshots/roots.png), [dark](screenshots/setup-dark.png),
  [projects](screenshots/projects.png), [narrow](screenshots/narrow.png).

## Limits / next
- Page contents are restyled, not redesigned one by one; that waits for the founder's decision on the feature review.
- Local single-project mode (no hub) has no pot.

## Follow-up S47-02 (founder's decision on the feature review, 2026-12-11: remove what can go, merge around the garden)
- Sidebar: seven pages. Home, Ready to submit?, Stem and branches (Thesis, Setup), Leaves and flowers (Review, LaTeX),
  Growth record (Trail); search in the header. The pages the review merges (Graph, Baselines, Key numbers, Checks,
  Notation, Changes, Growth, Tasks, Ask) sit under "More", closed, until their content moves (`SIDE_MORE`, `MERGED_INTO`).
  No page, data or record was deleted: the founder said the history is very important and its view is still open.
  [sidebar](screenshots/sidebar-seven.png)
- Checklist into the garden and the history view are the feature-review thread's part.

## Follow-up S47-03 (founder, 2026-12-11: "when a due date nears, put a star on my pot")
- `hub/plant.py due_soon`: the nearest open date on this research's calendar (deadline, submission date, or a goal
  not marked done) within 7 days. The pot shows a star bar ("Due in 4 days · WWW rebuttal"); the folded pot button
  carries a star. [star](screenshots/due-star.png)
- Before/after: [project page](screenshots/ba_project.png), [project list](screenshots/ba_list.png). PR retargeted
  to `next` after #7 merged.

## Follow-up S47-04: the growth record (founder approved the feature review's "기록 시각화 제안": "너무 좋고 이대로 실행 해")
- `web/record.js`, at the top of Trail: four lanes (Paper, Code, Runs, Feedback and decisions) of what happened when,
  from `/api/trail`. Click an event: its claims (branches) and experiments (leaves) glow on the pot and a panel lists the
  claims, experiments (stale ones marked), files, and opens the commit or claim. Drag the date handle: the pot regrows
  as it was that day (a branch or leaf is born on the first record that touches it). Leaving Trail resets the pot.
- `pot3d.js`: `highlight(ids)` and `atDate(day, births)` are real now. The export inlines `record.js`.
- Touch rule: a claim entry touches its own branch; a commit touches every experiment whose files (result, script,
  settings) it changed, and that experiment's claim. [event](screenshots/record-event.png), [date](screenshots/record-date.png)
- The Growth page's slider still exists under More; it can go once this is accepted.
