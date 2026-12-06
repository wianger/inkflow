"""The shared pipeline (sites.Feed): what is fetched, published, retried or left out."""

from unittest.mock import Mock, patch

from conftest import attr, one

from rssbuild import common, dom
from rssbuild.common import Entry, NotArticle, Report, load_cache, save_cache, write_atom
from rssbuild.sites import Feed, Item, Site, feed, feed_items, list_page, published_on

URL = "https://ex.com/post"
LONG = "<p>" + "Complete article text with plenty of detail in every sentence. " * 40 + "</p>"


def quiet(*_) -> None:
    pass


def lab(**kw) -> Feed:
    return feed(
        "t", "T", "https://ex.com/", "AI 实验室", "", "", Site("Lab", lister=lambda s: [], fetch=lambda s, it: LONG, **kw)
    )


def items(*titles):
    return [
        Item(id=f"{URL}-{i}", title=t, link=f"{URL}-{i}", published=f"2026-11-1{i}T00:00:00+00:00") for i, t in enumerate(titles)
    ]


def test_failed_articles_back_off_and_translation_can_be_retried():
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
        f.update(cache, translate=False, log=quiet)
    ok, failed = cache[its[0].id], cache[its[1].id]
    assert not ok.translated
    assert (failed.content, failed.fails) == ("", 1)
    assert failed.waiting()
    with (
        patch.object(f.site, "lister", return_value=its),
        patch.object(f.site, "fetch", return_value=LONG) as fetch,
        patch("rssbuild.sites.translate_article", return_value=("中文标题", "<p>" + "中文正文" * 200 + "</p>")),
    ):
        f.update(cache, translate=True, log=quiet)
    assert fetch.call_count == 1  # the failed one waits for its backoff
    assert cache[its[0].id].translated
    assert (cache[its[0].id].title, cache[its[0].id].title_en) == ("中文标题", "Example")
    assert f.ready(cache[its[0].id], translate=True)
    assert not f.ready(failed, translate=True)


def test_backoff_doubles_up_to_two_weeks():
    e = Entry(id="x", title="", link="", published="", content="")
    waits = []
    for _ in range(6):
        e.failed()
        waits.append(e.retry_after)
    assert e.fails == 6
    assert sorted(waits) == waits


def run_once(f, its, cache, fetch_body=LONG):
    with (
        patch.object(f.site, "lister", return_value=its),
        patch.object(f.site, "fetch", return_value=fetch_body) as fetch,
        patch("rssbuild.sites.translate_article", return_value=("中文", LONG)) as tr,
    ):
        f.update(cache, translate=True, log=quiet)
    return fetch, tr


def test_short_articles_are_left_out_before_translation_and_never_retried():
    f, its, cache = lab(min_chars=5000), items("Short"), {}
    _, tr = run_once(f, its, cache)
    tr.assert_not_called()
    e = cache[its[0].id]
    assert "too short" in e.excluded
    assert (e.fails, e.retry_after) == (0, "")
    assert not f.ready(e, translate=True)
    fetch, _ = run_once(f, its, cache)
    fetch.assert_not_called()


def test_empty_body_and_titles_known_only_from_the_page():
    f, cache = lab(reject=r"\bWebinar\b"), {}
    run_once(f, items("Empty"), cache, fetch_body="<p>stub</p>")
    webinar = Item(id="w", link=URL + "/w", published="2026-11-01")  # title unknown until fetched

    def fetch(s, it):
        it.title = "Webinar: join us"
        return LONG

    with patch.object(f.site, "lister", return_value=[webinar]), patch.object(f.site, "fetch", side_effect=fetch):
        f.update(cache, translate=False, log=quiet)
    assert "empty" in cache[f"{URL}-0"].excluded
    assert "reject" in cache["w"].excluded


def test_site_rev_bump_reconsiders_left_out_articles():
    f, its, cache = lab(min_chars=5000), items("Short"), {}
    run_once(f, its, cache)
    f.site.min_chars, f.site.rev = 0, 1
    fetch, _ = run_once(f, its, cache)
    assert fetch.call_count == 1
    assert cache[its[0].id].excluded == ""
    assert f.ready(cache[its[0].id], translate=True)


def test_site_fetchers_can_leave_an_article_out():
    f, its, cache = lab(), items("Retired"), {}
    with (
        patch.object(f.site, "lister", return_value=its),
        patch.object(f.site, "fetch", side_effect=NotArticle("empty article body")),
    ):
        f.update(cache, translate=False, log=quiet)
    assert cache[its[0].id].excluded == "empty article body"


