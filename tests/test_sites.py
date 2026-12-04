import shutil
import unittest

from rssbuild.sites import feed_items, tidy

RSS = b"""<?xml version="1.0"?><rss xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel>
<item><title>Post</title><link>https://ex.com/p</link><guid>g1</guid><pubDate>Tue, 03 Nov 2026 10:00:00 GMT</pubDate>
<description>short</description><content:encoded><![CDATA[<p>full text</p>]]></content:encoded></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title type="html">Atom post</title><id>tag:a</id><link rel="alternate" href="https://ex.com/a"/>
<published>2026-11-01T00:00:00Z</published><category term="CUDA"/><category term="Gaming"/>
<content type="html">&lt;p&gt;body&lt;/p&gt;</content></entry></feed>"""


class SitesTest(unittest.TestCase):
    def test_formulas_katex_would_reject(self):
        from rssbuild.mathml import render_math

        cases = [
            r"<p>$$\begin{array}{c}<br/>\text{tiktoken o200k_base} \\<br/>\end{array}$$</p>",  # _ in \text
            r"<p>$$a \quad<br/>H_d = 1$$</p>",  # line break between \quad and H
            r"<p>\(\nabla_\tilde{\mathbf{x}} + t_\max\)</p>",  # command as a subscript
        ]
        for html in cases:
            out = render_math(html)
            self.assertIn("<math", out, html)
            self.assertNotIn("\\", out.split("<annotation")[0], html)  # no source left before the MathML

    def test_katex_plugin_spans(self):
        html = '<p>Rescale <span class="katex-eq" data-katex-display="false">O_j = e^{m}</span> then</p>'
        self.assertIn("<math", tidy(html, "https://ex.com/", [], True))

    def test_prices_are_not_math_when_dollars_off(self):
        out = tidy(r"<p>Costs $5 and $10; rate \(r\).</p>", "https://ex.com/", [], True, dollars=False)
        self.assertIn("$5 and $10", out)
        self.assertEqual(out.count("<math"), 1)

    def test_html_comments_leave_no_text(self):
        from bs4 import BeautifulSoup

        from rssbuild.common import clean_html

        body = BeautifulSoup("<div><p>a</p><!--$!--><template></template><!--/$--><p>b</p></div>", "html.parser").div
        clean_html(body, "https://ex.com/")
        self.assertEqual("".join(str(c) for c in body.contents), "<p>a</p><p>b</p>")

    def test_feed_categories(self):
        (atom,) = feed_items(ATOM)
        self.assertEqual(atom.categories, ["CUDA", "Gaming"])

    def test_lazy_images_use_the_real_source(self):
        html = '<p>text</p><img src="data:image/svg+xml,%3Csvg%3E" data-src="/a.webp" alt="chart">'
        self.assertIn('src="https://ex.com/a.webp"', tidy(html, "https://ex.com/p", [], False))

    def test_feed_items_rss_and_atom(self):
        (rss,) = feed_items(RSS)
        self.assertEqual((rss.id, rss.link, rss.html), ("g1", "https://ex.com/p", "<p>full text</p>"))
        self.assertTrue(rss.published.startswith("2026-11-03T10:00:00"))
        (atom,) = feed_items(ATOM)
        self.assertEqual((atom.id, atom.title, atom.link, atom.html), ("tag:a", "Atom post", "https://ex.com/a", "<p>body</p>"))

    def test_existing_mathml_survives_cleanup(self):
        html = (
            '<p class="x">a <span class="katex"><math display="block"><semantics><mi mathvariant="bold">x</mi>'
            '<annotation encoding="application/x-tex">x</annotation></semantics></math>'
            '<span class="katex-html">x</span></span></p>'
        )
        out = tidy(html, "https://ex.com/", [], math=False)
        self.assertIn('<math display="block">', out)
        self.assertIn('mathvariant="bold"', out)
        self.assertNotIn("annotation", out)
        self.assertNotIn("katex-html", out)
        self.assertNotIn('class="x"', out)

    def test_reject_filters_titles_and_cached_entries(self):
        from unittest import mock

        from rssbuild.common import Entry
        from rssbuild.sites import Site, feed

        rss = b"""<?xml version="1.0"?><rss><channel>
<item><title>Introducing Gemini 9</title><link>https://ex.com/g</link><pubDate>Tue, 03 Nov 2026 10:00:00 GMT</pubDate><description>x</description></item>
</channel></rss>"""
        src = feed("t", "T", "https://ex.com/", "AI 实验室", "", "", Site("Lab", "https://ex.com/feed", reject=r"\bGemini\b"))
        old = Entry(
            id="old",
            title="介绍",
            title_en="Introducing Gemini 8",
            link="https://ex.com/o",
            published="2026-01-01",
            content="c",
            translated=True,
            author="Lab",
        )
        with mock.patch("rssbuild.sites.get", return_value=mock.Mock(content=rss)):
            cache = src.update({"old": old}, translate=False, log=lambda *_: None)
        self.assertEqual(cache, {})

    def test_paid_preview_detection(self):
        from rssbuild.common import is_paid_preview

        teaser = '<p>Intro</p><p class="button-wrapper"><a class="button primary" href="https://x.substack.com/p/a"><span>Read more</span></a></p>'
        self.assertTrue(is_paid_preview(teaser))
        self.assertFalse(is_paid_preview("<p>Read more about it <a href='x'>here</a>.</p>"))

    def test_chart_labels_translated_inside_exported_svg_only(self):
        from unittest import mock

        from rssbuild import sites

        html = (
            '<p>Growth</p><svg data-chart="1" viewBox="0 0 10 10"><text x="1">Growth since 2025</text>'
            "<text>4.6×</text><tspan>Other chips</tspan></svg>"
        )
        fake = {"Growth since 2025": "自 2025 年以来的增长", "Other chips": "其他芯片"}
        with mock.patch.object(sites, "translate_labels", side_effect=lambda labels: {k: fake[k] for k in labels}) as tl:
            out = sites.translate_chart_text(html)
        tl.assert_called_once_with(["Growth since 2025", "Other chips"])
        self.assertIn('<text x="1">自 2025 年以来的增长</text>', out)
        self.assertIn("<text>4.6×</text>", out)
        self.assertTrue(out.startswith("<p>Growth</p>"))

    def test_comments_dropped_and_cut_removes_the_tail(self):
        html = "<div><!-- wrapper --><p>Body</p><p>Legal Information and Disclosures</p><p>legal</p></div><p>more legal</p>"
        out = tidy(html, "https://ex.com/", [], math=False, cut=r"Legal Information and Disclosures")
        self.assertEqual(out, "<div><p>Body</p></div>")

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_wordpress_latex_images_become_mathml(self):
        html = '<p>Let <img src="https://s0.wp.com/latex.php?latex=x%5E2" alt="{x^2}" class="latex"> be \\(y\\).</p>'
        out = tidy(html, "https://ex.com/", [], math=True)
        self.assertEqual(out.count("<math"), 2)
        self.assertNotIn("latex.php", out)

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_distill_d_math(self):
        out = tidy("<p>x <d-math>a^2</d-math> and</p><d-math block>b</d-math>", "https://ex.com/", [], math=True)
        self.assertEqual(out.count("<math"), 2)
        self.assertIn('display="block"', out)

    def test_lmsys_index_json(self):
        import json
        from unittest import mock

        from rssbuild.sites import list_lmsys

        posts = [
            {"slug": "2026-11-27-sglang-intel", "title": 'SGLang on Intel & "Xeon"', "author": "A", "date": "November 27, 2026"},
            {"slug": "2023-03-30-vicuna", "title": "Vicuna", "date": "March 30, 2023"},
        ]
        page = f"<script>self.__next_f.push([1,{json.dumps(json.dumps(posts, separators=(',', ':')))}])</script>"
        with mock.patch("rssbuild.sites.get", return_value=mock.Mock(text=page)):
            items = list_lmsys(None)
        self.assertEqual(
            [i.link for i in items],
            ["https://www.lmsys.org/blog/2026-11-27-sglang-intel/", "https://www.lmsys.org/blog/2023-03-30-vicuna/"],
        )
        self.assertEqual(items[0].title, 'SGLang on Intel & "Xeon"')
        self.assertEqual(items[1].published[:10], "2023-03-30")


if __name__ == "__main__":
    unittest.main()
