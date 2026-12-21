#!/usr/bin/env python3
"""S58 demo: a small anomaly-detector evaluation project, made up, for showing the Feedback page end to end.

    python3 make_feedback_demo.py <target_dir>

A paper repo and a code repo with real dependencies the trace can follow: Table 3 and Fig. 4 both read results/rq2.csv,
which run_rq2.py writes; run_rq1.py and run_rq2.py share eval_common.py and configs/eval.yaml (the threshold); the abstract
quotes a number from Table 3; a past commit switched the main metric to point-adjusted F1. Stdlib + git only; fixed dates
and identity so every hash is the same on every run. Writes only inside <target_dir>.
"""
import json
import sys
from pathlib import Path

from lemmata.samples.make_sample import MARKER, commit, git

PROFESSOR = ("RQ2's conclusion rests on point-adjusted F1. Does the ranking of the detectors still hold without point "
             "adjustment? And why is the threshold fixed at 0.5?")

# S63: the same concerns as a conference review, with headings, to show issues (a weakness and its question together)
REVIEW = """Strengths:
The paper asks a practical question: do detector rankings survive the choice of metric.
Five detectors on five public benchmarks is a reasonable scope.
Weaknesses:
The main conclusion rests on point-adjusted F1 only, which is known to inflate scores of detectors that fire once per anomaly.
The fixed threshold of 0.5 is not justified, and its influence on the ranking is not ruled out.
Questions For The Authors:
Does the ranking of the detectors in Table 3 still hold under plain F1 without point adjustment?
Why is the threshold fixed at 0.5, and how sensitive are the conclusions to it?
Rating: 4: Ok but not good enough - rejection
Confidence: 3: The reviewer is fairly confident that the evaluation is correct
"""
ISSUES = [{"parts": ["W1", "Q1"], "kind": "experiment", "title": "Does the ranking hold without point adjustment?",
           "ask": "Re-run the RQ2 ranking under plain F1 (no point adjustment) and show whether Table 3's order still holds."},
          {"parts": ["W2", "Q2"], "kind": "justify", "title": "Why a fixed threshold of 0.5?",
           "ask": "Justify the 0.5 threshold and show the conclusions do not depend on it."}]

MAIN_TEX = r"""\documentclass{article}
\usepackage{graphicx}
\begin{document}
\title{Do Detector Rankings Survive the Metric? Point-Adjusted Evaluation of Time-Series Anomaly Detectors}
\author{Anonymous}
\maketitle

\begin{abstract}
We compare five anomaly detectors on five public benchmarks.
Under point-adjusted F1, TempoNet ranks first on four of five datasets with a mean F1 of 0.82.
We release the evaluation code.
\end{abstract}

\section{Introduction}\label{sec:intro}
Time-series anomaly detectors are usually compared with a single score.
We study two questions.
RQ1: How sensitive are the scores to the detection threshold?
RQ2: Is the ranking of detectors stable across datasets?
Our contributions are as follows:
\begin{itemize}
\item We show that the ranking of detectors is stable across five benchmarks under point-adjusted F1.
\item We release a single evaluation harness for five detectors.
\end{itemize}

\section{Experimental Setup}\label{sec:setup}
We evaluate IForest, LSTM-AE, USAD, Anomaly Transformer and TempoNet.
Scores are turned into labels with a fixed threshold $\tau = 0.5$ on the normalised anomaly score.
The main metric is point-adjusted F1: a detected point inside a true anomaly segment marks the whole segment as detected.
Table~\ref{tab:data} lists the datasets.
{{TAB_DATA}}
\section{Threshold Sensitivity}\label{sec:rq1}
Table~\ref{tab:rq1} reports point-adjusted F1 for three thresholds (RQ1).
Scores move by less than 0.05 between $\tau = 0.3$ and $\tau = 0.7$.
{{TAB_RQ1}}
\section{Ranking Across Datasets}\label{sec:rq2}
Table~\ref{tab:rq2} reports point-adjusted F1 per dataset (RQ2).
TempoNet ranks first on four of five datasets, with a mean F1 of 0.82, and USAD is second.
Figure~\ref{fig:rank} shows the rank of each detector on each dataset.
The ranking is stable across datasets, which answers RQ2.
{{TAB_RQ2}}
{{FIG_RANK}}
\section{Conclusion}\label{sec:conclusion}
Detector rankings are stable across benchmarks, and the threshold matters little.

\appendix
\input{appendix}
\end{document}
"""

