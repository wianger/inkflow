"""Every feed: where its articles come from, how they are cleaned, and the one
pipeline that fetches, translates and caches them.

A site lists its articles through its RSS/Atom feed or, without one, a lister
function. The body comes from the feed, from the article page (`selector` or
`extract`), from a headless browser (`snapshot`), or from a site-specific
`fetch`. Math: LaTeX (MathJax-style, WordPress latex.php images, KaTeX plugin
spans, Distill <d-math>) is rendered to MathML; MathML already in the page is
kept.
"""

from __future__ import annotations

import json
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import escape
from urllib.parse import urljoin

from . import dom, openai
from .common import REPORT, Entry, NotArticle, clean_html, get, is_paid_preview, now_iso, page_html, session, text_length
from .mathml import render_math
from .openai import svg_markup
from .translate import GLOSSARIES, translate_article, translate_labels

CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
ATOM = "{http://www.w3.org/2005/Atom}"

# Substack page chrome.
SUBSTACK_DROP = [
    ".subscription-widget-wrap",
    ".subscription-widget",
    ".subscribe-widget",
    ".button-wrapper",
    ".captioned-button-wrap",
    ".image-link-expand",
    ".post-ufi",
    ".share-dialog",
    "source",
]
PARALLEL_ARTICLES = 2  # per feed; each article's translation is itself parallel

# Always dropped: KaTeX's visual HTML (its <math> twin is kept), heading anchors.
COMMON_DROP = [".katex-html", "a.anchor", "a.headerlink", "a.heading-anchor"]

# Feed groups: subscribe page sections, OPML folders, translation glossaries.
GROUPS = {
    "AI 实验室": "AI labs",
    "研究者博客": "Researchers' blogs",
    "GPU 与加速器": "GPUs and accelerators",
    "播客文字稿": "Podcast transcripts",
    "投资": "Investing",
}


@dataclass
class Item:
    id: str
    title: str = ""  # filled from the page when the lister doesn't know it
    link: str = ""
    published: str = ""  # likewise
    html: str = ""
    categories: list[str] = field(default_factory=list)


@dataclass
class Site:
    author: str
    feed: str | None = None
    lister: Callable[[object], list[Item]] | None = None  # for sites without a feed
    limit: int | None = 10  # only the newest N listed items are considered (None: all)
    selector: str | None = None  # take the body from the article page: the largest match
    extract: Callable[[dom.Node], str | None] | None = None  # the body from the article page, custom
    fetch: Callable[[object, Item], str] | None = None  # the finished body, site-specific (no tidy)
    date: str | None = None  # selector where the page writes its date, when it has no date markup
    accept: str | None = None  # regex the link must match
    category: str | None = None  # regex one of the item's feed categories must fully match
    reject: str | None = None  # regex on the original title: announcements, sponsored posts, reposts
    min_chars: int = 0  # articles with less text (original, before translation) are left out
    snapshot: str | None = None  # selector of script-drawn figures: render the page and screenshot them
    snapshot_svg: bool = False  # export single-SVG figures as SVG (vector, translatable labels) instead
    rev: int = 0  # bump to rebuild this site's cached entries
    math: bool = False  # render LaTeX in the text
    dollars: bool = False  # with math: `$...$` is inline math too (off: sites that write prices)
    translate: bool = True  # False for sites already in Chinese
    drop: list[str] = field(default_factory=list)
    cut: str | None = None  # regex: a block whose whole text matches it, and everything after, is removed


# --- feeds and pages ------------------------------------------------------------------


def _date(text: str) -> str:
    """RFC 822 or ISO 8601 -> ISO 8601; "" when missing or unreadable (one bad
    date must not fail the whole feed)."""
    text = text.strip()
    try:
        return parsedate_to_datetime(text).isoformat()
    except TypeError, ValueError:
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).isoformat()
    except ValueError:
        return ""


def _parse_xml(content: bytes) -> ET.Element:
    try:
        return ET.fromstring(content)
    except ET.ParseError:
        # Common breakage: a bare "&", control characters. Repair and try once more.
        text = content.decode("utf-8", "replace")
        text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
        text = re.sub(r"&(?!#\d+;|#x[0-9a-fA-F]+;|\w+;)", "&amp;", text)
        return ET.fromstring(text.encode())


