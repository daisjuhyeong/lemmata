"""S71 screenshots (not a unit test). Usage: python3 shots_s71_rebuttal.py <out dir> <port>
Drive the rebuttal mode on the S58 demo: a review comes in as a text file, one issue is thought through (notes, questions,
evidence in three groups, an answer), then the compile panel. Needs playwright and a Chromium (CHROME=/path/to/chrome)."""
import json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
PORT = int(sys.argv[2])
APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "src"))
from lemmata.samples.make_feedback_demo import ISSUES, REVIEW, build   # noqa: E402
DIR = tempfile.mkdtemp(prefix="lemmata-s71-")
build(Path(DIR) / "demo")
env = dict(os.environ, PYTHONPATH=str(APP / "src"))
srv = subprocess.Popen([sys.executable, "-m", "lemmata", "serve", str(Path(DIR) / "demo"), "--no-open", "--port", str(PORT)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = "http://127.0.0.1:%d" % PORT
for _ in range(120):
    try:
        urllib.request.urlopen(base + "/api/status", timeout=1)
        break
    except Exception:
        time.sleep(0.5)


def post(path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json", "Origin": base})
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


from playwright.sync_api import sync_playwright   # noqa: E402
NOTES = ("They're right that PA-F1 alone is weak. Plain F1 is one line in metrics.py.\n"
         "Does the order in Table 3 survive? Don't promise the result, only the run.\n"
         "minmax normalisation is not in the paper either: say it in the setup.")
ANSWER = (r"We agree that point-adjusted F1 alone can inflate scores [@main.tex:28]. We will add plain F1 next to it in the shared scorer "
          r"[@eval_common.py] and re-run RQ2 [@results/rq2.csv], reporting both in Table~\ref{tab:rq2}. Scores are normalised per series "
          r"(min-max) before the threshold $\tau=0.5$ [@eval.yaml:5]; we will state this in Section~\ref{sec:setup}.")
try:
    rv = Path(DIR) / "reviewer_kq7d.txt"
    rv.write_text(REVIEW)
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
        pg = br.new_context(viewport={"width": 1500, "height": 1000}, device_scale_factor=1).new_page()
        pg.add_init_script("try { localStorage.setItem('lemmata.seen_intro', 'true'); } catch (e) {}")
        pg.goto(base + "/#go=reviews")
        pg.wait_for_timeout(3000)
        pg.locator(".rv2-paste").first.screenshot(path=str(OUT / "1-review-files.png"))
        pg.set_input_files("input.fb-file", str(rv))
        pg.wait_for_timeout(4000)
        d = post("/api/reviews", {"text": "", "reviewer": "x"}) if False else None
        st = json.loads(urllib.request.urlopen(base + "/api/reviews", timeout=120).read())
        rid = st["reviews"][0]["id"]
        st = post("/api/reviews/group", {"review": rid, "groups": ISSUES})
        pid = [p for p in st["reviews"][0]["points"] if p["part"] not in ("summary", "strength")][0]["id"]
        post("/api/reviews/notes", {"id": pid, "text": NOTES})
        post("/api/reviews/answer", {"id": pid, "text": ANSWER})
        post("/api/reviews/rebuttal", {"venue": "WWW 2026 (OpenReview)", "closes": "2027-01-13", "review": rid, "opening": "We thank the reviewer for the careful reading."})
        pg.reload()
        pg.wait_for_timeout(3000)
        pg.get_by_role("tab", name="Your answer").first.click()
        pg.wait_for_timeout(1500)
        pg.locator(".fb-rev").first.screenshot(path=str(OUT / "2-think-it-through.png"))
        pg.locator("#fb-compile").first.scroll_into_view_if_needed()
        pg.wait_for_timeout(800)
        pg.locator("#fb-compile").first.screenshot(path=str(OUT / "3-compile-openreview.png"))
        pg.get_by_role("button", name="Markdown").first.click()
        pg.wait_for_timeout(800)
        pg.locator("#fb-compile").first.screenshot(path=str(OUT / "4-compile-markdown.png"))
        br.close()
    print(urllib.request.urlopen(base + "/api/rebuttal.md", timeout=60).read().decode())
finally:
    srv.terminate()
