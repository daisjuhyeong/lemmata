---
type: handoff
owner_agent: lead
status: built on branch s39-survey-csur (from next at 80c3529); needs QA and Juhyeong
sources:
  - "founder in the project thread, 2026-12-08: 'Chose Survey taxonomy first' (decision card: which paper type should Lemmata get smarter for first)"
  - "founder, 2026-12-08 16:17 UTC: 'This is the targeting survey that I want to write. Consider the ACM computing survey style of what a survey paper is, what is needed, what are valued, and more. https://dl.acm.org/magazine/csur'"
  - "founder, 2026-12-08 16:19 UTC: 'Fully comprehend what is required and somewhat guide a roadmap so that Lemmata can guide the user to follow what is needed for submitting computing survey level paper'"
  - "https://dl.acm.org/journal/csur/author-guidelines (read 2026-12-08 through a stored copy; dl.acm.org refused the direct fetch)"
  - "https://dl.acm.org/journal/csur/reviewers (read 2026-12-08, same way)"
  - "https://www.acm.org/publications/authors/submissions (acmart, CCS concepts, keywords)"
  - "https://arxiv.org/abs/2502.00881 (Toward Living Narrative Reviews, 2025: survey authors on reviewers asking for a refreshed search)"
  - "plan doc: https://claude.ai/artifact/7tA6wwaraWJPnymRnHdWzn (P2, survey taxonomy)"
last_reviewed: 2026-12-08
---
# S39-01 handoff: is the taxonomy sound, and is the survey ready for ACM Computing Surveys?

## Why
S37 made Lemmata check that a survey agrees with itself when a sentence changes. It did not ask what a co-author asks of
the survey itself: is the taxonomy applied cleanly, does it cover recent work, and does the paper meet what the target
journal asks. Juhyeong's survey (ODAD) targets ACM Computing Surveys (CSUR), and he asked for a roadmap that guides him to a
CSUR-ready submission.

## What CSUR asks (read 2026-12-08)
| Source | What it says |
|---|---|
| [Author guidelines](https://dl.acm.org/journal/csur/author-guidelines) | A survey "summarizes and organizes recent research results in a novel way"; it emphasises classification of the existing literature, developing a perspective on the area, and evaluating trends. Long surveys normally at most 35 pages including references (short 15); abstract at most 100 words, no first person, no citation numbers; ACM template. An expanded conference paper needs significant amplification and must be noted. |
| [Reviewers](https://dl.acm.org/journal/csur/reviewers) | Technical quality, relevance, general interest, presentation; a substandard level in any one is ground for rejection. New technical results are not the point. |
| [ACM submissions](https://www.acm.org/publications/authors/submissions) | acmart, CCS concepts, keywords, ACM reference format. |
| [Living Narrative Reviews](https://arxiv.org/abs/2502.00881) | Not CSUR policy: survey authors report reviewers asking for a refreshed literature search after a year in review, and taxonomies that took rounds to become informative. |

Comparison with earlier surveys and a stated search method are **not written CSUR rules**; the page says so on those items.

## What changed
### Engine (rules only, no model on the hub)
- `engine/taxcheck.py` (new)
  - **Soundness** of the confirmed taxonomy: a model not placed on an axis, placed twice on one axis, an empty category,
    a one-model category (axes with three or more categories), a category that appears in no table and no tree node,
    a surveyed model (GitHub list, named in the paper) outside the taxonomy, a finding/trend/gap/position claim with no cite.
  - **Coverage by category and year**: model → cite key (the key beside its name in table rows, tree nodes and sentences)
    → year from the .bib. A category with three or more models and none in the last two years is flagged.
  - **Recent work you may have missed**, on request: OpenAlex `cites:` filter for each surveyed paper (taxonomy papers
    first, at most 150), last ~18 months; a paper that cites several of them and is not in the bibliography is listed.
    Only titles and DOIs go out, like the S31 reference lookup; refused when the project's online lookup is off.
  - **CSUR rows**: abstract over 100 words, first person, citations in the abstract; no perspective claim; a trend claim
    whose cites come from one year; no heading naming earlier surveys.
- `engine/csur.py` (new): the **roadmap**, 7 steps and 24 items (fit the journal, cover the literature, classify, develop a
  perspective, present it the ACM way, say the same thing everywhere, prepare the submission). Each item: state
  (done / to do / you check / does not apply), why, its source URL, and the rows behind it. "You check" items (page count,
  cover letter, prior version, response to reviewers) are marked done or not applicable by the researcher.
- `engine/api.py`: `survey_taxonomy()`, `survey_taxonomy_act(look|mark)`, `survey_missed_look()`, `survey_roadmap()`.
  Marks for these rows live in `survey_taxonomy_marks.json`, apart from the S37 marks, because confirming a version clears those.
- `server.py`: `GET /api/survey/taxonomy`, `GET /api/survey/roadmap`, `POST /api/survey/taxonomy`.

### Website
- New page **Ready for CSUR?** (sidebar → Survey, above Changes to apply): the seven steps with counts, each item with its
  source link, the rows to look at with Fixed / Leave as is, the coverage table under "Cover the literature", and the
  **Look for recent work** button.
- **Home** for a survey: one more line, "6 of 24 steps toward ACM Computing Surveys are done. Next: …".

## Checked
- `tests/test_taxcheck.py`: 9 tests (units, OpenAlex lookup with a stand-in for the network, the engine, the roadmap, marks
  kept after confirming a version). Whole suite: 314 run, OK, 2 skipped.
- Browser (Chrome headless, fixture survey with a confirmed map): Ready for CSUR? and Home at 1360 and 420 px, light and
  dark; no console errors, no sideways scroll. [1360](screenshots/csur-1360-light.png), [420](screenshots/csur-420-light.png),
  [dark](screenshots/csur-1360-dark.png), [Home](screenshots/digest-1360-light.png).

## Not checked
- The real ODAD paper and its Overleaf Git; the real OpenAlex service (blocked here; tests use a stand-in); the Mac mini hub;
  the VS Code Survey panel (still not built, S37 Phase 4).

## Open questions for Juhyeong
1. Thresholds: a one-model category is flagged only on axes with three or more categories; "nothing recent" means none in
   the last two years; a missed paper must cite at least 3 of the surveyed papers (2 on small surveys). Keep?
2. The venue is fixed to CSUR. Make it a per-project choice later (TPAMI, IEEE Surveys and Tutorials) when needed?
3. Page count: Lemmata does not compile. Read the page count from a PDF the hub can fetch, or leave it to you?
