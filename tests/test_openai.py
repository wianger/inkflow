from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import Mock

import niquests
import pytest
from conftest import attr, needs_node, one
from conftest import html as parse

from rssbuild import dom, openai
from rssbuild.common import NotArticle

URL = "https://openai.com/index/example"
INDEX = "https://openai.com/research/index/"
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


def response(status: int, body: str) -> niquests.Response:
    result = niquests.Response()
    result.status_code = status
    result._content = body.encode()
    result.encoding = "utf-8"
    return result


# --- listing -------------------------------------------------------------------------


def test_urls_exclude_indexes_other_hosts_and_translations():
    assert openai.article_url(URL + "/?utm_source=rss#results") == URL
    for url in (INDEX, "https://openai.com/zh-Hans-CN/index/example/", "https://example.com/index/example/"):
        assert openai.article_url(url) == ""


def test_sitemaps_include_every_research_collection_without_duplicates(monkeypatch):
    def sitemap(_, url):
        name = url.rstrip("/").rsplit("/", 1)[-1]
        xml = f"""<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
        <url><loc>https://openai.com/index/{name}/</loc></url>
        <url><loc>{URL}/</loc></url><url><loc>{INDEX}</loc></url>
        <url><loc>https://openai.com/zh-Hans-CN/index/{name}/</loc></url></urlset>"""
        return SimpleNamespace(content=xml.encode())

    monkeypatch.setattr(openai, "get", sitemap)
    urls = openai.list_article_urls(None)
    assert len(urls) == 6
    assert {"https://openai.com/index/release", "https://openai.com/index/publication"} <= urls


def test_rss_category_does_not_define_research_membership(monkeypatch):
    feed = f"""<rss><channel>
    <item><title>Unrelated</title><link>https://openai.com/index/company</link><category>Research</category><pubDate>Mon, 16 Nov 2026 09:00:00 GMT</pubDate></item>
    <item><title>Model release</title><link>{URL}/</link><category>Product</category><pubDate>Sun, 15 Nov 2026 09:00:00 GMT</pubDate></item>
    <item><title>Duplicate</title><link>{URL}</link><pubDate>Sun, 15 Nov 2026 09:00:00 GMT</pubDate></item>
    </channel></rss>"""
    monkeypatch.setattr(openai, "list_article_urls", lambda s: {URL})
    monkeypatch.setattr(openai, "get", lambda s, url: SimpleNamespace(content=feed.encode()))
    articles = openai.list_articles(None)
    assert [(a[0], a[2]) for a in articles] == [(URL, "2026-11-15T09:00:00+00:00")]


def test_a_bad_rss_date_skips_only_that_article(monkeypatch):
    other = "https://openai.com/index/other"
    feed = f"""<rss><channel>
    <item><title>Bad date</title><link>{other}</link><pubDate>Mon, 32 Foo 2026</pubDate></item>
    <item><title>Good</title><link>{URL}</link><pubDate>Sun, 15 Nov 2026 09:00:00 GMT</pubDate></item>
    </channel></rss>"""
    monkeypatch.setattr(openai, "list_article_urls", lambda s: {URL, other})
    monkeypatch.setattr(openai, "get", lambda s, url: SimpleNamespace(content=feed.encode()))
    assert [a[0] for a in openai.list_articles(None)] == [URL]


# --- article pages -------------------------------------------------------------------


def test_complete_body_figures_code_and_footnotes_survive_cleaning():
    doc = parse(openai.parse_article(ARTICLE, URL))
    text = dom.text(doc)
    for wanted in (
        PARAGRAPH.strip(),
        "Article introduction.",
        "Final paragraph of the complete article.",
        "Important footnote.",
        "$5 for input and $10 for output",
    ):
        assert wanted in text
    for unwanted in ("Repeated table of contents", "Listen to article", "Duplicate formula", "Unrelated recommended article"):
        assert unwanted not in text
    assert attr(one(doc, "img"), "src") == "https://openai.com/images/result.png"
    assert attr(one(doc, "a"), "href") == "https://openai.com/papers/example.pdf"
    assert one(doc, "pre").text() == "print('$5 & $10')"
    assert doc.css("td")[-1].text() == "95"
    assert attr(one(doc, "math"), "display") == "block"
    svg = one(doc, "svg")
    assert attr(svg, "viewBox") == "0 0 200 100"  # an HTML5 parser keeps SVG's camelCase
    assert "onclick" not in svg.attrs


def test_fixed_width_charts_scale_to_the_column():
    html = ARTICLE.replace(
        '<svg viewBox="0 0 200 100"', '<svg width="900" height="415" style="background-color: transparent;" viewBox="0 0 200 100"'
    )
    style = attr(one(parse(openai.parse_article(html, URL)), "svg"), "style")
    assert "max-width:100%" in style
    assert "background-color: transparent" in style


