"""The research garden on the hub (S43): every project of one person as a plant, shared roots, a calendar and what is on-going.

Stored on the hub's own computer, in the data folder (default ~/Lemmata):
    garden/garden.json          the person's choices: colour per research, links (VS Code, Claude, Overleaf), confirmed roots,
                                goals and milestones, on-going items they added
    garden/index.md             every research in one line with its three scores            (written by Lemmata)
    garden/research/<name>.md   one page per research: checklist, branches, [[root]] links   (written by Lemmata)
    garden/roots/<name>.md      one page per confirmed root, with backlinks                  (written by Lemmata)
    garden/log.md               append-only: a research's stage changed, a root was confirmed
This follows Karpathy's LLM Wiki (index.md, log.md, pages that link to each other), so the folder opens as an Obsidian
vault and draws the same graph. Scores and automatic on-going items are never stored: they are computed from the projects.
Another person on the public site gets garden/users/<login>/ instead.

Roots: Lemmata suggests a concept shared by two or more projects (engine/garden.py CONCEPTS); the researcher confirms,
renames or dismisses it, and may put it under another root (founder, 2026-12-11: "공통의 뿌리는 Lemmata가 제안하고 내가 확정").
"""
import json
import re
import secrets
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait as _wait
from datetime import date, datetime, timezone
from pathlib import Path

from lemmata.engine import garden as gardenmod

SCHEMA = "lemmata.hub.garden/1"
# 8 hues that read apart on the sage page, light and dark (checked against tokens.css)
PALETTE = ["#d98c7a", "#6fb3c4", "#c9a94f", "#8f7fc8", "#6fa77f", "#c77fa6", "#5f8fbf", "#b8865b"]
# a suggested root sits under another one when both are suggested or confirmed
PARENT = {"concept-drift": "data-streams", "temporal-dependency": "time-series", "data-streams": "anomaly-detection",
          "time-series": "anomaly-detection", "evaluation-metrics": "anomaly-detection"}
# Where a paper is on its way out (the founder's choice, 2026-12-11): it flowers when it is submitted and bears fruit when it
# is accepted. Before submission the plant grows by its checklist score but stops at "budding" ("ready" when the score
# would have bloomed); under review and rebuttal it blooms and waits; a rejection goes back to budding to be revised.
SUBMIT_STATES = ("drafting", "submitted", "rebuttal", "accepted", "rejected")
SUBMIT_WORDS = {"drafting": "Not submitted", "submitted": "Under review", "rebuttal": "Rebuttal", "accepted": "Accepted", "rejected": "Revise and resubmit"}
# Where the research is, in the founder's own words (2026-12-12), shown instead of the plant words (sprout, leafing...):
#   ideation   the beginning
#   developing the motivation is thorough and the research idea is fixed
#   drafting   the experiments are somewhat done and the LaTeX / Overleaf writing has started
#   review     after submission (submitted, rebuttal)
#   revision   the work was not accepted
# plus "accepted" at the end. Lemmata reads the phase from the checklist and the submission state; the researcher can set it.
PHASES = ("ideation", "developing", "drafting", "review", "revision", "accepted")
PHASE_WORDS = {"ideation": "Ideation", "developing": "Developing", "drafting": "Drafting", "review": "Review", "revision": "Revision", "accepted": "Accepted"}
TARGETS = ("lemmata", "vscode", "github", "overleaf", "claude", "url")
_lock = threading.Lock()
# Reading a research for the garden can take long the first time (a cold engine, or a sync holding the project's lock), so
# each one runs on a worker; the page gets what is ready within BUDGET seconds, the last good copy (CACHE, in the project's
# hub folder) for the rest, and polls again while anything is still "pending".
BUDGET = 12.0
QUICK = 0.4
CACHE = "garden_last.json"
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="garden")
_inflight = {}
_flock = threading.Lock()
# The last read of each research, kept in memory: a calendar or root change does not touch any research, so it answers
# from here instead of reading every project again (that made dragging a goal slow). Valid while the project's last sync
# is unchanged; a page load uses it for MEMO_LOAD seconds, a garden change for MEMO_ACT seconds. A checklist mark drops it.
# S53: past MEMO_LOAD a page load no longer waits for the new read: it gets the last one at once, listed in "refreshing", and
# the page asks again a moment later (the garden is then updated in place, without growing again).
MEMO_LOAD, MEMO_ACT = 30.0, 900.0
_memo = {}


