"""S55/S65 tests: Related works (the works the paper cites, the role each plays, the researcher's tags and note, links to the wiki).
Run: PYTHONPATH=app/src python3 -m unittest discover -s app/tests -p 'test_related*.py'

A small metric-benchmark project: a paper whose citations sit in an introduction, a related-work section, a datasets
subsection, a detectors subsection and a results table; and a code repository that vendors upstream code in
"Name (Venue Year)" folders and lists its detectors in a README table. Rules only: nothing is run, no link is opened."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "src"))

from lemmata.engine import related as rw  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from lemmata.engine.errors import BadRequest  # noqa: E402

TEX = r"""\documentclass{article}
\begin{document}
\begin{abstract}
Metrics disagree. We measure what each one evaluates.
\end{abstract}
\section{Introduction}
Range-aware metrics were proposed because point-wise F1 rewards trivial detectors~\cite{tatbul2018range,kim2022towards}.
\section{Related Work}
Surveys cover classical and deep methods~\cite{chandola2009survey}.
\section{Experimental Setup}
\subsection{Datasets}
We use the UCR archive~\cite{wu2021current}, following its splits.
\subsection{Detectors}
We compare against USAD~\cite{audibert2020usad} and OmniAnomaly~\cite{su2019robust}.
\section{Results}
\begin{table}
\caption{Rank correlation of each metric with the reference measures.}
\begin{tabular}{lcc}
Metric & A & B \\
PATE~\cite{ghorbani2024pate} & 0.81 & 0.22 \\
\end{tabular}
\end{table}
TranAD~\cite{tuli2022tranad} is discussed in the appendix.
\bibliography{refs}
\end{document}
"""
BIB = r"""@inproceedings{tatbul2018range, title={Precision and Recall for Time Series}, author={Tatbul, Nesime and Lee, Tae Jun}, booktitle={NeurIPS}, year={2018}}
@inproceedings{kim2022towards, title={Towards a Rigorous Evaluation of Time-Series Anomaly Detection}, author={Kim, Siwon}, booktitle={AAAI}, year={2022}}
@article{chandola2009survey, title={Anomaly Detection: A Survey}, author={Chandola, Varun and Banerjee, Arindam and Kumar, Vipin and Doe, Jane}, journal={ACM Computing Surveys}, year={2009}}
@article{wu2021current, title={Current Time Series Anomaly Detection Benchmarks are Flawed}, author={Wu, Renjie and Keogh, Eamonn}, journal={IEEE TKDE}, year={2021}}
@inproceedings{audibert2020usad, title={USAD: UnSupervised Anomaly Detection on Multivariate Time Series}, author={Audibert, Julien}, booktitle={KDD}, year={2020}, doi={10.1145/3394486.3403392}}
@inproceedings{su2019robust, title={Robust Anomaly Detection for Multivariate Time Series through Stochastic Recurrent Neural Network}, author={Su, Ya}, booktitle={KDD}, year={2019}}
@inproceedings{ghorbani2024pate, title={PATE: Proximity-Aware Time Series Anomaly Evaluation}, author={Ghorbani, Ramin}, booktitle={KDD}, year={2024}}
@article{tuli2022tranad, title={Deep Transformer Networks for Anomaly Detection in Multivariate Time Series Data}, author={Tuli, Shreshth}, journal={PVLDB}, year={2022}, url={https://arxiv.org/abs/2201.07284}}
"""
README = """# Detectors

| detector | implementation | upstream @ commit |
|---|---|---|
| HBOS, IForest | pyod | pip |
| DAGMM | TranAD's re-implementation (`TranAD (VLDB 2022)/`) | imperial-qore/TranAD @ 7ffb98d |
| MEMTO | official | gunny97/MEMTO @ 5a32871 |
"""


def make(R):
    def w(p, s):
        os.makedirs(os.path.dirname(os.path.join(R, p)), exist_ok=True)
        with open(os.path.join(R, p), "w") as f:
            f.write(s)

    def git(d):
        env = dict(os.environ, GIT_AUTHOR_NAME="j", GIT_AUTHOR_EMAIL="j@x", GIT_COMMITTER_NAME="j", GIT_COMMITTER_EMAIL="j@x")
        for a in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-C", os.path.join(R, d)] + a, check=True, env=env, capture_output=True)

    w(".lemmata/project.json", json.dumps({"schema": "lemmata.project/1", "name": "aa", "repos": [{"id": "paper", "role": "paper", "path": "paper"}, {"id": "code", "role": "code", "path": "code"}]}))
    w("paper/main.tex", TEX)
    w("paper/refs.bib", BIB)
    w("code/models/README.md", README)
    w("code/models/TranAD (VLDB 2022)/LICENSE", "BSD\n")
    w("code/models/TranAD (VLDB 2022)/tranad/model.py", "x = 1\n")
    w("code/metrics/PATE (KDD 2024)/LICENSE", "MIT\n")
    w("code/run.py", "print(1)\n")
    git("paper")
    git("code")


class RelatedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        make(cls.tmp)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        p = Path(self.tmp, ".lemmata", "related.json")
        if p.exists():
            p.unlink()
        self.e = Engine(self.tmp)
        self.e.scan()

    def row(self, d, wid):
        return next(r for r in d["rows"] if r["id"] == wid)

    def roles(self, d):
        """S66: an experiment ingredient reads as how it is used (baseline / model / dataset / metric)."""
        for r in d["rows"]:
            self.assertEqual(r["use"] is not None, r["role"] == "experiment", r["id"])
        return {r["id"]: (r["use"] or r["role"], r["rule"]) for r in d["rows"]}

    def test_method_paper_roles(self):
        d = self.e.related()
        self.assertEqual(d["study"], "method")
        role = self.roles(d)
        self.assertEqual(role["bib:su2019robust"], ("baseline", "P4"))               # compared with, in the experiments section
        self.assertEqual(role["bib:tuli2022tranad"], ("baseline", "C1"))             # run from your code
        self.assertEqual(role["bib:wu2021current"], ("dataset", "K3"))                  # a dataset
        self.assertEqual(role["bib:ghorbani2024pate"][0], "metric")                    # a method paper scores with a metric
        self.assertEqual(role["bib:chandola2009survey"], ("background", "P6"))
        r = self.row(d, "bib:su2019robust")
        self.assertEqual(r["name"], "OmniAnomaly")                                     # the name written before the citation
        c = r["cites"][0]
        self.assertEqual((c["where"], c["path"], c["line"]), ("§3.2 Detectors", "main.tex", 14))
        self.assertEqual(c["text"], "We compare against USAD [audibert2020usad] and OmniAnomaly [su2019robust].")
        self.assertIn("§3.2 Detectors", r["why_auto"])
        pate = self.row(d, "bib:ghorbani2024pate")
        self.assertEqual((pate["cites"][0]["table"], pate["cites"][0]["row"]), ("Table 1", "PATE"))
        ch = self.row(d, "bib:chandola2009survey")
        self.assertEqual((ch["name"], ch["authors"], ch["venue"], ch["kind"]), ("Chandola et al. 2009", "Chandola, Banerjee, Kumar et al.", "ACM Computing Surveys", "survey"))
        self.assertEqual(self.row(d, "bib:audibert2020usad")["link"], "https://doi.org/10.1145/3394486.3403392")
        self.assertEqual(d["counts"]["total"], len(d["rows"]))
        self.assertEqual([r["role"] for r in d["rows"]], sorted([r["role"] for r in d["rows"]], key=rw.ROLES.index))

    def test_metric_paper_roles(self):
        """alarm-analyzer's shape: existing metrics are the baselines, detectors are run to have something to score."""
        t = self.e._ensure()
        G = t["G"]
        d = rw.build(G.paper, G.bib_entries, t["repos"], t["trees"], None, {"marks": {}}, "benchmark")
        role = self.roles(d)
        self.assertEqual(role["bib:ghorbani2024pate"], ("baseline", "K1"))
        self.assertEqual(role["bib:tatbul2018range"], ("baseline", "K1"))
        self.assertEqual(role["bib:su2019robust"], ("model", "K2"))
        self.assertEqual(role["bib:tuli2022tranad"], ("model", "K2"))
        self.assertEqual(role["bib:wu2021current"][0], "dataset")
        self.assertEqual(role["bib:chandola2009survey"][0], "background")
        s = rw.build(G.paper, G.bib_entries, t["repos"], t["trees"], None, {"marks": {}}, "survey")
        self.assertEqual(self.roles(s)["bib:chandola2009survey"][0], "baseline")     # an earlier survey
        self.assertEqual(self.roles(s)["bib:su2019robust"][0], "surveyed")

    def test_only_cited_works_are_related_works(self):
        d = self.e.related()
        self.assertTrue(all(r["cited"] for r in d["rows"]))
        un = {u["id"]: u for u in d["uncited"]}
        self.assertEqual(sorted(un), ["code:dagmm", "code:hbos", "code:iforest", "code:memto"])   # run, but nothing cites them
        self.assertEqual(un["code:memto"]["link"], "https://github.com/gunny97/MEMTO")
        self.assertEqual(d["counts"]["uncited"], 4)
        tr = self.row(d, "bib:tuli2022tranad")                                         # the folder joins the .bib key tuli2022tranad
        self.assertEqual([(x["path"], x["url"], x["commit"]) for x in tr["code"]][0], ("models/TranAD (VLDB 2022)/", "https://github.com/imperial-qore/TranAD", "7ffb98d"))
        self.assertTrue(tr["link"].startswith("https://arxiv.org/abs/"))               # the paper link stays the paper's
        d = self.e.mark_related("code:hbos", ignored=True)
        self.assertEqual((d["counts"]["uncited"], d["counts"]["uncited_ignored"]), (3, 1))
        self.assertEqual(d["sources"]["code_repos"], 1)

    def test_noise_from_tables_is_not_a_work(self):
        """S65: result tables, notes and synthetic data in the code are not lists of works."""
        R = tempfile.mkdtemp()
        try:
            files = {"results/BRIEF.md": "| method | score |\n|---|---|\n| realMEMTO | 0.4 |\n| end | 1 |\n",
                     "datasets/synthetic/README.md": "| family | metric |\n|---|---|\n| pointA, pointB | x |\n",
                     "docs/NOTES.md": "| model | gap |\n|---|---|\n| 0.453 | x |\n| 24 + 10 | y |\n",
                     "models/MODELS.md": "| model | source |\n|---|---|\n| IForest | pyod |\n| random | x |\n"}
            for p, txt in files.items():
                os.makedirs(os.path.dirname(os.path.join(R, p)), exist_ok=True)
                Path(R, p).write_text(txt)

            class T:
                def list_files(self):
                    return list(files)

                def size(self, f):
                    return len(files[f])

                def read(self, f):
                    return files[f].encode()
            names = [w["name"] for w in rw.code_works([{"id": "c", "role": "code"}], {"c": T()})]
            self.assertEqual(names, ["IForest"])
        finally:
            shutil.rmtree(R, ignore_errors=True)
        for good in ("IForest", "Range-based PR", "eTaPR", "AutoEncoder", "TSB-AD"):
            self.assertTrue(rw.looks_like_name(good), good)
        for bad in ("end", "yes", "0.453", "24 + 10", "realMEMTO", "\u22120.24 \u2026 +0.86 = 1.1"):
            self.assertFalse(rw.looks_like_name(bad), bad)

    def test_researcher_role_tags_and_note(self):
        d = self.e.mark_related("bib:wu2021current", "built_on", "  We follow   their flawed-benchmark argument. ", tags=["closest", " reviewer asked ", "closest"])
        r = self.row(d, "bib:wu2021current")
        self.assertEqual((r["role"], r["proposed"], r["confirmed"], r["corrected"], r["note"], r["tags"]),
                         ("built_on", "experiment", True, True, "We follow their flawed-benchmark argument.", ["closest", "reviewer asked"]))
        self.assertEqual(d["tags"], ["closest", "reviewer asked"])
        d = self.e.mark_related("bib:wu2021current", note="")                         # an empty note clears it; the role stays
        r = self.row(d, "bib:wu2021current")
        self.assertEqual((r["role"], r["note"]), ("built_on", None))
        d = self.e.mark_related("bib:wu2021current", clear=True)
        self.assertEqual(self.row(d, "bib:wu2021current")["role"], "experiment")
        with self.assertRaises(BadRequest):
            self.e.mark_related("bib:wu2021current", "maybe")
        with self.assertRaises(BadRequest):
            self.e.mark_related("nonsense")
        d = self.e.confirm_related()
        self.assertEqual(d["counts"]["confirmed"], d["counts"]["total"])
        self.assertEqual(d["counts"]["corrected"], 0)
        self.assertEqual(Engine(self.tmp).related()["counts"]["confirmed"], d["counts"]["total"])     # kept in the hub

    def test_experiment_ingredient_side_tag(self):
        """S66: compared / run / data are one role, experiment, with a side-tag for how the ingredient is used."""
        d = self.e.related()
        self.assertEqual(d["roles"], ["experiment", "built_on", "background", "surveyed"])
        self.assertEqual(d["uses"], ["baseline", "model", "dataset", "metric"])
        exp = [r for r in d["rows"] if r["role"] == "experiment"]
        self.assertEqual(d["counts"]["experiment"], len(exp))
        self.assertEqual(sum(d["counts"]["use_" + u] for u in d["uses"]), len(exp))
        self.assertEqual([r["use"] for r in exp], sorted([r["use"] for r in exp], key=rw.USES.index))   # grouped by use
        d = self.e.mark_related("bib:su2019robust", use="model")                       # change only the side-tag
        r = self.row(d, "bib:su2019robust")
        self.assertEqual((r["role"], r["use"], r["proposed_use"], r["confirmed"], r["corrected"]), ("experiment", "model", "baseline", True, True))
        d = self.e.mark_related("bib:chandola2009survey", use="dataset")                # a side-tag makes it an ingredient
        self.assertEqual((self.row(d, "bib:chandola2009survey")["role"], self.row(d, "bib:chandola2009survey")["use"]), ("experiment", "dataset"))
        d = self.e.mark_related("bib:chandola2009survey", "background")                 # another role drops the side-tag
        self.assertEqual((self.row(d, "bib:chandola2009survey")["role"], self.row(d, "bib:chandola2009survey")["use"]), ("background", None))
        with self.assertRaises(BadRequest):
            self.e.mark_related("bib:su2019robust", use="sauce")
        st = {"marks": {"bib:su2019robust": {"role": "run", "by": "you", "at": "x"}, "bib:wu2021current": {"role": "data", "by": "you", "at": "x"}}}
        t = self.e._ensure()
        d = rw.build(t["G"].paper, t["G"].bib_entries, t["repos"], t["trees"], None, st, "method")       # an S65 mark reads on
        self.assertEqual((self.row(d, "bib:su2019robust")["role"], self.row(d, "bib:su2019robust")["use"]), ("experiment", "model"))
        self.assertEqual((self.row(d, "bib:wu2021current")["use"], self.row(d, "bib:wu2021current")["corrected"]), ("dataset", False))
        st = rw.mark({"marks": {}}, "bib:su2019robust", role="run")
        self.assertEqual(st["marks"]["bib:su2019robust"]["role"], "experiment")
        self.assertEqual(st["marks"]["bib:su2019robust"]["use"], "model")

    def test_s55_marks_read_on(self):
        st = {"marks": {"bib:wu2021current": {"category": "experimented", "why": "We re-run it.", "by": "you", "at": "x"}}}
        t = self.e._ensure()
        d = rw.build(t["G"].paper, t["G"].bib_entries, t["repos"], t["trees"], None, st, "method")
        r = self.row(d, "bib:wu2021current")
        self.assertEqual((r["role"], r["confirmed"], r["note"]), ("experiment", False, "We re-run it."))   # the old category meant something else

    def test_roots_link_to_claims_and_experiments(self):
        t = self.e._ensure()
        pages = [{"path": "claims/q1.md", "type": "claim", "title": "RQ1: point-wise F1 rewards trivial detectors", "body": "PATE and the range-based measures disagree."},
                 {"path": "experiments/detectors.md", "type": "experiment", "title": "Real detectors", "body": "Runs OmniAnomaly and TranAD on UCR."},
                 {"path": "methods/x.md", "type": "method", "title": "PATE", "body": "PATE"}]
        d = rw.build(t["G"].paper, t["G"].bib_entries, t["repos"], t["trees"], None, {"marks": {}}, "benchmark", pages)
        self.assertEqual([x["path"] for x in self.row(d, "bib:ghorbani2024pate")["links"]], ["claims/q1.md"])
        self.assertEqual([x["path"] for x in self.row(d, "bib:su2019robust")["links"]], ["experiments/detectors.md"])
        self.assertEqual(self.row(d, "bib:chandola2009survey")["links"], [])
        self.assertEqual(d["counts"]["linked"], 4)                                       # PATE, OmniAnomaly, TranAD, and UCR (the name written before its citation)

    def test_no_paper_still_reads_the_code(self):
        view = rw.build(None, [], [{"id": "code", "role": "code"}], {"code": self.e._ensure()["trees"]["code"]}, None, {"marks": {}})
        self.assertFalse(view["sources"]["paper"])
        self.assertIn("code:tranad", [r["id"] for r in view["rows"]])
        self.assertEqual(view["uncited"], [])

    def test_short_names(self):
        self.assertEqual(rw.short_name("TranAD: Deep Transformer Networks"), "TranAD")
        self.assertEqual(rw.short_name("Anomaly Detection: A Survey"), None)
        self.assertEqual(rw.short_name("Volume Under the Surface: A New Measure"), None)
        self.assertEqual(rw.named_before(r"the TSB-AD benchmark suite~", 27), "TSB-AD")


if __name__ == "__main__":
    unittest.main()