def test_chart_css_variables_are_resolved_from_page_styles():
    style = "<style>.scope{--custom-chart-theme-fill-0:#BFE88F;--alias:var(--dotcom-chart-theme-pink-3-ink)}.dark{--custom-chart-theme-fill-0:#000}</style>"
    chart = (
        '<svg viewBox="0 0 200 100"><text fill="var(--dotcom-chart-color-foreground)">Chart</text>'
        '<g class="mark-rect role-mark bars" style="opacity: 0;"><path fill="var(--custom-chart-theme-fill-0)" stroke="var(--dotcom-chart-theme-pink-3-ink)"></path></g></svg>'
    )
    html = style + ARTICLE.replace('<svg viewBox="0 0 200 100" onclick="alert(1)"><text>Chart result</text></svg>', chart)
    svg = one(parse(openai.parse_article(html, URL)), "svg")
    assert "var(--dotcom" not in (svg.html or "")
    assert attr(one(svg, "text"), "fill") == "currentColor"
    assert attr(one(svg, "path"), "fill") == "#BFE88F"
    assert attr(one(svg, "path"), "stroke") == "#ab4f7a"
    assert "opacity" not in (one(svg, "g").attrs.get("style") or "")


def test_wide_charts_scroll_and_unrendered_charts_link_to_the_original():
    html = ARTICLE.replace('<svg viewBox="0 0 200 100"', '<svg width="900" viewBox="0 0 900 415"').replace(
        "<p>Final paragraph",
        "<figure><div></div><figcaption><p>Lazy chart caption.</p></figcaption></figure><p>Final paragraph",
    )
    doc = parse(openai.parse_article(html, URL))
    svg = one(doc, "svg")
    assert "overflow-x:auto" in attr(svg.parent, "style")
    assert "min-width:600px" in attr(svg, "style")
    assert "max-width:900px" in attr(svg, "style")
    first, lazy = doc.css("figure")[0], doc.css("figure")[-1]
    assert attr(one(lazy, "a"), "href") == URL
    assert "original article" not in dom.text(first)


@pytest.mark.parametrize(
    "html",
    [
        "<html>Enable JavaScript and cookies to continue</html>",
        "<main><article><p>RSS summary only</p></article></main>",
        "<main><article><p>Skip to main content {nav}</p><p>Introducing X | OpenAI 500 Internal Server Error.</p><p>{nav}</p></article></main>",
    ],
    ids=["challenge", "empty", "error page padded by navigation"],
)
def test_challenges_empty_and_error_pages_are_rejected(html):
    nav = " ".join(["Research Products Business Developers Company"] * 20)
    with pytest.raises(LookupError):
        openai.parse_article(html.format(nav=nav), URL)


def test_a_real_page_without_a_body_is_left_out_without_the_reader():
    retired = "<html><main><article><div><h1>Old post</h1></div><p>This post introduced X. For the latest: Y.</p></article></main></html>"
    s = Mock()
    s.get.return_value = response(200, retired)
    with pytest.raises(NotArticle):
        openai.fetch_article(s, URL)
    assert s.get.call_count == 1


def test_reader_retries_challenge_html_instead_of_caching_it(monkeypatch):
    client = Mock()
    client.get.side_effect = [response(403, "Blocked"), response(200, "<html>Challenge</html>"), response(200, ARTICLE)]
    monkeypatch.setattr(openai.time, "sleep", lambda _: None)
    assert "Final paragraph" in openai.fetch_article(client, URL)
    assert client.get.call_args_list[0].args[0] == URL + "/"
    assert client.get.call_args_list[-1].args[0] == "https://r.jina.ai/http://openai.com/index/example/"


