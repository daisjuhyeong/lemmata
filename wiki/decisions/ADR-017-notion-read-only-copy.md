---
type: adr
owner_agent: lead
status: proposed
sources: [founder request in the project thread, 2026-12-14; founder choice "Build the Notion mirror" on the proposal card, 2026-12-14]
last_reviewed: 2026-12-14
---
# ADR-017 Notion as a read-only source, kept as a local copy

**Status:** proposed (needs Juhyeong's approval). Amends the S05/S07 "Notion: not now".

**Decision:** the hub may follow one Notion page per project with the owner's own integration secret. It reads only, and
stores what it read as plain text in a git repository inside the project folder on the owner's computer; Lemmata's
comparisons work on that copy. No model reads it (ADR-006). Other users' projects cannot use the owner's secret.

**Why:** his survey notes, model tables and to-dos live in Notion; the data must stay on his computer and in Lemmata. A local
git copy reuses what Lemmata already does with papers (versions, differences, Trail) and keeps a history Notion's API does not give.

**Consequences:** polling, not webhooks (the hub has no public HTTPS address by default); changes seen at sync granularity.
