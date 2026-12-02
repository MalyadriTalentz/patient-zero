import unittest

from patientzero import fetch

HTML = b"""<html><head><title>T</title><meta property="article:published_time" content="2016-09-12T10:00:00Z"></head>
<body><nav><a href="/home">Home</a></nav><script>var x = "53%";</script>
<p>New <a href="https://example.com/study">research by Google</a> has found that 53% of visitors leave.</p>
<p>See <a href="/footnote#x">footnote</a> and again <a href="https://example.com/study">the study</a>.</p>
<a href="https://twitter.com/intent/tweet?u=1">Share</a> <a href="mailto:a@b.c">Mail</a> <a href="#top">Top</a>
<p>""" + b"Filler sentence. " * 30 + b"</p></body></html>"


class Parse(unittest.TestCase):
    def setUp(self):
        self.p = fetch.build_page("https://news.test/a", "https://news.test/a", 200, "text/html", HTML, "test", 0)

    def test_links_numbered_deduped_and_share_dropped(self):
        urls = [l["url"] for l in self.p.links]
        self.assertEqual(urls, ["https://example.com/study", "https://news.test/footnote"])
        self.assertIn("research by Google [L1] has found", self.p.marked)
        self.assertIn("the study [L1]", self.p.marked)

    def test_clean_text_has_no_markers_scripts_or_nav(self):
        self.assertNotIn("[L1]", self.p.text)
        self.assertNotIn("var x", self.p.text)
        self.assertNotIn("Home", self.p.text)
        self.assertIn("research by Google has found that 53% of visitors leave", self.p.text)

    def test_meta(self):
        self.assertTrue(self.p.ok)
        self.assertEqual(self.p.published, "2016-09-12")
        self.assertFalse(self.p.redirected)

    def test_redirect_detection(self):
        self.assertTrue(fetch._redirected("https://www.doubleclickbygoogle.com/articles/mobile-speed-matters/",
                                          "https://marketingplatform.google.com/about/resources/"))
        self.assertFalse(fetch._redirected("http://www.x.com/a/", "https://x.com/a"))

    def test_error_status(self):
        p = fetch.build_page("https://x.test", "https://x.test", 403, "", b"", "live", 0)
        self.assertFalse(p.ok)
        self.assertEqual(p.error, "HTTP 403")

    def test_pubmed_record_ignores_ids_in_the_reference_list(self):
        from unittest import mock
        from patientzero import scholar
        xml = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>111</PMID><Article><Journal><Title>J</Title>
        <JournalIssue><PubDate><Year>2020</Year></PubDate></JournalIssue></Journal><ArticleTitle>Real title</ArticleTitle>
        <Abstract><AbstractText>Text.</AbstractText></Abstract><PublicationTypeList><PublicationType>Randomized Controlled Trial
        </PublicationType></PublicationTypeList></Article></MedlineCitation><PubmedData><ArticleIdList>
        <ArticleId IdType="doi">10.1/own</ArticleId><ArticleId IdType="pmc">PMC1</ArticleId></ArticleIdList><ReferenceList><Reference>
        <ArticleIdList><ArticleId IdType="doi">10.9/cited</ArticleId><ArticleId IdType="pmc">PMC999</ArticleId></ArticleIdList>
        </Reference></ReferenceList></PubmedData></PubmedArticle></PubmedArticleSet>"""
        with mock.patch.object(scholar, "_ncbi", lambda *a, **k: mock.Mock(content=xml)):
            r = scholar.pubmed_fetch(["111"])[0]
        self.assertEqual((r["doi"], r["pmcid"], r["year"], r["indexed_design"]),
                         ("https://doi.org/10.1/own", "PMC1", 2020, "randomised experiment"))


if __name__ == "__main__":
    unittest.main()