def forget(pid):
    with _flock:
        _memo.pop(pid, None)
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class GardenError(Exception):
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def folder(data, user, owner):
    base = Path(data.root) / "garden"
    if user and owner and user.lower() != owner.lower():
        return base / "users" / re.sub(r"[^a-z0-9-]", "", user.lower())[:40]
    return base


def load(path):
    try:
        d = json.loads((path / "garden.json").read_text("utf-8"))
    except (OSError, ValueError):
        d = None
    if not isinstance(d, dict):
        d = {}
    d.setdefault("schema", SCHEMA)
    for k, v in (("projects", {}), ("roots", []), ("dismissed", []), ("goals", []), ("ongoing", []), ("stages", {})):
        if not isinstance(d.get(k), type(v)):
            d[k] = v
    return d


def save(path, d):
    path.mkdir(parents=True, exist_ok=True)
    tmp = path / ("garden.json.%s" % secrets.token_hex(4))
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(path / "garden.json")


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(v, n, what, required=True):
    if v is None and not required:
        return None
    if not isinstance(v, str) or not v.strip() or len(v) > n:
        raise GardenError("%s must be text of 1 to %d characters" % (what, n))
    return v.strip()


def _url(v, what):
    if v in (None, ""):
        return None
    if not isinstance(v, str) or len(v) > 600 or not re.match(r"^(https://|vscode://|vscode-insiders://|cursor://|file:///|claude://)", v):
        raise GardenError("%s must start with https://, vscode://, cursor://, claude:// or file:///" % what)
    return v


# ------------------------------------------------------------------ building the page
def research_links(summary, prefs):
    """Where each research opens. The person's own links win; otherwise what the project already knows."""
    repo = summary.get("code_repo")
    ps = summary.get("paper_source") or {}
    own = prefs.get("links") or {}
    out = {"lemmata": "/p/%s/" % summary["id"],
           "github": "https://github.com/%s" % repo if repo else None,
           "vscode": "https://vscode.dev/github/%s" % repo if repo else None,
           "overleaf": "https://www.overleaf.com/project/%s" % ps["project_id"] if ps.get("kind") == "overleaf" else None,
           "paper": "https://github.com/%s" % ps["repo"] if ps.get("kind") == "github" else None,
           "claude": "https://claude.ai/code"}
    for k in ("vscode", "claude", "overleaf", "github"):
        if own.get(k):
            out[k] = own[k]
    return out


def suggest_roots(rows, g):
    """Concepts that two or more projects share, not yet confirmed or dismissed."""
    have = {r["id"] for r in g["roots"]}
    by = {}
    for r in rows:
        for c in r.get("concepts") or []:
            by.setdefault(c["id"], {"id": c["id"], "name": c["name"], "projects": [], "weight": 0})
            by[c["id"]]["projects"].append(r["id"])
            by[c["id"]]["weight"] += c["weight"]
    out = []
    for cid, s in by.items():
        if len(s["projects"]) >= 2 and cid not in have and cid not in g["dismissed"]:
            par = PARENT.get(cid)
            s.update(state="suggested", parent=par if par and (par in by or par in have) else None)
            out.append(s)
    out.sort(key=lambda s: -s["weight"])
    return out[:12]


