from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin
from xml.sax.saxutils import escape

import requests
from bs4 import BeautifulSoup, Comment, Tag

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PUBLIC_DIR = ROOT / "public"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)


@dataclass
class Entry:
    id: str
    title: str
    link: str
    published: str  # ISO 8601
    content: str  # HTML
    summary: str = ""
    translated: bool = False
    rev: int = 0  # processing revision, for sources that upgrade cached entries
    author: str = ""  # shown as the byline; used where one feed mixes several authors


def text_length(html: str) -> int:
    """Visible characters of an HTML fragment (markup, formulas and charts excluded)."""
    html = re.sub(r"<(math|svg|pre)\b.*?</\1>", "", html, flags=re.S)
    return len(re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", html)))


# Substack ends a paid post's free preview with a "Read more" button.
_SUBSTACK_PREVIEW = re.compile(r"<a[^>]*>\s*(?:<span[^>]*>\s*)?Read more\s*(?:</span>\s*)?</a>\s*(?:</p>|</div>)*\s*$", re.I)


def is_paid_preview(html: str) -> bool:
    return bool(_SUBSTACK_PREVIEW.search(html.strip())) or 'class="paywall' in html


def session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = UA
    return s


def get(s: requests.Session, url: str, tries: int = 3, **kw) -> requests.Response:
    last = None
    for i in range(tries):
        try:
            r = s.get(url, timeout=30, **kw)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code} for {url}")
        except requests.RequestException as e:
            last = e
        time.sleep(2 * (i + 1))
    raise last  # type: ignore[misc]


def load_cache(name: str) -> dict[str, Entry]:
    p = DATA_DIR / f"{name}.json"
    if not p.exists():
        return {}
    return {k: Entry(**v) for k, v in json.loads(p.read_text("utf-8")).items()}


def save_cache(name: str, entries: dict[str, Entry]) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    p = DATA_DIR / f"{name}.json"
    data = {k: asdict(v) for k, v in sorted(entries.items(), key=lambda kv: kv[1].published, reverse=True)}
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")


KEEP_ATTRS = {"a": {"href", "title"}, "img": {"src", "alt", "title", "width", "height"}, "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"}}


def clean_html(root: Tag, base_url: str) -> None:
    """Strip site chrome from an article body in place: scripts, buttons,
    inline SVG icons, styling attributes; make URLs absolute."""
    # Comments (e.g. React's <!--$!--> streaming markers): str() of a Comment
    # drops the <!-- --> and would leave "$!" in the text.
    for c in root.find_all(string=lambda t: isinstance(t, Comment)):
        c.extract()
    for t in root.find_all(["script", "style", "button", "svg", "noscript", "iframe", "form", "input", "template"]):
        t.decompose()
    for pre in root.find_all("pre"):
        code_text = pre.get_text()
        pre.clear()
        code = BeautifulSoup("", "html.parser").new_tag("code")
        code.string = code_text
        pre.append(code)
        pre.attrs = {}
    for t in root.find_all(True):
        if t.name == "img":
            src = t.get("src", "")
            if not src or src.startswith("data:"):  # lazy loading: a blank placeholder until scrolled to
                src = t.get("data-src") or t.get("data-lazy-src") or src
            if src:
                t["src"] = src
        allowed = KEEP_ATTRS.get(t.name, set())
        t.attrs = {k: v for k, v in t.attrs.items() if k in allowed}
        for attr in ("href", "src"):
            if t.get(attr):
                t[attr] = urljoin(base_url, t[attr])
    if root.name:
        root.attrs = {}


def write_atom(path: Path, *, title: str, site: str, self_url: str, entries: list[Entry], subtitle: str = "") -> None:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    updated = entries[0].published if entries else now
    parts = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<feed xmlns="http://www.w3.org/2005/Atom">',
        f"<title>{escape(title)}</title>",
        f"<subtitle>{escape(subtitle)}</subtitle>" if subtitle else "",
        f'<link href="{escape(site)}"/>',
        f'<link rel="self" href="{escape(self_url)}"/>',
        f"<id>{escape(self_url)}</id>",
        f"<updated>{updated}</updated>",
    ]
    for e in entries:
        parts += [
            "<entry>",
            f"<title>{escape(e.title)}</title>",
            f'<link href="{escape(e.link)}"/>',
            f"<id>{escape(e.id)}</id>",
            f"<published>{e.published}</published>",
            f"<updated>{e.published}</updated>",
            f"<author><name>{escape(e.author)}</name></author>" if e.author else "",
            f'<summary type="html">{escape(e.summary)}</summary>' if e.summary else "",
            f'<content type="html">{escape(e.content)}</content>',
            "</entry>",
        ]
    parts.append("</feed>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(p for p in parts if p), "utf-8")
