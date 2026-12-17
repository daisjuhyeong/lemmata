"""S69: plant health in the garden. Drying is about time (7 days without a change), resting while the reviews are out,
stakes and pests come from the hub. healthOf is plain JS without three.js, so garden.js can import it before the 3D loads."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

HUB_WEB = Path(__file__).resolve().parents[1] / "src" / "lemmata" / "web" / "hub"


class Health(unittest.TestCase):
    def test_garden_js_does_not_pull_three_through_health(self):
        self.assertNotIn("three", (HUB_WEB / "garden-health.js").read_text().split("*/", 1)[1])
        html = (HUB_WEB / "garden.html").read_text()
        for f in ("garden-health.js", "garden-health3d.js"):
            self.assertIn('href="%s"' % f, html)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_days_without_a_change(self):
        js = """
        const { healthOf } = await import(%s);
        const now = Date.parse('2026-12-17T00:00:00Z'), ago = d => new Date(now - d * 864e5).toISOString();
        const row = (d, extra) => Object.assign({ id: 'x', stage: 'leafing', care: [{ time: ago(d) }] }, extra || {});
        console.log(JSON.stringify([
          healthOf(row(3), now).level, healthOf(row(7), now).level, healthOf(row(15), now).level, healthOf(row(30), now).level,
          healthOf(row(30, { submission: { state: 'submitted' } }), now).level, healthOf(row(30, { submission: { state: 'rebuttal' } }), now).level,
          healthOf(row(30, { stage: 'seed' }), now).level,
          healthOf(row(1, { health: { stakes: [{ branch: 'c1' }], pests: [{ branch: 'c2', kind: 'review' }] } }), now).stakes.length,
        ]));
        """ % json.dumps((HUB_WEB / "garden-health.js").as_uri())
        out = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), [0, 1, 2, 3, 0, 3, 0, 1])


if __name__ == "__main__":
    unittest.main()
