from __future__ import annotations

import json
import shutil
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests
from bs4 import BeautifulSoup

from rssbuild import openai, translate

URL = "https://openai.com/index/example"
PARAGRAPH = "Complete article text with details absent from the RSS description. " * 5
ARTICLE = f"""<html><main><article>
<div><h1>Example</h1><div data-article-hero-copy-region><p>Article introduction.</p></div>
<a href="/papers/example.pdf">Read the paper</a><div data-read-aloud-ui>Listen to article</div></div>
<div><nav>Repeated table of contents</nav><p>{PARAGRAPH}</p><h2>Results</h2>
<p>Pricing is $5 for input and $10 for output.</p><img src="/images/result.png" alt="Result">
<table><tr><th>Model</th><th>Score</th></tr><tr><td>A</td><td>95</td></tr></table>
<pre><code>print('$5 &amp; $10')</code></pre>
<span class="katex"><span class="katex-mathml"><math xmlns="http://www.w3.org/1998/Math/MathML" display="block"><mi>x</mi></math></span><span class="katex-html">Duplicate formula</span></span>
<figure><svg viewBox="0 0 200 100" onclick="alert(1)"><text>Chart result</text></svg><figcaption>Figure caption.</figcaption></figure>
<p>Final paragraph of the complete article.</p></div>
<section id="citations"><h3>Footnotes</h3><p>Important footnote.</p></section>
<div><h2>Keep reading</h2><p>Unrelated recommended article.</p></div>
</article></main></html>"""


ARTICLE_BODY = "<p>" + PARAGRAPH * 3 + "</p>"


def response(status: int, body: str) -> requests.Response:
    result = requests.Response()
    result.status_code = status
    result._content = body.encode()
    result.encoding = "utf-8"
    return result


class ResearchArticlesTest(unittest.TestCase):
    def test_urls_exclude_indexes_other_hosts_and_translations(self):
        self.assertEqual(openai.article_url(URL + "/?utm_source=rss#results"), URL)
        for url in (openai.SITE, "https://openai.com/zh-Hans-CN/index/example/", "https://example.com/index/example/"):
            self.assertEqual(openai.article_url(url), "")

    def test_sitemaps_include_every_research_collection_without_duplicates(self):
        def sitemap(_, url):
            name = url.rstrip("/").rsplit("/", 1)[-1]
            xml = f"""<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
            <url><loc>https://openai.com/index/{name}/</loc></url>
            <url><loc>{URL}/</loc></url><url><loc>{openai.SITE}</loc></url>
            <url><loc>https://openai.com/zh-Hans-CN/index/{name}/</loc></url></urlset>"""
            return SimpleNamespace(content=xml.encode())

        with patch.object(openai, "get", side_effect=sitemap):
            urls = openai.list_article_urls(None)
        self.assertEqual(len(urls), 6)
        self.assertIn("https://openai.com/index/release", urls)
        self.assertIn("https://openai.com/index/publication", urls)

    def test_rss_category_does_not_define_research_membership(self):
        feed = f"""<rss><channel>
        <item><title>Unrelated</title><link>https://openai.com/index/company</link><category>Research</category><pubDate>Mon, 16 Nov 2026 09:00:00 GMT</pubDate></item>
        <item><title>Model release</title><link>{URL}/</link><category>Product</category><pubDate>Sun, 15 Nov 2026 09:00:00 GMT</pubDate></item>
        <item><title>Duplicate</title><link>{URL}</link><pubDate>Sun, 15 Nov 2026 09:00:00 GMT</pubDate></item>
        </channel></rss>"""
        with (
            patch.object(openai, "list_article_urls", return_value={URL}),
            patch.object(openai, "get", return_value=SimpleNamespace(content=feed.encode())),
        ):
            articles = openai.list_articles(None)
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0][0], URL)
        self.assertEqual(articles[0][2], "2026-11-15T09:00:00+00:00")


