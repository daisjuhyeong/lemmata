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
           "plant": gd["plant"], "care": gd.get("care") or [], "stale": stale, "deadlines": gd.get("deadlines") or [],
           "venue": gd.get("target_venue")}
    gardenhub.lifecycle(row, pref.get("submission"))
    gardenhub.phase(row, pref.get("phase"))       # the same phase as the garden; ideation draws a seed
    cal = gardenhub.calendar([row], g)
    row["alert"] = gardenhub.due_soon(cal, pid, date.today().isoformat())    # the same star as the garden
    # the garden's calendar items for this research (goals, milestones, the submission's next date), so the project's own
    # calendar shows the same due dates as the garden (founder's ask, 2026-12-14)
    row["events"] = cal
    return row

