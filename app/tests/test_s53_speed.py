"""S53: the garden's first load. Static files compressed and revalidated, the page answered from the last read while the
hub reads again, a busy research with a last copy not holding the page for long, and the scripts fetched in parallel.
Run: PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p 'test_s53_speed.py'"""
import gzip
import sys
import time
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lemmata.hub import garden as GH  # noqa: E402

HUB_WEB = APP / "src" / "lemmata" / "web" / "hub"
from test_hub import HubBase  # noqa: E402


class Page(unittest.TestCase):
    def test_scripts_are_preloaded_and_3d_loads_beside_the_data(self):
        html = (HUB_WEB / "garden.html").read_text()
        for f in ("garden.js", "garden3d.js", "garden-table.js", "garden-land.js", "garden-fence.js", "vendor/three-garden.min.js"):
            self.assertIn('<link rel="modulepreload" href="%s">' % f, html)
        js = (HUB_WEB / "garden.js").read_text()
        self.assertNotIn("from './garden3d.js'", js)      # a static import would hold the data request until three.js is in
        self.assertIn("import('./garden3d.js')", js)
        self.assertIn("{ quiet }", js)
        g3 = (HUB_WEB / "garden3d.js").read_text()
        self.assertIn("(now - growAt) / GROW_MS", g3)

    def test_the_idle_turn_is_slow_and_stops_at_once(self):
        """S79: measured in seconds, not frames, so a fast screen does not turn the garden faster."""
        g3 = (HUB_WEB / "garden3d.js").read_text()
        self.assertIn("const MOTION = 300, TURN = 0.01, GLIDE = 60, FLY = 400;", g3)
        self.assertIn("TURN * Math.min(50, now - frameAt) / 1000", g3)
        self.assertIn("1 - Math.exp(-Math.min(50, now - frameAt) / pace)", g3)      # the glide after a drag too (S80)
        self.assertNotIn("goal.az += dt", (HUB_WEB / "pot3d.js").read_text())      # the pot beside a project page rests too (S81)

    def test_the_garden_stands_in_open_land_that_opens_to_the_roots(self):
        """S78: land on every side; closed in front until a plant or a root is looked at, and nothing under it can be picked meanwhile."""
        self.assertIn("land(grp, w, d)", (HUB_WEB / "garden-roots.js").read_text())
        self.assertIn("return { front, cutaway }", (HUB_WEB / "garden-land.js").read_text())
        g3 = (HUB_WEB / "garden3d.js").read_text()
        self.assertIn("return !focus && !hl.roots.size", g3)
        self.assertIn("isShut() ? h.point.y > -0.05 : h.object.userData.type !== 'sign'", g3)


