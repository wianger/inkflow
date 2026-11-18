import unittest

from rssbuild.youtube import description_html, player, short_url


class YouTubeTest(unittest.TestCase):
    def test_paragraphs_and_inline_links(self):
        html = description_html("Intro line\nsee https://example.com/a. now\n\nSecond <para>")
        self.assertEqual(
            html,
            '<p>Intro line<br>see <a href="https://example.com/a">example.com/a</a>. now</p><p>Second &lt;para&gt;</p>',
        )

    def test_clutter_becomes_lists(self):
        text = (
            "Summary.\n\nPart 1: https://youtu.be/abc\n\nhttps://x.com/me\n- Kit: https://shop.example/kit\n"
            "------\n#tag #more\n\nTimestamps:\n0:00 - Intro\n1:02:03 Outro"
        )
        html = description_html(text, "VID")
        self.assertEqual(
            html,
            '<p>Summary.</p>'
            '<ul><li><a href="https://youtu.be/abc">Part 1</a></li><li><a href="https://x.com/me">x.com/me</a></li>'
            '<li><a href="https://shop.example/kit">Kit</a></li></ul>'
            '<p>Timestamps:</p>'
            '<ul class="chapters" style="list-style:none;padding-left:0">'
            '<li><a href="https://www.youtube.com/watch?v=VID&amp;t=0s">0:00</a> Intro</li>'
            '<li><a href="https://www.youtube.com/watch?v=VID&amp;t=3723s">1:02:03</a> Outro</li></ul>',
        )

    def test_short_url(self):
        self.assertEqual(short_url("https://www.example.com/"), "example.com")
        self.assertEqual(short_url("https://example.com/" + "a" * 40), "example.com/" + "a" * 18 + "…")

    def test_player(self):
        self.assertIn("youtube-nocookie.com/embed/abc?playsinline=1", player("abc"))
        self.assertIn('width="560" height="315"', player("abc"))
        self.assertIn('width="315" height="560"', player("abc", vertical=True))


if __name__ == "__main__":
    unittest.main()
