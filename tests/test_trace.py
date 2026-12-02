"""The loop and stop rules, with fake pages and a fake reader (no network, no model)."""
import unittest
from unittest import mock

from patientzero import fetch, llm, trace


def page(url, body, links=()):
    raw = "<html><body><p>" + "Filler text about the topic. " * 12 + "</p><p>" + body + "</p>" + \
          "".join(f'<a href="{u}">source {i}</a> ' for i, u in enumerate(links)) + "</body></html>"
    return fetch.build_page(url, url, 200, "text/html", raw.encode(), "test", 0)


def fake_reader(spec):
    """spec: url -> dict(found, link, original, named)"""
    def read(claim, pg):
        s = spec[pg.url]
        q = "53% of visits are abandoned" if s.get("found", True) else ""
        return {"reading": {"quote": q, "closest_quote": "", "method_quote": "n=3.7K" if s.get("original") else ""},
                "checks": {"quote_on_page": bool(q)}, "unresolved": [], "retries": [], "found": s.get("found", True),
                "link": s.get("link"), "named_source": s.get("named"), "original": s.get("original", False), "secs": 0}
    return read


def run(pages, spec, start="https://a.test/1"):
    with mock.patch.object(trace, "open_page", lambda url, near="", use_cache=False: (pages[url], [])), \
         mock.patch.object(llm, "read_page", fake_reader(spec)), \
         mock.patch.object(llm, "compare", lambda *a: []), \
         mock.patch.object(llm, "find_named_source", lambda *a: []), \
         mock.patch.object(trace, "save", lambda t: None):
        evs = list(trace.check_citation("53% of visits are abandoned", start))
    return evs[-1]["trail"]


class Loop(unittest.TestCase):
    def test_follows_link_to_original(self):
        pages = {"https://a.test/1": page("https://a.test/1", "53% of visits are abandoned", ["https://b.test/2"]),
                 "https://b.test/2": page("https://b.test/2", "53% of visits are abandoned n=3.7K")}
        t = run(pages, {"https://a.test/1": {"link": 1}, "https://b.test/2": {"original": True}})
        self.assertEqual([s["n"] for s in t["steps"]], [1, 2])
        self.assertEqual(t["steps"][0]["link_url"], "https://b.test/2")
        self.assertEqual(t["verdict"]["key"], "original")

    def test_number_missing_on_second_page(self):
        pages = {"https://a.test/1": page("https://a.test/1", "53% of visits", ["https://b.test/2"]),
                 "https://b.test/2": page("https://b.test/2", "nothing here")}
        t = run(pages, {"https://a.test/1": {"link": 1}, "https://b.test/2": {"found": False}})
        self.assertEqual((t["verdict"]["key"], t["stop"]["step"]), ("not_on_page", 2))

    def test_loop(self):
        pages = {"https://a.test/1": page("https://a.test/1", "53%", ["https://b.test/2"]),
                 "https://b.test/2": page("https://b.test/2", "53%", ["https://a.test/1"])}
        t = run(pages, {"https://a.test/1": {"link": 1}, "https://b.test/2": {"link": 1}})
        self.assertEqual(t["verdict"]["key"], "loop")

    def test_named_without_link(self):
        pages = {"https://a.test/1": page("https://a.test/1", "53%, says Google")}
        t = run(pages, {"https://a.test/1": {"named": "Google"}})
        self.assertEqual(t["verdict"]["key"], "named_no_link")
        self.assertIn("Google", t["verdict"]["label"])

    def test_page_limit(self):
        urls = [f"https://p{i}.test/" for i in range(8)]
        pages = {u: page(u, "53%", [urls[i + 1]]) for i, u in enumerate(urls[:-1])}
        t = run(pages, {u: {"link": 1} for u in urls[:-1]}, start=urls[0])
        self.assertEqual(t["verdict"]["key"], "budget")
        self.assertEqual(len(t["steps"]), 5)

    def test_blocked(self):
        bad = fetch.Page(url="https://a.test/1", error="HTTP 403")
        with mock.patch.object(trace, "open_page", lambda url, near="", use_cache=False: (bad, [])), \
             mock.patch.object(trace, "save", lambda t: None):
            t = list(trace.check_citation("53% of visits", "https://a.test/1"))[-1]["trail"]
        self.assertEqual(t["verdict"]["key"], "blocked")


if __name__ == "__main__":
    unittest.main()