def feed_items(content: bytes) -> list[Item]:
    """RSS 2.0 or Atom -> items, newest first as the feed lists them."""
    root = _parse_xml(content)
    items = []
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        items.append(
            Item(
                id=(it.findtext("guid") or link).strip(),
                title=(it.findtext("title") or "").strip(),
                link=link,
                published=_date(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date") or ""),
                html=it.findtext(CONTENT) or it.findtext("description") or "",
                categories=[(c.text or "").strip() for c in it.findall("category")],
            )
        )
    for it in root.iter(f"{ATOM}entry"):
        link_el = it.find(f"{ATOM}link[@rel='alternate']")
        if link_el is None:
            link_el = it.find(f"{ATOM}link")
        link = link_el.get("href", "") if link_el is not None else ""
        body = it.find(f"{ATOM}content")
        if body is None:
            body = it.find(f"{ATOM}summary")
        items.append(
            Item(
                id=(it.findtext(f"{ATOM}id") or link).strip(),
                title="".join(title_el.itertext()).strip() if (title_el := it.find(f"{ATOM}title")) is not None else "",
                link=link,
                published=_date(it.findtext(f"{ATOM}published") or it.findtext(f"{ATOM}updated") or ""),
                html=(body.text or "") if body is not None else "",
                categories=[c.get("term", "").strip() for c in it.findall(f"{ATOM}category")],
            )
        )
    return items


_MONTH_DATE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2}),? (20\d\d)\b")
_CN_DATE = re.compile(r"(20\d\d)年(\d{1,2})月(\d{1,2})日?")


def page_date(text: str) -> str | None:
    """First "Mon D, YYYY" or "YYYY年M月D日" in the text, as ISO 8601 (UTC)."""
    m, cn = _MONTH_DATE.search(text), _CN_DATE.search(text)
    if cn and (not m or cn.start() < m.start()):
        d = datetime(*map(int, cn.groups()), tzinfo=UTC)
    elif m:
        d = datetime.strptime(" ".join(m.groups()), "%b %d %Y").replace(tzinfo=UTC)
    else:
        return None
    return d.isoformat()


def published_on(page: dom.Node, date_selector: str | None = None) -> str | None:
    """A page's publication date: machine-readable markup first, then the
    first date written out in `date_selector` (or anywhere on the page)."""
    meta = page.css_first('meta[property="article:published_time"]') or page.css_first('meta[itemprop="datePublished"]')
    if meta is not None and (c := meta.attrs.get("content")):
        if d := (_date(c) if "T" in c else page_date(c.replace("-", "年", 1).replace("-", "月", 1))):
            return d
    m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', page.html or "")
    if m and (d := _date(m.group(1))):
        return d
    t = page.css_first("time[datetime]") if not date_selector else None
    m = re.search(r"(20\d\d)-(\d\d)-(\d\d)", t.attrs.get("datetime") or "") if t is not None else None
    if m:
        return datetime(*map(int, m.groups()), tzinfo=UTC).isoformat()
    scope = page.css_first(date_selector) if date_selector else None
    return page_date(dom.text(scope or page))


def select_body(page: dom.Node, selector: str) -> str | None:
    """The largest block matching `selector`."""
    found = page.css(selector)
    return max(found, key=lambda n: len(n.text())).inner_html if found else None


def fetch_page(s, site: Site, it: Item) -> str:
    """The article body from its page; fills in the item's title and date if
    the listing didn't have them. Some sites answer the first request with a
    403 or a stub that sets a cookie, so a missing body is retried."""
    last: Exception = LookupError("no body")
    for attempt in range(3):
        if attempt:
            time.sleep(2 * attempt)
        try:
            page = dom.parse(page_html(get(s, it.link))).root
        except Exception as e:
            last = e
            continue
        assert page is not None
        body = site.extract(page) if site.extract else select_body(page, site.selector or "body")
        if body is None:
            last = LookupError(f"no {site.selector!r} on the page")
            continue
        if not it.title:
            og = page.css_first('meta[property="og:title"]')
            it.title = ((og.attrs.get("content") if og is not None else None) or dom.text(page.css_first("title"))).strip()
            if not it.title:
                raise LookupError("no title on the page")
        if not it.published:
            it.published = published_on(page, site.date) or ""
            if not it.published:
                raise LookupError("no publication date on the page")
        return body
    raise last


# --- cleanup --------------------------------------------------------------------------


def latex_images_to_tex(root: dom.Node) -> None:
    """WordPress renders $latex ...$ as <img src=".../latex.php?..." alt="TeX">."""
    for img in root.css('img[src*="latex.php"]'):
        tex = img.attrs.get("alt") or ""
        display = "displaymath" in (img.attrs.get("class") or "").split() or "\\displaystyle" in tex
        img.replace_with(f"\\[{tex}\\]" if display else f"\\({tex}\\)")
    # Distill-style <d-math block>…</d-math> (Transformer Circuits).
    for dm in root.css("d-math"):
        tex = dm.text()
        dm.replace_with(f"\\[{tex}\\]" if "block" in dm.attrs else f"\\({tex}\\)")
    # WordPress KaTeX plugin: <span class="katex-eq" data-katex-display="false">TeX</span> (Colfax).
    for sp in root.css("span.katex-eq"):
        tex = sp.text()
        sp.replace_with(f"\\[{tex}\\]" if sp.attrs.get("data-katex-display") == "true" else f"\\({tex}\\)")


_STASH = re.compile(r"\ue000(\d+)\ue001")  # private-use characters: never in a page


