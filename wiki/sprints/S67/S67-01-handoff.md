---
type: handoff
owner_agent: lead
status: review
sources: [founder message and his choice "Build all of it" on the mock-up, project thread "Simplify Thesis claim check", 2026-12-15]
last_reviewed: 2026-12-15
---
# S67-01 Is the thesis backed? One verdict per claim from results, related works and the paper itself

**Ask (Juhyeong, 2026-12-15):** the Thesis page's purpose is to check whether the thesis and claims are backed, but it has
too many words to follow. Claims should be finalised by the researcher, with Lemmata's suggestion after reading the paper
and code organised in the wiki. Then Lemmata shows how each claim is backed or weak, from the experiment results,
opposition from related works, or mismatches inside the paper. Also: how this differs for benchmark, survey and method
papers. Walkthrough and mock-up: https://claude.ai/artifact/2BCqTjbyhNXCSFBVBKS8RL. He chose "Build all of it".

**Found before:** the verdict came from experiments only (rules C2-C10, L1-L5); related works never fed Thesis; paper
mismatches showed on Review, not on the claim; the rule-drafted claims and the wiki's claim pages were two lists. On the
demo the old page says "3 of 4 claims are backed ... none in mismatch" while the abstract contradicts Table 3.

**Done**
- `engine/verdict.py` (schema `lemmata.thesis/1`): per confirmed claim three lenses and a verdict (V1 weak, V2 backed,
  V3 being tested, V4 not tested) with one reason, ordered results > paper > related.
  - results: the existing stage and link rules (nothing new decides). Survey: "Cited works" (the map's cite keys).
  - paper: Review's rule mismatches put on the claim whose experiments they touch (differs, untraced, bold, "every
    dataset" coverage; survey: changed sentence, model placed in another category). Main-text/appendix and key-number
    mismatches sit on the thesis. Plus Claude's pairs of places, kept only when both quotes are in the paper.
  - related: Claude proposes "opposes" / "same_result" for a cited work (cite key must be cited; quote from the cited work
    kept as Claude's, since Lemmata cannot open it). Counts only once the researcher confirms; stops counting when they
    answer how theirs differs (note required) or dismiss it. A new check replaces the last; decisions kept by id.
  - claims: the project map's questions when mapped (the wiki is its ground, S60), else the LaTeX draft. Suggestions
    to confirm / edit / drop: the drafted thesis and claims (unmapped), pending wiki claim pages, a proposed survey map.
- `engine/api.py`: `thesis()`, `claim_check_brief(page)`, `propose_claim_check(items)`, `mark_claim_check(id, state, note)`.
- `server.py`: `GET /api/thesis`, `GET /api/thesis/brief?page=`, `POST /api/thesis {id, state, note}`.
- `mcp.py`: `claim_check_brief`, `propose_claim_check`. `research.py`: task `claimcheck` (web allowed) so "Check with
  Claude" runs the researcher's own Claude.
- `web/research.js`, `app.js`, `app.css`: new Thesis page (question "Is the thesis backed?"): thesis line, suggestions box,
  check bar, one row per claim (verdict, claim, reason, three marks), open row shows the three checks with their buttons;
  the earlier page (tree, experiment tables, map, result files) is behind "Show everything". The VS Code tab keeps the
  earlier page. Sidebar badge = weak + suggestions + items to check.
- `samples/make_thesis_demo.py`: the S58 demo with two made-up cited works and a Claude check played through the real calls.
- Tests: `tests/test_thesis.py` (5), `tests/test_mcp.py` tool list. Full suite 462 passed, 2 skipped.

**Checked on:** the synthetic demo only (screenshots in `screenshots/`). Not yet on alarm-analyzer or with a real Claude run.

**Open:** benchmark claims need their own test set per claim before Results can say backed (rule C10 says so); the
answer to an opposition is kept on the claim, not yet written into the wiki or the paper; survey rows use the map's claim
ids as labels.
