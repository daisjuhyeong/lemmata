---
type: handoff
owner_agent: lead
status: draft
sources: [wiki/sprints/S58/S58-01-handoff.md, wiki/sprints/S59/S59-01-handoff.md, wiki/decisions/ADR-016-use-ai-not-depend-on-it.md]
last_reviewed: 2026-12-15
---
# S61-01 handoff: the Feedback page reads the research wiki

Stacks S58 (Feedback, PR 22) and S59 (research wiki, PR 24); this branch merges both.

## What changed
- **Step 0 "Is the premise right?"** per comment. The owner's Claude Code reads the wiki pages that touch the comment
  (`wiki_page` via MCP) and gives a verdict: premise holds / already addressed / premise conflicts / unknown.
  Rules keep it honest: a verdict counts only if it cites an applied wiki page AND a raw quote that is found in the
  paper or code; otherwise it shows as "unknown". If a cited page goes stale (a source hash changed) the verdict is
  shown as "wiki page out of date: not used". It never dismisses a comment; the researcher decides.
- **Where it lands** adds claim / decision / experiment / overview wiki pages whose sources hit the map (Claims lane, "wiki" tag).
- **Clashes**: "Earlier decision (wiki)" reads confirmed decision pages that cite the files a step changes; when one
  exists the commit-message heuristic is skipped for that step.
- No wiki built: step 0 says so and links to the Research wiki page; everything else works as in S58.

## Files
engine/trace.py (wiki_pages_for, check_premises, premise_view, wiki_decisions), engine/api.py (_trace_wiki),
research.py (trace prompt), web/reviews.js + app.css, samples/make_feedback_demo.py (WIKI_PAGES, write_wiki),
tests/test_feedback_trace.py (FeedbackWiki, 3 tests).

## Checked
Targeted modules (feedback_trace, mcp, reviews, wiki, s36_ui, s47_shell): 99 tests OK. Demo screenshots in screenshots/
use the synthetic detector project with a hand-sent Claude proposal, not real Claude Code or alarm-analyzer.

## Open
Merge order: PR 24 and PR 22 first, then this. Try on alarm-analyzer after its first wiki build.
