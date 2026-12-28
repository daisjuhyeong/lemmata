---
type: handoff
owner_agent: lead
status: draft
sources: [docs/PUBLIC-SITE.md, wiki/decisions/ADR-006-public-multi-user-site.md, wiki/decisions/ADR-018-saas-github-app-sign-in.md]
last_reviewed: 2026-12-22
---
# S73-01 handoff: one invite link

Juhyeong (22 Dec): people who come in from the link he shares (the introduction page) should count as invited.

## What changed
- `lemmata hub config --invite-link new|off|CODE` keeps one code in `invite_code`. The link is `<public_url>/?invite=<code>`.
- While `signup` is `invite`, a new account is admitted when its sign-in started with that code (one-click and sign-in code).
  `owner` mode ignores it, and `max_users` still applies. People who joined stay after the link is replaced or ended.
- The site takes the code out of the address bar, keeps it for the tab, and never sends it to GitHub. `/api/hub/status` answers
  only whether a given code is valid.

## Why not `--signup open`
Open sign-up admits anyone who finds the public address and cannot be ended for one link. The link can be, without a restart.

## Limits
- Whoever has the link can pass it on. There is one link at a time, with no per-link count or expiry; `off` or `new` ends it.
- The items under "Before you invite people" in ADR-006 are Juhyeong's and are not covered here.
