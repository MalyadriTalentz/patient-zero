import unittest

from patientzero.stats import binom_two_sided, paired_t, pearson, welch_t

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


if __name__ == "__main__":
    unittest.main()