def tidy(html: str, base_url: str, drop: list[str], math: bool, cut: str | None = None, dollars: bool = False) -> str:
    root = dom.body(html)
    for c in [n for n in root.traverse(include_text=True) if n.is_comment_node]:
        c.decompose()
    for sel in COMMON_DROP + drop:
        for n in root.css(sel):
            if n.parent is not None:
                n.decompose()
    if cut:
        mark = next((n for n in root.css("p, h1, h2, h3, h4, div") if re.fullmatch(cut, dom.text(n))), None)
        if mark is not None:
            dom.remove_following(mark, root)
    if math:
        latex_images_to_tex(root)
    # clean_html strips attributes, which MathML and charts need: keep them aside.
    kept: list[str] = []
    for m in root.css("math"):
        for a in m.css("annotation"):
            a.decompose()
        kept.append(m.html or "")
        m.replace_with(f"\ue000{len(kept) - 1}\ue001")
    for svg in root.css("svg[data-chart]"):  # exported chart (snapshots.py)
        kept.append(svg_markup(svg))
        svg.replace_with(f"\ue000{len(kept) - 1}\ue001")
    clean_html(root, base_url)
    out = root.inner_html or ""
    if math:
        out = render_math(out, dollars)
    out = _STASH.sub(lambda m: kept[int(m.group(1))], out)
    # Empty wrappers left behind by removed chrome.
    return re.sub(r"<(div|span|p)>\s*</\1>", "", out)


_SVG_TEXT = re.compile(r"(<(text|tspan)\b[^>]*>)([^<]*[A-Za-z]{2,}[^<]*)(</\2>)")


def translate_chart_text(html: str) -> str:
    """Translate the labels inside exported charts (translate_html leaves SVG alone)."""
    charts = re.findall(r"<svg\b[^>]*data-chart[^>]*>.*?</svg>", html, flags=re.S)
    labels = sorted({m.group(3).strip() for c in charts for m in _SVG_TEXT.finditer(c)})
    if not labels:
        return html
    zh = translate_labels(labels)

    def fix(chart: re.Match) -> str:
        return _SVG_TEXT.sub(
            lambda m: m.group(1) + escape(zh.get(m.group(3).strip(), m.group(3)), quote=False) + m.group(4), chart.group(0)
        )

    return re.sub(r"<svg\b[^>]*data-chart[^>]*>.*?</svg>", fix, html, flags=re.S)


# --- the pipeline ------------------------------------------------------------------------