class FullArticleTest(unittest.TestCase):
    def test_complete_body_figures_code_and_footnotes_survive_cleaning(self):
        content = openai.parse_article(ARTICLE, URL)
        soup = BeautifulSoup(content, "html.parser")
        text = soup.get_text(" ", strip=True)
        for wanted in (
            PARAGRAPH.strip(),
            "Article introduction.",
            "Final paragraph of the complete article.",
            "Important footnote.",
            "$5 for input and $10 for output",
        ):
            self.assertIn(wanted, text)
        for unwanted in ("Repeated table of contents", "Listen to article", "Duplicate formula", "Unrelated recommended article"):
            self.assertNotIn(unwanted, text)
        self.assertEqual(soup.img["src"], "https://openai.com/images/result.png")
        self.assertEqual(soup.a["href"], "https://openai.com/papers/example.pdf")
        self.assertEqual(soup.pre.get_text(), "print('$5 & $10')")
        self.assertEqual(soup.table.find_all("td")[-1].text, "95")
        self.assertEqual(soup.math["display"], "block")
        self.assertIn("viewbox", soup.svg.attrs)
        self.assertNotIn("onclick", soup.svg.attrs)

    def test_fixed_width_charts_scale_to_the_column(self):
        html = ARTICLE.replace(
            '<svg viewBox="0 0 200 100"',
            '<svg width="900" height="415" style="background-color: transparent;" viewBox="0 0 200 100"',
        )
        svg = BeautifulSoup(openai.parse_article(html, URL), "html.parser").svg
        self.assertIn("max-width:100%", svg["style"])
        self.assertIn("background-color: transparent", svg["style"])

    def test_chart_css_variables_are_resolved_from_page_styles(self):
        style = "<style>.scope{--custom-chart-theme-fill-0:#BFE88F;--alias:var(--dotcom-chart-theme-pink-3-ink)}.dark{--custom-chart-theme-fill-0:#000}</style>"
        chart = (
            '<svg viewBox="0 0 200 100"><text fill="var(--dotcom-chart-color-foreground)">Chart</text>'
            '<g class="mark-rect role-mark bars" style="opacity: 0;"><path fill="var(--custom-chart-theme-fill-0)" stroke="var(--dotcom-chart-theme-pink-3-ink)"></path></g></svg>'
        )
        html = style + ARTICLE.replace('<svg viewBox="0 0 200 100" onclick="alert(1)"><text>Chart result</text></svg>', chart)
        svg = BeautifulSoup(openai.parse_article(html, URL), "html.parser").svg
        self.assertNotIn("var(--dotcom", str(svg))
        self.assertEqual(svg.find("text")["fill"], "currentColor")
        self.assertEqual(svg.path["fill"], "#BFE88F")
        self.assertEqual(svg.path["stroke"], "#ab4f7a")
        self.assertNotIn("opacity", svg.g.get("style", ""))

    def test_wide_charts_scroll_and_unrendered_charts_link_to_the_original(self):
        html = ARTICLE.replace('<svg viewBox="0 0 200 100"', '<svg width="900" viewBox="0 0 900 415"').replace(
            "<p>Final paragraph",
            "<figure><div></div><figcaption><p>Lazy chart caption.</p></figcaption></figure><p>Final paragraph",
        )
        soup = BeautifulSoup(openai.parse_article(html, URL), "html.parser")
        self.assertIn("overflow-x:auto", soup.svg.parent["style"])
        self.assertIn("min-width:600px", soup.svg["style"])
        self.assertIn("max-width:900px", soup.svg["style"])
        lazy = soup.find_all("figure")[-1]
        self.assertEqual(lazy.a["href"], URL)
        self.assertIsNone(soup.find_all("figure")[0].find(string=lambda t: "original article" in t))

    def test_challenges_and_empty_articles_are_rejected(self):
        for html in (
            "<html>Enable JavaScript and cookies to continue</html>",
            "<main><article><p>RSS summary only</p></article></main>",
        ):
            with self.assertRaises(LookupError):
                openai.parse_article(html, URL)

    def test_error_pages_padded_by_navigation_are_rejected(self):
        nav = " ".join(["Research Products Business Developers Company"] * 20)
        html = f"<main><article><p>Skip to main content {nav}</p><p>Introducing X | OpenAI 500 Internal Server Error.</p><p>{nav}</p></article></main>"
        with self.assertRaises(LookupError):
            openai.parse_article(html, URL)

    def test_reader_retries_challenge_html_instead_of_caching_it(self):
        client = Mock()
        client.get.side_effect = [response(403, "Blocked"), response(200, "<html>Challenge</html>"), response(200, ARTICLE)]
        with patch.object(openai.time, "sleep"):
            content = openai.fetch_article(client, URL)
        self.assertIn("Final paragraph", content)
        self.assertEqual(client.get.call_args_list[0].args[0], URL + "/")
        self.assertEqual(client.get.call_args_list[-1].args[0], "https://r.jina.ai/http://openai.com/index/example/")

    def test_full_markdown_retains_tables_images_code_and_article_ending(self):
        markdown = f"""Title: Example

URL Source: {URL}/

Markdown Content:
{PARAGRAPH}

## Results

| Model | Score |
| --- | --- |
| A | 95 |

![Result](/images/result.png)

```python
print("Original code")
```

Final paragraph of the complete article.
"""
        content = openai.parse_reader_markdown(markdown, URL)
        soup = BeautifulSoup(content, "html.parser")
        self.assertIn("Final paragraph", soup.get_text())
        self.assertEqual(soup.table.find_all("td")[-1].text, "95")
        self.assertEqual(soup.img["src"], "https://openai.com/images/result.png")
        self.assertEqual(soup.pre.get_text().strip(), 'print("Original code")')
        for invalid in (
            "RSS description",
            markdown.replace(URL, URL + "-other"),
            markdown.replace(PARAGRAPH, "Enable JavaScript and cookies to continue"),
        ):
            with self.assertRaises(LookupError):
                openai.parse_reader_markdown(invalid, URL)

    def test_failed_articles_back_off_and_translation_can_be_retried(self):
        from rssbuild.sites import Item, feed_by_name

        f = feed_by_name("openai-research")
        failed_url = URL + "-failed"
        items = [
            Item(id=URL, title="Example", link=URL, published="2026-11-15T09:00:00+00:00"),
            Item(id=failed_url, title="Failed", link=failed_url, published="2026-11-14T09:00:00+00:00"),
        ]
        cache = {}
        site = f.site
        with (
            patch.object(site, "lister", return_value=items),
            patch.object(site, "fetch", side_effect=[ARTICLE_BODY, RuntimeError("Blocked")]),
        ):
            f.update(cache, translate=False, log=lambda *_: None)
        self.assertFalse(cache[URL].translated)
        self.assertEqual(cache[failed_url].content, "")
        self.assertEqual(cache[failed_url].fails, 1)
        self.assertTrue(cache[failed_url].waiting())
        with (
            patch.object(site, "lister", return_value=items),
            patch.object(site, "fetch", return_value=ARTICLE_BODY) as fetch,
            patch("rssbuild.sites.translate_article", return_value=("中文标题", "<p>" + "中文正文" * 200 + "</p>")),
        ):
            f.update(cache, translate=True, log=lambda *_: None)
        self.assertEqual(fetch.call_count, 1)  # the failed one waits for its backoff
        self.assertTrue(cache[URL].translated)
        self.assertEqual((cache[URL].title, cache[URL].title_en), ("中文标题", "Example"))
        self.assertTrue(f.ready(cache[URL], translate=True))
        self.assertFalse(f.ready(cache[failed_url], translate=True))


