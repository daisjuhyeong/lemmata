---
type: handoff
owner_agent: lead
status: draft
sources: [wiki/sprints/S61/S61-01-handoff.md, wiki/decisions/ADR-016-use-ai-not-depend-on-it.md]
last_reviewed: 2026-12-15
---
# S62-01 handoff: the Feedback check, digested

Juhyeong found the check screen too crowded (30 rows, 24 buttons) and chose the mock-up with one "why it needs you"
line per item that opens to its fix, one card per step, weak matches folded, without missing a discrepancy.

## What changed
- engine/trace.py `digest()` (returned as `check.digest`): rules sort the same findings into
  - **needs**: earlier decisions, shared settings (with the RQ they feed), sentences that quote a table that will change
    (attached to the last step that changes it), key numbers, strong places no step reaches (one grouped line), Claude notes.
    No cap. Each has `why` (one line), `detail`, `fixes` (add a step, add places to a step, open, leave). Handled ones are
    stored with `leave` under a `k:` key and counted as resolved (undo available).
  - **cards**: per step, what it changes, a count of what moves (with the chain behind "show"), downstream tables not in the
    plan, how many needs concern it, claims to re-check.
  - **weak**: line places tied only by words (no graph path, no number, no claim, no step reaching them). Folded, listed by name.
- `_resolve`: a step can now name a node or paper line that is not on the map (e.g. a sentence quoting Table 3).
- web/reviews.js: new fbCheck (lead sentence, needs rows with Fix, cards, folded weak, "Show everything" with the old lists).
- Merged origin/next (PR 24 + 25): "no wiki" now links to the wiki card on Home.

## Checked
Full suite 449 OK (2 skipped). New tests FeedbackDigest (nothing in `missed` is lost; fixes clear their line).
Screenshots in screenshots/ on the synthetic demo.
