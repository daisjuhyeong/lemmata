"""S58: Feedback, traced. A professor's comment on the demo project: where it lands (writing, tables, experiments, code,
claims), the researcher's plan, Lemmata's check (not in the plan, what else moves, clashes), Claude's places checked against
the files, and progress after a commit."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lemmata import mcp  # noqa: E402
from lemmata.engine import trace  # noqa: E402
from lemmata.engine.api import Engine  # noqa: E402
from lemmata.samples.make_feedback_demo import PROFESSOR, build  # noqa: E402
from lemmata.samples.make_sample import commit  # noqa: E402

STEPS = [
    {"lane": "code", "text": "Add plain F1 (no point adjustment) next to point-adjusted F1 in the shared scorer", "places": ["l:code:metrics.py:27"]},
    {"lane": "experiments", "text": "Re-run RQ2 with both metrics", "places": ["n:file:code/results/rq2.csv"]},
    {"lane": "tables", "text": "Add plain-F1 columns to Table 3", "places": ["n:tex:tab:rq2"]},
    {"lane": "reply", "text": "Explain 0.5 with the RQ1 sweep", "places": []},
]


class FeedbackTrace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = build(Path(self.tmp.name) / "demo")
        self.e = Engine(self.root)
        self.e.scan()
        d = self.e.add_review(PROFESSOR, "Prof. Kim", "professor")
        self.rv = d["reviews"][0]
        self.p = self.rv["points"][0]

    def tearDown(self):
        self.tmp.cleanup()

    def places(self, p=None):
        return {x["id"]: x for L in (p or self.p)["trace"]["lanes"] for x in L["places"]}

    def test_where_it_lands(self):
        self.assertEqual(self.rv["source"], "professor")
        P = self.places()
        lanes = {x["lane"] for x in P.values()}
        self.assertEqual(lanes, {"writing", "tables", "experiments", "code", "claims"})
        self.assertIn("n:tex:tab:rq2", P)                          # RQ2 -> the table that answers it
        self.assertIn("n:file:code/results/rq2.csv", P)            # the table -> its result file
        self.assertIn("l:paper:main.tex:10", P)                    # the abstract quotes 0.82 from Table 3
        self.assertIn("Quotes 0.82", P["l:paper:main.tex:10"]["why"])
        self.assertIn("l:code:configs/eval.yaml:3", P)             # threshold: 0.5
        self.assertTrue(any(k.startswith("l:code:metrics.py") for k in P))   # point_adjust
        self.assertIn("c:rq:RQ2", P)
        self.assertNotIn("n:tex:sec:conclusion", P)                # "RQ2's conclusion" is not the Conclusion section

    def test_plan_check_accept_progress(self):
        with self.assertRaises(Exception):
            self.e.set_feedback_plan(self.p["id"], [{"lane": "telepathy", "text": "x"}])
        d = self.e.set_feedback_plan(self.p["id"], STEPS)
        p = d["reviews"][0]["points"][0]
        C = p["trace"]["check"]
        missed = {x["id"] for x in C["missed"]}
        self.assertIn("l:paper:main.tex:10", missed)               # the abstract number is not in the plan
        self.assertNotIn("n:tex:tab:rq2", missed)
        kinds = [x["kind"] for x in C["clashes"]]
        self.assertIn("shared", kinds)                             # metrics.py also feeds Table 2 (RQ1)
        self.assertTrue(any("Table 2" in x["text"] for x in C["clashes"] if x["kind"] == "shared"))
        self.assertIn("decision", kinds)                           # the earlier switch to point-adjusted F1
        self.assertIn("claim", kinds)
        mv = {m["step"]: m["rows"] for m in C["moves"]}
        s1 = p["plan"]["steps"][0]["id"]
        names = [r["name"] for r in mv[s1]]
        self.assertIn("Table 3", names)
        self.assertLess(names.index("results/rq2.csv"), names.index("Table 3"))      # in the order it is redone
        # leave a place as is: it leaves the "not in your plan" list
        d = self.e.leave_feedback_place(self.p["id"], "l:paper:main.tex:10", "the abstract keeps F1-PA")
        self.assertNotIn("l:paper:main.tex:10", {x["id"] for x in d["reviews"][0]["points"][0]["trace"]["check"]["missed"]})
        # accept: one task per step, in order
        d = self.e.accept_feedback_plan(self.p["id"])
        p = d["reviews"][0]["points"][0]
        self.assertEqual(p["state"], "accepted")
        tasks = self.e.tasks()["tasks"]
        self.assertEqual(len(tasks), 4)
        self.assertIn("step 1 of 4", tasks[0]["text"])
        prog = {x["step"]: x["state"] for x in p["trace"]["progress"]}
        self.assertEqual(prog[s1], "not yet")
        # the researcher changes the scorer and commits; after a scan step 1 shows it changed
        code = self.root / "code"
        commit(code, "add plain F1", "2026-12-15T11:00:00", {"metrics.py": (code / "metrics.py").read_text() + "\nBOTH = ('f1', 'f1_point_adjusted')\n"})
        self.e.scan()
        p = self.e.reviews()["reviews"][0]["points"][0]
        prog = {x["step"]: x for x in p["trace"]["progress"]}
        self.assertEqual(prog[s1]["state"], "changed")
        self.assertEqual(prog[s1]["changed"], ["metrics.py"])

    def test_todos_and_tasks_are_one_list(self):
        """S82: after the to-dos are accepted, adding, changing, removing or ticking one shows in both places."""
        pid = self.p["id"]

        def point(d=None):
            return next(p for r in (d or self.e.reviews())["reviews"] for p in r["points"] if p["id"] == pid)

        def steps():
            return [dict(s) for s in point()["plan"]["steps"]]

        def states():
            return {x["step"]: x["state"] for x in point()["trace"]["progress"]}
        self.e.set_feedback_plan(pid, STEPS[:2])
        self.assertEqual(self.e.tasks()["tasks"], [])                      # nothing is a task before you accept
        self.e.accept_feedback_plan(pid)
        self.e.set_feedback_answer(pid, "We will add plain F1 to the appendix.")
        self.e.feedback_todos(pid)                                         # a new promise, after accepting
        T = self.e.tasks()["tasks"]
        self.assertEqual(len(T), 3)
        self.assertIn("step 3 of 3): Add plain F1", T[2]["text"])
        ss = steps()
        ss[0]["text"] = "Report plain F1 too"
        self.e.set_feedback_plan(pid, ss)
        self.assertTrue(self.e.tasks()["tasks"][0]["text"].endswith("Report plain F1 too"))
        self.e.set_task(T[1]["id"], state="dropped")                       # dropped in Tasks: Feedback says so, and an edit does not bring it back
        self.assertEqual(states()[ss[1]["id"]], "dropped")
        self.e.set_feedback_plan(pid, steps())
        self.assertEqual([t["state"] for t in self.e.tasks()["tasks"]], ["open", "dropped", "open"])
        self.e.set_feedback_plan(pid, steps()[:2])                         # removed in Feedback: its task is dropped
        self.assertEqual([t["state"] for t in self.e.tasks()["tasks"]], ["open", "dropped", "dropped"])
        self.assertFalse(point()["done"])
        self.e.set_task(T[0]["id"], state="done")
        self.assertEqual(states()[ss[0]["id"]], "done")
        self.assertTrue(point()["done"])
        self.e.set_feedback_plan(pid, [])
        self.assertEqual(point()["state"], "open")

    def test_fix_list_markdown(self):
        """S83: fixes.md says what to fix, where and what else to check, and never holds the private notes."""
        pid = self.p["id"]
        md = self.e.fix_list()["markdown"]
        self.assertIn("no answer yet", md)
        self.assertNotIn("## To fix, in short", md)
        self.e.set_feedback_notes(pid, "secret-note")
        self.e.set_feedback_answer(pid, "The order holds.\n\n# not a heading [@Table 3]")
        self.assertIn("nothing to change so far: 1", self.e.fix_list()["markdown"])
        self.e.set_feedback_answer(pid, "The order holds. We will add plain F1 to the appendix.")
        self.assertIn("you promised “Add plain F1 to the appendix”, not a to-do yet", self.e.fix_list()["markdown"])
        self.e.set_feedback_plan(pid, STEPS)
        self.e.accept_feedback_plan(pid)
        self.e.set_task(self.e.tasks()["tasks"][1]["id"], state="done")
        d = self.e.fix_list()
        md = d["markdown"]
        self.assertEqual((d["open"], d["done"]), (3, 1))
        self.assertIn("- [ ] **1.1 Code:** Add plain F1 (no point adjustment)", md)
        self.assertIn("  - Where: `metrics.py:27` (code)", md)
        self.assertIn("  - Then also check: ", md)
        self.assertIn("- [x] **1.2 Experiment:** Re-run RQ2", md)
        self.assertNotIn("**1.2** Experiment", md)                         # done: not in the short list
        self.assertNotIn("secret-note", md)
        self.assertTrue(all(ln.startswith(">") for ln in md.split("\n") if "The order holds" in ln))
        with mock.patch.object(mcp, "_project", return_value=("this", self.e)):
            self.assertEqual(mcp.t_fix_list(None, {})[0].split("\n")[4:], md.split("\n")[4:])

    def test_brief_holds_every_review_in_full(self):
        """S82: long reviews take as many pages as they need; none is cut, and files that are only imported are counted, not listed."""
        words = " ".join("word%d" % i for i in range(380))
        for k in range(4):
            self.e.add_review("Weaknesses:\n" + "\n".join("%d. Point %d-%d about metrics.py and Table 3: %s end%d-%d." % (i + 1, k, i, words, k, i) for i in range(10)), "R%d" % k, "reviewer")
        ctx = SimpleNamespace(engines={}, write_lock=None)
        text, page, seen = "", 1, 0
        while page:
            b = self.e.trace_brief(page)
            with mock.patch.object(mcp, "_project", return_value=("this", self.e)):
                out = mcp.t_feedback_trace(ctx, {"project": "this", "page": page})[0]
            self.assertLess(len(out), 59000)
            text, page, seen = text + out, b["next_page"], seen + len(b["points"])
            self.assertLess(b["page"], 60)
        self.assertEqual(seen, self.e.trace_brief(1)["points_total"])
        for k in range(4):
            for i in range(10):
                self.assertIn("end%d-%d." % (k, i), text)
        self.assertIn("main.tex:10:", text)                                # the paper still follows
        self.assertNotIn(" imports ", "".join(r for n in range(1, 4) for p in self.e.trace_brief(n)["points"] for r in p["rules_found"]))

    def test_claude_places_and_notes_are_checked(self):
        self.e.set_feedback_plan(self.p["id"], STEPS)
        b = self.e.trace_brief(1)
        self.assertIn("Do not write a plan", b["guide"])
        self.assertTrue(any(f.endswith("plot_rank.py") for f in b["code_files"]))
        self.assertEqual(b["points"][0]["plan"][0]["lane"], "code")
        n = self.e.propose_trace([{"point": self.p["id"],
            "places": [{"path": "code:plot_rank.py", "line": 8, "quote": "csv.DictReader(open(\"results/rq2.csv\"))", "lane": "code", "why": "Fig. 1 reads it."},
                       {"path": "main.tex", "line": 3, "quote": "not anywhere in the paper", "lane": "writing"}],
            "notes": [{"kind": "gap", "text": "The conclusion also claims stability."},
                      {"kind": "already_there", "text": "Table 2 already sweeps the threshold.", "where": [{"path": "main.tex", "line": 45, "quote": "Scores move by less than 0.05"}]},
                      {"kind": "risk", "text": "no evidence", "where": [{"path": "main.tex", "quote": "made up words here"}]}]},
            {"point": "p999", "places": []}])["notes"]
        self.assertTrue(any("is not in main.tex" in x for x in n), n)
        self.assertTrue(any("unknown point" in x for x in n), n)
        self.assertTrue(any("dropped note 3" in x for x in n), n)
        p = self.e.reviews()["reviews"][0]["points"][0]
        P = self.places(p)
        self.assertEqual(P["l:code:plot_rank.py:8"]["source"], "Claude")
        cl = [x for x in p["trace"]["check"]["clashes"] if x["kind"].startswith("claude:")]
        self.assertEqual(len(cl), 2)
        self.assertFalse(cl[0]["stale"])
        self.e.set_feedback_plan(self.p["id"], STEPS[:2])          # the plan changed after Claude read it
        p = self.e.reviews()["reviews"][0]["points"][0]
        self.assertTrue(all(x["stale"] for x in p["trace"]["check"]["clashes"] if x["kind"].startswith("claude:")))


class CodeWords(unittest.TestCase):
    """S77: the code's words are read once per scan, and each comment looks its words up."""

    FILES = [("code", "score.py", ["def point_adjust(pred, label):", "    threshold = 0.5", "x = 1", "    # adjust each point", "y" * 300 + " threshold"]),
             ("code", "conf.yaml", ["threshold: 0.5", "threshold: 0.55", "window: 64"]),
             ("code", "out.csv", ["threshold,0.5"])]

    def test_words_pairs_and_numbers(self):
        ix = trace.CodeIndex(self.FILES)
        got = {(ix.rows[n][1], ix.rows[n][2]): hit for n, hit in ix.hits(*trace._tokens("Is point adjusted scoring at a threshold of 0.5 fair?")).items()}
        self.assertEqual(got, {("score.py", 1): {"point adjust"}, ("score.py", 2): {"threshold", "0.5"},
                               ("conf.yaml", 1): {"threshold", "0.5"}, ("conf.yaml", 2): {"threshold"}})

    def test_read_once_per_scan(self):
        with tempfile.TemporaryDirectory() as d:
            e = Engine(build(Path(d) / "demo"))
            e.scan()
            e.add_review(PROFESSOR, "Prof. Kim", "professor")
            ix = e._s["G"]._code_index
            e.reviews()
            self.assertIs(e._s["G"]._code_index, ix)
            e.scan()
            e.reviews()
            self.assertIsNot(e._s["G"]._code_index, ix)