def next_payload(obj) -> str:
    """Embed an object the way Next.js streams it: a JSON string in a script."""
    text = '1a:["$","$L1b",null,{"id":"x","data":' + json.dumps(obj) + "}]"
    return f"<script>self.__next_f.push([1,{json.dumps(text)}])</script>"


BAR_SPEC = {
    "$schema": "https://vega.github.io/schema/vega-lite/v6.json",
    "title": {"text": "Share of messages", "subtitle": "Rounded."},
    "data": {"values": [{"k": "Reading", "v": 28}, {"k": "Writing", "v": 27}]},
    "mark": {"type": "bar", "color": "theme1"},
    "encoding": {"x": {"field": "k", "type": "nominal"}, "y": {"field": "v", "type": "quantitative"}},
}


class VegaChartTest(unittest.TestCase):
    def test_flight_references_and_text_rows_are_resolved(self):
        spec = dict(BAR_SPEC, mark={"type": "point", "shape": "$1e2", "color": "$1e3"})
        text = (
            '1e2:T5,M0,0Z1e3:"theme1"\n'
            '1a:["$","$L1b",null,{"id":"abc","anchorId":"anchor","data":'
            + json.dumps({"dotcomConfig": {}, "vegaLiteSpec": spec})
            + "}]\n"
        )
        html = f"<script>self.__next_f.push([1,{json.dumps(text)}])</script>"
        (chart,) = openai.page_vega_charts(html)
        self.assertEqual(chart["vegaLiteSpec"]["mark"], {"type": "point", "shape": "M0,0Z", "color": "theme1"})
        self.assertEqual(chart["slots"], ["abc", "anchor", "chart-abc"])

    def test_theme_tokens_map_to_the_site_palette(self):
        custom = {"light": {"fill": ["#BFE88F", "#78B52D"], "keyline": "#78B52D"}}
        self.assertEqual(openai.theme_colors(["theme1", "theme2", "theme3"], custom), ["#BFE88F", "#78B52D", "#78B52D"])
        palette = openai._CHART_COLORS
        self.assertEqual(openai.theme_colors("theme4_blue", "multi"), palette["--dotcom-chart-theme-blue-4-ink"])
        self.assertEqual(openai.theme_colors("light_blue", "multi"), palette["--dotcom-chart-theme-blue-4-ink"])
        self.assertEqual(openai.theme_colors("dark_purple", None), palette["--dotcom-chart-theme-purple-2-ink"])
        self.assertEqual(openai.theme_colors("theme3", "multi"), palette["--dotcom-chart-theme-multi-3-ink"])
        self.assertEqual(
            openai.theme_colors({"field": "theme1x", "value": "transparent"}, None), {"field": "theme1x", "value": "transparent"}
        )
        self.assertEqual(
            openai.theme_colors(["theme1", "theme5"], "blue", ["theme1_blue", "theme5_gray"]),
            [palette["--dotcom-chart-theme-blue-1-ink"], palette["--dotcom-chart-theme-gray-5-ink"]],
        )
        self.assertEqual(openai.theme_colors("theme1", "blue", ["theme2", "theme1"]), palette["--dotcom-chart-theme-blue-1-ink"])

    @unittest.skipUnless(shutil.which("node"), "node is required to render charts")
    def test_lazy_chart_placeholders_are_rendered_from_the_page_payload(self):
        chart = {"dotcomConfig": {"minWidth": 700, "theme": {"light": {"fill": ["#BFE88F"]}}}, "vegaLiteSpec": BAR_SPEC}
        html = ARTICLE.replace(
            "<p>Final paragraph",
            '<figure><div id="chart-x" style="height:400px"></div><figcaption><p>Caption 28.</p></figcaption></figure><p>Final paragraph',
        )
        soup = BeautifulSoup(openai.parse_article(next_payload(chart) + html, URL), "html.parser")
        svg = soup.find("svg", attrs={"data-vega": True})
        self.assertIsNotNone(svg)
        figure = svg.find_parent("figure")
        self.assertEqual(figure.p.get_text(), "Share of messages")
        self.assertIn("Rounded.", figure.get_text())
        self.assertIn("#bfe88f", str(svg).lower())
        self.assertIn("overflow-x:auto", svg.parent["style"])
        self.assertNotIn("Figure not available", figure.get_text())