class Speed(HubBase):
    def _pid(self):
        self.signin()
        s, r = self.api("POST", "/api/hub/projects", {"code_repo": "alice/demo-code"})
        return r.get("id") or self.api("GET", "/api/hub/projects")[1]["projects"][0]["id"]

    def test_static_is_gzipped_and_revalidated(self):
        s, hd, out = self.raw("GET", "/vendor/three-garden.min.js", headers={"Accept-Encoding": "gzip, deflate"})
        self.assertEqual(s, 200)
        self.assertEqual(hd.get("content-encoding"), "gzip")
        self.assertEqual(hd.get("cache-control"), "no-cache")
        full = gzip.decompress(out)
        self.assertLess(len(out), len(full) / 2)
        self.assertEqual(full, (APP / "src" / "lemmata" / "web" / "vendor" / "three-garden.min.js").read_bytes())
        etag = hd["etag"]
        s, hd2, out2 = self.raw("GET", "/vendor/three-garden.min.js", headers={"If-None-Match": etag})
        self.assertEqual((s, out2), (304, b""))
        s, hd3, out3 = self.raw("GET", "/garden.js")      # no Accept-Encoding: plain
        self.assertEqual(s, 200)
        self.assertIsNone(hd3.get("content-encoding"))
        self.assertEqual(out3, (HUB_WEB / "garden.js").read_bytes())
        self.assertEqual(self.raw("GET", "/..%2fserver.py")[0], 404)

    def test_an_old_read_answers_at_once_and_is_read_again(self):
        from unittest import mock
        pid = self._pid()
        GH._memo.clear(); GH._inflight.clear()
        self.assertEqual(self.api("GET", "/api/hub/garden")[0], 200)
        self.assertIn(pid, GH._memo)
        GH._memo[pid]["at"] -= GH.MEMO_LOAD + 1      # the last read is old
        real, gate = GH._read_one, __import__("threading").Event()

        def slow(mgr, p):
            gate.wait(10)
            return real(mgr, p)
        with mock.patch.object(GH, "_read_one", side_effect=slow):
            t = time.time()
            s, g = self.api("GET", "/api/hub/garden")
            self.assertLess(time.time() - t, 2)
            self.assertEqual(s, 200, g)
            self.assertIn(pid, [x["id"] for x in g["research"]])
            self.assertEqual(g["refreshing"], [pid])
            gate.set()
            f = GH._inflight[pid][0]
            f.result(10)
        s, g = self.api("GET", "/api/hub/garden")
        self.assertEqual(g["refreshing"], [])

    def test_busy_research_with_a_last_copy_waits_only_briefly(self):
        pid = self._pid()
        GH._memo.clear(); GH._inflight.clear()
        self.api("GET", "/api/hub/garden")      # leaves the last copy on disk
        GH._memo.clear(); GH._inflight.clear()
        lock = self.hub.mgr.app(pid).lock
        lock.acquire()
        try:
            t = time.time()
            s, g = self.api("GET", "/api/hub/garden")
            dt = time.time() - t
        finally:
            lock.release()
        self.assertEqual(s, 200, g)
        self.assertLess(dt, GH.QUICK + 1.5)
        self.assertTrue(next(x for x in g["research"] if x["id"] == pid)["stale"])
        self.assertEqual(g["refreshing"], [pid])
        self.assertEqual(g["pending"], [])


class Engine(unittest.TestCase):
    def test_number_tracer_matches_rounding_every_number(self):
        import random
        from lemmata.engine.checks import _tracer
        rnd = random.Random(7)
        xs = [round(rnd.uniform(-2, 120), rnd.choice([1, 2, 3, 6])) for _ in range(5000)] + [rnd.random() for _ in range(5000)] + [float("inf")]
        vals = [(round(rnd.uniform(-2, 110), d), d) for d in (1, 2, 3) for _ in range(300)]
        vals += [(round(f * x, d), d) for x in rnd.sample(xs[:-1], 300) for d in (1, 2, 3) for f in (1, 100)]
        tr = _tracer(xs)
        fin = [x for x in xs if x != float("inf")]
        for v, d in vals:
            self.assertEqual(tr(v, d), v in ({round(x, d) for x in fin} | {round(100 * x, d) for x in fin}), (v, d))

    def test_mentions_are_searched_once_per_scan(self):
        from unittest import mock
        from lemmata.engine import setup as SM

        class G:
            paper, bib_entries, nodes = None, [], {}
        g = G()
        calls = []
        real = SM.mentions

        def spy(items, *a):
            calls.append(sorted(items))
            return real(items, *a)
        with mock.patch.object(SM, "mentions", side_effect=spy):
            a = {"x": {"tokens": ["adam"]}, "y": {"tokens": ["sgd"]}}
            SM._mentions_cached(a, g, {})
            b = {"x2": {"tokens": ["adam"]}, "z": {"tokens": ["lstm"]}}
            SM._mentions_cached(b, g, {})
        self.assertEqual(calls, [["x", "y"], ["z"]])
        self.assertEqual(b["x2"]["paper"], a["x"]["paper"])
        b["x2"]["paper"]["n"] = 99      # a copy, not the remembered one
        self.assertNotEqual(g._mentions_memo[(("adam",), ())][0]["n"], 99)


if __name__ == "__main__":
    unittest.main()
