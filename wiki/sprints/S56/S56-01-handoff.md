---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the project thread 2026-12-14 (decision card "Yes, tests + GitHub App"), ../../decisions/ADR-018-saas-github-app-sign-in.md]
last_reviewed: 2026-12-14
---
# S56-01 SaaS step 1+2: second-user isolation tests, read-only GitHub App sign-in

**Ask (Juhyeong, 2026-12-14):** share one Lemmata website; people sign in with GitHub and use it with ease, as a SaaS,
without joining his Tailscale. Plan: https://claude.ai/artifact/B3VYbqq8G25ENVxmrAgVnY

**Done**
- `app/tests/test_s56_second_user.py`: owner (alice) and another account (bob) each with a project. Bob gets 404 on
  every GET route of alice's project (42), every write route of the pages added since S07 (15), the hub project routes,
  the garden (plant, mark, venue, research colour/phase), MCP with his own token, and the owner-only features; a
  paired device does not work on the public address. Found and fixed: `owner` in status shown to every signed-in
  person, and the garden's `folder` (the Mac's disk path) shown to everyone. Both are now owner-only.
- GitHub App + one-click sign-in (ADR-018): `hub/github.py` (`web_start`, `web_finish`, `_app_repos`, refresh with the
  secret for web tokens), `hub/routes.py` (`/api/hub/login/github`, `/api/hub/login/callback`, status
  `github_web_login`, `github_app_install`), `hub/cli.py` (`lemmata hub github-app`), `hub/config.py`
  (`github_app_slug`), `server.py` (several Set-Cookie lines), `web/hub/hub.js` (Sign in with GitHub button, "Use a
  sign-in code instead", login errors, install link in the repository picker), `web/hub/garden.js` (no disk path for
  others). `app/tests/test_s56_github_app.py` and `fake_github.py` (authorize, code exchange with PKCE, installations).
- `docs/PUBLIC-SITE.md` section 8: registering the GitHub App, field by field.

**Tests:** full suite 416 passed, 2 skipped (was 405 + 11 new).

**Needs Juhyeong:** approve ADR-018 (and ADR-006, still proposed); register the GitHub App; run
`lemmata hub github-app` and the public-url setup on the Mac mini. Not QA'd by the QA agent; no browser screenshot of
the new button yet (needs the public address and the app).
