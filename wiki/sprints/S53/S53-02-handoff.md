---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the project thread, 2026-12-14]
last_reviewed: 2026-12-14
---
# S53-02 Faster first load of the research garden

**Ask (Juhyeong, 2026-12-14):** the garden takes more than two seconds to appear when the page first opens. Why?

**Where the time went (before)**
- The scripts loaded one after another: garden.html, then garden.js, then garden3d.js, then three.js (580 KB). Static files
  were sent uncompressed with `Cache-Control: no-store`, so every visit downloaded all of them again.
- The request for the garden data started only after all of those had loaded (a static import).
- On the hub, a page load re-read every research once the last read was older than 30 s (MEMO_LOAD), and waited for it.
  After a hub restart a busy research held the page up to 12 s (BUDGET) even when its last copy was on disk.
- The grow-in animation: a fixed step per frame, about 0.9 s at 60 fps and longer on a busy machine.

**Done**
- `server.py` static files: gzip when accepted (three.js 580 KB -> about 150 KB), `ETag` + `Cache-Control: no-cache`, so a
  repeat visit gets 304s. Updates still show on the next load.
- `garden.html`: `modulepreload` for every garden script, so they download in parallel.
- `garden.js`: garden3d.js is imported dynamically, beside the data request; the garden as last seen in this browser
  (`lemmata.garden.last`, already kept for offline) is drawn at once, then updated in place when the hub answers
  ("Updating…" in the status line meanwhile); polls again after 1.5 s while the hub lists research as `refreshing`.
- `garden3d.js`: `build(d, {quiet: true})` updates the plants without growing them again or moving the camera; the grow-in
  is time based (900 ms).
- `hub/garden.py`: an old in-memory read is answered at once and read again in the background (`refreshing`); a research
  with a last copy on disk waits at most QUICK = 0.4 s.

**Measured on the Mac mini (preview data, before):** mcd-extension dominates. Cold scan 15 s, of which about 13 s is the
untraced-numbers check (checks.py: every number in ~1,575 code files rounded to every paper precision, 53 M round() calls);
its garden takes 4 to 6 s even on a warm engine because setup.mentions() searched every paper line and code file three times
(Setup, baselines, to-do). Other projects: 0.4 to 2.7 s. Static files: about 2 ms each on the machine itself.

**Also done (engine)**
- `engine/checks.py` `_tracer`: the numbers are sorted once and each paper number checks only its neighbours, with the same
  round() test as before (same answers; a test compares both on random data).
- `engine/setup.py` `_mentions_cached`: mentions remembered on the scanned graph per item's tokens, so a garden read searches once.

**Measured** (this container, 4 projects with a simulated 1.5 s read each, headless Chrome; painted / up to date):
before 2.4 s / 2.5 s first visit, 2.2 s / 2.3 s coming back; after 1.6 s / 2.8 s first visit (empty browser), 0.7 s / 2.2 s
coming back. Tests: app/tests/test_s53_speed.py.

**Trade-off to watch:** for a second or two after opening, the garden can show what it showed last time (the status line
says "Updating…") before it updates in place.