TAB_DATA = r"""\begin{table}[t]
\centering
\caption{Datasets.}\label{tab:data}
\begin{tabular}{lrr}
Dataset & Series & Anomaly ratio \\
SMD & 28 & 4.2\% \\
MSL & 27 & 10.5\% \\
SMAP & 55 & 12.8\% \\
SWaT & 1 & 12.1\% \\
PSM & 1 & 27.8\% \\
\end{tabular}
\end{table}
"""
TAB_RQ1 = r"""\begin{table}[t]
% source: code:results/rq1.csv
\centering
\caption{Point-adjusted F1 of TempoNet at three thresholds.}\label{tab:rq1}
\begin{tabular}{lrrr}
Dataset & $\tau=0.3$ & $\tau=0.5$ & $\tau=0.7$ \\
SMD & 0.84 & 0.86 & 0.83 \\
MSL & 0.79 & 0.81 & 0.78 \\
SMAP & 0.77 & 0.80 & 0.76 \\
\end{tabular}
\end{table}
"""
TAB_RQ2 = r"""\begin{table}[t]
% source: code:results/rq2.csv
\centering
\caption{Point-adjusted F1 per dataset (higher is better).}\label{tab:rq2}
\begin{tabular}{lrrrrrr}
Detector & SMD & MSL & SMAP & SWaT & PSM & Mean \\
IForest & 0.61 & 0.58 & 0.55 & 0.70 & 0.66 & 0.62 \\
LSTM-AE & 0.70 & 0.66 & 0.63 & 0.74 & 0.71 & 0.69 \\
USAD & 0.79 & 0.77 & 0.76 & 0.80 & 0.78 & 0.78 \\
Anomaly Transformer & 0.76 & 0.80 & 0.71 & 0.77 & 0.75 & 0.76 \\
TempoNet & 0.86 & 0.81 & 0.80 & 0.83 & 0.79 & 0.82 \\
\end{tabular}
\end{table}
"""
FIG_RANK = r"""\begin{figure}[t]
% generated-by: code:plot_rank.py
\centering
\includegraphics[width=0.9\linewidth]{figures/rank.png}
\caption{Rank of each detector on each dataset.}\label{fig:rank}
\end{figure}
"""
APPENDIX_TEX = r"""\section{Evaluation Details}\label{app:eval}
All detectors use the same threshold of 0.5 and three seeds.
Point adjustment follows the common protocol for these benchmarks.
"""