class FeedbackWiki(unittest.TestCase):
    """S61: the premise check and decisions from the research wiki (S59)."""

    def setUp(self):
        from lemmata.samples.make_feedback_demo import write_wiki
        self.tmp = tempfile.TemporaryDirectory()
        self.root = build(Path(self.tmp.name) / "demo")
        self.e = Engine(self.root)
        self.e.scan()
        write_wiki(self.e)
        self.p = self.e.add_review(PROFESSOR, "Prof. Kim", "professor")["reviews"][0]["points"][0]

    def tearDown(self):
        self.tmp.cleanup()

    def point(self):
        return self.e.reviews()["reviews"][0]["points"][0]

    def test_no_wiki_no_premise(self):
        tmp = tempfile.TemporaryDirectory()
        root = build(Path(tmp.name) / "demo")
        e = Engine(root)
        e.scan()
        p = e.add_review(PROFESSOR, "Prof. Kim", "professor")["reviews"][0]["points"][0]
        self.assertFalse(p["trace"]["wiki"]["built"])
        self.assertIsNone(p["trace"]["wiki"]["premise"])
        tmp.cleanup()

    def test_pages_on_the_map_and_premises_checked(self):
        W = self.p["trace"]["wiki"]
        paths = [w["path"] for w in W["pages"]]
        self.assertIn("claims/rq2-ranking-stable.md", paths)
        self.assertIn("decisions/point-adjusted-f1.md", paths)
        claims = {x["id"] for L in self.p["trace"]["lanes"] if L["id"] == "claims" for x in L["places"]}
        self.assertIn("w:claims/rq2-ranking-stable.md", claims)
        b = self.e.trace_brief(1)
        self.assertIn("premises", b["guide"])
        self.assertTrue(b["points"][0]["wiki_pages"])
        n = self.e.propose_trace([{"point": self.p["id"], "premises": [
            {"premise": "RQ2's conclusion rests on point-adjusted F1", "verdict": "holds", "why": "claim page",
             "pages": ["claims/rq2-ranking-stable.md", "decisions/point-adjusted-f1.md"], "where": [{"path": "main.tex", "line": 59, "quote": "reports point-adjusted F1 per dataset"}]},
            {"premise": "The threshold is not justified", "verdict": "addressed", "pages": ["experiments/rq1-threshold-sensitivity.md"],
             "where": [{"path": "main.tex", "line": 45, "quote": "Scores move by less than 0.05"}]},
            {"premise": "No baseline is strong", "verdict": "conflicts", "pages": ["claims/nope.md"], "where": [{"path": "main.tex", "quote": "words that are nowhere"}]},
            {"premise": "bad", "verdict": "maybe"}]}])["notes"]
        self.assertTrue(any("no applied wiki page claims/nope.md" in x for x in n), n)
        self.assertTrue(any("dropped premise 4" in x for x in n), n)
        pr = self.point()["trace"]["wiki"]["premise"]["items"]
        self.assertEqual([x["verdict"] for x in pr], ["holds", "addressed", "unknown"])
        self.assertEqual(pr[2]["was"], "conflicts")
        # the decision page's source changes: its page is out of date, and the verdict that used it is not used any more
        code = self.root / "code"
        commit(code, "tidy settings", "2026-12-15T12:00:00", {"configs/eval.yaml": (code / "configs/eval.yaml").read_text() + "# tidy\n"})
        self.e.scan()
        pr = self.point()["trace"]["wiki"]["premise"]["items"]
        self.assertEqual(pr[0]["verdict"], "stale")
        self.assertEqual(pr[0]["was"], "holds")
        self.assertEqual(pr[1]["verdict"], "addressed")

    def test_fix_list_says_what_the_wiki_says(self):
        """S83: fixes.md names the wiki pages of a comment and what they rest on, an uploaded note included; a stale page's text is left out."""
        self.e.wiki_notes_act("add", "Meeting.md", "# Meeting\n\nPoint-adjusted F1 stays the main metric for RQ2.\n")
        self.e.propose_wiki([{"type": "note", "name": "metric-meeting", "title": "Point-adjusted F1 meeting", "sources": [],
                              "summary": "RQ2 keeps point-adjusted F1 as the main metric and its ranking per dataset.",
                              "body": "The team said \"Point-adjusted F1 stays the main metric\" [src:loc:notes/meeting.md]."}], "agent")
        self.e.propose_trace([{"point": self.p["id"], "premises": [
            {"premise": "RQ2 rests on point-adjusted F1", "verdict": "holds", "pages": ["claims/rq2-ranking-stable.md"],
             "where": [{"path": "main.tex", "line": 59, "quote": "reports point-adjusted F1 per dataset"}]},
            {"premise": "Unchecked premise", "verdict": "conflicts", "pages": ["claims/nope.md"], "where": []}]}])
        md = self.e.fix_list()["markdown"]
        self.assertIn("**What your research wiki says**", md)
        self.assertIn("RQ2 keeps point-adjusted F1 as the main metric", md)
        self.assertIn("  - Rests on: your note `meeting.md`", md)
        self.assertIn("checked by Claude: “RQ2 rests on point-adjusted F1”", md)
        self.assertNotIn("Unchecked premise", md)
        self.e.wiki_notes_act("add", "Meeting.md", "# Meeting\n\nWe now report plain F1.\n")
        md = self.e.fix_list()["markdown"]
        self.assertIn("`notes/metric-meeting.md`): out of date", md)
        self.assertNotIn("RQ2 keeps point-adjusted F1 as the main metric", md)

    def test_decision_comes_from_the_wiki(self):
        d = self.e.set_feedback_plan(self.p["id"], STEPS)
        cl = d["reviews"][0]["points"][0]["trace"]["check"]["clashes"]
        kinds = [x["kind"] for x in cl]
        self.assertIn("wiki_decision", kinds)
        self.assertNotIn("decision", kinds)          # the commit-message guess gives way to the wiki's decision page
        self.assertIn("Main metric is point-adjusted F1", next(x["text"] for x in cl if x["kind"] == "wiki_decision"))


