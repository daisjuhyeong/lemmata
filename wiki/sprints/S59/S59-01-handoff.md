---
type: handoff
owner_agent: lead
status: done
sources:
  - "founder in the project thread, 2026-12-15 (see ADR-019 sources)"
  - "app/src/lemmata/engine/wiki.py ; app/tests/test_wiki.py"
last_reviewed: 2026-12-15
---
# S59-01 handoff: research wiki (LLM-wiki per project) with hash-based updates

Task (founder, 2026-12-15): organise "my research" across GitHub, VS Code, NAS / GPU server and local folders as an LLM-wiki,
with a mechanism that updates it when sources change; build it for alarm-analyzer so he can check it.

Built:
- `engine/wiki.py` (rules only): source manifest, source locations (`path`, `ssh`), page format with `sources:` id + hash,
  stale and candidate detection, proposals with rules checks, confirm / reject / seen / edit, `index.md`, `log.md`, git
  history, `SCHEMA.md`, lint (broken links, sources gone, duplicate titles).
- Engine API `wiki*`; HTTP `GET /api/wiki`, `/api/wiki/page`, `/api/wiki/lint`, `POST /api/wiki`.
- MCP `wiki_brief`, `wiki_page`, `propose_wiki_pages`; research task `wiki` (Update wiki button), 50-minute limit, the
  location folders passed to Claude Code with `--add-dir`.
- Hub: `lemmata hub location list|add|remove <project>`, ssh mirrors pulled with rsync on each sync, nightly run
  (`wiki_nightly_hour`, owner's projects only, once a day, only when built and something is stale or uncited).
- Web: Research wiki page under Growth record (list by type, waiting pages, page view with sources and history, edit).

Checked: `test_wiki.py` 16 tests; full suite 433 run, the one failure was the MCP tool list, updated. Browser checked on a
made-up demo project (screenshots in the project files, wiki-s59/). Not yet run with Claude on alarm-analyzer.

Open: run it on alarm-analyzer on the Mac mini (add NAS and GPU-server locations there); Feedback reads the wiki first.
