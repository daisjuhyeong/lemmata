---
type: adr
owner_agent: lead
status: proposed
sources:
  - "founder in the project thread, 2026-12-15: asked to organise his information with Karpathy's LLM-wiki and asked for a mechanism that updates it when sources change; answers to the plan's four questions: build it for alarm-analyzer first, update 'when I press a button and nightly', 'go with your recommendation' (claims and decisions need him, other pages apply with a badge), source access 'should be generalized because every people have different method'; for him the Mac mini reaches the NAS and the GPU server"
  - "https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f (raw / wiki / schema layers; ingest, query, lint; index.md and log.md; no automatic update trigger)"
  - "plan doc https://claude.ai/artifact/XY9ewjhmfHzR2dE8MPszKH ; ADR-015-claude-runs-on-the-hub.md ; ADR-016-use-ai-not-depend-on-it.md"
last_reviewed: 2026-12-15
---
# ADR-019: A research wiki per project, kept current by hashes, written by the researcher's own Claude

Status: **proposed** (Juhyeong approves).

## Context
Lemmata's understanding of a project is spread over about 40 JSON stores, one per page. Nothing holds one readable account of
"my research" that the researcher can check and that other pages (Feedback, Ask) can start from. Karpathy's LLM-wiki pattern
fits, but the gist has no way to follow a source that changes after it was ingested, which is Lemmata's normal case.

## Decision
1. Each project gets `<hub>/wiki/`: markdown pages (overview, claim, experiment, method, dataset, decision, note), `index.md`,
   append-only `log.md`, an editable `SCHEMA.md`, and its own git history.
2. Every page lists the exact source ids and their hashes it was written from. A source manifest (graph nodes, runs, claims,
   source locations) is rebuilt by rules. A page whose cited hash differs is stale; an uncited source is a candidate. No model.
3. Only the researcher's own Claude writes page text (ADR-015, ADR-016), through MCP (`wiki_brief`, `wiki_page`,
   `propose_wiki_pages`). Rules drop unknown ids and check quotes against the cited sources.
4. Claim and decision pages, and any page with a rules problem, wait for the researcher. Other pages apply at once with a
   "changed" badge until marked checked.
5. Updates run when the researcher presses Update wiki, and nightly on the hub (`wiki_nightly_hour`, default 3) for the
   owner's projects whose wiki is built and has something stale or uncited.
6. Source locations generalise where research lives: `path` (any folder the hub machine reads: NAS share, SMB/NFS mount of a
   GPU server, local folder) and `ssh` (read-only rsync into a mirror). Set only on the hub machine (`lemmata hub location`),
   never over HTTP. Big or binary files are fingerprinted by size and time, never read. The VS Code `agent` kind is later.

## Consequences
- The Feedback page (PR 22) can read the wiki first; that change is a follow-up.
- A run reads the location folders (`--add-dir`), so a location must not hold secrets the owner would not show Claude.
- Notion and Overleaf can join later as more raw sources without changing the wiki or the update loop.