@dataclass
class Feed:
    name: str
    title: str
    home: str
    group: str
    desc: str  # one line, Chinese (subscribe page, README)
    desc_en: str  # one line, English (README)
    site: Site

    def ready(self, e: Entry, translate: bool) -> bool:
        """Published in the feed. Translated sources hold entries back until they
        are translated: readers keep the first version they see."""
        return bool(e.content) and not e.excluded and (e.translated or not translate or not self.site.translate)

    def _done(self, e: Entry | None, translate: bool) -> bool:
        """Nothing left to do (until the site's `rev` changes)."""
        return bool(e and e.rev >= self.site.rev and (e.excluded or self.ready(e, translate)))

    def list_items(self, s) -> list[Item]:
        site = self.site
        if site.lister:
            items = site.lister(s)
        else:
            assert site.feed, f"{self.name}: a Site needs a feed or a lister"
            items = feed_items(get(s, site.feed).content or b"")
        if site.accept:
            items = [i for i in items if re.search(site.accept, i.link)]
        if site.category:
            items = [i for i in items if any(re.fullmatch(site.category, c) for c in i.categories)]
        if site.reject:
            items = [i for i in items if not re.search(site.reject, i.title)]
        return items[: site.limit] if site.limit else items

    def update(self, cache: dict[str, Entry], translate: bool = True, max_new: int = 40, log=print) -> dict[str, Entry]:
        site, s = self.site, session()
        try:
            items = self.list_items(s)
        except Exception as ex:  # one broken site shouldn't stop the others
            log(f"[{self.name}] FAILED listing: {ex}")
            REPORT.listing_failed(self.name, str(ex))
            return cache
        if site.reject:  # drop entries cached before the rule existed
            for k, e in list(cache.items()):
                if e.content and re.search(site.reject, e.title_en or e.title):
                    del cache[k]
        todo = []
        for it in items:
            if is_paid_preview(it.html):  # paid post: only a teaser in the feed
                cache.pop(it.id, None)
                continue
            e = cache.get(it.id)
            if not self._done(e, translate) and not (e and e.waiting()):
                todo.append(it)
        if all(it.published for it in todo):
            todo.sort(key=lambda it: it.published, reverse=True)
        todo = todo[:max_new]
        log(f"[{self.name}] {len(todo)} articles to process")
        todo = self._render_snapshots(todo, cache, log)
        lock = threading.Lock()

        def work(it: Item) -> None:
            try:
                body, title, title_en = self.process(s, it, translate)
            except NotArticle as ex:  # final: never retried, not a failure
                log(f"[{self.name}] left out {it.link}: {ex}")
                with lock:
                    cache[it.id] = Entry(
                        id=it.id, title=it.title, link=it.link, published=it.published, content="", excluded=str(ex), rev=site.rev
                    )
                return
            except Exception as ex:
                log(f"[{self.name}] FAILED {it.link}: {type(ex).__name__}: {ex}")
                with lock:
                    self._failed(cache, it, f"{type(ex).__name__}: {ex}")
                return
            with lock:
                prev = cache.get(it.id)
                cache[it.id] = Entry(
                    id=it.id,
                    title=title,
                    title_en=title_en,
                    link=it.link,
                    # A feed item without a date: first seen, kept on later updates.
                    published=it.published or (prev.published if prev and prev.published else now_iso()),
                    content=body,
                    updated=prev.updated if prev and prev.content == body else now_iso(),
                    translated=translate and site.translate,
                    rev=site.rev,
                    author=site.author,
                )
            REPORT.ok(self.name)
            log(f"[{self.name}] {it.published[:10]} {title}")

        with ThreadPoolExecutor(PARALLEL_ARTICLES) as pool:
            list(pool.map(work, todo))
        return cache

    def process(self, s, it: Item, translate: bool) -> tuple[str, str, str]:
        """(body, title, original title) of one article. Raises NotArticle when it
        is to be left out: title rejected (some titles are only known from the
        page), no body, or too short. Length is checked before translating."""
        site = self.site
        if site.fetch:
            body = site.fetch(s, it)
        else:
            if site.snapshot:
                raw = it.html  # rendered with snapshots by _render_snapshots
            elif site.selector or site.extract:
                raw = fetch_page(s, site, it)
            else:
                raw = it.html
            body = tidy(raw, it.link, site.drop, site.math, site.cut, site.dollars)
        if site.reject and re.search(site.reject, it.title):
            raise NotArticle("title matches the reject rule")
        n = text_length(body)
        if n < 200:
            raise NotArticle("article body is (nearly) empty")
        if n < site.min_chars:
            raise NotArticle(f"too short: {n} < {site.min_chars} characters")
        if not (translate and site.translate):
            return body, it.title, ""
        title_zh, body = translate_article(it.title, body, GLOSSARIES.get(self.group, ""))
        return translate_chart_text(body), title_zh, it.title

    def _failed(self, cache: dict[str, Entry], it: Item, error: str) -> None:
        e = cache.get(it.id) or Entry(id=it.id, title=it.title, link=it.link, published=it.published, content="")
        e.failed()
        cache[it.id] = e
        REPORT.fail(self.name, it.link, error)

    def _render_snapshots(self, todo: list[Item], cache: dict[str, Entry], log) -> list[Item]:
        """Fetch a snapshot site's articles through a browser, one at a time
        (Playwright's sync API is single-threaded)."""
        if not (self.site.snapshot and todo):
            return todo
        from .snapshots import Snapshotter

        ok = []
        shooter = Snapshotter()
        try:
            for it in todo:
                try:
                    it.html = shooter.render(
                        it.link, self.site.selector or "body", self.site.snapshot, self.name, svg=self.site.snapshot_svg
                    )
                    ok.append(it)
                except Exception as ex:
                    log(f"[{self.name}] FAILED rendering {it.link}: {ex}")
                    self._failed(cache, it, f"rendering: {ex}")
        finally:
            shooter.close()
        return ok


# --- listers and extractors for sites without a feed ---------------------------------------


def list_page(index: str, link_prefix: str) -> Callable[[object], list[Item]]:
    """Links under `link_prefix` on an index page, newest first as listed. Title,
    date and body come from each article page (Site.selector, Site.date)."""

    def lister(s) -> list[Item]:
        listing = dom.parse(page_html(get(s, index)))
        links: list[str] = []
        for a in listing.css(f'a[href*="{link_prefix}"]'):
            url = urljoin(index, a.attrs.get("href") or "").split("#")[0]
            if url.split(link_prefix, 1)[-1].strip("/") and url.rstrip("/") != index.rstrip("/") and url not in links:
                links.append(url)
        return [Item(id=url, link=url) for url in links]

    return lister


def list_lmsys(s) -> list[Item]:
    """LMSYS has no feed; its Next.js blog index embeds every post's slug,
    title and date as JSON (the <a> links there point at image folders)."""
    index = "https://www.lmsys.org/blog/"
    chunks = re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', page_html(get(s, index)))
    text = "".join(json.loads(c) for c in chunks)  # each chunk is a JS string literal holding JSON
    items: list[Item] = []
    for m in re.finditer(r'"slug":"([^"]+)","title":("(?:[^"\\]|\\.)*")(?:(?!"slug").){0,2000}?"date":"([^"]+)"', text):
        slug, title, date = m.groups()
        url = urljoin(index, slug + "/")
        published = page_date(date)
        if published and all(i.id != url for i in items):
            items.append(Item(id=url, title=json.loads(title), link=url, published=published))
    items.sort(key=lambda i: i.published, reverse=True)
    return items