def build(mgr, user, owner, data, today=None, reuse=MEMO_LOAD):
    path = folder(data, user, owner)
    with _lock:
        g = load(path)
    today = today or date.today().isoformat()
    rows, errors, pending, refreshing = [], [], [], []
    pids = list(mgr.ids(user))
    memo, again = {}, []
    for pid in pids:
        m = _memo.get(pid)
        if m and m["key"] == _sync_key(mgr, pid):
            memo[pid] = m
            if time.time() - m["at"] >= reuse:      # S53: answer from the last read now and read again in the background
                again.append(pid)
    with _flock:
        futs = {}
        for pid in pids:
            f, started = _inflight.get(pid) or (None, 0)
            if pid in memo:
                if pid in again:
                    if f is None or f.done():
                        _inflight[pid] = (_pool.submit(_read_one, mgr, pid), time.time())
                    refreshing.append(pid)
                continue
            if f is None or (f.done() and time.time() - started > 60):    # a finished read left from long ago: read again
                f = _pool.submit(_read_one, mgr, pid)
                _inflight[pid] = (f, time.time())
            futs[pid] = f
    if futs:
        # S53: a research with a last good copy (CACHE) waits only QUICK seconds, then the page shows that copy and asks again
        # shortly; only one never read before waits up to BUDGET seconds.
        _wait(list(futs.values()), timeout=min(QUICK, BUDGET))
        slow = [pid for pid, f in futs.items() if not f.done()]
        cached = {pid: _cached(mgr, pid) for pid in slow}
        never = [futs[pid] for pid in slow if not cached[pid]]
        if never and BUDGET > QUICK:
            _wait(never, timeout=BUDGET - QUICK)
    for i, pid in enumerate(pids):
        f, stale = futs.get(pid), None
        if f is None:
            sm, gd = memo[pid]["sm"], memo[pid]["gd"]
        elif f.done():
            with _flock:
                if (_inflight.get(pid) or (None,))[0] is f:
                    del _inflight[pid]
            try:
                sm, gd = f.result()
            except Exception as e:      # one broken project must not hide the garden
                errors.append({"id": pid, "name": _name(mgr, pid), "error": str(e)[:200]})
                continue
        else:
            c = cached.get(pid) or _cached(mgr, pid)
            if not c:
                pending.append({"id": pid, "name": _name(mgr, pid)})
                continue
            sm, gd, stale = c["summary"], c["garden"], c.get("at")
            refreshing.append(pid)
        pref = g["projects"].get(pid) or {}
        rows.append({"id": pid, "name": sm.get("name") or pid, "short": pref.get("short"), "color": pref.get("color") or PALETTE[i % len(PALETTE)],
                     "kind": gd["kind"], "title": gd.get("title"), "core": gd.get("core"), "stage": gd["stage"], "score": gd["score"],
                     "axes": gd["axes"], "plant": gd["plant"], "concepts": gd["concepts"], "links": research_links(sm, pref),
                     "code_repo": sm.get("code_repo"), "deadlines": gd.get("deadlines") or [], "venue": gd.get("target_venue"), "todo": gd.get("todo") or [],
                     "counts": sm.get("counts"), "last_sync": sm.get("last_sync"), "stale": stale, "aspects": gd.get("aspects") or [], "care": gd.get("care") or []})
        lifecycle(rows[-1], pref.get("submission"))
        phase(rows[-1], pref.get("phase"))
    ids = {r["id"] for r in rows}
    roots = [dict(r, projects=[p for p in r.get("projects") or [] if p in ids]) for r in g["roots"]]
    cal = calendar(rows, g)
    for r in rows:
        r["alert"] = due_soon(cal, r["id"], today)
    out = {"schema": SCHEMA, "today": today, "research": rows, "roots": roots, "suggested": suggest_roots(rows, g),
           "calendar": cal, "ongoing": ongoing(rows, g, today), "goals": g["goals"], "errors": errors, "pending": pending, "refreshing": refreshing,
           "folder": str(path), "palette": PALETTE, "sign": g["sign"] if isinstance(g.get("sign"), str) else None}
    try:
        changed = mirror(path, out, g)
        if changed:
            with _lock:
                g2 = load(path)
                g2["stages"] = g["stages"]
                save(path, g2)
    except OSError as e:
        out["mirror_error"] = str(e)[:200]
    return out


def _items(row):
    return {i["id"]: i for a in (row.get("axes") or {}).values() for i in a.get("items") or []}


