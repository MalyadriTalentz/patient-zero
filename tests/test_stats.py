import unittest

from patientzero.stats import binom_two_sided, paired_t, pearson, pool, random_effects, welch_t

# Student's "sleep" data (Cushny & Peebles 1905, used by Student 1908; R's datasets::sleep). Extra hours of sleep.
DRUG1 = [0.7, -1.6, -0.2, -1.2, -0.1, 3.4, 3.7, 0.8, 0.0, 2.0]
DRUG2 = [1.9, 0.8, 1.1, 0.1, -0.1, 4.4, 5.5, 1.6, 4.6, 3.4]


class Stats(unittest.TestCase):
    def test_welch_matches_r(self):          # R: t.test(extra ~ group, sleep): t = -1.8608, df = 17.776, p = 0.07939
        r = welch_t(DRUG1, DRUG2)
        self.assertAlmostEqual(r["t"], -1.8608, places=3)
        self.assertAlmostEqual(r["df"], 17.776, places=2)
        self.assertAlmostEqual(r["p"], 0.07939, places=4)

    def test_paired_matches_r(self):         # R: paired: t = -4.0621, df = 9, p = 0.002833
        r = paired_t(DRUG1, DRUG2)
        self.assertAlmostEqual(r["t"], -4.0621, places=3)
        self.assertAlmostEqual(r["p"], 0.002833, places=5)

    def test_pearson_and_binom(self):
        r = pearson([1, 2, 3, 4, 5], [2, 4, 5, 4, 5])  # R: cor.test: r = 0.7746, p = 0.1240
        self.assertAlmostEqual(r["r"], 0.7746, places=3)
        self.assertAlmostEqual(r["p"], 0.1240, places=3)
        self.assertAlmostEqual(binom_two_sided(9, 10), 0.02148, places=4)  # R: binom.test(9, 10)
        self.assertAlmostEqual(binom_two_sided(5, 10), 1.0, places=6)

    def test_random_effects_by_hand(self):
        # effects 0.2 and 0.4, both SE 0.1: w = 100 each, fixed mean 0.3, Q = 2, C = 100, tau^2 = (2-1)/100 = 0.01,
        # new weights 1/(0.01+0.01) = 50 each -> pooled 0.3, SE = sqrt(1/100) = 0.1, I^2 = (2-1)/2 = 50%
        r = random_effects([0.2, 0.4], [0.1, 0.1])
        self.assertAlmostEqual(r["q"], 2.0)
        self.assertAlmostEqual(r["tau2"], 0.01)
        self.assertAlmostEqual(r["estimate"], 0.3)
        self.assertAlmostEqual(r["se"], 0.1)
        self.assertAlmostEqual(r["i2"], 50.0)
        same = random_effects([0.5, 0.5, 0.5], [0.1, 0.2, 0.3])       # identical studies: no heterogeneity
        self.assertAlmostEqual(same["estimate"], 0.5)
        self.assertEqual((same["tau2"], same["i2"]), (0.0, 0.0))

    def test_pool_ratios_on_log_scale_with_leave_one_out(self):
        rows = [{"id": "E1", "value": 2.0, "lo": 1.0, "hi": 4.0}, {"id": "E2", "value": 2.0, "lo": 1.0, "hi": 4.0},
                {"id": "E3", "value": 2.0, "lo": 1.0, "hi": 4.0}]
        r = pool("odds ratio", rows)
        self.assertAlmostEqual(r["estimate"], 2.0)
        self.assertTrue(r["excludes_null"])            # three studies together: CI no longer reaches 1
        self.assertEqual(len(r["leave_one_out"]), 3)
        self.assertTrue(r["robust"])


if __name__ == "__main__":
    unittest.main()
