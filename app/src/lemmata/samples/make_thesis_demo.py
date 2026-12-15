#!/usr/bin/env python3
"""S67 demo: the S58 detector-ranking demo with a reference list, for showing the Thesis page's three checks.

    python3 make_thesis_demo.py <target_dir>

Made up from start to end: the two cited works below do not exist. Adds references.bib and two citations to the S58 paper,
then (with --decide) plays the researcher and their Claude: confirms the thesis and three claims, links Contribution 1 to
Table 3, and stores one claim check as Claude would propose it (an opposing work, a work with the same result, and a
mismatch inside the paper: the abstract says "four of five datasets", Table 3 shows TempoNet first on all five).
"""
import sys
from pathlib import Path

from lemmata.samples import make_feedback_demo as fd
from lemmata.samples.make_sample import commit

BIB = r"""@inproceedings{doe2024pa,
  title = {Point Adjustment Hides Detector Differences},
  author = {Doe, Jane and Roe, Richard},
  booktitle = {Synthetic Workshop on Evaluation},
  year = {2024}
}
@article{lee2021bench,
  title = {A Common Protocol for Time-Series Anomaly Benchmarks},
  author = {Lee, Min and Park, Ara},
  journal = {Journal of Made-up Benchmarks},
  year = {2021}
}
"""

THESIS = "Detector rankings under point-adjusted F1 are stable across benchmarks, and the threshold matters little."


def build(target):
    root = fd.build(target)
    paper = root / "paper"
    tex = (paper / "main.tex").read_text(encoding="utf-8")
    tex = tex.replace("Time-series anomaly detectors are usually compared with a single score.\n",
                      "Time-series anomaly detectors are usually compared with a single score.\n"
                      "Point adjustment is known to change how detectors compare~\\cite{doe2024pa}.\n")
    tex = tex.replace("The main metric is point-adjusted F1:", "We follow the common protocol~\\cite{lee2021bench}. The main metric is point-adjusted F1:")
    tex = tex.replace("\\appendix", "\\bibliographystyle{plain}\n\\bibliography{references}\n\n\\appendix")
    commit(paper, "related work and references", "2026-11-10T10:00:00", {"main.tex": tex, "references.bib": BIB})
    return root


def decide(engine):
    """Play the researcher and their Claude through the same calls the page and the MCP tools use."""
    engine.set_claim("core", "confirmed", THESIS)
    for cid in ("contrib:1", "rq:RQ1", "rq:RQ2"):
        engine.set_claim(cid, "confirmed")
    engine.link_claim("contrib:1", "tex:tab:rq2", True)
    P = engine._ensure()["G"].paper
    line = {}
    for ln in P.lines:
        for key, needle in (("abstract", "ranks first on four of five datasets"), ("row", "TempoNet & 0.86"), ("intro", "Point adjustment is known"),
                            ("protocol", "We follow the common protocol")):
            if needle in ln.code and key not in line:
                line[key] = (ln.path, ln.no)
    items = [
        {"claim": "contrib:1", "kind": "related", "relation": "opposes", "work": "doe2024pa",
         "text": "Doe and Roe find that rankings of the same detectors change once point adjustment is removed, so stability under point-adjusted F1 alone may not hold.",
         "quote": "rankings change substantially once point adjustment is removed",
         "where": [{"path": line["intro"][0], "line": line["intro"][1], "quote": "Point adjustment is known to change how detectors compare"}]},
        {"claim": "rq:RQ1", "kind": "related", "relation": "same_result", "work": "lee2021bench",
         "text": "Lee and Park already report that point-adjusted F1 moves little across thresholds on SMD, MSL and SMAP.",
         "quote": "scores vary by less than 0.05 across thresholds",
         "where": [{"path": line["protocol"][0], "line": line["protocol"][1], "quote": "We follow the common protocol"}]},
        {"claim": "contrib:1", "kind": "paper",
         "text": "The abstract says TempoNet ranks first on four of five datasets; Table 3 shows it first on all five.",
         "where": [{"path": line["abstract"][0], "line": line["abstract"][1], "quote": "ranks first on four of five datasets"},
                   {"path": line["row"][0], "line": line["row"][1], "quote": "TempoNet & 0.86 & 0.81 & 0.80 & 0.83 & 0.79"}]},
    ]
    engine.propose_claim_check(items, by="Claude (demo)")
    engine.mark_claim_check("r:contrib:1|doe2024pa|opposes", "confirmed")
    return engine.thesis()


def main(argv):
    if len(argv) < 2:
        print("usage: make_thesis_demo.py <target_dir> [--decide]", file=sys.stderr)
        return 2
    root = build(argv[1])
    if "--decide" in argv:
        from lemmata.engine.api import Engine
        e = Engine(root)
        e.scan()
        decide(e)
    print("demo written to %s" % Path(root))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