class FeedbackDigest(unittest.TestCase):
    """S62: the check, digested: needs-you lines with a why, one card per step, weak word matches folded; nothing dropped."""
    PLAN = [
        {"lane": "code", "text": "Add plain F1 next to point-adjusted F1 in the shared scorer", "places": ["l:code:metrics.py:27", "l:code:eval_common.py:1"]},
        {"lane": "experiments", "text": "Re-run RQ2 with both metrics", "places": ["n:run:code/rq2_main", "n:file:code/results/rq2.csv"]},
        {"lane": "writing", "text": "Point to the RQ1 threshold sweep from the setup section", "places": ["l:paper:main.tex:27"]}]

    def setUp(self):
        from lemmata.samples.make_feedback_demo import write_wiki
        self.tmp = tempfile.TemporaryDirectory()
        self.root = build(Path(self.tmp.name) / "demo")
        self.e = Engine(self.root)
        self.e.scan()
        write_wiki(self.e)
        self.p = self.e.add_review(PROFESSOR, "Prof. Kim", "professor")["reviews"][0]["points"][0]
        self.e.set_feedback_plan(self.p["id"], self.PLAN)

    def tearDown(self):
        self.tmp.cleanup()

    def check(self):
        return self.e.reviews()["reviews"][0]["points"][0]["trace"]["check"]

    def test_needs_cards_weak(self):
        C = self.check()
        G = C["digest"]
        kinds = [n["kind"] for n in G["needs"]]
        self.assertEqual(kinds[:2], ["decision", "shared"])
        self.assertIn("Table 2 (RQ1)", G["needs"][1]["why"])
        num = next(n for n in G["needs"] if n["kind"] == "number" and "Table 3" in n["why"])
        self.assertIn("main.tex:10", num["why"])
        self.assertEqual(num["fixes"][0]["label"], "Add to to-do 2")       # the step that re-runs Table 3
        self.assertEqual([c["n"] for c in G["cards"]], [1, 2, 3])
        self.assertIn("RQ2", G["cards"][1]["recheck"])
        weak = {x["id"] for x in G["weak"]}
        self.assertIn("l:paper:main.tex:21", weak)
        self.assertNotIn("l:paper:main.tex:10", weak)                    # quotes a number: never folded
        # nothing dropped: every missed place is folded, in a needs line, or downstream of a step
        shown = weak | {i for n in G["needs"] for f in n["fixes"] for i in f.get("places") or []} | {r["id"] for c in G["cards"] for r in c["rows"]}
        for x in C["missed"]:
            self.assertIn(x["id"], shown, x["name"])

    def test_fixes(self):
        G = self.check()["digest"]
        dec = G["needs"][0]
        self.e.leave_feedback_place(self.p["id"], dec["key"], "added a step")
        G2 = self.check()["digest"]
        self.assertNotIn(dec["key"], [n["key"] for n in G2["needs"]])
        self.assertEqual(G2["resolved"], 1)
        num = next(n for n in G2["needs"] if n["kind"] == "number" and "Table 3" in n["why"])
        add = num["fixes"][0]
        plan = [dict(s) for s in self.PLAN]
        plan[1] = dict(plan[1], places=plan[1]["places"] + add["places"])
        self.e.set_feedback_plan(self.p["id"], plan)
        G3 = self.check()["digest"]
        self.assertFalse(any(n["kind"] == "number" and "Table 3" in n["why"] for n in G3["needs"]))


