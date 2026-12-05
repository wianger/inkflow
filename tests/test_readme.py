import pytest

import build
from rssbuild.common import ROOT


@pytest.mark.parametrize(("path", "zh"), [("README.md", False), ("README.zh-CN.md", True)])
def test_feed_tables_match_the_code(path, zh):
    text = (ROOT / path).read_text("utf-8")
    assert text == build.readme_with_tables(text, zh), f"{path} is out of date: run build.py --readme"
