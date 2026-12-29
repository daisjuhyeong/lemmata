---
type: handoff
owner_agent: lead
status: draft
sources: [app/src/lemmata/web/hub/garden-fence.js, app/src/lemmata/web/hub/garden3d.js, app/src/lemmata/hub/garden.py]
last_reviewed: 2026-12-29
---
# S85-01 handoff: a fence and a name sign for the garden

Juhyeong, 2026-12-29: "is it possible to add a fence around my research and have a sign that says my name on it?"

## What changed
- A low picket fence stands round the bed, with a way in at the front. It grows with the garden.
- A sign at the front shows the person's name over "Research garden": their GitHub name, else their GitHub login, else "My research".
- Clicking the sign (or "Change the name on the sign" in Search) changes the name, up to 40 characters. Empty goes back to the GitHub name.
  It is kept per person in garden.json as `sign` (action `sign` of POST /api/hub/garden).
- The front of the fence and the sign step aside while a plant or a root is looked at, like the land there, so the roots stay in view.
- A garden with few plants is seen from a little farther out, so more of its fence shows.

## Checked
- The real garden page with made-up data in software WebGL: 1 and 5 plants, day and night, a selected plant, a phone width, a Korean name, renaming by clicking the sign.

## Limits
- With one plant, or at phone width, the ends of the fence are outside the first view.
