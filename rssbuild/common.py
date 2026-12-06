from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from html import escape as html_escape
from pathlib import Path
from urllib.parse import urljoin
from xml.sax.saxutils import escape

import niquests

from .dom import Node, decode

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ARTICLE_DIR = DATA_DIR / "articles"
PUBLIC_DIR = ROOT / "public"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


@dataclass
class Entry:
    id: str
    title: str  # Chinese when translated, else the original
    link: str
    published: str  # ISO 8601
    content: str  # HTML; empty while the article has never been fetched successfully
    title_en: str = ""  # the original title, when `title` is a translation
    updated: str = ""  # ISO 8601: when `content` last changed
    translated: bool = False
    rev: int = 0  # processing revision; a site's `rev` above it reprocesses the entry
    author: str = ""
    fails: int = 0  # consecutive failed attempts
    retry_after: str = ""  # ISO 8601: don't try again before this
    excluded: str = ""  # why the article is left out for good (title rule, empty or too short)

    def failed(self) -> None:
        """Back off 1, 2, 4, 8, 14, 14, ... days after consecutive failures."""
        self.fails += 1
        wait = timedelta(days=min(2 ** (self.fails - 1), 14))
        self.retry_after = (datetime.now(UTC) + wait).replace(microsecond=0).isoformat()

    def waiting(self) -> bool:
        return bool(self.retry_after) and self.retry_after > now_iso()


def text_length(html: str) -> int:
    """Visible characters of an HTML fragment (markup, formulas and charts excluded)."""
    html = re.sub(r"<(math|svg|pre)\b.*?</\1>", "", html, flags=re.S)
    return len(re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", html)))


# Substack ends a paid post's free preview with a "Read more" button.
_SUBSTACK_PREVIEW = re.compile(r"<a[^>]*>\s*(?:<span[^>]*>\s*)?Read more\s*(?:</span>\s*)?</a>\s*(?:</p>|</div>)*\s*$", re.I)


def is_paid_preview(html: str) -> bool:
    return bool(_SUBSTACK_PREVIEW.search(html.strip())) or 'class="paywall' in html


def session() -> niquests.Session:
    s = niquests.Session()
    s.headers["User-Agent"] = UA
    return s


class NotArticle(LookupError):
    """The page is there but holds no article worth publishing (a stub, an
    abstract, a retired post): leaving it out is final, not a failure."""


class HTTPError(RuntimeError):
    def __init__(self, status: int, url: str):
        super().__init__(f"HTTP {status} for {url}")
        self.status = status


def get(s: niquests.Session, url: str, tries: int = 3, **kw) -> niquests.Response:
    """GET, retrying only what may pass on its own: network errors, 429 and 5xx."""
    last: Exception | None = None
    for i in range(tries):
        try:
            r = s.get(url, timeout=30, **kw)
            status = r.status_code or 0
            if status == 200:
                return r
            last = HTTPError(status, url)
            if status != 429 and status < 500:
                break
        except niquests.RequestException as e:
            last = e
        if i < tries - 1:
            time.sleep(2 * (i + 1))
    assert last is not None
    raise last


# --- cache: data/articles/<feed>/<hash of id>.json, one file per article -----------


def _entry_path(feed: str, entry_id: str) -> Path:
    return ARTICLE_DIR / feed / (hashlib.sha1(entry_id.encode()).hexdigest()[:16] + ".json")


def _dump(e: Entry) -> str:
    return json.dumps(asdict(e), ensure_ascii=False, indent=1) + "\n"


def load_cache(feed: str) -> dict[str, Entry]:
    out = {}
    for p in sorted((ARTICLE_DIR / feed).glob("*.json")):
        e = Entry(**json.loads(p.read_text("utf-8")))
        out[e.id] = e
    return out


def save_cache(feed: str, entries: dict[str, Entry]) -> None:
    """Write the entries whose file changed; delete files of removed entries."""
    keep = set()
    for e in entries.values():
        p = _entry_path(feed, e.id)
        keep.add(p)
        text = _dump(e)
        if not p.exists() or p.read_text("utf-8") != text:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, "utf-8")
    for p in (ARTICLE_DIR / feed).glob("*.json"):
        if p not in keep:
            p.unlink()


# --- build report (GitHub Actions job summary) ----------------------------------------


@dataclass
class FeedReport:
    new: int = 0
    failed: list[tuple[str, str]] = field(default_factory=list)  # (url, error)
    listing_error: str = ""


