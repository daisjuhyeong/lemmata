---
type: handoff
owner_agent: lead
status: draft
sources: [app/src/lemmata/engine/atlas.py, app/src/lemmata/web/atlas.js, app/tests/test_atlas.py, wiki/decisions/ADR-013-survey-papers.md, wiki/decisions/ADR-016-use-ai-not-depend-on-it.md]
last_reviewed: 2026-12-25
---
# S76-01 handoff: the survey atlas

Juhyeong (25 Dec): the survey's Markdown wiki and the taxonomy table should be organized in Lemmata in a more sophisticated way.

## What changed
- [engine/atlas.py](../../../app/src/lemmata/engine/atlas.py) reads the table (.csv), the wiki (.md), the GitHub model list and the
  confirmed survey map, and lines them up model by model and axis by axis. Rules only
  ([ADR-016](../../decisions/ADR-016-use-ai-not-depend-on-it.md)); it writes only the researcher's marks (`survey_atlas_marks.json`).
- "Your taxonomy" on a survey's Thesis page ([web/atlas.js](../../../app/src/lemmata/web/atlas.js)): **Map** (any axis against any other),
  **To settle** (models without a page, sentences and counts that newer models may change, sources that disagree, papers with no
  place, the problems listed in the notes) and **All models**. A model opens in a side panel. Home has one line that links to it.
- The notes box takes `.csv` ([engine/wiki.py](../../../app/src/lemmata/engine/wiki.py)). Routes: GET and POST `/api/survey/atlas`.

## Decisions taken while building
- The table with the most rows sets the values and counts; the other sources are compared with it. No side is called right.
- Counts cover the kinds of model the wiki has pages for.
- A page that arrives in a second file does not hide the first wiki's outdated sentences.

## Verified
[test_atlas.py](../../../app/tests/test_atlas.py) (made-up detectors) and the full suite. Tried in a browser on the founder's own
files, which are not in this public repository.

## Limits
- The sentence check finds wording such as "only" or "the three models" by pattern: it can miss a sentence, and it can list one that still holds.
- Notion is not read live; the table comes in as an export.
- Not tried together with the wiki update that Claude runs on added notes.