class FeedbackIssues(unittest.TestCase):
    """S63: a review becomes issues (a weakness and the questions that ask the same), answered in the researcher's words with
    cited evidence, and the 'we will' sentences become to-dos."""

    def setUp(self):
        from lemmata.samples.make_feedback_demo import REVIEW, write_wiki
        self.tmp = tempfile.TemporaryDirectory()
        self.root = build(Path(self.tmp.name) / "demo")
        self.e = Engine(self.root)
        self.e.scan()
        write_wiki(self.e)
        self.r = self.e.add_review(REVIEW, "Reviewer 1", "reviewer")["reviews"][0]

    def tearDown(self):
        self.tmp.cleanup()

    def pts(self):
        return {p["label"]: p for p in self.e.reviews()["reviews"][0]["points"]}

    def test_split_one_concern_per_line(self):
        labels = [p["label"] for p in self.r["points"]]
        self.assertEqual(labels, ["S1", "S2", "W1", "W2", "Q1", "Q2"])
        self.assertEqual(self.r["meta"]["confidence"].split(":")[0], "3")

    def test_group_answer_todos(self):
        from lemmata.samples.make_feedback_demo import ISSUES
        notes = self.e.propose_trace([], issues=[{"review": self.r["id"], "groups": ISSUES}])["notes"]
        self.assertIn("issues kept", notes[0])
        P = self.pts()
        self.assertEqual(sorted(k for k in P if not k.startswith("S")), ["W1 · Q1", "W2 · Q2"])
        p = P["W1 · Q1"]
        self.assertEqual(p["ikind"], "experiment")
        self.assertEqual([x["label"] for x in p["parts"]], ["W1", "Q1"])
        ev = {x["name"]: x for x in p["trace"]["evidence"]}
        self.assertIn("Table 3", ev)
        self.assertIn("Main metric is point-adjusted F1", ev)          # the wiki decision page
        # move Q1 to its own issue and back
        self.e.group_review(self.r["id"], [{"parts": ["Q1"]}])
        self.assertIn("Q1", self.pts())
        self.e.group_review(self.r["id"], [{"parts": ["W1", "Q1"]}])
        p = self.pts()["W1 · Q1"]
        self.assertEqual(p["title"], ISSUES[0]["title"])                # the name survives a move
        with self.assertRaises(Exception):
            self.e.group_review(self.r["id"], [{"parts": ["W1"]}, {"parts": ["W1", "Q2"]}])
        txt = ("Point-adjusted F1 was deliberate [@Main metric is point-adjusted F1]. We will add plain F1 to the shared scorer [@eval_common.py]. "
               "We will re-run RQ2 with both metrics and report both in Table 3 [@Table 3]. See [@nothing here].")
        p = next(x for x in self.e.set_feedback_answer(p["id"], txt)["reviews"][0]["points"] if x["id"] == p["id"])
        self.assertEqual([c["name"] for c in p["answer"]["cites"]], ["Main metric is point-adjusted F1", "eval_common.py", "Table 3"])
        self.assertEqual(p["answer"]["unknown"], ["nothing here"])
        p = next(x for x in self.e.feedback_todos(p["id"])["reviews"][0]["points"] if x["id"] == p["id"])
        steps = p["plan"]["steps"]
        self.assertEqual([s["lane"] for s in steps], ["code", "experiments"])
        self.assertEqual(steps[0]["text"], "Add plain F1 to the shared scorer.")
        self.assertEqual(steps[1]["places"], ["n:tex:tab:rq2"])
        self.assertTrue(p["trace"]["check"]["digest"]["needs"])        # Lemmata checks the to-dos
        p = next(x for x in self.e.set_feedback_answer(p["id"], txt, reply=True)["reviews"][0]["points"] if x["id"] == p["id"])
        self.assertTrue(p["reply_ok"])
        self.assertIn("(Table 3)", p["reply"])


class FeedbackResplit(unittest.TestCase):
    """S63: a review split by the old rules (three weaknesses in one point, the confidence line as a question) is split again."""

    def test_old_split_is_redone(self):
        from lemmata.engine import reviews as rv
        tmp = tempfile.TemporaryDirectory()
        root = build(Path(tmp.name) / "demo")
        e = Engine(root)
        e.scan()
        from lemmata.samples.make_feedback_demo import REVIEW
        e.add_review(REVIEW, "Reviewer 1", "reviewer")
        st = rv.load(e.hub)
        r = st["reviews"][0]
        del r["split"]                       # as stored by the old rules
        st["points"] = [
            dict(st["points"][2], id="p90", text="Weak one. Weak two.", label="W1", parts=None),
            dict(st["points"][2], id="p91", part="question", text="Confidence: 3: fairly confident", label="Q1", parts=None)]
        e.hub.write_json(rv.STORE, st)
        labels = [p["label"] for p in e.reviews()["reviews"][0]["points"]]
        self.assertEqual(labels, ["S1", "S2", "W1", "W2", "Q1", "Q2"])
        tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
