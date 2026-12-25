---
type: handoff
owner_agent: lead
status: draft
sources: [app/src/lemmata/engine/topics.py, app/tests/test_topics.py, wiki/sprints/S71/S71-01-handoff.md]
last_reviewed: 2026-12-25
---
# S74-01 handoff: topics across reviewers, with five checks

Juhyeong (25 Dec) chose "Topic board with five checks" after a real rebuttal: reviewers asked about the same topics "at a different
tone", and understanding each question, taking a position, checking that the reply answers it and checking it against the code took
too much time.

## What changed
- Feedback has a board above the reviews: topic, reviewers, significance, five checks, what is missing. A topic holds the asks of
  several reviewers. A comment that asks two things can be in two topics. A line says how many comments are in a topic.
- The status is computed: the first check that has not passed. 1 Understood (each ask in plain words, confirmed). 2 My position.
  3 Answers the ask (each ask tied to a sentence that is still in the saved reply). 4 Proven (each checkable sentence says what it
  rests on; each run has a verdict, and an exception must be written down). 5 Consistent (replies agree; "already done" is ticked).
- Lemmata fills in proof by itself for a cited [@evidence], numbers found in the results or the paper, and numbers in a table of the
  same reply. Sentences that name no number, result or setting are listed as argument.
- Replies are compared by rule: nearly equal lists with a member missing, and two counts of the same thing.
- Promises list "we will" and "we have revised" sentences with the section they name.
- Claude may propose topics, restatements and differences (`topics_brief`, `propose_topics`, task `topics`). It never reads notes or
  positions and never writes a reply. Nothing is used until the researcher accepts it, and topics they worked on are kept.
- "We will ... in Sec. 5.4.2" is now one to-do; the text used to stop at "Sec.".

## Checked
- `app/tests/test_topics.py`, and `app/tests/shots_s74_topics.py` in a browser ([screenshot](screenshots/topic-board.png), made-up reviews).
- Once on a real rebuttal, locally. No text of it is in this repository.

## Limits
- The proposal was written by hand in the test. The `topics` task has not been run with Claude Code on a real project.
- Which sentences need proof is decided by word rules, so one that needs proof can be listed as argument. Every one can be changed.
- The compare rules find lists and counts only. Other differences need "Compare my replies".
- The general comment is searched for promises but not compared with the replies.
