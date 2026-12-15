---
type: handoff
owner_agent: lead
status: review
sources: [founder feedback in the project thread after using Related works on alarm-analyzer (seeds20), 2026-12-15]
last_reviewed: 2026-12-15
---
# S65-01 Related works as the roots: cited works only, roles, your tags and note, links to claims and experiments

**Ask (Juhyeong, 2026-12-15):** alarm-analyzer showed 139 related works, "which is not true": synthetic datasets and
scenarios came in, "why it is here" said "included in the table". Related works should be straightforward: the
necessary works, which are the cited ones. The line between used and experimented is vague for a benchmark paper. The
researcher should be able to add a tag or note per work saying how or why it is mentioned. For alarm-analyzer: existing
metrics are the baselines, TSAD models are run to produce results, datasets get a short description, and fundamental
time-series papers are background. Related works should connect to the stem and branches.

**Cause found:** rule C2 read every markdown table whose first column was called model / method / family, anywhere in
the code: result briefs, docs, synthetic-data READMEs. On the seeds20 branch that alone gave 111 "works" (table words
like end / yes / good, numbers such as 0.453 and "24 + 10", synthetic sets pointA/pointB, scenarios early / late /
singlehit, run variants realMEMTO). Rule R1 added scenario detectors from the result files (alarm_d0.10, analyzer_c0.20,
real_TranAD, R1, R2). With a small paper on the same code, the old page shows 136 works, 122 of them not cited.

**Done**
- `engine/related.py` (schema `lemmata.related/2`)
  - W1: a related work is a cited work. Works that only the code or results name go to `uncited` (shown folded as
    "In your code, not cited in the paper": cite it or Ignore). With no paper source the code's works stay as rows.
  - C2 reads only registries: a table in a models/, metrics/, datasets/ ... folder, or a row naming its upstream repo;
    a cell must look like a name (`looks_like_name`). R1 names go through `result_name` (real_X -> X; scenario ids out).
  - Roles replace experimented / used / referenced: compared, run, data, built_on, background, surveyed. The proposal
    uses the study kind and the work's kind (method / metric / dataset / library / survey, from its code folder or
    title): metric/benchmark paper -> metrics compared (K1), detectors run (K2); method paper -> run methods compared,
    metrics data (K3); libraries built on (K4); survey -> earlier surveys compared, the rest surveyed.
  - The researcher's role, tags (up to 8) and note per work; never overwritten. S55 marks: the old category is dropped
    (it meant something else), the old "why" reads on as the note.
  - B1: each work links to the research wiki's claim / experiment / overview pages that name it.
  - Naming: "Affiliation~\cite{..}" now names the work; "Range-based PR" (folder) joins "Range-based" (paper).
- `engine/baselines.py`: scenario ids in the result files no longer become baseline cards.
- `engine/api.py`, `server.py`: `POST /api/related {action: mark, id, role, note, tags, ignored}` (category / why still read).
- `web/research.js`, `app.css`: page grouped by role, columns Work (kind) / Role / Your note / Claims and experiments /
  Where; filters To confirm, With your note, Not linked to a claim, and one per tag; detail with role, tags, note,
  linked wiki pages (open in the side panel), evidence; folded uncited list.
- Tests: `tests/test_related.py` rewritten (9 tests: method / metric / survey roles, cited-only, noise, marks, S55 marks,
  links, no paper).

**Checked on:** the real alarm-analyzer-eval code (seeds20) with a small synthetic paper and two demo wiki pages (the
real paper is not in that repository). Before: 136 works, 122 not cited. After: 14 cited works by role, 29 code works
folded as not cited. Screenshots in `screenshots/`.

**Open:** the real paper's citations decide the final list on the hub; datasets in `datasets/registry_*.md` are not
read as works (they are not cited there by name); an LLM pass (allowed by the founder for related works, 2026-12-15)
could draft kind, short dataset details and a first note, quoted and checked; a `work` page type in the research wiki
(see the design in the features doc) is not built.
