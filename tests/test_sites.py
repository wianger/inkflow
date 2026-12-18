import json
import re
from unittest.mock import Mock

import pytest
from conftest import needs_node, one

from rssbuild import dom, sites
from rssbuild.common import Entry, clean_html, is_paid_preview
from rssbuild.mathml import render_math
from rssbuild.sites import Site, feed, feed_items, list_lmsys, tidy

RSS = b"""<?xml version="1.0"?><rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
<item><title>Post</title><link>https://ex.com/p</link><guid>g1</guid><pubDate>Tue, 03 Nov 2026 10:00:00 GMT</pubDate>
<description>short</description><content:encoded><![CDATA[<p>full text</p>]]></content:encoded></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title type="html">Atom post</title><id>tag:a</id><link rel="alternate" href="https://ex.com/a"/>
<published>2026-11-01T00:00:00Z</published><category term="CUDA"/><category term="Gaming"/>
<content type="html">&lt;p&gt;body&lt;/p&gt;</content></entry></feed>"""


def page(content: bytes) -> Mock:
    return Mock(content=content, headers={})


# --- feeds ---------------------------------------------------------------------------


def test_feed_items_rss_and_atom():
    (rss,) = feed_items(RSS)
    assert (rss.id, rss.link, rss.html) == ("g1", "https://ex.com/p", "<p>full text</p>")
    assert rss.published.startswith("2026-11-03T10:00:00")
    (atom,) = feed_items(ATOM)
    assert (atom.id, atom.title, atom.link, atom.html) == ("tag:a", "Atom post", "https://ex.com/a", "<p>body</p>")
    assert atom.categories == ["CUDA", "Gaming"]


def test_atom_entries_without_a_title_do_not_break_the_feed():
    atom = ATOM.replace(b'<title type="html">Atom post</title>', b"")
    assert feed_items(atom)[0].title == ""


def test_one_missing_or_unreadable_date_does_not_break_the_feed():
    rss = RSS.replace(b"<pubDate>Tue, 03 Nov 2026 10:00:00 GMT</pubDate>", b"<pubDate>Mon, 32 Foo 2026</pubDate>")
    assert feed_items(rss)[0].published == ""
    assert feed_items(RSS.replace(b"<pubDate>Tue, 03 Nov 2026 10:00:00 GMT</pubDate>", b""))[0].published == ""


def test_reject_filters_titles_and_cached_entries(monkeypatch):
    rss = b"""<?xml version="1.0"?><rss><channel>
<item><title>Introducing Gemini 9</title><link>https://ex.com/g</link><pubDate>Tue, 03 Nov 2026 10:00:00 GMT</pubDate><description>x</description></item>
</channel></rss>"""
    src = feed("t", "T", "https://ex.com/", "AI 实验室", "", "", Site("Lab", "https://ex.com/feed", reject=r"\bGemini\b"))
    old = Entry(
        id="old", title="介绍", title_en="Introducing Gemini 8", link="https://ex.com/o", published="2026-01-01", content="c"
    )
    monkeypatch.setattr(sites, "get", lambda *a, **k: page(rss))
    assert src.update({"old": old}, translate=False, log=lambda *_: None) == {}


def test_paid_preview_detection():
    teaser = '<p>Intro</p><p class="button-wrapper"><a class="button primary" href="https://x.substack.com/p/a"><span>Read more</span></a></p>'
    assert is_paid_preview(teaser)
    assert not is_paid_preview("<p>Read more about it <a href='x'>here</a>.</p>")


def test_lmsys_index_json(monkeypatch):
    posts = [
        {"slug": "2026-11-27-sglang-intel", "title": 'SGLang on Intel & "Xeon"', "author": "A", "date": "November 27, 2026"},
        {"slug": "2023-03-30-vicuna", "title": "Vicuna", "date": "March 30, 2023"},
    ]
    script = f"<script>self.__next_f.push([1,{json.dumps(json.dumps(posts, separators=(',', ':')))}])</script>"
    monkeypatch.setattr(sites, "get", lambda *a, **k: page(script.encode()))
    items = list_lmsys(None)
    assert [i.link for i in items] == [
        "https://www.lmsys.org/blog/2026-11-27-sglang-intel/",
        "https://www.lmsys.org/blog/2023-03-30-vicuna/",
    ]
    assert items[0].title == 'SGLang on Intel & "Xeon"'
    assert items[1].published[:10] == "2023-03-30"


# --- cleanup -------------------------------------------------------------------------


def test_html_comments_leave_no_text():
    body = one(dom.body("<div><p>a</p><!--$!--><template></template><!--/$--><p>b</p></div>"), "div")
    clean_html(body, "https://ex.com/")
    assert body.inner_html == "<p>a</p><p>b</p>"


def test_comments_dropped_and_cut_removes_the_tail():
    html = "<div><!-- wrapper --><p>Body</p><p>Legal Information and Disclosures</p><p>legal</p></div><p>more legal</p>"
    assert tidy(html, "https://ex.com/", [], math=False, cut=r"Legal Information and Disclosures") == "<div><p>Body</p></div>"


def test_lazy_images_use_the_real_source():
    html = '<p>text</p><img src="data:image/svg+xml,%3Csvg%3E" data-src="/a.webp" alt="chart">'
    assert 'src="https://ex.com/a.webp"' in tidy(html, "https://ex.com/p", [], False)


