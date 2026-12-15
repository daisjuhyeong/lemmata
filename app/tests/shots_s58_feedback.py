"""S58 screenshots (not a unit test). Usage: python3 shots_s58_feedback.py <app dir> <out dir> <port> before|after
BEFORE runs the server from an older checkout; the demo builder always comes from this checkout.

Drive the S58 demo: build the demo project, start Lemmata, walk one professor comment through the Feedback page."""
import json, subprocess, sys, time, urllib.request, os
from pathlib import Path
APP = sys.argv[1]            # path to app/ (the code under test)
OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
PORT = int(sys.argv[3]); MODE = sys.argv[4]   # before | after
DIR = os.path.join(os.environ.get("TMPDIR", "/tmp"), "lemmata-s58-" + MODE)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from lemmata.samples.make_feedback_demo import PROFESSOR, build   # demo builder is new: copy for "before"
build(DIR)
env = dict(os.environ, PYTHONPATH=APP + "/src")
srv = subprocess.Popen([sys.executable, "-m", "lemmata", "serve", DIR, "--no-open", "--port", str(PORT)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = "http://127.0.0.1:%d" % PORT
for _ in range(60):
    try: urllib.request.urlopen(base + "/api/status", timeout=1); break
    except Exception: time.sleep(0.5)
def post(path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST", headers={"Content-Type": "application/json", "Origin": base})
    return json.loads(urllib.request.urlopen(req, timeout=60).read())
from playwright.sync_api import sync_playwright
def shot(pg, name, sel=None, full=False):
    pg.wait_for_timeout(900)
    if sel:
        pg.locator(sel).first.screenshot(path=str(OUT / name))
    else:
        pg.screenshot(path=str(OUT / name), full_page=full)
try:
    body = {"text": PROFESSOR, "reviewer": "Prof. Kim"}
    if MODE == "after": body["source"] = "professor"
    d = post("/api/reviews", body)
    pid = d["reviews"][0]["points"][0]["id"]
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
        pg = br.new_context(viewport={"width": 1500, "height": 1000}, device_scale_factor=1).new_page()
        pg.add_init_script("try { localStorage.setItem('lemmata.seen_intro', 'true'); } catch (e) {}")
        pg.goto(base + "/#go=reviews"); pg.wait_for_timeout(2500)
        if MODE == "before":
            shot(pg, "before-reviews.png", full=True)
        else:
            shot(pg, "after-1-where-it-lands.png", ".rv2-pt")
            steps = [
             {"lane": "code", "text": "Add plain F1 (no point adjustment) next to point-adjusted F1 in the shared scorer", "places": ["l:code:metrics.py:27", "l:code:eval_common.py:1"]},
             {"lane": "experiments", "text": "Re-run RQ2 with both metrics", "places": ["n:run:code/rq2_main", "n:file:code/results/rq2.csv"]},
             {"lane": "tables", "text": "Add plain-F1 columns to Table 3", "places": ["n:tex:tab:rq2"]},
             {"lane": "writing", "text": "Rewrite the RQ2 paragraph: say whether the ranking holds under both metrics", "places": ["l:paper:main.tex:59", "l:paper:main.tex:60"]},
             {"lane": "reply", "text": "Explain 0.5: the RQ1 sweep (Table 2) shows scores move by less than 0.05 between 0.3 and 0.7", "places": []}]
            post("/api/reviews/plan", {"id": pid, "steps": steps})
            pg.goto(base + "/#go=reviews"); pg.reload(); pg.wait_for_timeout(2500)
            shot(pg, "after-2-your-plan.png", ".fb-plan")
            shot(pg, "after-3-lemmata-check.png", ".fb-check")
            # Claude (hand-sent here, as Claude Code would through propose_trace)
            sys.path.insert(0, APP + "/src")
            from lemmata.engine.api import Engine
            e = Engine(Path(DIR)); e.scan()
            n = e.propose_trace([{"point": pid,
                "places": [{"path": "code:plot_rank.py", "line": 8, "quote": "csv.DictReader(open(\"results/rq2.csv\"))", "lane": "code", "why": "Fig. 1 is drawn from results/rq2.csv, so it changes when RQ2 is re-run."},
                           {"path": "main.tex", "line": 86, "quote": "Detector rankings are stable across benchmarks", "lane": "writing", "why": "The conclusion repeats the RQ2 finding."},
                           {"path": "main.tex", "line": 99, "quote": "this line is not in the paper", "lane": "writing", "why": "made up, to show the check"}],
                "notes": [{"kind": "gap", "text": "The plan reports whether the ranking holds, but the contribution bullet and the conclusion claim stability under point-adjusted F1 only; if plain F1 changes the ranking, both need rewording.",
                           "where": [{"path": "main.tex", "line": 21, "quote": "the ranking of detectors is stable across five benchmarks"}]},
                          {"kind": "already_there", "text": "Table 2 already sweeps the threshold (0.3, 0.5, 0.7); the reply can point to it rather than add an experiment.",
                           "where": [{"path": "main.tex", "line": 45, "quote": "Scores move by less than 0.05"}]}]}])
            print("\n".join(n["notes"]))
            pg.goto(base + "/#go=reviews"); pg.reload(); pg.wait_for_timeout(2500)
            shot(pg, "after-4-claude-places.png", ".fb-map")
            shot(pg, "after-4b-claude-notes.png", ".fb-check")
            # leave the threshold places as is (answered in the reply), accept
            for place in ("l:paper:main.tex:27", "l:paper:appendix.tex:2", "l:code:configs/eval.yaml:3", "l:code:run_rq2.py:1"):
                post("/api/reviews/leave", {"id": pid, "place": place})
            post("/api/reviews/accept", {"id": pid})
            # the researcher does steps 1 and 2: changes the scorer, re-runs RQ2, commits
            code = Path(DIR) / "code"
            m = (code / "metrics.py").read_text().replace('METRICS = {"f1": f1, "f1_point_adjusted": f1_point_adjusted}', 'METRICS = {"f1": f1, "f1_point_adjusted": f1_point_adjusted}\nBOTH = ("f1", "f1_point_adjusted")')
            (code / "metrics.py").write_text(m)
            (code / "results" / "rq2.csv").write_text((code / "results" / "rq2.csv").read_text().replace("detector,", "detector,metric,", 1))
            from lemmata.samples.make_sample import commit
            commit(code, "add plain F1 next to point-adjusted F1; re-run RQ2", "2026-12-15T11:00:00", {})
            post("/api/scan", {})
            pg.goto(base + "/#go=reviews"); pg.reload(); pg.wait_for_timeout(2500)
            shot(pg, "after-5-progress.png", ".fb-plan")
            pg.goto(base + "/#go=tasks"); pg.reload(); pg.wait_for_timeout(2000)
            shot(pg, "after-6-tasks.png", full=False)
            pg.goto(base + "/#go=reviews"); pg.reload(); pg.wait_for_timeout(2500)
            shot(pg, "after-full.png", full=True)
        br.close()
finally:
    srv.terminate()
