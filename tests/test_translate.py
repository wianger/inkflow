import json
import unittest
from unittest.mock import Mock, patch

from rssbuild import translate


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


class ApiRetryTest(unittest.TestCase):
    def reply(self, status, text="中文"):
        r = Mock(status_code=status, text="error")
        r.json.return_value = {"model": "m", "choices": [{"message": {"content": text}}]}
        r.raise_for_status.side_effect = None if status == 200 else Exception(f"HTTP {status}")
        return r

    def test_client_errors_fail_at_once_and_temporary_ones_are_retried(self):
        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "k"}), patch.object(translate.time, "sleep"):
            with patch.object(translate.niquests, "post", return_value=self.reply(401)) as post:
                with self.assertRaises(translate.TranslationError):
                    translate.translate_title("Hello")
            self.assertEqual(post.call_count, 1)
            with patch.object(
                translate.niquests, "post", side_effect=[self.reply(429), self.reply(503), self.reply(200)]
            ) as post:
                self.assertEqual(translate.translate_title("Hello"), "中文")
            self.assertEqual(post.call_count, 3)


if __name__ == "__main__":
    unittest.main()
