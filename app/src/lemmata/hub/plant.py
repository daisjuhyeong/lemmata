"""One research's plant for the pot beside every project page (S47). The project pages show the plant that the research
garden (hub/garden.py) draws for this project, so this returns the same row as one entry of GET /api/hub/garden, without
reading every other project. Route: GET /api/hub/garden/plant?id=<project id>.

A fresh read gets FRESH seconds; past that the last copy the garden kept (garden_last.json) is used, and the page asks again.
"""
import time
from datetime import date
from concurrent.futures import TimeoutError as _Timeout

from . import garden as gardenhub

FRESH = 4.0


def one(mgr, user, owner, data, pid):
    """The garden row for project `pid`, or None when it is not one of the user's projects. Raises nothing for a slow
    or broken project: the row then carries `pending` (still reading) or `error`."""
    pids = list(mgr.ids(user))
    if pid not in pids:
        return None
    g = gardenhub.load(gardenhub.folder(data, user, owner))
    stale = None
    m = gardenhub._memo.get(pid)
    try:
        if m and time.time() - m["at"] < gardenhub.MEMO_LOAD and m["key"] == gardenhub._sync_key(mgr, pid):    # the garden just read it
            sm, gd = m["sm"], m["gd"]
        else:
            sm, gd = gardenhub._pool.submit(gardenhub._read_one, mgr, pid).result(timeout=FRESH)
    except _Timeout:
        c = gardenhub._cached(mgr, pid)
        if not c:
            return {"id": pid, "name": gardenhub._name(mgr, pid), "pending": True}
        sm, gd, stale = c["summary"], c["garden"], c.get("at")
    except Exception as e:          # the pot is decoration: a broken read must not break the page
        return {"id": pid, "name": gardenhub._name(mgr, pid), "error": str(e)[:200]}
    pref = g["projects"].get(pid) or {}
    i = pids.index(pid)
    row = {"id": pid, "name": sm.get("name") or pid, "short": pref.get("short"),
           "color": pref.get("color") or gardenhub.PALETTE[i % len(gardenhub.PALETTE)],
           "kind": gd["kind"], "title": gd.get("title"), "stage": gd["stage"], "score": gd["score"], "axes": gd["axes"],
           "plant": gd["plant"], "care": gd.get("care") or [], "stale": stale, "deadlines": gd.get("deadlines") or []}
    gardenhub.lifecycle(row, pref.get("submission"))
    row["due"] = due_soon(row, g)
    return row


SOON = 7      # days: a date this close puts a star on the pot (founder, 2026-12-11: "when a due date nears, a star on my pot")


def due_soon(row, g, today=None):
    """The nearest open date on this research's calendar (deadline, submission date or goal) within SOON days, or None."""
    today = today or date.today()
    best = None
    for e in gardenhub.calendar([row], g):
        if e.get("done"):
            continue
        try:
            start, end = date.fromisoformat(e["start"][:10]), date.fromisoformat((e.get("end") or e["start"])[:10])
        except (TypeError, ValueError):
            continue
        if end < today:
            continue
        days = max(0, (start - today).days)
        if days <= SOON and (best is None or days < best["days"]):
            best = {"title": e.get("title") or "Due", "date": e["start"][:10], "days": days}
    return best
