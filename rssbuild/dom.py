"""HTML trees (selectolax / Lexbor: an HTML5 parser).

Lexbor copies a node when it is inserted elsewhere, so the helpers here build
new markup as a string and swap it in, rather than moving nodes around.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from selectolax.lexbor import LexborHTMLParser, LexborNode

Node = LexborNode

_META_CHARSET = re.compile(rb"""<meta[^>]+charset=["']?([\w-]+)""", re.I)


def decode(content: bytes, header: str | None = None) -> str:
    """Page bytes -> text: the charset from the Content-Type header, else from
    the page's <meta>, else UTF-8."""
    charset = None
    if header and (m := re.search(r"charset=([\w-]+)", header, re.I)):
        charset = m[1]
    elif m := _META_CHARSET.search(content[:4096]):
        charset = m[1].decode()
    try:
        return content.decode(charset or "utf-8", "replace")
    except LookupError:
        return content.decode("utf-8", "replace")


def parse(html: str) -> LexborHTMLParser:
    return LexborHTMLParser(html)


def body(html: str) -> Node:
    """A fragment's container (its <body>)."""
    b = LexborHTMLParser(html).body
    assert b is not None
    return b


def text(node: Node | None) -> str:
    """Visible text, whitespace collapsed."""
    return " ".join(node.text(separator=" ").split()) if node is not None else ""


def children(node: Node) -> list[Node]:
    """Direct children, text and comments included."""
    return list(node.iter(include_text=True))


def elements(node: Node) -> list[Node]:
    return list(node.iter(include_text=False))


def descendants(node: Node) -> Iterable[Node]:
    """Element descendants in document order (the node itself excluded)."""
    it = node.traverse(include_text=False)
    next(it, None)
    return it


def is_inside(node: Node, ancestor: Node) -> bool:
    p = node.parent
    while p is not None:
        if p.mem_id == ancestor.mem_id:
            return True
        p = p.parent
    return False


def outermost(nodes: list[Node]) -> list[Node]:
    """Drop nodes nested inside another node of the list."""
    ids = {n.mem_id for n in nodes}
    out = []
    for n in nodes:
        p = n.parent
        while p is not None and p.mem_id not in ids:
            p = p.parent
        if p is None:
            out.append(n)
    return out


def insert_html_before(node: Node, html: str) -> None:
    for c in children(body(html)):
        node.insert_before(c)


def replace_html(node: Node, html: str) -> None:
    insert_html_before(node, html)
    node.decompose()


def prepend_html(node: Node, html: str) -> None:
    first = node.child
    if first is None:
        node.inner_html = html
    else:
        insert_html_before(first, html)


def remove_following(mark: Node, root: Node) -> None:
    """Remove `mark` and everything after it in document order, up to the end of `root`."""
    n = mark
    while n is not None and n.mem_id != root.mem_id:
        sib = n.next
        while sib is not None:
            nxt = sib.next
            sib.decompose()
            sib = nxt
        n = n.parent
    mark.decompose()


def order(root: Node) -> dict[int, int]:
    """Document position of every element under `root` (by mem_id)."""
    return {n.mem_id: i for i, n in enumerate(root.traverse(include_text=False))}