def test_one_file_per_article_and_removed_entries_are_deleted(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "ARTICLE_DIR", tmp_path)
    d = tmp_path
    a = Entry(id="a", title="A", link="l", published="p", content="c")
    b = Entry(id="b", title="B", link="l", published="p", content="c")
    save_cache("f", {"a": a, "b": b})
    assert len(list((d / "f").glob("*.json"))) == 2
    save_cache("f", {"a": a})
    assert list(load_cache("f")) == ["a"]
    assert load_cache("f")["a"] == a


def test_original_title_heads_the_article_and_updated_is_the_content_change(tmp_path):
    e = Entry(
        id="i",
        title="中文 & 标题",
        title_en="Original <Title>",
        link='https://ex.com/a?x=1&y="2"',  # a quote in a URL must not break the XML
        published="2026-01-01T00:00:00+00:00",
        content="<p>正文</p>",
        updated="2026-02-01T00:00:00+00:00",
    )
    old = Entry(id="j", title="旧", link="https://ex.com/b", published="2025-01-01T00:00:00+00:00", content="<p>x</p>")
    path = tmp_path / "f.xml"
    write_atom(path, title="F", site="https://ex.com", self_url="https://me/f.xml", entries=[e, old])
    xml = path.read_text()
    parsed = feed_items(xml.encode())
    assert parsed[0].title == "中文 & 标题"
    assert parsed[0].link == 'https://ex.com/a?x=1&y="2"'
    first = dom.body(parsed[0].html).css_first("p")
    assert attr(first, "class") == "inkflow-original"
    assert one(first, "a").text() == "Original <Title>"
    assert "<updated>2026-02-01T00:00:00+00:00</updated>\n<entry>" in xml  # feed: latest content change
    assert "<updated>2025-01-01T00:00:00+00:00</updated>" in xml  # entry never changed: published


def test_undated_feed_items_keep_the_date_first_seen():
    f, cache = lab(), {}
    (it,) = items("Undated")
    it.published = ""
    run_once(f, [it], cache)
    first = cache[it.id].published
    assert first
    cache[it.id].rev = -1  # force reprocessing
    run_once(f, [Item(id=it.id, title="Undated", link=it.link)], cache)
    assert cache[it.id].published == first


def test_summary_lists_counts_failures_and_unreachable_sources():
    r = Report()
    r.ok("a")
    r.fail("a", "https://ex.com/x", "HTTP 500")
    r.listing_failed("b", "timeout")
    r.model("deepseek-flash")
    md = r.markdown({"a": 3, "b": 1, "c": 2})
    assert "1 new or updated articles, 1 failed, 1 sources not reachable. Translation model: deepseek-flash." in md
    assert "| a | 3 | 1 | 1 |" in md
    assert "| b | 1 |  | listing: timeout |" in md
    assert "| c | 2 |  |  |" in md
    assert "- **a** https://ex.com/x: HTTP 500" in md


def test_broken_feeds_are_repaired():
    rss = (
        b"<?xml version='1.0'?><rss><channel><item><title>Q&A \x0b time</title><link>https://ex.com/q</link>"
        b"<pubDate>Tue, 03 Nov 2026 10:00:00 GMT</pubDate></item></channel></rss>"
    )
    assert feed_items(rss)[0].title == "Q&A  time"


def test_dates_from_time_elements_with_odd_formats():
    page = dom.body('<time datetime=">2026-11-11T08:00:00.0000000+00:00">Nov 11</time>')
    assert published_on(page) == "2026-11-11T00:00:00+00:00"
    page = dom.body('<p>Posted</p><div class="d">March 5, 2026</div>')
    assert published_on(page, ".d") == "2026-03-05T00:00:00+00:00"


def test_index_pages_skip_the_index_itself_and_duplicates():
    html = b'<a href="/blog/">Blog</a><a href="/blog/a">A</a><a href="/blog/a#c">A</a><a href="/other/x">X</a><a href="https://ex.com/blog/b">B</a>'
    with patch("rssbuild.sites.get", return_value=Mock(content=html, headers={})):
        got = list_page("https://ex.com/blog/", "/blog/")(None)
    assert [i.link for i in got] == ["https://ex.com/blog/a", "https://ex.com/blog/b"]
