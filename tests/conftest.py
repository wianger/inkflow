import shutil

import pytest

from rssbuild import dom

needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node renders formulas and charts")


def html(fragment: str) -> dom.Node:
    """Parse output HTML for assertions."""
    return dom.body(fragment)


def one(node: dom.Node | None, selector: str) -> dom.Node:
    """The first match, which must exist."""
    assert node is not None
    found = node.css_first(selector)
    assert found is not None, selector
    return found


def attr(node: dom.Node | None, name: str) -> str:
    assert node is not None
    value = node.attrs.get(name)
    assert value is not None, name
    return value
