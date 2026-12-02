import unittest

from patientzero.textcheck import context, figure_in_text, figure_values, first_figure, footnotes_for, quote_on_page

PAGE = ("Dive Brief: New research by Google [L12] has found that 53% of mobile website visitors will leave "
        "if a webpage doesn’t load within three seconds. The average load time is 19 seconds on 3G.")


class QuoteOnPage(unittest.TestCase):
    def test_exact_with_curly_quote_and_marker(self):
        ok, how = quote_on_page("New research by Google [L12] has found that 53% of mobile website visitors will leave "
                                "if a webpage doesn't load within three seconds.", PAGE)
        self.assertTrue(ok, how)

    def test_invented_quote_rejected(self):
        ok, _ = quote_on_page("53% of mobile users abandon sites that take over 3 seconds to load.", PAGE)
        self.assertFalse(ok)

    def test_segments_in_order(self):
        ok, how = quote_on_page("research by Google has found ... will leave if a webpage", PAGE)
        self.assertTrue(ok)
        self.assertEqual(how, "segments")
        ok, _ = quote_on_page("will leave if a webpage ... research by Google has found", PAGE)
        self.assertFalse(ok)

    def test_too_short(self):
        self.assertFalse(quote_on_page("53%", PAGE)[0])

    def test_context(self):
        self.assertIn("53% of mobile", context("53% of mobile website visitors", PAGE))


class Figures(unittest.TestCase):
    def test_values(self):
        self.assertEqual(figure_values("$4.99 million"), [4.99])
        self.assertEqual(figure_values("5 to 25 times"), [5, 25])
        self.assertEqual(figure_values("one in five"), [20.0])
        self.assertEqual(figure_values("70.22% (2025)"), [70.22])
        self.assertEqual(figure_values("five times"), [5.0])

    def test_match(self):
        self.assertEqual(figure_in_text("53%", PAGE)[0], "exact")
        self.assertEqual(figure_in_text("$4.99 million", "a record USD 4.99 million")[0], "exact")
        self.assertEqual(figure_in_text("$4.44 million", "a record USD 4.99 million")[0], "absent")
        self.assertEqual(figure_in_text("70%", "70.22% of carts")[0], "approx")
        self.assertEqual(figure_in_text("5 times", "costs five times as much")[0], "approx")
        self.assertEqual(figure_in_text("5 to 25 times", "anywhere from five to 25 times more")[0], "approx")
        self.assertEqual(figure_in_text("25%", "one in four adults")[0], "approx")
        self.assertEqual(figure_in_text("53%", "founded in 1953")[0], "absent")
        self.assertEqual(figure_in_text("1,285", "we followed 1285 statistics")[0], "exact")

    def test_first_figure(self):
        self.assertEqual(first_figure("53% of mobile users leave slow sites"), "53%")
        self.assertEqual(first_figure("A breach costs $4.99 million on average"), "$4.99 million")
        self.assertEqual(first_figure("It costs 5 to 25 times more to acquire"), "5 to 25 times")
        self.assertEqual(first_figure("One in five young people"), "One in five")


class Footnotes(unittest.TestCase):
    def test_footnote_on_next_line(self):
        page = "Blockers:\n53% of visits are likely to be abandoned\n6\nOther text\n6 tips for speed are below\n" \
               "Footnotes\n6 Google Data, Aggregated, anonymized, n=3.7K, Global, March 2016\n7 Akamai survey"
        self.assertEqual(footnotes_for("53%", page), {"6": "Google Data, Aggregated, anonymized, n=3.7K, Global, March 2016"})

    def test_bracket_ref_and_none(self):
        self.assertEqual(footnotes_for("62%", "62% said yes [2].\nx\n[2] Acme survey of 1,000 adults, 2024"),
                         {"2": "Acme survey of 1,000 adults, 2024"})
        self.assertEqual(footnotes_for("62%", "A survey found 62% said yes.\nOther"), {})


if __name__ == "__main__":
    unittest.main()
