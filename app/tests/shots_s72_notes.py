"""S72 screenshots (not a unit test). Usage: python3 shots_s72_notes.py <out dir> <port>
Markdown notes on Home's wiki card, on the made-up ToyDet project of test_wiki.py: before (no notes), after dropping two
notes (not read yet), and after the researcher's Claude folded them into pages (proposed here as Claude would through MCP).
Needs playwright and a Chromium (CHROME=/path/to/chrome)."""
import json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
PORT = int(sys.argv[2])
APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "src")); sys.path.insert(0, str(APP / "tests"))
from test_wiki import make   # noqa: E402
from lemmata.engine.api import Engine   # noqa: E402
from playwright.sync_api import sync_playwright   # noqa: E402

DIR = Path(tempfile.mkdtemp(prefix="lemmata-s72-"))
R = DIR / "proj"
make(str(R), str(DIR / "nas"))
e = Engine(str(R)); e.scan()
e.propose_wiki([{"type": "overview", "name": "overview", "title": "ToyDet", "summary": "ToyDet vs MockNet on the toy benchmark",
                 "body": "ToyDet finds anomalies faster than MockNet [src:tex:tab:main].", "sources": []},
                {"type": "experiment", "name": "main-results", "title": "Main results", "summary": "F1 on the toy benchmark",
                 "body": "ToyDet 0.91, MockNet 0.84 [src:tex:tab:main] [src:file:code/results/f1.csv].", "sources": []}], "agent")
e.wiki_act("seen", by="you")
N1 = DIR / "Meeting 2026-12-20.md"
N1.write_text("# Meeting 2026-12-20\n\n- We keep the window at 64 because 32 missed long anomalies.\n- Open: MockNet may need its own tuned learning rate.\n")
N2 = DIR / "idea-threshold.md"
N2.write_text("# Idea: per-series threshold\n\nA fixed threshold of 0.5 hides the drift cases. Try a per-series threshold on the toy benchmark.\n")
env = dict(os.environ, PYTHONPATH=str(APP / "src"))
base = "http://127.0.0.1:%d" % PORT


def serve():
    p = subprocess.Popen([sys.executable, "-m", "lemmata", "serve", str(R), "--no-open", "--port", str(PORT)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(120):
        try:
            urllib.request.urlopen(base + "/api/status", timeout=1); break
        except Exception:
            time.sleep(0.5)
    return p


def shot(pg, name):
    pg.goto(base + "/#go=digest"); pg.wait_for_timeout(3500)
    el = pg.locator("section.wk-knows").first
    el.scroll_into_view_if_needed(); el.screenshot(path=str(OUT / name))


srv = serve()
try:
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path=os.environ.get("CHROME") or None, args=["--no-sandbox"])
        pg = br.new_context(viewport={"width": 1400, "height": 1100}, device_scale_factor=1).new_page()
        pg.add_init_script("try { localStorage.setItem('lemmata.seen_intro', 'true'); } catch (e) {}")
        shot(pg, "1-before.png")
        pg.set_input_files("input.wk-note-input", [str(N1), str(N2)]); pg.wait_for_timeout(2500)
        pg.locator("section.wk-knows").first.screenshot(path=str(OUT / "2-notes-added.png"))
        srv.terminate(); srv.wait()
        e = Engine(str(R)); e.scan()
        e.propose_wiki([{"type": "decision", "name": "window-64", "title": "Window stays at 64", "summary": "32 missed long anomalies",
                         "body": "The window stays at 64 [src:file:code/configs/main.yaml] because \"32 missed long anomalies\" [src:loc:notes/meeting-2026-12-20.md].", "sources": []},
                        {"type": "experiment", "name": "main-results", "title": "Main results", "summary": "F1 on the toy benchmark",
                         "body": "ToyDet 0.91, MockNet 0.84 [src:tex:tab:main] [src:file:code/results/f1.csv].\n\n## Open issues\n- From the meeting note: MockNet \"may need its own tuned learning rate\" [src:loc:notes/meeting-2026-12-20.md].", "sources": []},
                        {"type": "note", "name": "per-series-threshold", "title": "Idea: per-series threshold", "summary": "not tried yet",
                         "body": "Your idea: \"A fixed threshold of 0.5 hides the drift cases\" [src:loc:notes/idea-threshold.md]. Not tried yet.", "sources": []}], "agent")
        srv = serve()
        shot(pg, "3-after-claude-read.png")
        br.close()
finally:
    srv.terminate()