class VideoTest(unittest.TestCase):
    def test_videos_become_thumbnails_linking_to_the_video(self):
        payload = (
            "<script>self.__next_f.push([1,"
            + json.dumps('9:{"videoEmbedUrl":"https://player.vimeo.com/video/123?h=abc&amp;badge=0"}')
            + "])</script>"
        )
        html = ARTICLE.replace(
            "<p>Final paragraph",
            '<figure><div data-video-container="true"><template></template></div><figcaption><p>Demo video.</p></figcaption></figure><p>Final paragraph',
        )
        with patch.object(openai, "vimeo_thumbnail", return_value="https://i.vimeocdn.com/video/1-d_1280"):
            soup = BeautifulSoup(openai.parse_article(payload + html, URL), "html.parser")
        figure = soup.find_all("figure")[-1]
        self.assertEqual(figure.a["href"], "https://vimeo.com/123/abc")
        self.assertEqual(figure.img["src"], "https://i.vimeocdn.com/video/1-d_1280")
        self.assertNotIn("Figure not available", figure.get_text())

    @unittest.skipUnless(shutil.which("node"), "node is required to render charts")
    def test_caption_survives_when_figure_and_placeholder_share_the_id(self):
        chart = {"dotcomConfig": {"linkId": "card-1"}, "vegaLiteSpec": BAR_SPEC}
        html = ARTICLE.replace(
            "<p>Final paragraph",
            '<figure id="card-1"><div><div id="card-1"></div></div><figcaption><p>Pass@1 caption.</p></figcaption></figure><p>Final paragraph',
        )
        soup = BeautifulSoup(openai.parse_article(next_payload(chart) + html, URL), "html.parser")
        figure = soup.find("svg", attrs={"data-vega": True}).find_parent("figure")
        self.assertEqual(figure.figcaption.get_text(strip=True), "Pass@1 caption.")


