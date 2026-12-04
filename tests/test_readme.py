import unittest

import build
from rssbuild.common import ROOT


class ReadmeTest(unittest.TestCase):
    def test_feed_tables_match_the_code(self):
        # Regenerate with: uv run build.py --readme
        for path, zh in (("README.md", False), ("README.zh-CN.md", True)):
            text = (ROOT / path).read_text("utf-8")
            self.assertEqual(text, build.readme_with_tables(text, zh), f"{path} is out of date: run build.py --readme")
