"""S74 screenshots (not a unit test). Usage: python3 shots_s74_topics.py <out dir> <port>
The topic board on the S58 demo with two made-up reviewers. Needs playwright and a Chromium (CHROME=/path/to/chrome)."""
import os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
PORT = int(sys.argv[2])
APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP / "src"), str(APP / "tests")]
from lemmata.engine import reviews as rv, topics as tp   # noqa: E402
from lemmata.engine.api import Engine   # noqa: E402
from lemmata.samples.make_feedback_demo import ISSUES, REVIEW, build   # noqa: E402
from test_topics import A1, B1, REVIEW_B   # noqa: E402
from playwright.sync_api import sync_playwright   # noqa: E402
DIR = Path(tempfile.mkdtemp(prefix="lemmata-s74-")) / "demo"
e = Engine(build(DIR))
e.scan()
a = e.add_review(REVIEW, "Reviewer kq7d", "reviewer")["reviews"][-1]["id"]
e.group_review(a, ISSUES)
b = next(r["id"] for r in e.add_review(REVIEW_B, "Reviewer m2Lx", "reviewer")["reviews"] if r["id"] != a)
have = tp.parts_of(rv.load(e.hub))
e.set_feedback_answer(have[(a, "W1")]["point"]["id"], A1)
e.set_feedback_answer(have[(b, "W1")]["point"]["id"], B1)
e.propose_topics([{"title": "Does the ranking hold without point adjustment?", "significance": "high", "asks": [
    {"review": a, "part": "W1", "ask": "Is the order the same under plain F1?", "settles": "Table 3 under plain F1"},
    {"review": a, "part": "Q1", "ask": "Show the ranking under plain F1.", "settles": "Table 3 under plain F1"},
    {"review": b, "part": "W1", "ask": "Is TempoNet still first?", "settles": "Its plain F1"}]}])
t = next(x for x in e.set_topics({"op": "use_proposal"})["board"]["topics"])
for x in t["asks"]:
    e.set_topics({"op": "ask", "id": t["id"], "ask_id": x["id"], "ok": True})
srv = subprocess.Popen([sys.executable, "-m", "lemmata", "serve", str(DIR), "--no-open", "--port", str(PORT)], env=dict(os.environ, PYTHONPATH=str(APP / "src")), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = "http://127.0.0.1:%d" % PORT
try:
    for _ in range(60):
        try:
            urllib.request.urlopen(base + "/api/status", timeout=1)
            break
        except Exception:
            time.sleep(0.5)
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
        pg = br.new_page(viewport={"width": 1500, "height": 2600})
        errs = []
        pg.on("pageerror", lambda x: errs.append(str(x)))
        pg.add_init_script("try { localStorage.setItem('lemmata.seen_intro', 'true'); } catch (e) {}")
        pg.goto(base + "/#go=reviews")
        pg.wait_for_selector("#fb-topics", timeout=20000)
        pg.locator("#fb-topics .tb-t").first.click()
        pg.wait_for_timeout(400)
        pg.locator("#fb-topics").screenshot(path=str(OUT / "topic-board.png"))
        pg.set_viewport_size({"width": 700, "height": 2600})
        pg.wait_for_timeout(400)
        assert not pg.evaluate("document.documentElement.scrollWidth > innerWidth"), "the page scrolls sideways"
        pg.locator("#fb-topics").screenshot(path=str(OUT / "topic-board-narrow.png"))
        # a real click: the last ask in the topic is taken out through the page
        n = pg.locator("#fb-topics .tb-ask").count()
        pg.locator("#fb-topics .tb-ask button", has_text="Take out").last.click()
        pg.wait_for_function("n => document.querySelectorAll('#fb-topics .tb-ask').length === n - 1", arg=n, timeout=8000)
        assert not errs, errs
        br.close()
finally:
    srv.terminate()
