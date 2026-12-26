---
type: handoff
owner_agent: lead
status: draft
sources: [app/src/lemmata/engine/trace.py, app/src/lemmata/engine/rebuttal.py, app/src/lemmata/engine/api.py]
last_reviewed: 2026-12-26
---
# S77-01 handoff: Feedback opens fast on a large project

With four reviews (16 open issues) in a 1.2 GB project, building the Feedback view took about 100 s under a profiler on the Mac mini.
77% of it was `code_hits`, which read every line of the code again for every comment; 15% was asking the paper about every setting
again for every issue.

## What changed
- `trace.CodeIndex`: the words of the code are read once per scan. Each comment looks its words up. A new scan makes a new index.
- `rebuttal._in_paper`: what the paper says about a setting is asked once for all issues of a page.
- `api.reviews`: the result numbers are read once instead of twice.
- No change to what the page shows.

## Checked
- A made-up project with 250 generated code files (70,000 lines) and 17 issues: 25.5 s before, 1.3 s the first time and 0.7 s after that.
  The whole answer of `Engine.reviews()` was identical before and after (same hash, times left out).
- On a copy of the real project on the Mac mini: 34.8 s before, 5.8 s the first time after a scan and 0.8 s after that, identical answer.
- `app/tests/test_feedback_trace.py` (words, pairs, numbers; one index per scan).

## Limits
- The first view after a scan still takes about 6 s in that project.
- Between a file change and the next scan, the code matches come from the last scan.