class TranslationMarkupTest(unittest.TestCase):
    def fake_model(self, transform):
        def chat(content, system, json_mode):
            if not json_mode:
                return "中文标题"
            segments = json.loads(content)["segments"]
            return json.dumps({"segments": [transform(s) for s in segments]}, ensure_ascii=False)

        return patch.object(translate, "_chat", side_effect=chat)

    def test_code_math_and_charts_never_reach_the_model(self):
        protected = [
            '<pre><code>print("original")</code></pre>',
            '<math display="block"><mi>x</mi></math>',
            '<svg viewBox="0 0 10 10"><text>Chart</text></svg>',
        ]
        sent = []

        def transform(s):
            sent.append(s)
            return "中文：" + s

        with self.fake_model(transform):
            title, body = translate.translate_article(
                "Example", "<p>English prose with <code>f(x)</code> inside</p>" + "".join(protected)
            )
        self.assertEqual(title, "中文标题")
        self.assertIn("中文：English prose with <code>f(x)</code> inside", body)
        for markup in protected:
            self.assertIn(markup, body)
        self.assertEqual(sent, ["English prose with <t0/> inside"])

    def test_one_wrapper_around_the_whole_article_is_split_into_paragraphs(self):
        # The bug this design fixes: a body wrapped in one <div> went out as one huge chunk.
        html = "<div><div>" + "".join(f"<p>Paragraph number {i} of a long article.</p>" for i in range(100)) + "</div></div>"
        sent = []

        def transform(s):
            sent.append(s)
            return "中文段落"

        with self.fake_model(transform):
            body = translate.translate_html(html)
        self.assertEqual(len(sent), 100)
        self.assertEqual(body.count("<p>中文段落</p>"), 100)
        self.assertTrue(body.startswith("<div><div><p>"))

    def test_links_keep_their_targets_when_the_model_reorders_them(self):
        html = '<p>See <a href="https://a.org/x?y=1&amp;z=2">the paper</a> and <em>the code</em> for details.</p>'
        with self.fake_model(lambda s: "详见<t1>代码</t1>和<t0>论文</t0>。"):
            body = translate.translate_html(html)
        self.assertEqual(body, '<p>详见<em>代码</em>和<a href="https://a.org/x?y=1&amp;z=2">论文</a>。</p>')

    def test_lost_markers_fall_back_to_plain_text_and_english_replies_fail(self):
        html = '<p>A sentence with <a href="u">a link</a> and <code>x</code> in it.</p>'
        with (
            self.fake_model(lambda s: "丢了链接，保留<t1/>。" if "<t0>" not in s else "丢了链接"),
            patch.object(translate.time, "sleep"),
        ):
            self.assertEqual(translate.translate_html(html), "<p>丢了链接，保留<code>x</code>。</p>")
        with self.fake_model(lambda s: "Something else entirely, said in English words."), patch.object(translate.time, "sleep"):
            with self.assertRaises(translate.TranslationError):
                translate.translate_html("<p>This English sentence has more than six words in it.</p>")

    def test_names_and_references_may_come_back_unchanged(self):
        html = "<p>Jared Kaplan, Sam McCandlish, Tom Henighan, Tom Brown, Benjamin Chess</p>"
        with self.fake_model(lambda s: s):
            self.assertEqual(translate.translate_html(html), html)
        ref = "<p>[3] Smith, J. &amp; Doe, A. “Scaling laws for neural language models.” arXiv, 2020.</p>"
        with self.fake_model(lambda s: s.replace("&amp;", "&").replace("“", '"').replace("”", '"')):
            self.assertIn("Scaling laws", translate.translate_html(ref))


if __name__ == "__main__":
    unittest.main()