CONFIG_V1 = "# evaluation settings shared by every experiment\nmetric: f1\nthreshold: 0.5\nseeds: 3\nscore_normalisation: minmax  # per series, before the threshold\n"
CONFIG_V2 = CONFIG_V1.replace("metric: f1", "metric: f1_point_adjusted")
METRICS_PY = '''"""Scores for anomaly detection."""


def f1(pred, label):
    tp = sum(1 for p, y in zip(pred, label) if p and y)
    fp = sum(1 for p, y in zip(pred, label) if p and not y)
    fn = sum(1 for p, y in zip(pred, label) if y and not p)
    return 2 * tp / max(2 * tp + fp + fn, 1)


def point_adjust(pred, label):
    """A detected point inside a true anomaly segment marks the whole segment as detected."""
    out, i = list(pred), 0
    while i < len(label):
        if label[i]:
            j = i
            while j < len(label) and label[j]:
                j += 1
            if any(pred[i:j]):
                out[i:j] = [1] * (j - i)
            i = j
        else:
            i += 1
    return out


def f1_point_adjusted(pred, label):
    return f1(point_adjust(pred, label), label)


METRICS = {"f1": f1, "f1_point_adjusted": f1_point_adjusted}
'''
EVAL_COMMON_PY = '''"""Shared by every experiment: settings, thresholding and the main metric."""
from metrics import METRICS

CONFIG = "configs/eval.yaml"


def load_config(path=CONFIG):
    cfg = {}
    for line in open(path):
        if ":" in line and not line.startswith("#"):
            key, value = line.split(":", 1)
            cfg[key.strip()] = value.strip()
    return cfg


def to_labels(scores, threshold):
    return [1 if s >= threshold else 0 for s in scores]


def score(scores, label, cfg, threshold=None):
    t = float(cfg["threshold"]) if threshold is None else threshold
    return METRICS[cfg["metric"]](to_labels(scores, t), label)
'''
RUN_RQ1_PY = '''"""RQ1: threshold sensitivity (Table 2)."""
from eval_common import load_config, score


def main(data):
    cfg = load_config()
    with open("results/rq1.csv", "w") as f:
        f.write("dataset,t0.3,t0.5,t0.7\\n")
        for name, (scores, label) in data.items():
            f.write("%s,%.2f,%.2f,%.2f\\n" % (name, score(scores, label, cfg, 0.3), score(scores, label, cfg, 0.5), score(scores, label, cfg, 0.7)))
'''
RUN_RQ2_PY = '''"""RQ2: ranking of detectors across datasets (Table 3, Figure 4)."""
from eval_common import load_config, score


def main(results):
    cfg = load_config()
    with open("results/rq2.csv", "w") as f:
        f.write("detector,SMD,MSL,SMAP,SWaT,PSM,mean\\n")
        for det, per in results.items():
            vals = [score(s, y, cfg) for s, y in per]
            f.write(det + "," + ",".join("%.2f" % v for v in vals) + ",%.2f\\n" % (sum(vals) / len(vals)))
'''
PLOT_RANK_PY = '''"""Figure 4: rank of each detector on each dataset, from results/rq2.csv."""
import csv

import matplotlib.pyplot as plt


def main():
    rows = list(csv.DictReader(open("results/rq2.csv")))
    for r in rows:
        plt.plot([float(r[d]) for d in ("SMD", "MSL", "SMAP", "SWaT", "PSM")], label=r["detector"])
    plt.legend()
    plt.savefig("../paper/figures/rank.png")
'''
RQ1_CSV = "dataset,t0.3,t0.5,t0.7\nSMD,0.84,0.86,0.83\nMSL,0.79,0.81,0.78\nSMAP,0.77,0.80,0.76\n"
RQ2_CSV = ("detector,SMD,MSL,SMAP,SWaT,PSM,mean\nIForest,0.61,0.58,0.55,0.70,0.66,0.62\nLSTM-AE,0.70,0.66,0.63,0.74,0.71,0.69\n"
           "USAD,0.79,0.77,0.76,0.80,0.78,0.78\nAnomaly Transformer,0.76,0.80,0.71,0.77,0.75,0.76\nTempoNet,0.86,0.81,0.80,0.83,0.79,0.82\n")


def run_record(rid, script, out, when):
    return json.dumps({"schema": "lemmata.run/1", "run_id": rid, "started_at": when, "command": "python %s" % script, "script": script,
                       "inputs": ["configs/eval.yaml"], "outputs": [out]}, indent=1) + "\n"


def fill(t, **kw):
    for k, v in kw.items():
        t = t.replace("{{%s}}" % k, v)
    return t


