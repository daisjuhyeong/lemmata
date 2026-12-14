"""S55 tests: Related works (every work the paper cites or the code runs, as experimented / used / referenced, and why).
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

    def test_paper_rules_sort_each_citation(self):
        d = self.e.related()
        cat = {r["id"]: (r["category"], r["rule"]) for r in d["rows"]}
        self.assertEqual(cat["bib:ghorbani2024pate"], ("experimented", "P3"))          # a row of a results table
        self.assertEqual(cat["bib:su2019robust"], ("experimented", "P4"))              # compared with, in the experiments section
        self.assertEqual(cat["bib:wu2021current"], ("used", "P5"))                     # a dataset
        self.assertEqual(cat["bib:tatbul2018range"], ("referenced", "P6"))
        self.assertEqual(cat["bib:chandola2009survey"], ("referenced", "P6"))
        r = self.row(d, "bib:su2019robust")
        self.assertEqual(r["name"], "OmniAnomaly")                                     # the name written before the citation
        c = r["cites"][0]
        self.assertEqual((c["where"], c["path"], c["line"]), ("§3.2 Detectors", "main.tex", 14))
        self.assertEqual(c["text"], "We compare against USAD [audibert2020usad] and OmniAnomaly [su2019robust].")
        self.assertIn("§3.2 Detectors", r["why_auto"])
        pate = self.row(d, "bib:ghorbani2024pate")
        self.assertEqual((pate["cites"][0]["table"], pate["cites"][0]["row"]), ("Table 1", "PATE"))
        self.assertEqual(pate["why_auto"], "Cited in Table 1 as the row “PATE”.")
        ch = self.row(d, "bib:chandola2009survey")
        self.assertEqual((ch["name"], ch["authors"], ch["venue"]), ("Chandola et al. 2009", "Chandola, Banerjee, Kumar et al.", "ACM Computing Surveys"))   # "Anomaly Detection" is a phrase, not a name
        self.assertEqual(self.row(d, "bib:audibert2020usad")["link"], "https://doi.org/10.1145/3394486.3403392")
        self.assertEqual(d["counts"]["total"], len(d["rows"]))
        self.assertEqual([r["category"] for r in d["rows"]], sorted([r["category"] for r in d["rows"]], key=rw.CATS.index))

    def test_code_rules_and_joining(self):
        d = self.e.related()
        tr = self.row(d, "bib:tuli2022tranad")                                         # the folder joins the .bib key tuli2022tranad
        self.assertEqual((tr["category"], tr["rule"], tr["name"]), ("experimented", "C1", "TranAD"))
        self.assertEqual([(x["path"], x["url"], x["commit"]) for x in tr["code"]][0], ("models/TranAD (VLDB 2022)/", "https://github.com/imperial-qore/TranAD", "7ffb98d"))
        self.assertTrue(tr["link"].startswith("https://arxiv.org/abs/"))               # the paper link stays the paper's
        memto = self.row(d, "code:memto")                                              # run, but nothing cites it
        self.assertEqual((memto["category"], memto["cited"], memto["link"]), ("experimented", False, "https://github.com/gunny97/MEMTO"))
        hb = self.row(d, "code:hbos")
        self.assertIsNone(hb["link"])                                                  # a row naming two methods points at a library, not at HBOS's code
        self.assertGreaterEqual(d["counts"]["not_cited"], 4)
        self.assertEqual(d["sources"]["code_repos"], 1)

    def test_researcher_confirms_and_corrects(self):
        d = self.e.mark_related("bib:wu2021current", "experimented", "  We re-run   their detectors. ")
        r = self.row(d, "bib:wu2021current")
        self.assertEqual((r["category"], r["proposed"], r["confirmed"], r["corrected"], r["why"]), ("experimented", "used", True, True, "We re-run their detectors."))
        d = self.e.mark_related("bib:wu2021current", why="")                          # an empty reason clears it; the category stays
        r = self.row(d, "bib:wu2021current")
        self.assertEqual((r["category"], r["why"]), ("experimented", None))
        d = self.e.mark_related("bib:wu2021current", clear=True)
        self.assertEqual(self.row(d, "bib:wu2021current")["category"], "used")
        with self.assertRaises(BadRequest):
            self.e.mark_related("bib:wu2021current", "maybe")
        with self.assertRaises(BadRequest):
            self.e.mark_related("nonsense")
        d = self.e.confirm_related()
        self.assertEqual(d["counts"]["confirmed"], d["counts"]["total"])
        self.assertEqual(d["counts"]["corrected"], 0)
        self.assertEqual(Engine(self.tmp).related()["counts"]["confirmed"], d["counts"]["total"])     # kept in the hub

    def test_no_paper_still_reads_the_code(self):
        view = rw.build(None, [], [{"id": "code", "role": "code"}], {"code": self.e._ensure()["trees"]["code"]}, None, {"marks": {}})
        self.assertFalse(view["sources"]["paper"])
        self.assertIn("code:tranad", [r["id"] for r in view["rows"]])

    def test_short_names(self):
        self.assertEqual(rw.short_name("TranAD: Deep Transformer Networks"), "TranAD")
        self.assertEqual(rw.short_name("Anomaly Detection: A Survey"), None)
        self.assertEqual(rw.short_name("Volume Under the Surface: A New Measure"), None)
        self.assertEqual(rw.named_before(r"the TSB-AD benchmark suite~", 27), "TSB-AD")


if __name__ == "__main__":
    unittest.main()
