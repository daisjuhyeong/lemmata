---
type: adr
owner_agent: lead
status: accepted (founder, project thread 2026-12-11 09:48 UTC: 'Use AI, not depend on it으로 확정')
sources:
  - "founder in the project thread, 2026-12-11 09:48 UTC: 'Use AI, not depend on it으로 확정'"
  - "ADR-010-lemmata-watches-writing-agents.md (decision 1, which this ADR amends)"
  - "feature review 2026-12-11: https://claude.ai/artifact/PP4ie7RN9X6XaQqnuEFmMW"
last_reviewed: 2026-12-11
---
# ADR-016: The product line is "Use AI, not depend on it"

Status: **accepted**. Amends [ADR-010](ADR-010-lemmata-watches-writing-agents.md) decision 1, which had replaced this line
with "make the agents' work visible and checkable".

## Decision
1. **Lemmata's line is "Use AI, not depend on it."** The researcher stays the one who understands and decides. Making
   the agents' work visible (ADR-010) is how Lemmata does that, not the goal itself.
2. **Every feature is judged by it.** An agent may propose; rules check the proposal; only the researcher confirms
   (ADR-007, ADR-014, ADR-015 stay as they are).
3. **Text an agent writes for the paper is the researcher's only after the researcher has read and confirmed it.** This
   applies first to LaTeX "Written for you" and to the Baselines field "how this work differs" (follow-up, not built here).

## Consequences
- ADR-010 decisions 2 to 5 stand. Its decision 1 now reads as the means, not the product line.
- The two follow-ups in decision 3 need a build task each.