_ANTHROPIC = "https://www.anthropic.com"
_ANTHROPIC_PATH = re.compile(r"^/research/(?!team/)[a-z0-9][a-z0-9-]*$")


def list_anthropic(s) -> list[Item]:
    """Anthropic research and engineering posts (no official feed): the index
    pages (newest posts) first, then the sitemap by lastmod."""
    href = re.compile(r'href="(/research/[a-z0-9][a-z0-9-]*)"')
    paths: list[str] = []
    for page in (_ANTHROPIC + "/research", _ANTHROPIC + "/engineering"):
        for p in href.findall(page_html(get(s, page))):
            if _ANTHROPIC_PATH.match(p) and p not in paths:
                paths.append(p)
    locs = re.findall(
        r"<loc>https://www\.anthropic\.com(/research/[^<]+)</loc>\s*(?:<lastmod>([^<]+)</lastmod>)?",
        page_html(get(s, _ANTHROPIC + "/sitemap.xml")),
    )
    for p, _ in sorted(locs, key=lambda x: x[1] or "", reverse=True):
        if _ANTHROPIC_PATH.match(p) and p not in paths:
            paths.append(p)
    return [Item(id=_ANTHROPIC + p, link=_ANTHROPIC + p) for p in paths]


def anthropic_body(page: dom.Node) -> str | None:
    body = page.css_first("[data-article-body]")
    if body is None:
        return None
    extra = ""  # authors and acknowledgements live in a section after the body
    pos = dom.order(page)
    for h in page.css("h2, h3"):
        if dom.text(h) == "Acknowledgements":
            after = [r for r in page.css('[data-component="RichTextWrapper"]') if pos[r.mem_id] > pos[h.mem_id]]
            if after:
                extra = "<h3>Acknowledgements</h3>" + (after[0].inner_html or "")
            break
    return (body.inner_html or "") + extra


INFERENCE_PR = (
    r"Day[- ]?0|Recap|Consortium|Partnership|Meetup|Security Update|\bLaunch(es)?\b|in Production\b"
    r"|\bNIM\b|Hiring|Office Hours"
)


# --- feeds -----------------------------------------------------------------------------------


def feed(name: str, title: str, home: str, group: str, desc: str, desc_en: str, site: Site) -> Feed:
    assert group in GROUPS, group
    return Feed(name=name, title=title, home=home, group=group, desc=desc, desc_en=desc_en, site=site)


LABS, RESEARCHERS, GPUS, PODCASTS, INVESTING = GROUPS