def phase(row, chosen=None):
    """Set row["phase"] (PHASES): the researcher's choice if any, else read from the submission state and the checklist."""
    st = (row.get("submission") or {}).get("state")
    it = _items(row)
    on = lambda k, full=False: (it.get(k) or {}).get("state") in (("done",) if full else ("done", "part"))
    motive = sum(on(k, True) for k in ("d_what", "d_today", "d_new", "d_who"))
    writing = sum(on(k) for k in ("w_abstract", "w_intro", "w_method", "w_results"))
    runs = sum(on(k) for k in ("x_train", "x_eval", "x_readme", "x_linked"))
    if st in ("submitted", "rebuttal"):
        auto, why = "review", "Submitted, waiting for the reviews."
    elif st == "rejected":
        auto, why = "revision", "Not accepted; being revised."
    elif st == "accepted":
        auto, why = "accepted", "Accepted."
    elif writing >= 2 and runs >= 2:
        auto, why = "drafting", "Experiments are under way and the paper has %d of 4 main parts written." % writing
    elif on("d_core", True) or motive >= 3:
        auto, why = "developing", "The idea is fixed: %s." % ("you confirmed the core message" if on("d_core", True) else "%d of 4 motivation questions answered" % motive)
    else:
        auto, why = "ideation", "The motivation and the core idea are still open (%d of 4 motivation questions answered)." % motive
    p = chosen if chosen in PHASES else auto
    row.update(phase=p, phase_word=PHASE_WORDS[p], phase_auto=auto, phase_why=why if p == auto else "Set by you (Lemmata reads: %s)." % PHASE_WORDS[auto])
    if p == "ideation":      # the very beginning is a seed on the dirt, not a plant (founder, 2026-12-15), whatever the checklist score
        row.update(stage="seed", ready=False)
    return row


def lifecycle(row, sub):
    """Set the row's stage from its checklist growth and where the paper is in submission (SUBMIT_STATES)."""
    sub = dict(sub) if isinstance(sub, dict) else {}
    st = sub.get("state") if sub.get("state") in SUBMIT_STATES else "drafting"
    growth = row["stage"]
    if st in ("submitted", "rebuttal"):
        stage = "blooming"
    elif st == "accepted":
        stage = "fruiting"
    else:
        stage = "budding" if growth == "blooming" else growth
    sub["state"], sub["word"] = st, SUBMIT_WORDS[st]
    row.update(stage=stage, growth=growth, ready=(st in ("drafting", "rejected") and growth == "blooming"), submission=sub)
    return row


def _sync_key(mgr, pid):
    try:
        return mgr.meta(pid).get("last_sync")
    except Exception:
        return None


def _read_one(mgr, pid):
    t0 = time.time()
    key = _sync_key(mgr, pid)
    sm = mgr.summary(pid)
    a = mgr.app(pid)
    with a.lock:
        gd = a.engine.garden()
        try:
            a.engine.hub.write_json(CACHE, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "summary": sm, "garden": gd})
        except Exception:       # the copy is only a fallback
            pass
    with _flock:
        _memo[pid] = {"at": time.time(), "key": key, "sm": sm, "gd": gd}
    dt = time.time() - t0
    if dt > 3:
        print("lemmata hub: garden read %s in %.1fs" % (pid, dt), file=sys.stderr, flush=True)
    return sm, gd


def _cached(mgr, pid):
    try:
        c = mgr.app(pid).engine.hub.read_json(CACHE, None)
    except Exception:
        return None
    return c if isinstance(c, dict) and isinstance(c.get("summary"), dict) and isinstance(c.get("garden"), dict) else None


def _name(mgr, pid):
    try:
        return mgr.meta(pid).get("name") or pid
    except Exception:
        return pid


SOON_DAYS = 7


def due_soon(events, research_id, today, days=SOON_DAYS):
    """The star on a plant (the founder's ask, 2026-12-11): open calendar items of this research that fall due within
    `days` (a deadline on its day, a goal on its last day), and goals already past their end and not done. -> None or
    {"items": [{title, date, kind, days, overdue}], "first": the nearest, "urgent": overdue or due within 2 days}."""
    t0 = date.fromisoformat(today)
    items = []
    for e in events:
        if e.get("research") != research_id or e.get("done"):
            continue
        d = e["start"] if e.get("kind") == "deadline" else (e.get("end") or e["start"])
        try:
            n = (date.fromisoformat(d) - t0).days
        except ValueError:
            continue
        overdue = n < 0 and bool(e.get("editable"))
        if overdue or 0 <= n <= days:
            items.append({"title": e["title"], "date": d, "kind": e.get("kind"), "days": n, "overdue": overdue})
    items.sort(key=lambda x: x["date"])
    return {"items": items, "first": items[0], "urgent": any(x["overdue"] or x["days"] <= 2 for x in items)} if items else None


