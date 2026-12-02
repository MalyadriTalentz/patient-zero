import unittest

from patientzero.trace import verdict

CH = [{"kind": "measure", "source_words": "visits", "repeater_words": "visitors"}]


class Verdicts(unittest.TestCase):
    def test_original(self):
        v = verdict([{"changes": []}, {"changes": []}], {"reason": "original", "step": 2})
        self.assertEqual((v["key"], v["bucket"]), ("original", "match"))

    def test_original_with_change_is_changed(self):
        v = verdict([{"changes": []}, {"changes": CH}], {"reason": "original", "step": 2})
        self.assertEqual((v["key"], v["bucket"]), ("changed", "changed"))

    def test_no_source_on_first_page_is_nowhere(self):
        self.assertEqual(verdict([{"changes": []}], {"reason": "no_source", "step": 1})["bucket"], "nowhere")
        self.assertEqual(verdict([{}, {}], {"reason": "no_source", "step": 2})["bucket"], "unseen")

    def test_stop_with_change_keeps_stop_and_notes_change(self):
        v = verdict([{"changes": CH}], {"reason": "named_no_link", "step": 1, "named": "Google"})
        self.assertEqual(v["key"], "named_no_link")
        self.assertIn("Names Google", v["label"])
        self.assertIn("changed on the way", v["label"])

    def test_never_says_false(self):
        for r in ("no_source", "not_on_page", "blocked", "budget", "loop", "no_citation", "error"):
            self.assertNotIn("false", verdict([{}], {"reason": r, "step": 1})["label"].lower())


if __name__ == "__main__":
    unittest.main()
