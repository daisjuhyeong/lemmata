---
type: handoff
owner_agent: lead
status: review
sources: [founder request in the project thread, 2026-12-14]
last_reviewed: 2026-12-14
---
# S55-01 Related works: experimented / used / referenced, why each is there, extracted from LaTeX and code

**Ask (Juhyeong, 2026-12-14):** related works are one of the most important parts of research. See them in Lemmata as a
table (lighter than the ODAD survey's per-model detail), categorise each as experimented or just referenced, show why each
paper was selected (tie it to the reference section), and extract baselines automatically from the GitHub and LaTeX code.
Trigger: Baselines said "No baseline yet" for alarm-analyzer, a submitted paper, because it waited for result files.

**Done**
- `engine/related.py`: one row per work, from three sources, rules only (no model, nothing run, no link opened).
  The procedure (P1-P6 paper, C1-C2 code, R1 results, J1 joining) is in the module docstring and shown on the page
  under "How Lemmata finds these".
  - Paper: every `\cite` joined to its .bib entry (bib.py now keeps author, venue, url, eprint); the section and the
    sentence around each citation (a table row is shown as its cells); cited in a results table -> experimented (P3);
    compared or run in an experiments section -> experimented (P4); dataset / library / protocol sentence -> used (P5);
    else referenced (P6). The name written just before a citation ("USAD~\cite{..}") becomes an alias.
  - Code: folders named `Name (Venue Year)` / `Name (library)` (C1); README tables whose first column names
    detectors / models / methods / metric families, with `owner/repo @ commit` as the code link (C2).
  - Results: the Setup page's baselines (R1).
  - Joining: short name (title before ":"), part of the bib key (tuli2022tranad -> TranAD), table row label, or the
    name before the cite. Unjoined code works stay as rows marked "not cited".
- The researcher confirms or corrects each category (dropdown) and types their own reason, which replaces Lemmata's;
  "Accept all proposals"; "Forget my mark". Stored in the hub's `related.json`. API: `GET /api/related`,
  `POST /api/related {action: mark|clear|confirm_all, id, category, why}`.
- Page: the Baselines page (key `baselines`, links unchanged) is now **Related works**, in a new sidebar group
  **Roots** (the garden already calls this page "the prior work you grow from"). The S30 baseline cards sit below the
  table; an experimented work has "Make a baseline card" / "Open its baseline card". The sidebar now has 8 pages
  (was 7): a deliberate change for review.
- Garden: the "Baselines listed" item falls back to experimented works found here when no result file names a baseline.

**Checked:** alarm-analyzer-eval's real code (41 works from its models/ and metrics/ folders and READMEs) with a small
synthetic LaTeX paper (his Overleaf source was not available here); `test_related.py` (5) new; full suite 374 run,
1 failure fixed (sidebar count). Screenshots: [before](screenshots/before.png), [after](screenshots/after.png),
[row open](screenshots/after-row-open.png), [confirmed with reasons](screenshots/after-confirmed.png),
[procedure](screenshots/after-procedure.png).

**Open:** have the owner's Claude (ADR-015) draft a one-line "why" per work from the citation sentences, for the
researcher to confirm; try it on his real Overleaf sources for alarm-analyzer, mcd_extension and ODAD.