def calendar(rows, g):
    color = {r["id"]: r["color"] for r in rows}
    name = {r["id"]: r.get("short") or r["name"] for r in rows}
    ev = []
    for r in rows:
        for dl in r["deadlines"]:
            if not isinstance(dl, dict) or not dl.get("date"):
                continue
            ev.append({"id": "dl:%s:%s" % (r["id"], dl.get("id") or dl["date"]), "research": r["id"], "title": dl.get("title") or "Deadline",
                       "start": dl["date"][:10], "end": dl["date"][:10], "kind": "deadline", "color": color[r["id"]], "label": name[r["id"]], "editable": False})
        sub = r.get("submission") or {}
        if sub.get("due") and sub.get("state") in ("submitted", "rebuttal"):
            ev.append({"id": "sub:%s" % r["id"], "research": r["id"], "title": (sub.get("due_label") or ("Rebuttal due" if sub["state"] == "rebuttal" else "Decision")),
                       "start": sub["due"], "end": sub["due"], "kind": "deadline", "color": color[r["id"]], "label": name[r["id"]], "editable": False})
    for gl in g["goals"]:
        if gl.get("research") in color:
            ev.append({"id": gl["id"], "research": gl["research"], "title": gl["title"], "start": gl["start"], "end": gl.get("end") or gl["start"],
                       "kind": gl.get("kind") or "goal", "color": color[gl["research"]], "label": name[gl["research"]], "editable": True, "done": bool(gl.get("done"))})
    ev.sort(key=lambda e: (e["start"], e["end"]))
    return ev


AUTO_TARGET = {"experiments": "vscode", "setup": "vscode", "bench": "vscode", "numbers": "lemmata", "claims": "lemmata", "checks": "overleaf", "latex": "overleaf"}


def ongoing(rows, g, today):
    """What each research is in the middle of: the items you added, then Lemmata's to-do items that wait on you, then the
    nearest deadline. Each says where it opens."""
    out = []
    by = {r["id"]: r for r in rows}
    for o in g["ongoing"]:
        r = by.get(o.get("research"))
        if r and not o.get("done"):
            out.append({"id": o["id"], "research": r["id"], "color": r["color"], "label": r.get("short") or r["name"], "title": o["title"],
                        "target": o.get("target") or "lemmata", "url": o.get("url") or r["links"].get(o.get("target") or "lemmata"), "by": "you"})
    for r in rows:
        n = 0
        for t in r["todo"]:
            if not t.get("needs_you") or n >= 3:
                continue
            view = (t.get("target") or {}).get("view")
            tgt = AUTO_TARGET.get(view, "lemmata")
            url = r["links"].get(tgt) or r["links"].get("paper") if tgt == "overleaf" else r["links"].get(tgt)
            if not url:
                tgt, url = "lemmata", r["links"]["lemmata"]
            if tgt == "lemmata" and view:
                url = "%s#%s" % (r["links"]["lemmata"], view)
            out.append({"id": "todo:%s:%s" % (r["id"], t["key"]), "research": r["id"], "color": r["color"], "label": r.get("short") or r["name"],
                        "title": t["text"], "why": t.get("why"), "target": tgt, "url": url, "by": "lemmata", "due": t.get("due")})
            n += 1
        nxt = next((d for d in sorted((d for d in r["deadlines"] if isinstance(d, dict) and d.get("date")), key=lambda d: d["date"]) if d["date"][:10] >= today), None)
        if nxt:
            out.append({"id": "next:%s" % r["id"], "research": r["id"], "color": r["color"], "label": r.get("short") or r["name"],
                        "title": "%s on %s" % (nxt.get("title") or "Deadline", nxt["date"][:10]), "target": "lemmata",
                        "url": r["links"]["lemmata"] + "#trail", "by": "lemmata", "due": nxt["date"][:10]})
    return out[:40]