MARKDOWN = f"""Title: Example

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


def test_full_markdown_retains_tables_images_code_and_article_ending():
    doc = parse(openai.parse_reader_markdown(MARKDOWN, URL))
    assert "Final paragraph" in dom.text(doc)
    assert doc.css("td")[-1].text() == "95"
    assert attr(one(doc, "img"), "src") == "https://openai.com/images/result.png"
    assert one(doc, "pre").text().strip() == 'print("Original code")'


@pytest.mark.parametrize(
    "markdown",
    [
        "RSS description",
        MARKDOWN.replace(URL, URL + "-other"),
        MARKDOWN.replace(PARAGRAPH, "Enable JavaScript and cookies to continue"),
    ],
    ids=["no header", "other article", "challenge"],
)
def test_invalid_reader_markdown_is_rejected(markdown):
    with pytest.raises(LookupError):
        openai.parse_reader_markdown(markdown, URL)


# --- charts and videos -----------------------------------------------------------------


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


def test_flight_references_and_text_rows_are_resolved():
    spec = dict(BAR_SPEC, mark={"type": "point", "shape": "$1e2", "color": "$1e3"})
    text = (
        '1e2:T5,M0,0Z1e3:"theme1"\n'
        '1a:["$","$L1b",null,{"id":"abc","anchorId":"anchor","data":'
        + json.dumps({"dotcomConfig": {}, "vegaLiteSpec": spec})
        + "}]\n"
    )
    (chart,) = openai.page_vega_charts(f"<script>self.__next_f.push([1,{json.dumps(text)}])</script>")
    assert chart["vegaLiteSpec"]["mark"] == {"type": "point", "shape": "M0,0Z", "color": "theme1"}
    assert chart["slots"] == ["abc", "anchor", "chart-abc"]


def test_theme_tokens_map_to_the_site_palette():
    palette = openai._CHART_COLORS
    custom = {"light": {"fill": ["#BFE88F", "#78B52D"], "keyline": "#78B52D"}}
    assert openai.theme_colors(["theme1", "theme2", "theme3"], custom) == ["#BFE88F", "#78B52D", "#78B52D"]
    assert openai.theme_colors("theme4_blue", "multi") == palette["--dotcom-chart-theme-blue-4-ink"]
    assert openai.theme_colors("light_blue", "multi") == palette["--dotcom-chart-theme-blue-4-ink"]
    assert openai.theme_colors("dark_purple", None) == palette["--dotcom-chart-theme-purple-2-ink"]
    assert openai.theme_colors("theme3", "multi") == palette["--dotcom-chart-theme-multi-3-ink"]
    assert openai.theme_colors({"field": "theme1x", "value": "transparent"}, None) == {"field": "theme1x", "value": "transparent"}
    assert openai.theme_colors(["theme1", "theme5"], "blue", ["theme1_blue", "theme5_gray"]) == [
        palette["--dotcom-chart-theme-blue-1-ink"],
        palette["--dotcom-chart-theme-gray-5-ink"],
    ]
    assert openai.theme_colors("theme1", "blue", ["theme2", "theme1"]) == palette["--dotcom-chart-theme-blue-1-ink"]


def _figure_of(node: dom.Node) -> dom.Node:
    parent = node.parent
    while parent is not None and parent.tag != "figure":
        parent = parent.parent
    assert parent is not None, "not inside a <figure>"
    return parent


@needs_node
def test_lazy_chart_placeholders_are_rendered_from_the_page_payload():
    chart = {"dotcomConfig": {"minWidth": 700, "theme": {"light": {"fill": ["#BFE88F"]}}}, "vegaLiteSpec": BAR_SPEC}
    html = ARTICLE.replace(
        "<p>Final paragraph",
        '<figure><div id="chart-x" style="height:400px"></div><figcaption><p>Caption 28.</p></figcaption></figure><p>Final paragraph',
    )
    svg = one(parse(openai.parse_article(next_payload(chart) + html, URL)), "svg[data-vega]")
    figure = _figure_of(svg)
    assert one(figure, "p").text() == "Share of messages"
    assert "Rounded." in dom.text(figure)
    assert "#bfe88f" in (svg.html or "").lower()
    assert "overflow-x:auto" in attr(svg.parent, "style")
    assert "Figure not available" not in dom.text(figure)


@needs_node
def test_caption_survives_when_figure_and_placeholder_share_the_id():
    chart = {"dotcomConfig": {"linkId": "card-1"}, "vegaLiteSpec": BAR_SPEC}
    html = ARTICLE.replace(
        "<p>Final paragraph",
        '<figure id="card-1"><div><div id="card-1"></div></div><figcaption><p>Pass@1 caption.</p></figcaption></figure><p>Final paragraph',
    )
    svg = one(parse(openai.parse_article(next_payload(chart) + html, URL)), "svg[data-vega]")
    assert dom.text(one(_figure_of(svg), "figcaption")) == "Pass@1 caption."


def test_videos_become_thumbnails_linking_to_the_video(monkeypatch):
    payload = (
        "<script>self.__next_f.push([1,"
        + json.dumps('9:{"videoEmbedUrl":"https://player.vimeo.com/video/123?h=abc&amp;badge=0"}')
        + "])</script>"
    )
    html = ARTICLE.replace(
        "<p>Final paragraph",
        '<figure><div data-video-container="true"><template></template></div><figcaption><p>Demo video.</p></figcaption></figure><p>Final paragraph',
    )
    monkeypatch.setattr(openai, "vimeo_thumbnail", lambda embed: "https://i.vimeocdn.com/video/1-d_1280")
    figure = parse(openai.parse_article(payload + html, URL)).css("figure")[-1]
    assert attr(one(figure, "a"), "href") == "https://vimeo.com/123/abc"
    assert attr(one(figure, "img"), "src") == "https://i.vimeocdn.com/video/1-d_1280"
    assert "Figure not available" not in dom.text(figure)