class Report:
    def __init__(self) -> None:
        self.feeds: dict[str, FeedReport] = {}
        self.models: set[str] = set()  # model names the translation API answered with
        self.problem = ""  # something that stopped the whole run
        self._lock = threading.Lock()

    def _get(self, feed: str) -> FeedReport:
        return self.feeds.setdefault(feed, FeedReport())

    def ok(self, feed: str) -> None:
        with self._lock:
            self._get(feed).new += 1

    def fail(self, feed: str, url: str, error: str) -> None:
        with self._lock:
            self._get(feed).failed.append((url, error))

    def listing_failed(self, feed: str, error: str) -> None:
        with self._lock:
            self._get(feed).listing_error = error

    def model(self, name: str) -> None:
        with self._lock:
            self.models.add(name)

    def markdown(self, counts: dict[str, int]) -> str:
        new = sum(r.new for r in self.feeds.values())
        failed = sum(len(r.failed) for r in self.feeds.values())
        broken = [n for n, r in self.feeds.items() if r.listing_error]
        lines = (
            ["## 墨流 Inkflow build", ""]
            + ([f"> **{self.problem}**", ""] if self.problem else [])
            + [
                f"{new} new or updated articles, {failed} failed, {len(broken)} sources not reachable. "
                f"Translation model: {', '.join(sorted(self.models)) or '—'}.",
                "",
                "| Feed | Articles | New | Failed |",
                "|---|---:|---:|---:|",
            ]
        )
        for name, n in counts.items():
            r = self.feeds.get(name, FeedReport())
            failed_cell = "listing: " + r.listing_error[:80] if r.listing_error else (str(len(r.failed)) if r.failed else "")
            lines.append(f"| {name} | {n} | {r.new or ''} | {failed_cell} |")
        if failed:
            lines += ["", "### Failed articles (retried later, with backoff)", ""]
            for name, r in self.feeds.items():
                for url, err in r.failed:
                    lines.append(f"- **{name}** {url}: {err[:200]}")
        return "\n".join(lines) + "\n"


REPORT = Report()


# --- HTML -------------------------------------------------------------------------

KEEP_ATTRS = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan"},
}


def clean_html(root: Node, base_url: str) -> None:
    """Strip site chrome from an article body in place: scripts, buttons,
    inline SVG icons, styling attributes; make URLs absolute."""
    # Comments (e.g. React's <!--$!--> streaming markers) would leave text behind.
    for c in [n for n in root.traverse(include_text=True) if n.is_comment_node]:
        c.decompose()
    for t in root.css("script, style, button, svg, noscript, iframe, form, input, template"):
        if t.parent is not None:  # not inside one removed already
            t.decompose()
    for pre in root.css("pre"):
        pre.inner_html = f"<code>{html_escape(pre.text(deep=True), quote=False)}</code>"
    for t in root.traverse(include_text=False):
        attrs = t.attrs
        if t.tag == "img":
            src = attrs.get("src") or ""
            if not src or src.startswith("data:"):  # lazy loading: a blank placeholder until scrolled to
                src = attrs.get("data-src") or attrs.get("data-lazy-src") or src
            if src:
                attrs["src"] = src
        allowed = KEEP_ATTRS.get(t.tag, set()) if t.mem_id != root.mem_id else set()
        for k in [k for k in attrs.keys() if k not in allowed]:
            del attrs[k]
        for attr in ("href", "src"):
            if attrs.get(attr):
                attrs[attr] = urljoin(base_url, attrs[attr])


def page_html(r: niquests.Response) -> str:
    """A fetched page as text, in its declared charset."""
    return decode(r.content or b"", r.headers.get("content-type"))


def _attr(value: str) -> str:
    """Text for a double-quoted XML attribute."""
    return escape(value, {'"': "&quot;"})


def write_atom(path: Path, *, title: str, site: str, self_url: str, entries: list[Entry]) -> None:
    updated = max((e.updated or e.published for e in entries), default=now_iso())
    parts = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<feed xmlns="http://www.w3.org/2005/Atom">',
        f"<title>{escape(title)}</title>",
        f'<link href="{_attr(site)}"/>',
        f'<link rel="self" href="{_attr(self_url)}"/>',
        f"<id>{escape(self_url)}</id>",
        f"<updated>{updated}</updated>",
    ]
    for e in entries:
        content = e.content
        if e.title_en:  # the original title heads the article, linked to it
            content = f'<p class="inkflow-original"><a href="{_attr(e.link)}">{escape(e.title_en)}</a></p>' + content
        parts += [
            "<entry>",
            f"<title>{escape(e.title)}</title>",
            f'<link href="{_attr(e.link)}"/>',
            f"<id>{escape(e.id)}</id>",
            f"<published>{e.published}</published>",
            f"<updated>{e.updated or e.published}</updated>",
            f"<author><name>{escape(e.author)}</name></author>" if e.author else "",
            f'<content type="html">{escape(content)}</content>',
            "</entry>",
        ]
    parts.append("</feed>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(p for p in parts if p), "utf-8")