# ------------------------------------------------------------------ changes the person makes
def act(data, user, owner, body, research_ids):
    """One change to the garden. -> the action done. research_ids: the projects this person owns."""
    path = folder(data, user, owner)
    a = body.get("action")
    with _lock:
        g = load(path)
        if a == "research":      # colour, short name, links
            pid = body.get("research")
            if pid not in research_ids:
                raise GardenError("unknown research")
            p = g["projects"].setdefault(pid, {})
            if "color" in body:
                c = body["color"]
                if c is not None and (not isinstance(c, str) or not re.match(r"^#[0-9a-fA-F]{6}$", c)):
                    raise GardenError("color must look like #a1b2c3")
                p["color"] = c
            if "short" in body:
                p["short"] = _text(body["short"], 24, "short name", False)
            if isinstance(body.get("links"), dict):
                links = p.setdefault("links", {})
                for k in ("vscode", "claude", "overleaf", "github"):
                    if k in body["links"]:
                        links[k] = _url(body["links"][k], k)
        elif a == "phase":           # the researcher sets where the research is; null goes back to what Lemmata reads
            pid = body.get("research")
            if pid not in research_ids:
                raise GardenError("unknown research")
            ph = body.get("phase")
            if ph not in PHASES + (None, ""):
                raise GardenError("phase must be one of " + ", ".join(PHASES))
            p = g["projects"].setdefault(pid, {})
            if ph:
                p["phase"] = ph
                _log(path, "phase", "%s: %s (set by you)" % (pid, PHASE_WORDS[ph]))
            else:
                p.pop("phase", None)
        elif a == "submission":      # where the paper is: drafting, submitted, rebuttal, accepted, rejected
            pid = body.get("research")
            if pid not in research_ids:
                raise GardenError("unknown research")
            st = body.get("state")
            if st not in SUBMIT_STATES:
                raise GardenError("state must be one of " + ", ".join(SUBMIT_STATES))
            sub = {"state": st}
            for k in ("date", "due"):
                v = body.get(k)
                if v not in (None, ""):
                    if not isinstance(v, str) or not DATE_RE.match(v):
                        raise GardenError("%s must be YYYY-MM-DD" % k)
                    sub[k] = v
            for k, n in (("venue", 80), ("due_label", 60)):
                v = _text(body.get(k) or None, n, k, False)
                if v:
                    sub[k] = v.strip()
            p = g["projects"].setdefault(pid, {})
            if (p.get("submission") or {}).get("state") != st:
                _log(path, "submission", "%s: %s%s" % (pid, SUBMIT_WORDS[st], (" (" + sub["venue"] + ")") if sub.get("venue") else ""))
            p["submission"] = sub
        elif a in ("root_confirm", "root_edit"):
            rid = body.get("id")
            if not isinstance(rid, str) or not ID_RE.match(rid):
                raise GardenError("id must be lowercase letters, digits and dashes")
            r = next((x for x in g["roots"] if x["id"] == rid), None)
            if r is None:
                if a == "root_edit":
                    raise GardenError("unknown root")
                r = {"id": rid, "confirmed_at": _now()}
                g["roots"].append(r)
                g["dismissed"] = [x for x in g["dismissed"] if x != rid]
                _log(path, "root", "confirmed root [[%s]]" % (body.get("name") or rid))
            if "name" in body or a == "root_confirm":
                r["name"] = _text(body.get("name") or r.get("name") or rid, 60, "name")
            if "parent" in body:
                par = body["parent"]
                if par is not None and (par == rid or not any(x["id"] == par for x in g["roots"])):
                    raise GardenError("parent must be another confirmed root")
                up, seen = par, set()
                while up and up not in seen:      # a root cannot go under one of its own branches
                    if up == rid:
                        raise GardenError("a root cannot go under a root that grows from it")
                    seen.add(up)
                    up = next((x.get("parent") for x in g["roots"] if x["id"] == up), None)
                r["parent"] = par
            if "projects" in body:
                ps = body["projects"]
                if not isinstance(ps, list) or any(p not in research_ids for p in ps):
                    raise GardenError("projects must be research ids you own")
                r["projects"] = list(dict.fromkeys(ps))
        elif a == "root_new":
            name = _text(body.get("name"), 60, "name")
            rid = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "root"
            if any(x["id"] == rid for x in g["roots"]):
                rid = "%s-%s" % (rid, secrets.token_hex(2))
            ps = [p for p in body.get("projects") or [] if p in research_ids]
            par = body.get("parent")
            par = par if isinstance(par, str) and any(x["id"] == par for x in g["roots"]) else None
            g["roots"].append({"id": rid, "name": name, "projects": ps, "parent": par, "confirmed_at": _now()})
            _log(path, "root", "added root [[%s]]" % name)
        elif a == "root_dismiss":
            rid = body.get("id")
            if not isinstance(rid, str):
                raise GardenError("id required")
            g["dismissed"] = list(dict.fromkeys(g["dismissed"] + [rid]))[-100:]
        elif a == "root_remove":
            rid = body.get("id")
            g["roots"] = [x for x in g["roots"] if x["id"] != rid]
            for x in g["roots"]:
                if x.get("parent") == rid:
                    x["parent"] = None
        elif a in ("goal_add", "goal_edit"):
            if a == "goal_add":
                gl = {"id": "g_" + secrets.token_hex(4), "created": _now()}
            else:
                gl = next((x for x in g["goals"] if x["id"] == body.get("id")), None)
                if gl is None:
                    raise GardenError("unknown goal")
            if "research" in body or a == "goal_add":
                if body.get("research") not in research_ids:
                    raise GardenError("unknown research")
                gl["research"] = body["research"]
            if "title" in body or a == "goal_add":
                gl["title"] = _text(body.get("title"), 120, "title")
            for k in ("start", "end"):
                if k in body or (a == "goal_add" and k == "start"):
                    v = body.get(k)
                    if v is not None and (not isinstance(v, str) or not DATE_RE.match(v)):
                        raise GardenError("%s must be YYYY-MM-DD" % k)
                    gl[k] = v
            if gl.get("end") and gl["end"] < gl["start"]:
                gl["end"] = gl["start"]
            if "kind" in body:
                if body["kind"] not in ("goal", "milestone", "task"):
                    raise GardenError("kind must be goal, milestone or task")
                gl["kind"] = body["kind"]
            if "done" in body:
                gl["done"] = bool(body["done"])
            if a == "goal_add":
                g["goals"].append(gl)
                g["goals"] = g["goals"][-500:]
        elif a == "goal_remove":
            g["goals"] = [x for x in g["goals"] if x["id"] != body.get("id")]
        elif a == "sign":      # S85: the name on the garden's sign; null goes back to the GitHub account's name
            name = _text(body.get("name"), 40, "name", False)
            if name:
                g["sign"] = " ".join(name.split())
            else:
                g.pop("sign", None)
        elif a == "ongoing_add":
            if body.get("research") not in research_ids:
                raise GardenError("unknown research")
            tgt = body.get("target") or "lemmata"
            if tgt not in TARGETS:
                raise GardenError("target must be one of %s" % ", ".join(TARGETS))
            g["ongoing"].append({"id": "o_" + secrets.token_hex(4), "research": body["research"], "title": _text(body.get("title"), 120, "title"),
                                 "target": tgt, "url": _url(body.get("url"), "url"), "created": _now()})
            g["ongoing"] = g["ongoing"][-200:]
        elif a == "ongoing_done":
            for o in g["ongoing"]:
                if o["id"] == body.get("id"):
                    o["done"] = True
        elif a == "ongoing_remove":
            g["ongoing"] = [x for x in g["ongoing"] if x["id"] != body.get("id")]
        else:
            raise GardenError("unknown action")
        save(path, g)
    return a


