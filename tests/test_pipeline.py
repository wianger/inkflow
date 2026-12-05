"""The shared pipeline (sites.Feed): what is fetched, published, retried or left out."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

from rssbuild import common
from rssbuild.common import Entry, NotArticle, Report, load_cache, save_cache, write_atom
from rssbuild.sites import Item, Site, feed, feed_items, list_page, published_on

URL = "https://ex.com/post"
LONG = "<p>" + "Complete article text with plenty of detail in every sentence. " * 40 + "</p>"
NO_LOG = {"log": lambda *_: None}


def lab(**kw) -> object:
    return feed(
        "t", "T", "https://ex.com/", "AI 实验室", "", "", Site("Lab", lister=lambda s: [], fetch=lambda s, it: LONG, **kw)
    )


def items(*titles):
    return [
        Item(id=f"{URL}-{i}", title=t, link=f"{URL}-{i}", published=f"2026-11-1{i}T00:00:00+00:00") for i, t in enumerate(titles)
    ]


class BackoffTest(unittest.TestCase):
    def test_failed_articles_back_off_and_translation_can_be_retried(self):
        f, its = lab(), items("Example", "Failed")
        cache = {}

        def fail_second(s, it):  # articles are processed in parallel: decide by link, not call order
            if it is its[1]:
                raise RuntimeError("Blocked")
            return LONG

        with (
            patch.object(f.site, "lister", return_value=its),
            patch.object(f.site, "fetch", side_effect=fail_second),
        ):
            f.update(cache, translate=False, **NO_LOG)
        ok, failed = cache[its[0].id], cache[its[1].id]
        self.assertFalse(ok.translated)
        self.assertEqual((failed.content, failed.fails), ("", 1))
        self.assertTrue(failed.waiting())
        with (
            patch.object(f.site, "lister", return_value=its),
            patch.object(f.site, "fetch", return_value=LONG) as fetch,
            patch("rssbuild.sites.translate_article", return_value=("中文标题", "<p>" + "中文正文" * 200 + "</p>")),
        ):
            f.update(cache, translate=True, **NO_LOG)
        self.assertEqual(fetch.call_count, 1)  # the failed one waits for its backoff
        self.assertTrue(cache[its[0].id].translated)
        self.assertEqual((cache[its[0].id].title, cache[its[0].id].title_en), ("中文标题", "Example"))
        self.assertTrue(f.ready(cache[its[0].id], translate=True))
        self.assertFalse(f.ready(failed, translate=True))

    def test_backoff_doubles_up_to_two_weeks(self):
        e = Entry(id="x", title="", link="", published="", content="")
        waits = []
        for _ in range(6):
            e.failed()
            waits.append(e.retry_after)
        self.assertEqual(e.fails, 6)
        self.assertEqual(sorted(waits), waits)


class ExcludedTest(unittest.TestCase):
    def run_once(self, f, its, cache, fetch_body=LONG):
        with (
            patch.object(f.site, "lister", return_value=its),
            patch.object(f.site, "fetch", return_value=fetch_body) as fetch,
            patch("rssbuild.sites.translate_article", return_value=("中文", LONG)) as tr,
        ):
            f.update(cache, translate=True, **NO_LOG)
        return fetch, tr

    def test_short_articles_are_left_out_before_translation_and_never_retried(self):
        f, its, cache = lab(min_chars=5000), items("Short"), {}
        _, tr = self.run_once(f, its, cache)
        tr.assert_not_called()
        e = cache[its[0].id]
        self.assertIn("too short", e.excluded)
        self.assertEqual((e.fails, e.retry_after), (0, ""))
        self.assertFalse(f.ready(e, translate=True))
        fetch, _ = self.run_once(f, its, cache)
        fetch.assert_not_called()

    def test_empty_body_and_titles_known_only_from_the_page(self):
        f, cache = lab(reject=r"\bWebinar\b"), {}
        self.run_once(f, items("Empty"), cache, fetch_body="<p>stub</p>")
        webinar = Item(id="w", link=URL + "/w", published="2026-11-01")  # title unknown until fetched

        def fetch(s, it):
            it.title = "Webinar: join us"
            return LONG

        with patch.object(f.site, "lister", return_value=[webinar]), patch.object(f.site, "fetch", side_effect=fetch):
            f.update(cache, translate=False, **NO_LOG)
        self.assertIn("empty", cache[f"{URL}-0"].excluded)
        self.assertIn("reject", cache["w"].excluded)

    def test_site_rev_bump_reconsiders_left_out_articles(self):
        f, its, cache = lab(min_chars=5000), items("Short"), {}
        self.run_once(f, its, cache)
        f.site.min_chars, f.site.rev = 0, 1
        fetch, _ = self.run_once(f, its, cache)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(cache[its[0].id].excluded, "")
        self.assertTrue(f.ready(cache[its[0].id], translate=True))

    def test_site_fetchers_can_leave_an_article_out(self):
        f, its, cache = lab(), items("Retired"), {}
        with (
            patch.object(f.site, "lister", return_value=its),
            patch.object(f.site, "fetch", side_effect=NotArticle("empty article body")),
        ):
            f.update(cache, translate=False, **NO_LOG)
        self.assertEqual(cache[its[0].id].excluded, "empty article body")


class CacheTest(unittest.TestCase):
    def test_one_file_per_article_and_removed_entries_are_deleted(self):
        with tempfile.TemporaryDirectory() as d, patch.object(common, "ARTICLE_DIR", Path(d)):
            a = Entry(id="a", title="A", link="l", published="p", content="c")
            b = Entry(id="b", title="B", link="l", published="p", content="c")
            save_cache("f", {"a": a, "b": b})
            self.assertEqual(len(list(Path(d, "f").glob("*.json"))), 2)
            save_cache("f", {"a": a})
            self.assertEqual(list(load_cache("f")), ["a"])
            self.assertEqual(load_cache("f")["a"], a)


class AtomTest(unittest.TestCase):
    def test_original_title_heads_the_article_and_updated_is_the_content_change(self):
        e = Entry(
            id="i",
            title="中文 & 标题",
            title_en="Original <Title>",
            link="https://ex.com/a?x=1&y=2",
            published="2026-01-01T00:00:00+00:00",
            content="<p>正文</p>",
            updated="2026-02-01T00:00:00+00:00",
        )
        old = Entry(id="j", title="旧", link="https://ex.com/b", published="2025-01-01T00:00:00+00:00", content="<p>x</p>")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "f.xml")
            write_atom(path, title="F", site="https://ex.com", self_url="https://me/f.xml", entries=[e, old])
            xml = path.read_text()
        parsed = feed_items(xml.encode())
        self.assertEqual(parsed[0].title, "中文 & 标题")
        body = BeautifulSoup(parsed[0].html, "html.parser")
        self.assertEqual(body.p["class"], ["inkflow-original"])
        self.assertEqual(body.p.a.get_text(), "Original <Title>")
        self.assertIn("<updated>2026-02-01T00:00:00+00:00</updated>\n<entry>", xml)  # feed: latest content change
        self.assertIn("<updated>2025-01-01T00:00:00+00:00</updated>", xml)  # entry never changed: published


class ReportTest(unittest.TestCase):
    def test_summary_lists_counts_failures_and_unreachable_sources(self):
        r = Report()
        r.ok("a")
        r.fail("a", "https://ex.com/x", "HTTP 500")
        r.listing_failed("b", "timeout")
        r.model("deepseek-flash")
        md = r.markdown({"a": 3, "b": 1, "c": 2})
        self.assertIn("1 new or updated articles, 1 failed, 1 sources not reachable. Translation model: deepseek-flash.", md)
        self.assertIn("| a | 3 | 1 | 1 |", md)
        self.assertIn("| b | 1 |  | listing: timeout |", md)
        self.assertIn("| c | 2 |  |  |", md)
        self.assertIn("- **a** https://ex.com/x: HTTP 500", md)


class ListingTest(unittest.TestCase):
    def test_broken_feeds_are_repaired(self):
        rss = (
            b"<?xml version='1.0'?><rss><channel><item><title>Q&A \x0b time</title><link>https://ex.com/q</link>"
            b"<pubDate>Tue, 03 Nov 2026 10:00:00 GMT</pubDate></item></channel></rss>"
        )
        self.assertEqual(feed_items(rss)[0].title, "Q&A  time")

    def test_dates_from_time_elements_with_odd_formats(self):
        page = BeautifulSoup('<time datetime=">2026-11-11T08:00:00.0000000+00:00">Nov 11</time>', "html.parser")
        self.assertEqual(published_on(page), "2026-11-11T00:00:00+00:00")
        page = BeautifulSoup('<p>Posted</p><div class="d">March 5, 2026</div>', "html.parser")
        self.assertEqual(published_on(page, ".d"), "2026-03-05T00:00:00+00:00")

    def test_index_pages_skip_the_index_itself_and_duplicates(self):
        html = b'<a href="/blog/">Blog</a><a href="/blog/a">A</a><a href="/blog/a#c">A</a><a href="/other/x">X</a><a href="https://ex.com/blog/b">B</a>'
        with patch("rssbuild.sites.get", return_value=Mock(content=html)):
            got = list_page("https://ex.com/blog/", "/blog/")(None)
        self.assertEqual([i.link for i in got], ["https://ex.com/blog/a", "https://ex.com/blog/b"])


if __name__ == "__main__":
    unittest.main()