def build(target):
    target = Path(target).resolve()
    if target.exists() and any(target.iterdir()):
        if not (target / MARKER).exists():
            raise SystemExit("refusing to overwrite %s (no %s marker)" % (target, MARKER))
        import shutil
        for child in target.iterdir():
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    target.mkdir(parents=True, exist_ok=True)
    (target / MARKER).write_text("synthetic demo; safe to delete\n", encoding="utf-8")
    paper, code = target / "paper", target / "code"
    for r in (paper, code):
        r.mkdir()
        git(r, ["init", "-q", "-b", "main"])
    commit(code, "harness: metrics, shared settings, RQ1 and RQ2 scripts", "2026-10-20T10:00:00", {
        "README.md": "# Detector evaluation harness (demo)\n", "metrics.py": METRICS_PY, "eval_common.py": EVAL_COMMON_PY,
        "configs/eval.yaml": CONFIG_V1, "run_rq1.py": RUN_RQ1_PY, "run_rq2.py": RUN_RQ2_PY, "plot_rank.py": PLOT_RANK_PY})
    commit(code, "switch main metric from F1 to point-adjusted F1, as the benchmarks' papers do", "2026-11-02T15:00:00",
           {"configs/eval.yaml": CONFIG_V2})
    commit(code, "results: RQ1 and RQ2 with point-adjusted F1", "2026-11-05T18:00:00", {
        "results/rq1.csv": RQ1_CSV, "results/rq2.csv": RQ2_CSV,
        "runs/rq1_main.json": run_record("rq1_main", "run_rq1.py", "results/rq1.csv", "2026-11-05T16:00:00+09:00"),
        "runs/rq2_main.json": run_record("rq2_main", "run_rq2.py", "results/rq2.csv", "2026-11-05T17:00:00+09:00")})
    commit(paper, "draft with RQ1 and RQ2 results", "2026-11-08T11:00:00", {
        "main.tex": fill(MAIN_TEX, TAB_DATA=TAB_DATA, TAB_RQ1=TAB_RQ1, TAB_RQ2=TAB_RQ2, FIG_RANK=FIG_RANK),
        "appendix.tex": APPENDIX_TEX, "figures/rank.png": b"\x89PNG demo rank figure\n"})
    hub = target / ".lemmata"
    (hub / "cache").mkdir(parents=True)
    manifest = {"schema": "lemmata.project/1", "name": "Demo: detector rankings",
                "repos": [{"id": "paper", "role": "paper", "path": "paper", "main_tex": "main.tex", "exclude": []},
                          {"id": "code", "role": "code", "path": "code", "exclude": []}]}
    (hub / "project.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    (hub / ".gitignore").write_text("*\n", encoding="utf-8")
    return target


def main(argv):
    if len(argv) != 2:
        print("usage: make_feedback_demo.py <target_dir>", file=sys.stderr)
        return 2
    print("demo written to %s" % build(argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))


# S61: the demo's research wiki, as the researcher's own Claude would write it (S59 rules apply: every fact cited, quotes exact)
WIKI_PAGES = [
    {"type": "overview", "name": "overview", "title": "Do detector rankings survive the metric?",
     "summary": "Five detectors on five benchmarks; RQ1 threshold sensitivity, RQ2 ranking stability, under point-adjusted F1.",
     "sources": ["thesis", "rq:RQ1", "rq:RQ2"],
     "body": "## What the research claims\nUnder point-adjusted F1, TempoNet ranks first on four of five datasets [src:thesis].\n\n"
             "## Questions\n- RQ1: threshold sensitivity [src:rq:RQ1]\n- RQ2: ranking stability across datasets [src:rq:RQ2]\n"},
    {"type": "claim", "name": "rq2-ranking-stable", "title": "RQ2: the ranking of detectors is stable across datasets",
     "summary": "Rests on point-adjusted F1 only (Table 3); no other metric is reported.",
     "sources": ["claim:rq:RQ2", "tex:tab:rq2", "file:code/results/rq2.csv", "tex:sec:rq2"],
     "body": "## Claim\n\"The ranking is stable across datasets, which answers RQ2.\" [src:tex:sec:rq2]\n\n"
             "## Evidence\n- Table 3 reports \"Point-adjusted F1 per dataset\" [src:tex:tab:rq2], read from results/rq2.csv [src:file:code/results/rq2.csv].\n"
             "- Only point-adjusted F1 is reported; no plain F1 or threshold-free score.\n\n"
             "Reading: the claim has not been tested under any metric without point adjustment.\n"},
    {"type": "decision", "name": "point-adjusted-f1", "title": "Main metric is point-adjusted F1",
     "summary": "Switched from F1 to point-adjusted F1 on 2 Nov to follow the benchmarks' own papers.",
     "sources": ["file:code/configs/eval.yaml", "tex:sec:setup"],
     "body": "## What\nThe settings use \"metric: f1_point_adjusted\" [src:file:code/configs/eval.yaml].\n\n"
             "## Why\nThe benchmarks' papers report point-adjusted F1; the paper says \"The main metric is point-adjusted F1\" [src:tex:sec:setup].\n\n"
             "## What it changed\nEvery score in Tables 2 and 3.\n"},
    {"type": "experiment", "name": "rq1-threshold-sensitivity", "title": "RQ1: threshold sensitivity",
     "summary": "Sweeps the threshold over 0.3, 0.5 and 0.7 for TempoNet on three datasets (Table 2).",
     "sources": ["tex:tab:rq1", "file:code/results/rq1.csv", "tex:sec:rq1", "file:code/run_rq1.py"],
     "body": "## Setup\nTempoNet at three thresholds [src:tex:tab:rq1], written by run_rq1.py [src:file:code/run_rq1.py].\n\n"
             "## Result\n\"Scores move by less than 0.05 between\" the lowest and highest threshold [src:tex:sec:rq1].\n"},
]


def write_wiki(engine):
    """Write and confirm the demo wiki through the same calls a real run uses (propose, then the researcher's confirm)."""
    out = engine.propose_wiki(WIKI_PAGES, by="demo")
    engine.wiki_act("confirm_all")
    return out