# ------------------------------------------------------------------ the markdown mirror (Karpathy's LLM Wiki layout)
def _slug(s):
    return re.sub(r"[^A-Za-z0-9가-힣_-]+", "-", s or "").strip("-")[:60] or "untitled"


def _write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        if p.read_text("utf-8") == text:
            return False
    except OSError:
        pass
    p.write_text(text, "utf-8")
    return True


def _log(path, kind, line):
    path.mkdir(parents=True, exist_ok=True)
    with open(path / "log.md", "a", encoding="utf-8") as f:
        f.write("## [%s] %s | %s\n" % (_now()[:10], kind, line))


def mirror(path, out, g):
    """Write index.md, one page per research and per confirmed root. -> whether a stage changed (logged)."""
    rootname = {r["id"]: r.get("name") or r["id"] for r in out["roots"]}
    rows = out["research"]
    lines = ["---", "type: index", "updated: %s" % _now()[:10], "---", "# Research garden", "",
             "| Research | Kind | Phase | Writing | Experiments | Design | Roots |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        rts = ", ".join("[[%s]]" % _slug(rootname[x["id"]]) for x in out["roots"] if r["id"] in (x.get("projects") or []))
        lines.append("| [[%s]] | %s | %s | %d | %d | %d | %s |" % (_slug(r["name"]), r["kind"], r.get("phase_word") or r["stage"], r["axes"]["writing"]["score"],
                                                              r["axes"]["experiments"]["score"], r["axes"]["design"]["score"], rts))
    _write(path / "index.md", "\n".join(lines) + "\n")
    for r in rows:
        rts = [rootname[x["id"]] for x in out["roots"] if r["id"] in (x.get("projects") or [])]
        md = ["---", "type: research", "kind: %s" % r["kind"], "phase: %s" % r.get("phase", ""), "stage: %s" % r["stage"], "submission: %s" % (r.get("submission") or {}).get("state", "drafting"), "lemmata_id: %s" % r["id"],
              "scores: {writing: %d, experiments: %d, design: %d}" % tuple(r["axes"][a]["score"] for a in gardenmod.AXES), "---",
              "# %s" % r["name"], ""]
        if r.get("core"):
            md += ["> %s" % r["core"].replace("\n", " "), ""]
        if rts:
            md += ["Roots: " + ", ".join("[[%s]]" % _slug(x) for x in rts), ""]
        for a in gardenmod.AXES:
            ax = r["axes"][a]
            md += ["## %s: %d (%d of %d)" % (ax["word"], ax["score"], ax["done"], ax["total"]), ""]
            for it in ax["items"]:
                box = "x" if it["state"] == "done" else "-" if it["state"] == "na" else " "
                md.append("- [%s] %s. %s (%s)" % (box, it["label"], it["why"], it["basis"]))
            md.append("")
        if r["plant"]["branches"]:
            md += ["## Branches", ""]
            for b in r["plant"]["branches"]:
                md.append("- **%s** (%s) %s" % (b["label"], b["stage"], b["text"]))
                for lf in b["leaves"][:12]:
                    md.append("    - %s%s" % (lf["name"], " (older than a change it depends on)" if lf.get("stale") else ""))
        _write(path / "research" / ("%s.md" % _slug(r["name"])), "\n".join(md) + "\n")
    for x in out["roots"]:
        kids = [rootname[y["id"]] for y in out["roots"] if y.get("parent") == x["id"]]
        md = ["---", "type: root", "---", "# %s" % rootname[x["id"]], ""]
        if x.get("parent") in rootname:
            md += ["Under [[%s]]" % _slug(rootname[x["parent"]]), ""]
        if kids:
            md += ["Roots below: " + ", ".join("[[%s]]" % _slug(k) for k in kids), ""]
        names = {r["id"]: r["name"] for r in rows}
        md += ["Research growing from it:", ""] + ["- [[%s]]" % _slug(names[p]) for p in x.get("projects") or [] if p in names]
        _write(path / "roots" / ("%s.md" % _slug(rootname[x["id"]])), "\n".join(md) + "\n")
    changed = False
    for r in rows:
        if g["stages"].get(r["id"]) != r["stage"]:
            if r["id"] in g["stages"]:
                _log(path, "stage", "[[%s]] %s -> %s" % (_slug(r["name"]), g["stages"][r["id"]], r["stage"]))
            else:
                _log(path, "plant", "[[%s]] planted as %s" % (_slug(r["name"]), r["stage"]))
            g["stages"][r["id"]] = r["stage"]
            changed = True
    return changed
