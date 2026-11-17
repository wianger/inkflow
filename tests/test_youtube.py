import unittest

from rssbuild.youtube import description_html, player


class YouTubeTest(unittest.TestCase):
    def test_description_paragraphs_and_links(self):
        html = description_html("Intro line\nhttps://example.com/a.\n\nSecond <para>")
        self.assertEqual(
            html,
            '<p>Intro line<br><a href="https://example.com/a">https://example.com/a</a>.</p><p>Second &lt;para&gt;</p>',
        )

    def test_player(self):
        self.assertIn("youtube-nocookie.com/embed/abc?playsinline=1", player("abc"))
        self.assertIn('width="560" height="315"', player("abc"))
        self.assertIn('width="315" height="560"', player("abc", vertical=True))


if __name__ == "__main__":
    unittest.main()