FEEDS = [
    # AI labs
    feed(
        "anthropic-research",
        "Anthropic Research",
        "https://www.anthropic.com/research",
        LABS,
        "研究与工程文章（官方无 RSS）",
        "Research and engineering posts (no official feed)",
        Site("Anthropic", lister=list_anthropic, extract=anthropic_body, limit=None, min_chars=1500),
    ),  # abstract-only paper stubs: the full text lives on transformer-circuits.pub
    feed(
        "openai-research",
        "OpenAI Research",
        "https://openai.com/research/index/",
        LABS,
        "研究文章，交互图表还原为 SVG",
        "Research posts, interactive charts rebuilt as SVG",
        Site(
            "OpenAI", lister=openai.list_items, fetch=openai.fetch_item, limit=None, reject=r"(?i)\bsystem card\b", min_chars=1500
        ),
    ),  # paper pages that are just an abstract and a PDF link
    feed(
        "deepmind",
        "Google DeepMind Blog",
        "https://deepmind.google/blog/",
        LABS,
        "研究文章，不含 Gemini 等产品发布",
        "Research posts, without product launches",
        Site(
            "Google DeepMind",
            "https://deepmind.google/blog/rss.xml",
            selector="main",
            drop=["section.section-cover", "section.section--grey", "video", ".video"],
            # product launches, not research
            reject=r"\bGemini\b|\bGenie\b|\bis now available\b|\bVeo\b|\bImagen\b|\bcollaborat|\bpartner",
        ),
    ),
    feed(
        "thinking-machines",
        "Thinking Machines · Connectionism",
        "https://thinkingmachines.ai/blog/",
        LABS,
        "Connectionism 研究博客（官方无 RSS）",
        "Connectionism research blog (no official feed)",
        Site("Thinking Machines", lister=list_page("https://thinkingmachines.ai/blog/", "/blog/"), limit=30, selector="article"),
    ),
    feed(
        "epoch-ai",
        "Epoch AI",
        "https://epoch.ai/",
        LABS,
        "AI 算力与趋势研究，图表为矢量图",
        "AI compute and trends, charts as vector graphics",
        Site("Epoch AI", "https://epoch.ai/atom.xml", selector=".content-body", snapshot="figure", snapshot_svg=True, rev=2),
    ),
    feed(
        "transformer-circuits",
        "Transformer Circuits",
        "https://transformer-circuits.pub/",
        LABS,
        "Anthropic 可解释性论文全文",
        "Anthropic interpretability papers in full",
        Site(
            "Anthropic Interpretability",
            "https://transformer-circuits.pub/feed.xml",
            selector="d-article",
            limit=6,
            math=True,
            snapshot="figure",
            rev=3,
        ),
    ),
    feed(
        "hazy-research",
        "Hazy Research",
        "https://hazyresearch.stanford.edu/blog",
        LABS,
        "斯坦福 Hazy Research（官方无 RSS）",
        "Stanford Hazy Research (no official feed)",
        Site(
            "Hazy Research",
            lister=list_page("https://hazyresearch.stanford.edu/blog", "/blog/20"),
            limit=12,
            selector="div[class^=Post_content]",
        ),
    ),
    feed(
        "ai-futures-project",
        "AI Futures Project",
        "https://blog.ai-futures.org/",
        LABS,
        "《AI 2027》团队的 AI 时间线预测与政策研究",
        "AI timelines forecasts and policy research from the AI 2027 team",
        Site("AI Futures Project", "https://blog.ai-futures.org/feed", limit=20, drop=SUBSTACK_DROP, min_chars=3000),
    ),  # short posts only link out or announce surveys
    # Researchers' blogs
    feed(
        "kexue",
        "科学空间|Scientific Spaces",
        "https://spaces.ac.cn/",
        RESEARCHERS,
        "苏剑林，中文原文，公式预渲染",
        "Su Jianlin, in Chinese, math pre-rendered",
        Site(
            "苏剑林",
            "https://spaces.ac.cn/feed",
            limit=None,
            selector="#PostContent",
            translate=False,
            math=True,
            dollars=True,
            cut=r"(?s)转载到请包括本文地址.*",
            drop=[f"{h} > a[href^='#']" for h in ("h1", "h2", "h3", "h4")],
        ),
    ),  # heading permalinks
    feed(
        "lilianweng",
        "Lil'Log",
        "https://lilianweng.github.io/",
        RESEARCHERS,
        "Lilian Weng 的长篇综述",
        "Lilian Weng's long-form surveys",
        Site(
            "Lilian Weng",
            "https://lilianweng.github.io/posts/index.xml",
            selector=".post-content",
            math=True,
            dollars=True,
            drop=[".post-meta", "#TableOfContents", ".toc"],
        ),
    ),
    feed(
        "sander-dieleman",
        "Sander Dieleman",
        "https://sander.ai/",
        RESEARCHERS,
        "扩散模型与生成模型",
        "Diffusion and generative models",
        Site("Sander Dieleman", "https://sander.ai/feed.xml", math=True, rev=1),
    ),
    feed(
        "francis-bach",
        "Francis Bach · Machine Learning Research Blog",
        "https://francisbach.com/",
        RESEARCHERS,
        "机器学习理论与优化",
        "Machine learning theory and optimization",
        Site("Francis Bach", "https://francisbach.com/feed/", math=True, reject=r"\bmy book\b", rev=1),
    ),
    feed(
        "gregory-gundersen",
        "Gregory Gundersen",
        "https://gregorygundersen.com/",
        RESEARCHERS,
        "统计与机器学习推导",
        "Statistics and ML derivations",
        Site("Gregory Gundersen", "https://gregorygundersen.com/feed.xml"),
    ),
    feed(
        "karpathy",
        "Andrej Karpathy",
        "https://karpathy.bearblog.dev/",
        RESEARCHERS,
        "Karpathy 的博客",
        "Karpathy's blog",
        Site("Andrej Karpathy", "https://karpathy.bearblog.dev/feed/"),
    ),
    feed(
        "terence-tao",
        "陶哲轩 · What's new",
        "https://terrytao.wordpress.com/",
        RESEARCHERS,
        "数学研究与讲义，不含公告类短帖",
        "Mathematics research and notes, without notices",
        Site(
            "Terence Tao",
            "https://terrytao.wordpress.com/feed/",
            math=True,  # math comes as latex images
            drop=["#jp-post-flair", ".sharedaddy", ".jp-relatedposts"],
            # job ads, book and site notices, link-only posts
            reject=r"\bpositions?\b|\bpostdoc|\bnow available\b|\bopinion pieces\b|\bbook\b|\bworkshop\b",
            min_chars=2000,
        ),
    ),
    feed(
        "ahead-of-ai",
        "Ahead of AI",
        "https://magazine.sebastianraschka.com/",
        RESEARCHERS,
        "Sebastian Raschka 的 LLM 研究通讯",
        "Sebastian Raschka on LLM research",
        Site("Sebastian Raschka", "https://magazine.sebastianraschka.com/feed", drop=SUBSTACK_DROP),
    ),
    feed(
        "interconnects",
        "Interconnects",
        "https://www.interconnects.ai/",
        RESEARCHERS,
        "Nathan Lambert 谈后训练与开源模型",
        "Nathan Lambert on post-training and open models",
        Site("Nathan Lambert", "https://www.interconnects.ai/feed", drop=SUBSTACK_DROP),
    ),
    feed(
        "horace-he",
        "Thonk From First Principles · Horace He",
        "https://www.thonking.ai/",
        RESEARCHERS,
        "从第一性原理理解深度学习系统",
        "Deep learning systems from first principles",
        Site("Horace He", "https://www.thonking.ai/feed", drop=SUBSTACK_DROP),
    ),
    # GPUs and other accelerators
    feed(
        "chips-and-cheese",
        "Chips and Cheese",
        "https://chipsandcheese.com/",
        GPUS,
        "CPU / GPU 微架构深度评测与架构师访谈",
        "CPU / GPU microarchitecture deep dives and interviews",
        Site("Chips and Cheese", "https://chipsandcheese.com/feed", drop=SUBSTACK_DROP),
    ),
    feed(
        "nvidia-technical-blog",
        "NVIDIA Technical Blog · GPU 编程",
        "https://developer.nvidia.com/blog/",
        GPUS,
        "只收 CUDA、CUTLASS、NVFP4 等 GPU 编程与性能文章",
        "Only CUDA, CUTLASS, NVFP4 and other GPU programming posts",
        Site(
            "NVIDIA",
            "https://developer.nvidia.com/blog/feed/",
            selector=".entry-content",
            math=True,
            rev=1,
            # GPU programming and performance only: most posts are product and platform news
            category=r"CUDA|CUDA-X|CUTLASS|cuBLAS|cuDNN|CUDA Tile|cuTile|NVFP4|Inference Performance|Nsight.*"
            r"|NVLink|Tensor Cores?|Triton|PTX",
            reject=r"MLPerf|Kubernetes|\bAgents?\b|Agentic|\bDSX\b|Robot|Cosmos|\bGame|Q&A|Jetson|Holoscan"
            r"|AI Factory|NeMo|Nemotron|Get Started|How to Run|^\d+ Ways\b|Build Local",
        ),
    ),
    feed(
        "colfax-research",
        "Colfax Research",
        "https://research.colfax-intl.com/",
        GPUS,
        "CUTLASS 与 FlashAttention 内核优化",
        "CUTLASS and FlashAttention kernel optimization",
        Site(
            "Colfax Research",
            "https://research.colfax-intl.com/feed/",
            selector=".entry-content",
            math=True,
            rev=1,
            drop=[".sharedaddy", ".jp-relatedposts"],
        ),
    ),
    feed(
        "tri-dao",
        "Tri Dao",
        "https://tridao.me/blog/",
        GPUS,
        "FlashAttention、Mamba 与硬件友好的算法",
        "FlashAttention, Mamba and hardware-aware algorithms",
        Site("Tri Dao", "https://tridao.me/feed.xml", math=True, dollars=True),
    ),
    feed(
        "gau-nernst",
        "gau-nernst's blog",
        "https://gau-nernst.github.io/",
        GPUS,
        "Blackwell 内核实战（tcgen05、TMA）",
        "Hands-on Blackwell kernels (tcgen05, TMA)",
        Site(
            "Thien Tran",
            "https://gau-nernst.github.io/index.xml",
            selector="article",
            math=True,
            dollars=True,
            drop=["header:has(> h1)", "nav"],
        ),
    ),
    # Inference engines: deep systems posts, minus day-0 model support notes and partner/event PR.
    feed(
        "vllm-blog",
        "vLLM Blog",
        "https://vllm.ai/blog",
        GPUS,
        "vLLM 推理引擎：投机解码、PD 分离、KV 缓存、内核",
        "vLLM inference engine: speculative decoding, disaggregated serving, KV cache, kernels",
        Site(
            "vLLM",
            "https://vllm.ai/blog/rss.xml",
            limit=15,
            selector="article",
            math=True,
            min_chars=2500,
            drop=["header", "footer", ".lg\\:hidden"],
            reject=INFERENCE_PR,
        ),
    ),
    feed(
        "lmsys",
        "LMSYS Org Blog",
        "https://www.lmsys.org/blog/",
        GPUS,
        "SGLang 与 Miles：推理服务优化、强化学习基础设施",
        "SGLang and Miles: serving optimizations, RL infrastructure",
        Site(
            "LMSYS",
            lister=list_lmsys,
            limit=15,
            selector="article",
            math=True,
            min_chars=2500,
            drop=["header", ".toc-mobile", "nav.toc"],  # some posts redirect to the Miles site (nav.toc)
            reject=INFERENCE_PR,
        ),
    ),
    # Podcast transcripts
    feed(
        "dwarkesh",
        "Dwarkesh Podcast",
        "https://www.dwarkesh.com/",
        PODCASTS,
        "AI、历史与科学的长访谈",
        "Long interviews on AI, history and science",
        Site("Dwarkesh Patel", "https://www.dwarkesh.com/feed", drop=SUBSTACK_DROP),
    ),
    feed(
        "conversations-with-tyler",
        "Conversations with Tyler",
        "https://conversationswithtyler.com/",
        PODCASTS,
        "Tyler Cowen 的访谈",
        "Tyler Cowen's interviews",
        Site("Conversations with Tyler", "https://conversationswithtyler.com/episodes/feed/", limit=6, selector=".text-block"),
    ),
    feed(
        "80000-hours",
        "80,000 Hours Podcast",
        "https://80000hours.org/podcast/",
        PODCASTS,
        "重要问题与职业选择",
        "The world's most pressing problems and careers",
        Site(
            "80,000 Hours",
            "https://80000hours.org/feed/",
            limit=6,
            accept=r"/podcast/episodes/",
            selector=".collapse-gradient__target",
        ),
    ),
    # Investing
    feed(
        "howard-marks",
        "Howard Marks · Memos",
        "https://www.oaktreecapital.com/insights/memos",
        INVESTING,
        "橡树资本备忘录（官方无 RSS）",
        "Oaktree memos (no official feed)",
        Site(
            "Howard Marks",
            lister=list_page("https://www.oaktreecapital.com/insights/memos", "/insights/memo/"),
            limit=12,
            selector="div.col-md-8",
            drop=["h1"],
            cut=r"Legal Information and Disclosures",
        ),
    ),
    feed(
        "damodaran",
        "Musings on Markets",
        "https://aswathdamodaran.blogspot.com/",
        INVESTING,
        "Aswath Damodaran 谈估值",
        "Aswath Damodaran on valuation",
        Site("Aswath Damodaran", "https://aswathdamodaran.blogspot.com/feeds/posts/default"),
    ),
    feed(
        "morgan-housel",
        "Morgan Housel",
        "https://www.collaborativefund.com/blog/authors/morgan/",
        INVESTING,
        "金钱心理学",
        "The psychology of money",
        Site(
            "Morgan Housel",
            lister=list_page("https://www.collaborativefund.com/blog/authors/morgan/", "/blog/"),
            limit=10,
            selector="section.longform",
            drop=[".post__sidebar"],
            reject=r"\bMy New Book\b",
        ),
    ),
    feed(
        "of-dollars-and-data",
        "Of Dollars And Data",
        "https://ofdollarsanddata.com/",
        INVESTING,
        "Nick Maggiulli，用数据谈理财",
        "Nick Maggiulli, personal finance with data",
        Site("Nick Maggiulli", "https://ofdollarsanddata.com/feed/"),
    ),
    feed(
        "a-wealth-of-common-sense",
        "A Wealth of Common Sense",
        "https://awealthofcommonsense.com/",
        INVESTING,
        "Ben Carlson，市场历史与常识",
        "Ben Carlson on market history",
        Site(
            "Ben Carlson",
            "https://awealthofcommonsense.com/feed/",
            selector=".entry-content",
            reject=r"^(Talk Your Book|Animal Spirits)\b",
        ),
    ),
    feed(
        "aqr-perspectives",
        "Cliff's Perspectives · AQR",
        "https://www.aqr.com/Insights/Perspectives",
        INVESTING,
        "Cliff Asness 谈因子投资（进阶）",
        "Cliff Asness on factor investing (advanced)",
        Site(
            "Cliff Asness",
            lister=list_page("https://www.aqr.com/Insights/Perspectives", "/Insights/Perspectives/"),
            limit=12,
            selector="div.article-page-body__wrapper",
            date=".article-page__header__article-date",
        ),
    ),
    feed(
        "verdad",
        "Verdad Research",
        "https://verdadcap.com/archive",
        INVESTING,
        "量化价值研究（进阶）",
        "Quantitative value research (advanced)",
        Site("Verdad", "https://verdadcap.com/archive/rss.xml"),
    ),
    feed(
        "alpha-architect",
        "Alpha Architect",
        "https://alphaarchitect.com/blog/",
        INVESTING,
        "因子与学术研究解读（进阶）",
        "Factor research, explained (advanced)",
        Site("Alpha Architect", "https://alphaarchitect.com/feed/"),
    ),
    feed(
        "elm-wealth",
        "Elm Wealth",
        "https://elmwealth.com/",
        INVESTING,
        "仓位与决策（进阶）",
        "Position sizing and decisions (advanced)",
        Site(
            "Elm Wealth",
            "https://www.elmwealth.com/feed/",
            math=True,
            rev=1,
            reject=r"^(CNBC|ETF Edge|Rational Reminder|Bloomberg|Podcast|Interview)\b|Podcast|Network:|Haghani (on|’s|'s)\b",
        ),
    ),
    feed(
        "behavioural-investment",
        "Behavioural Investment",
        "https://behaviouralinvestment.com/",
        INVESTING,
        "Joe Wiggins 谈行为金融（进阶）",
        "Joe Wiggins on behavioural finance (advanced)",
        Site("Joe Wiggins", "https://behaviouralinvestment.com/feed/"),
    ),
]


def feed_by_name(name: str) -> Feed:
    return next(f for f in FEEDS if f.name == name)