def test_pages_in_other_charsets_are_decoded():
    gbk = '<meta charset="gbk"><p>中文</p>'.encode("gbk")
    assert dom.decode(gbk) == '<meta charset="gbk"><p>中文</p>'
    assert dom.decode("中文".encode(), "text/html; charset=UTF-8") == "中文"


def test_chart_labels_translated_inside_exported_svg_only(monkeypatch):
    html = (
        '<p>Growth</p><svg data-chart="1" viewBox="0 0 10 10"><text x="1">Growth since 2025</text>'
        "<text>4.6×</text><tspan>Other chips</tspan></svg>"
    )
    fake = {"Growth since 2025": "自 2025 年以来的增长", "Other chips": "其他芯片"}
    calls = []
    monkeypatch.setattr(sites, "translate_labels", lambda labels: calls.append(labels) or {k: fake[k] for k in labels})
    out = sites.translate_chart_text(html)
    assert calls == [["Growth since 2025", "Other chips"]]
    assert '<text x="1">自 2025 年以来的增长</text>' in out
    assert "<text>4.6×</text>" in out
    assert out.startswith("<p>Growth</p>")


def test_chart_labels_with_entities_are_escaped_once(monkeypatch):
    html = '<svg data-chart="1"><text>R&amp;D spend</text><text>Q2&nbsp;2025 &lt;1%</text></svg>'
    calls = []
    monkeypatch.setattr(sites, "translate_labels", lambda labels: calls.append(labels) or {"R&D spend": "R&D spend"})
    out = sites.translate_chart_text(html)
    assert calls == [["Q2\xa02025 <1%", "R&D spend"]]  # the model sees text, not markup
    assert "<text>Q2&nbsp;2025 &lt;1%</text>" in out  # untranslated: left exactly as it was
    assert "<text>R&amp;D spend</text>" in out  # echoed back by the model: escaped once


# --- math ----------------------------------------------------------------------------


@needs_node
@pytest.mark.parametrize(
    "html",
    [
        r"<p>$$\begin{array}{c}<br/>\text{tiktoken o200k_base} \\<br/>\end{array}$$</p>",  # _ in \text
        r"<p>$$a \quad<br/>H_d = 1$$</p>",  # line break between \quad and H
        r"<p>\(\nabla_\tilde{\mathbf{x}} + t_\max\)</p>",  # command as a subscript
    ],
)
def test_formulas_katex_would_reject(html):
    out = render_math(html)
    assert "<math" in out
    assert "\\" not in out.split("<annotation")[0]  # no source left before the MathML


@needs_node
def test_katex_plugin_spans():
    html = '<p>Rescale <span class="katex-eq" data-katex-display="false">O_j = e^{m}</span> then</p>'
    assert "<math" in tidy(html, "https://ex.com/", [], True)


@needs_node
def test_prices_are_not_math_when_dollars_off():
    out = tidy(r"<p>Costs $5 and $10; rate \(r\).</p>", "https://ex.com/", [], True, dollars=False)
    assert "$5 and $10" in out
    assert out.count("<math") == 1


def test_existing_mathml_survives_cleanup():
    html = (
        '<p class="x">a <span class="katex"><math display="block"><semantics><mi mathvariant="bold">x</mi>'
        '<annotation encoding="application/x-tex">x</annotation></semantics></math>'
        '<span class="katex-html">x</span></span></p>'
    )
    out = tidy(html, "https://ex.com/", [], math=False)
    assert '<math display="block">' in out
    assert 'mathvariant="bold"' in out
    assert "annotation" not in out
    assert "katex-html" not in out
    assert 'class="x"' not in out


@needs_node
def test_wordpress_latex_images_become_mathml():
    html = '<p>Let <img src="https://s0.wp.com/latex.php?latex=x%5E2" alt="{x^2}" class="latex"> be \\(y\\).</p>'
    out = tidy(html, "https://ex.com/", [], math=True)
    assert out.count("<math") == 2
    assert "latex.php" not in out


@needs_node
def test_distill_d_math():
    out = tidy("<p>x <d-math>a^2</d-math> and</p><d-math block>b</d-math>", "https://ex.com/", [], math=True)
    assert out.count("<math") == 2
    assert 'display="block"' in out


def test_multiline_environments_number_each_row(monkeypatch):
    sent = []

    def fake(items, macros):
        sent.extend(items)
        return ["<math></math>"] * len(items)

    monkeypatch.setattr("rssbuild.mathml._render_batch", fake)
    render_math(
        r"<p>\begin{align} a &= b \label{x} \\ c &= \begin{cases} 1 \\ 2 \end{cases} \nonumber \\ e &= f \label{y} \end{align}"
        r"\begin{equation} g \end{equation}"
        r"\begin{gather*} h \\ i \end{gather*}"
        r"\begin{equation} j \eqref{x} \eqref{y} \end{equation}</p>"
    )
    tags = [re.search(r"\\tag\{([^}]*)\}", item["tex"]) for item in sent]
    assert [t and t.group(1) for t in tags] == ["1–2", "3", None, "4"]  # \nonumber row and starred block: no number
    assert r"\text{(1)} \text{(2)}" in sent[3]["tex"]  # labels point at their own rows
