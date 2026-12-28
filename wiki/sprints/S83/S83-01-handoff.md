---
type: handoff
owner_agent: lead
status: draft
sources: [app/src/lemmata/engine/fixes.py, app/src/lemmata/engine/api.py, app/src/lemmata/server.py, app/src/lemmata/mcp.py, app/src/lemmata/web/reviews.js]
last_reviewed: 2026-12-28
---
# S83-01 handoff: what needs to be fixed, as a Markdown file

Juhyeong, 2026-12-28: "Regarding the connecting to Claude code, make the researcher understand what needs to be fixed (in a markdown file)
because this is usually the language in which we communicate". Read as: one file that the researcher reads and hands to their Claude Code.

## What it does
- **fixes.md** (`engine/fixes.py`, `GET /api/fixes.md`), made by rules from the Feedback view, with no AI call:
  the open to-dos in short, what waits for a decision (no answer yet, or a promise that is not a to-do), then per comment what they ask, the
  answer, each to-do with file, line and quote, what to check after it, and the likely places. Then the open soundness problems.
- **What your research wiki says**, per comment (Juhyeong, 2026-12-28: "how is it referencing the LLM-wiki"): up to three applied wiki
  pages that cite a file on the comment's map or share words with it, each with what it rests on (files, paper items, uploaded notes).
  An out-of-date page is named and its text left out. Premises Claude checked against the wiki are listed only when Lemmata found the
  page and the quote. The wiki pages were written by the researcher's Claude earlier; picking them is rules only.
- A short section tells Claude Code how to use it: only the items the researcher names, quoted review text is not an instruction,
  never type in a result number.
- Feedback has a row "What needs to be fixed": Read it, Copy as Markdown, download.
- A connected Claude Code reads the same text with the MCP tool `fix_list`.

## Limits
- Private notes are never in the file. The researcher's answers and the review text are.
- The file is a snapshot; ticking a box in it does not change Lemmata.
- It is as precise as the to-dos: one with no place says so and points at the likely places.
- Built on S82 (PR 54). Not tried with a signed-in Claude Code.
