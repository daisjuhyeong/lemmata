---
type: handoff
owner_agent: lead
status: draft
sources: [app/src/lemmata/engine/topics.py, app/src/lemmata/engine/runs.py, docs/RUN-CAPTURE.md, wiki/sprints/S74/S74-01-handoff.md]
last_reviewed: 2026-12-25
---
# S75-01 handoff: the topic board reads the run log

Juhyeong (25 Dec) chose "Link the board to your logged runs" as the next part of the rebuttal to automate. Until now a run on the
board was typed in by hand.

## What changed
- A run entry can be tied to up to 20 logged runs (VS Code terminal, results watcher, coding agent). Its result file fills in, and
  its command, commit, state and numbers are read live from the log.
- A number in a reply is also looked up in the runs tied to the topic, and in the mean of a metric over several of them.
- When a number is in no result file but is in the log, the sentence says which run holds it, with "Link this run".
- When the same command was run again later, the entry offers the newer run.
- A failed run proves nothing: the check stays open until a run that finished is tied. The verdict is always the researcher's.

## Checked
- `app/tests/test_topics.py`, and `app/tests/shots_s74_topics.py` in a browser ([screenshot](screenshots/topic-board-linked.png), made-up runs).

## Limits
- Not tried with a real run log. The numbers come from what the extension or the agent hook logged; a run without logged numbers can
  be tied but proves no number.
- A match says the number is in the run, not that the sentence describes it correctly. One number is searched only when it has three
  decimals or more; the search covers the newest 400 runs with numbers, the menu the newest 60.
- Notebooks, Weights & Biases and MLflow are still not read.
