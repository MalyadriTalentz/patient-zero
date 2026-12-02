import pathlib
import time
import unittest
from unittest import mock

from patientzero import research

CSV = (pathlib.Path(__file__).resolve().parent.parent / "eval" / "data" / "sleep.csv").read_text()
FRAME = {"hypothesis": "Hyoscine gives more extra sleep than hyoscyamine", "question_type": "comparative",
         "needs_academic": True, "has_numeric_claims": False}


def new_run(q="q", data=True):
    r = research.Run(q, data)
    r.t0 = time.time()
    return r


class Research(unittest.TestCase):
    def test_validator_rejects_wrong_test_then_paired_runs(self):
        answers = iter([
            {"test": "welch", "value_col": "extra_sleep_hours", "group_col": "drug", "id_col": "patient",
             "x_col": None, "y_col": None, "reason": "two groups"},
            {"test": "paired", "value_col": "extra_sleep_hours", "group_col": "drug", "id_col": "patient",
             "x_col": None, "y_col": None, "reason": "same patients took both drugs"}])
        with mock.patch.object(research.llm, "_forced", lambda *a, **k: next(answers)):
            run = new_run()
            research.data_test(run, FRAME, CSV)
        cfg_checks = [v for v in run.d["validator"] if v["check"].startswith("Test configuration")]
        self.assertFalse(cfg_checks[0]["ok"])                      # round 1: Welch on paired data is rejected
        self.assertIn("paired design", cfg_checks[0]["detail"])
        self.assertTrue(cfg_checks[1]["ok"])                       # round 2: fixed
        res = run.d["data_test"]["result"]
        self.assertEqual(res["test"], "Paired t-test")
        self.assertAlmostEqual(res["p"], 0.002833, places=5)       # matches R's t.test(..., paired = TRUE)

    def test_tools_switch_on_by_question(self):
        run = new_run(data=False)
        on = research.route(run, {"question_type": "prevalence", "needs_academic": False, "has_numeric_claims": True}, False)
        self.assertIn("trace", on)
        self.assertNotIn("scholar", on)
        self.assertNotIn("data", on)
        on = research.route(run, FRAME, True)
        self.assertTrue({"scholar", "doi", "data", "counter"} <= on)

    def test_split_is_deterministic_and_holds_out(self):
        def ev(i, stance):
            return {"source": f"S{i}", "eid": f"E{i}", "finding": "x", "included": True, "stance": stance, "study_type": "survey"}
        sets = []
        for _ in range(2):
            run = new_run("Does X cause Y?", False)
            run.d["sources"] = [{"id": f"S{i}", "site": "a.org"} for i in range(1, 9)]
            run.d["evidence"] = [ev(i, "supports" if i % 3 else "contradicts") for i in range(1, 9)]
            with mock.patch.object(research.llm, "_forced", lambda *a, **k: {"groups": []}):
                research.split_and_test(run, {})
            sets.append([e["set"] for e in run.d["evidence"]])
        self.assertEqual(sets[0], sets[1])
        self.assertIn("validation", sets[0])
        self.assertIn("discovery", sets[0])

    def test_same_study_counts_once_and_stays_together(self):
        run = new_run("Does WFH raise output?", False)
        run.d["sources"] = [{"id": f"S{i}", "site": f"site{i}.org"} for i in range(1, 7)]
        run.d["evidence"] = [{"source": f"S{i}", "eid": f"E{i}", "included": True, "study_type": "survey", "finding": "x",
                              "stance": "contradicts" if i <= 3 else "supports"} for i in range(1, 7)]
        fake = {"groups": [{"ids": ["E1", "E2", "E3", "E99"], "study": "Trip.com RCT"}]}   # E99 doesn't exist: ignored
        with mock.patch.object(research.llm, "_forced", lambda *a, **k: fake):
            research.split_and_test(run, {})
        a = run.d["analysis"]
        self.assertEqual((a["contradicts"], a["supports"], a["studies"]), (1, 3, 4))
        self.assertEqual(len({e["set"] for e in run.d["evidence"][:3]}), 1)

    def test_mixed_evidence_is_never_high_certainty(self):
        run = new_run("q", False)
        run.d["evidence"] = [{"source": "S1", "eid": "E1", "included": True, "study_type": "meta-analysis or systematic review",
                              "stance": "mixed"}] * 5
        run.d["synthesis"] = {"verdict": "mixed"}
        run.d["analysis"] = {"sign_test_p": 1.0, "validation_agrees": True}
        research.grade(run, {})
        self.assertLess(run.d["grade"]["level"], 4)
        self.assertIn("studies disagree (inconsistency)", run.d["grade"]["why"])

    def test_numbers_in_claims_must_be_in_cited_evidence(self):
        ev = "Home workers were 13% more productive (n = 249) in a 2013 trial."
        self.assertEqual(research.unsupported_numbers("Productivity rose 13% [E1] in 2 trials", ev), [])
        self.assertEqual(research.unsupported_numbers("Productivity rose 31% among 249 workers", ev), ["31"])

    def test_invented_quote_is_reasked_then_excluded(self):
        text = "We ran a randomised trial. " * 10 + "Remote staff completed 13% more calls than office staff."
        src = {"id": "S1", "kind": "paper", "title": "T", "abstract": text, "site": "doi.org"}
        ans = {"relevant": True, "stance": "supports", "finding": "More calls at home", "study_type": "randomised experiment",
               "quote": "Remote staff were far happier and richer.", "sample_size": 999, "year": 2015,
               "numeric_claim": "40% more", "limitations": ""}
        calls = []
        with mock.patch.object(research.llm, "_forced", lambda *a, **k: calls.append(1) or dict(ans)):
            e = research.read_one(new_run(), src, {"hypothesis": "h", "population": "p", "outcome": "o"})
        self.assertEqual(len(calls), 2)                 # asked again with the exact error
        self.assertFalse(e["included"])                 # still not on the source: never used
        self.assertIsNone(e["sample_size"])             # 999 isn't in the text
        self.assertIsNone(e["numeric_claim"])           # neither is 40%

    def test_synthesis_is_sent_back_until_claims_are_backed(self):
        run = new_run("q", False)
        run.d["sources"] = [{"id": "S1", "site": "a.org"}]
        run.d["evidence"] = [{"source": "S1", "eid": "E1", "included": True, "set": "discovery", "stance": "supports",
                              "study_type": "survey", "finding": "13% gain", "quote": "a 13% gain", "basis": "full page"}]
        run.d["analysis"] = {"supports": 1, "contradicts": 0, "sign_test_p": 1.0}
        f = {"research_question": "q", "hypothesis": "h", "null_hypothesis": "h0", "population": "p"}

        def syn(claims):
            return {"verdict": "supported", "answer": "a", "claims": claims, "limitations": ["one survey"], "would_change_mind": "x"}
        answers = iter([syn([{"text": "A 50% gain", "evidence": ["E1"]}]),      # invented number
                        syn([{"text": "A gain", "evidence": ["E7"]}]),          # invented citation
                        syn([{"text": "A 13% gain", "evidence": ["E1"]}])])
        from concurrent.futures import ThreadPoolExecutor
        with mock.patch.object(research.llm, "_forced", lambda *a, **k: next(answers)), ThreadPoolExecutor(1) as pool, \
                mock.patch.object(research, "peer_review", lambda c: ({"issues": []}, "test reviewer")):
            list(research.synthesize(run, f, pool, pool))
        checks = [(v["check"], v["ok"]) for v in run.d["validator"] if v["stage"] == "synthesis"]
        self.assertIn(("Numbers match cited evidence (round 1)", False), checks)
        self.assertIn(("Every claim cited (round 2)", False), checks)
        self.assertIn(("Numbers match cited evidence (round 3)", True), checks)
        self.assertEqual(run.d["synthesis"]["unresolved"], [])

    def test_opposite_blind_reading_counts_for_neither_side(self):
        run = new_run("q", False)
        run.d["evidence"] = [{"eid": "E1", "included": True, "stance": "supports", "quote": "x"},
                             {"eid": "E2", "included": True, "stance": "contradicts", "quote": "y"}]
        second = {"items": [{"id": "E1", "stance": "contradicts"}, {"id": "E2", "stance": "contradicts"}]}
        with mock.patch.object(research.llm, "_forced", lambda *a, **k: second):
            research.blind_stance(run, {"hypothesis": "h"})
        self.assertEqual([e["stance"] for e in run.d["evidence"]], ["mixed", "contradicts"])

    def test_risk_of_bias_scoring(self):
        rct = {"study_type": "randomised experiment", "rob_randomised": "yes", "rob_control_group": "yes", "rob_blinded": "yes",
               "rob_attrition_reported": "yes", "rob_preregistered": "yes", "rob_objective_outcome": "yes",
               "rob_conflict_of_interest": "no"}
        self.assertEqual(research.risk_of_bias(rct)["level"], "low")
        weak = dict(rct, rob_blinded="no", rob_preregistered="no", rob_objective_outcome="no")
        self.assertEqual(research.risk_of_bias(weak)["level"], "high")
        self.assertEqual(research.risk_of_bias(dict(rct, study_type="survey"))["level"], "some concerns")
        self.assertEqual(research.risk_of_bias({"study_type": "expert opinion, news or blog"})["level"], "high")

    def test_pooling_refuses_mixed_measures(self):
        def ev(i, metric, v, lo, hi):
            return {"eid": f"E{i}", "source": f"S{i}", "included": True, "finding": "f", "stance": "supports",
                    "study_type": "meta-analysis or systematic review" if i == 4 else "randomised experiment",
                    "effect": {"metric": metric, "value": v, "lo": lo, "hi": hi, "outcome": "pain"}}
        run = new_run("q", False)
        run.d["evidence"] = [ev(1, "odds ratio", 2.0, 1.0, 4.0), ev(2, "correlation", 0.3, 0.1, 0.5), ev(3, "odds ratio", 2.0, 1.0, 4.0),
                             ev(4, "odds ratio", 9.0, 8.0, 10.0)]                         # E4 is a published meta-analysis
        groups = iter([{"groups": [{"ids": ["E1", "E2"], "outcome": "pain"}]},          # the model wrongly mixes OR and r
                       {"groups": [{"ids": ["E1", "E3", "E4", "E9"], "outcome": "pain"}]}])   # E9 doesn't exist; E4 must not be re-pooled
        with mock.patch.object(research.llm, "_forced", lambda *a, **k: next(groups)):
            research.pool_effects(run, {"hypothesis": "h"})
            self.assertIsNone(run.d["analysis"]["pooled"])
            research.pool_effects(run, {"hypothesis": "h"})
        self.assertEqual(run.d["analysis"]["pooled"]["ids"], ["E1", "E3"])
        self.assertAlmostEqual(run.d["analysis"]["pooled"]["estimate"], 2.0)
        self.assertEqual(len(run.d["analysis"]["effects"]), 4)                             # all four are still shown as reported

    def test_unstable_verdict_lowers_certainty(self):
        def r(i, verdict):
            return {"id": i, "synthesis": {"verdict": verdict}, "grade": {"level": 3, "label": "Moderate", "why": []},
                    "sources": [{"url": "https://a.org/1"}], "validator": [], "report": {}}
        main = r("a", "refuted")
        research.add_stability(main, [r("b", "mixed"), r("c", "refuted")])
        self.assertEqual((main["stability"]["same_verdict"], main["stability"]["finished"]), (2, 3))
        self.assertEqual(main["grade"]["label"], "Low")
        steady = r("a", "mixed")
        research.add_stability(steady, [r("b", "mixed"), r("c", "mixed")])
        self.assertTrue(steady["stability"]["stable"])
        self.assertEqual(steady["grade"]["label"], "Moderate")

    def test_verdict_label_must_match_the_counts_and_limits_must_be_stated(self):
        syn = {"verdict": "supported", "limitations": []}
        probs = research.conclusion_problems(syn, {"supports": 1, "contradicts": 3}, None)
        self.assertEqual(len(probs), 2)
        ok = {"verdict": "supported", "limitations": ["small samples"]}
        self.assertEqual(research.conclusion_problems(ok, {"supports": 3, "contradicts": 1}, None), [])
        self.assertEqual(research.conclusion_problems(ok, {"supports": 0, "contradicts": 0}, {"p": 0.003}), [])   # backed by the user's data


if __name__ == "__main__":
    unittest.main()
