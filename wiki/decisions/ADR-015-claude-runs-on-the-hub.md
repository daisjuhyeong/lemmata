---
type: adr
owner_agent: lead
status: accepted (founder, project thread 2026-12-09: card "How should Lemmata run Claude for Ready to submit, without the copy step?", chose "Both")
sources:
  - "founder in the project thread, 2026-12-09: 'For the ready to submit, I do not want copy prompt to claude code, rather just run the internal llm, so connect the claude of my account with Lemmata so that necessary runs are through our account.'"
  - "https://code.claude.com/docs/en/legal-and-compliance (apps may not offer Claude.ai login or route other people's requests through a Free/Pro/Max plan; API keys are billed to their owner)"
  - "ADR-006-public-multi-user-site.md (no model on the hub; amended here) ; ADR-014-venue-readiness.md"
last_reviewed: 2026-12-09
---
# ADR-015: Claude runs on the hub, on the owner's own plan for the owner's projects, and on each person's own API key otherwise

Status: **accepted**, 2026-12-09 (the founder chose "Both" on the decision card). Amends ADR-006 ("no model on the hub").

## Context
ADR-014 made venue research a copy-and-paste prompt for the researcher's own Claude Code. Juhyeong wants one button that
runs it. Anthropic's terms allow a person to run the unmodified Claude Code program on their own plan, but not an app
that signs other people in with Claude.ai or routes their requests through someone's Free/Pro/Max plan.

## Decision
1. **The owner's projects use the owner's Claude Code.** For the hub owner (or the person running Lemmata locally) the hub
   runs `claude -p` on that machine, signed in with the owner's own plan, with only WebSearch and WebFetch, in an empty
   folder, without MCP servers and with any API key variable removed. Lemmata never sees or stores the sign-in.
2. **Anyone else uses only their own Anthropic API key.** Saved under Account, one file per person (mode 600), never sent
   back to the browser, removed with the account. Calls use the anthropic SDK (claude-opus-5-5, web search and fetch,
   server-side fallbacks), billed to that key. If a person has no key, the button is not offered; the copy prompt stays.
   Another person's work never runs on the owner's plan.
3. **Nothing changes in what Claude may do.** The answer goes through `propose_venue`: rules drop items without an https
   source or a runnable check, and the researcher confirms. The run is a background job per project; the page shows its
   state and says why it failed.

## Consequences
- The owner's plan limits are spent by research runs (one per click, about a few minutes each).
- The hub needs `claude` installed and signed in on the Mac mini (`claude_bin` in config if it is not on the launchd PATH),
  and the `anthropic` package only for API keys (`pip install 'anthropic>=1.1'`; optional extra `api`).
- Only venue research uses this now. Other agent proposals (survey map, key numbers) can use the same runner later.

## Extended 2026-12-09 (S42; founder chose "All six, in the order listed")
The same two ways now run six more proposal steps: survey claims and taxonomy, baseline cards, key numbers, project map,
next experiment and LaTeX. Claude works through Lemmata's own MCP tools for that one project only: every read tool plus
the one proposal tool of the step (Claude Code reaches them over a one-time token on the server's own address; an API
key run calls them in process). A run gets either the project's files (Read, Grep, Glob) or the web (baselines), never
both. Nothing edits code or runs experiments, and every proposal waits for the researcher's confirm as before.
