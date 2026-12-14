---
type: adr
owner_agent: lead
status: proposed
sources:
  - "founder in the project thread, 2026-12-14: 'in the end, I want to share a website of Lemmata and people log in with their github account and use Lemmata with ease'; 'I would not want to add them into my Tailscale. Think of Lemmata working as a SAAS'; chose 'Yes, tests + GitHub App' on the decision card"
  - "https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app (fetched 2026-12-14: web flow needs client_secret, PKCE S256, token limited to what both user and app can access, GET /user/installations and /user/installations/{id}/repositories)"
  - "https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens (fetched 2026-12-14: client_secret required to refresh unless the token came from the device flow)"
  - "ADR-006-public-multi-user-site.md ; ADR-015-claude-runs-on-the-hub.md ; plan doc https://claude.ai/artifact/B3VYbqq8G25ENVxmrAgVnY"
last_reviewed: 2026-12-14
---
# ADR-018: Lemmata as a SaaS: sign in through a read-only GitHub App, one click

Status: **proposed** (Juhyeong approves). Builds on [ADR-006](ADR-006-public-multi-user-site.md), which made the hub serve
other GitHub accounts on a public address and named the GitHub App as "a must before any open sign-up".

## Context
- Juhyeong wants one Lemmata website that researchers open, sign into with GitHub and use. Nobody joins his Tailscale.
  Pair codes stay for his own devices on the private address.
- ADR-006 signs people in with an OAuth app and the `repo` scope (write access to every repository) through the device
  flow (a code to copy to github.com). Both are heavier than a normal website.

## Decision
1. **A GitHub App replaces the OAuth app** once `lemmata hub github-app --client-id … --slug …` is run on the hub
   (client secret from standard input, stored in `hub/github_client_secret`, mode 600, never over HTTP, never echoed).
   The app asks for Repository Contents: read-only and Metadata: read-only, nothing else. A sign-in then reads only the
   repositories the person chose when installing the app; the repository picker lists them from
   `/user/installations/…/repositories` and links "Let Lemmata read more repositories" to the app's install page.
2. **One-click sign-in (web flow)** on the public address: `/api/hub/login/github` sends the browser to GitHub with a
   one-time state and a PKCE challenge; `/api/hub/login/callback` takes the code back, checks the state against a
   short-lived cookie set in the same browser (no login CSRF), admits the account under the existing sign-up rules
   (owner / invite / open, caps) and sets the session cookie. Errors come back as `/?login_error=<code>` with a plain
   sentence on the page. The sign-in code (device flow) stays as "Use a sign-in code instead".
3. **Tokens expire after 8 hours and renew**: web-flow tokens renew with the client secret, device-flow tokens without.
4. **Nothing else changes**: projects belong to one account (ADR-006), Claude for other people runs only on their own
   API key (ADR-015), Overleaf and the Notion mirror stay owner-only.
5. **Small fixes found by the second-user tests**: `owner` in `/api/hub/status` and the garden's disk folder are shown
   to the hub owner only.

## Consequences
- Juhyeong registers the GitHub App on his account (fields in `docs/PUBLIC-SITE.md`, section 8). Free.
- The app's callback must be the site's https address. Moving the site (Funnel address -> own domain) means editing the
  callback URL in the app settings and `--public-url`.
- People who signed in before keep their old OAuth token until they reconnect.
- Organisations can require approval before members install the app; the error says so.

## Not done here (plan steps 3-6)
VS Code and desktop app sign-in without pasted tokens; a public Notion "Connect"; hosting off the Mac mini with a
database; billing.
