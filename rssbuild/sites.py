"""Full-text sites translated to Chinese, one feed per site.

Each site gives its articles either through its RSS/Atom feed (full text in the
feed, or a page selector to fetch the full text from the article page) or, for
sites without a feed, through a list-page function. The site name becomes the
entry's author (the byline).

Math: LaTeX (MathJax-style, or WordPress latex.php images whose alt text is the
TeX) is rendered to MathML; MathML already in the page (KaTeX output) is kept.
"""

from __future__ import annotations

import re
import threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import escape
from typing import Callable
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Comment

from .common import Entry, clean_html, get, session
from .mathml import render_math
from .translate import translate_article

CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"
ATOM = "{http://www.w3.org/2005/Atom}"

# Substack page chrome (same set as Ahead of AI).
SUBSTACK_DROP = [
    ".subscription-widget-wrap", ".subscription-widget", ".subscribe-widget",
    ".button-wrapper", ".captioned-button-wrap", ".image-link-expand",
    ".post-ufi", ".share-dialog", "source",
]
# Always dropped: KaTeX's visual HTML (its <math> twin is kept), heading anchors.
COMMON_DROP = [".katex-html", "a.anchor", "a.headerlink", "a.heading-anchor"]


@dataclass
class Item:
    id: str
    title: str
    link: str
    published: str
    html: str = ""


@dataclass
class Site:
    author: str
    feed: str | None = None
    limit: int = 10  # only the newest N items are considered
    selector: str | None = None  # take the full text from the article page instead of the feed
    accept: str | None = None  # regex the link must match
    math: bool = False  # render LaTeX in the text
    translate: bool = True  # False for sites already in Chinese
    drop: list[str] = field(default_factory=list)
    cut: str | None = None  # regex: a block whose whole text matches it, and everything after, is removed
    lister: Callable[[object], list[Item]] | None = None  # for sites without a feed


def _date(text: str) -> str:
    text = text.strip()
    try:
        return parsedate_to_datetime(text).isoformat()
    except (TypeError, ValueError):
        return datetime.fromisoformat(text.replace("Z", "+00:00")).isoformat()


def feed_items(content: bytes) -> list[Item]:
    """RSS 2.0 or Atom -> items, newest first as the feed lists them."""
    root = ET.fromstring(content)
    items = []
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        items.append(Item(
            id=(it.findtext("guid") or link).strip(),
            title=(it.findtext("title") or "").strip(),
            link=link,
            published=_date(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date") or ""),
            html=it.findtext(CONTENT) or it.findtext("description") or "",
        ))
    for it in root.iter(f"{ATOM}entry"):
        link_el = it.find(f"{ATOM}link[@rel='alternate']")
        if link_el is None:
            link_el = it.find(f"{ATOM}link")
        link = link_el.get("href", "") if link_el is not None else ""
        content = it.find(f"{ATOM}content")
        if content is None:
            content = it.find(f"{ATOM}summary")
        items.append(Item(
            id=(it.findtext(f"{ATOM}id") or link).strip(),
            title="".join(it.find(f"{ATOM}title").itertext()).strip(),
            link=link,
            published=_date(it.findtext(f"{ATOM}published") or it.findtext(f"{ATOM}updated") or ""),
            html=(content.text or "") if content is not None else "",
        ))
    return items


def latex_images_to_tex(soup: BeautifulSoup) -> None:
    """WordPress renders $latex ...$ as <img src=".../latex.php?..." alt="TeX">."""
    for img in soup.find_all("img"):
        if "latex.php" in (img.get("src") or ""):
            tex = img.get("alt") or ""
            display = "displaymath" in (img.get("class") or []) or "\\displaystyle" in tex
            img.replace_with(f"\\[{tex}\\]" if display else f"\\({tex}\\)")


def tidy(html: str, base_url: str, drop: list[str], math: bool, cut: str | None = None) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for c in soup.find_all(string=lambda t: isinstance(t, Comment)):
        c.extract()
    for sel in COMMON_DROP + drop:
        for t in soup.select(sel):
            t.decompose()
    if cut:
        mark = next((t for t in soup.find_all(["p", "h1", "h2", "h3", "h4", "div"])
                     if re.fullmatch(cut, t.get_text(" ", strip=True))), None)
        if mark is not None:
            for t in list(mark.find_all_next()):
                t.decompose()
            for t in list(mark.find_all_next(string=True)):
                t.extract()
            mark.decompose()
    if math:
        latex_images_to_tex(soup)
    # clean_html strips attributes, which MathML needs: keep formulas aside.
    kept: list[str] = []
    for m in soup.find_all("math"):
        for a in m.find_all("annotation"):
            a.decompose()
        kept.append(str(m))
        m.replace_with(f"\x00M{len(kept) - 1}\x00")
    clean_html(soup, base_url)
    out = soup.decode_contents()
    if math:
        out = render_math(out)
    out = re.sub(r"\x00M(\d+)\x00", lambda m: kept[int(m.group(1))], out)
    # Empty wrappers left behind by removed chrome.
    return re.sub(r"<(div|span|p)>\s*</\1>", "", out)


def page_body(s, url: str, selector: str) -> str:
    soup = BeautifulSoup(get(s, url).text, "html.parser")
    found = soup.select(selector)
    if not found:
        raise LookupError(f"no {selector!r} on the page")
    body = max(found, key=lambda t: len(t.get_text()))
    return body.decode_contents()


@dataclass
class MultiSource:
    NAME: str
    TITLE: str
    SITE: str
    SITES: list[Site]
    FEED_LIMIT: int = 50
    PARALLEL: int = 2

    def update(self, cache: dict[str, Entry], translate: bool = True, max_new: int = 40, log=print) -> dict[str, Entry]:
        s = session()
        todo: list[tuple[Site, Item]] = []
        for site in self.SITES:
            try:
                items = site.lister(s) if site.lister else feed_items(get(s, site.feed).content)
            except Exception as ex:  # one broken site shouldn't stop the others
                log(f"[{self.NAME}] FAILED listing {site.author}: {ex}")
                continue
            if site.accept:
                items = [i for i in items if re.search(site.accept, i.link)]
            for it in items[: site.limit]:
                e = cache.get(it.id)
                if not (e and (e.translated or not translate)):
                    todo.append((site, it))
        todo.sort(key=lambda t: t[1].published, reverse=True)
        todo = todo[:max_new]
        log(f"[{self.NAME}] {len(todo)} articles to process")
        lock = threading.Lock()

        def work(job: tuple[Site, Item]) -> None:
            site, it = job
            try:
                raw = page_body(s, it.link, site.selector) if site.selector else it.html
                body = tidy(raw, it.link, site.drop, site.math, site.cut)
                if len(BeautifulSoup(body, "html.parser").get_text(strip=True)) < 200:
                    raise ValueError("article body is (nearly) empty")
                title = it.title
                if translate and site.translate:
                    title_zh, body = translate_article(it.title, body, log=lambda *_: None)
                    title = f"{title_zh}｜{it.title}"
            except Exception as ex:
                log(f"[{self.NAME}] FAILED {it.link}: {ex}")
                return
            log(f"[{self.NAME}] {it.published[:10]} {site.author}: {title}")
            with lock:
                cache[it.id] = Entry(id=it.id, title=title, link=it.link, published=it.published,
                                     content=body, translated=translate, author=site.author)

        with ThreadPoolExecutor(self.PARALLEL) as pool:
            list(pool.map(work, todo))
        return cache


# --- sites without a feed ----------------------------------------------------

_MONTH_DATE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2}),? (20\d\d)\b")
_CN_DATE = re.compile(r"(20\d\d)年(\d{1,2})月(\d{1,2})日?")


def page_date(text: str) -> str | None:
    """First "Mon D, YYYY" or "YYYY年M月D日" in the text, as ISO 8601 (UTC)."""
    m, cn = _MONTH_DATE.search(text), _CN_DATE.search(text)
    if cn and (not m or cn.start() < m.start()):
        d = datetime(*map(int, cn.groups()), tzinfo=timezone.utc)
    elif m:
        d = datetime.strptime(" ".join(m.groups()), "%b %d %Y").replace(tzinfo=timezone.utc)
    else:
        return None
    return d.isoformat()


def published_on(page: BeautifulSoup, date_selector: str | None = None) -> str | None:
    """A page's publication date: machine-readable markup first, then the
    first date written out in `date_selector` (or anywhere on the page)."""
    meta = page.find("meta", property="article:published_time") or page.find("meta", itemprop="datePublished")
    if meta and meta.get("content"):
        return _date(meta["content"]) if "T" in meta["content"] else page_date(meta["content"].replace("-", "年", 1).replace("-", "月", 1))
    m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', str(page))
    if m:
        return _date(m.group(1))
    scope = page.select_one(date_selector) if date_selector else None
    return page_date((scope or page).get_text(" "))


def list_page(index: str, link_prefix: str, body: str, max_pages: int = 12,
              date: str | None = None) -> Callable[[object], list[Item]]:
    """Lister for a site without a feed: links under `link_prefix` on the index
    page (newest first), then each article page for its title, date (see
    published_on; `date` is a selector for where the site writes it) and body
    (largest match of `body`)."""

    def lister(s) -> list[Item]:
        listing = BeautifulSoup(get(s, index).text, "html.parser")
        links = []
        for a in listing.select(f'a[href*="{link_prefix}"]'):
            url = urljoin(index, a["href"]).split("#")[0]
            if url.rstrip("/") != index.rstrip("/") and url not in links:
                links.append(url)
        items = []
        for url in links[:max_pages]:
            page = BeautifulSoup(get(s, url).text, "html.parser")
            og = page.find("meta", property="og:title")
            title = og["content"].strip() if og else page.title.get_text(strip=True)
            published = published_on(page, date)
            found = page.select(body)
            if not published or not found:
                continue
            main = max(found, key=lambda t: len(t.get_text()))
            items.append(Item(id=url, title=title, link=url, published=published,
                              html=main.decode_contents()))
        items.sort(key=lambda i: i.published, reverse=True)
        return items

    return lister


# --- feeds ---------------------------------------------------------------------

def feed(name: str, title: str, home: str, site: Site) -> MultiSource:
    return MultiSource(NAME=name, TITLE=title, SITE=home, SITES=[site])


# One feed per site.
FEEDS = [
    feed("lilianweng", "Lil'Log", "https://lilianweng.github.io/",
         Site("Lilian Weng", "https://lilianweng.github.io/posts/index.xml", selector=".post-content", math=True,
              drop=[".post-meta", "#TableOfContents", ".toc"])),
    feed("sander-dieleman", "Sander Dieleman", "https://sander.ai/",
         Site("Sander Dieleman", "https://sander.ai/feed.xml", math=True)),
    feed("francis-bach", "Francis Bach · Machine Learning Research Blog", "https://francisbach.com/",
         Site("Francis Bach", "https://francisbach.com/feed/", math=True)),
    feed("gregory-gundersen", "Gregory Gundersen", "https://gregorygundersen.com/",
         Site("Gregory Gundersen", "https://gregorygundersen.com/feed.xml")),
    feed("karpathy", "Andrej Karpathy", "https://karpathy.bearblog.dev/",
         Site("Andrej Karpathy", "https://karpathy.bearblog.dev/feed/")),
    feed("thinking-machines", "Thinking Machines · Connectionism", "https://thinkingmachines.ai/blog/",
         Site("Thinking Machines", lister=list_page("https://thinkingmachines.ai/blog/", "/blog/", "article", 30))),
    feed("terence-tao", "陶哲轩 · What's new", "https://terrytao.wordpress.com/",
         Site("Terence Tao", "https://terrytao.wordpress.com/feed/", math=True,
              drop=["#jp-post-flair", ".sharedaddy", ".jp-relatedposts"])),
    feed("interconnects", "Interconnects", "https://www.interconnects.ai/",
         Site("Nathan Lambert", "https://www.interconnects.ai/feed", drop=SUBSTACK_DROP)),
    feed("dwarkesh", "Dwarkesh Podcast", "https://www.dwarkesh.com/",
         Site("Dwarkesh Patel", "https://www.dwarkesh.com/feed", drop=SUBSTACK_DROP)),
    feed("conversations-with-tyler", "Conversations with Tyler", "https://conversationswithtyler.com/",
         Site("Conversations with Tyler", "https://conversationswithtyler.com/episodes/feed/", limit=6,
              selector=".text-block")),
    feed("80000-hours", "80,000 Hours Podcast", "https://80000hours.org/podcast/",
         Site("80,000 Hours", "https://80000hours.org/feed/", limit=6, accept=r"/podcast/episodes/",
              selector=".collapse-gradient__target")),
    # Investing
    feed("howard-marks", "Howard Marks · Memos", "https://www.oaktreecapital.com/insights/memos",
         Site("Howard Marks", lister=list_page("https://www.oaktreecapital.com/insights/memos", "/insights/memo/",
                                               "div.col-md-8"), drop=["h1"], cut=r"Legal Information and Disclosures")),
    feed("damodaran", "Musings on Markets", "https://aswathdamodaran.blogspot.com/",
         Site("Aswath Damodaran", "https://aswathdamodaran.blogspot.com/feeds/posts/default")),
    feed("morgan-housel", "Morgan Housel", "https://www.collaborativefund.com/blog/authors/morgan/",
         Site("Morgan Housel", lister=list_page("https://www.collaborativefund.com/blog/authors/morgan/", "/blog/",
                                                "section.longform", 10), drop=[".post__sidebar"])),
    feed("of-dollars-and-data", "Of Dollars And Data", "https://ofdollarsanddata.com/",
         Site("Nick Maggiulli", "https://ofdollarsanddata.com/feed/")),
    feed("a-wealth-of-common-sense", "A Wealth of Common Sense", "https://awealthofcommonsense.com/",
         Site("Ben Carlson", "https://awealthofcommonsense.com/feed/", selector=".entry-content")),
    feed("youzhiyouxing", "有知有行", "https://youzhiyouxing.cn/materials",
         Site("有知有行", lister=list_page("https://youzhiyouxing.cn/materials", "/materials/", "div.tw-px-8.tw-pt-8"),
              translate=False, cut=r"(点此了解|本文所载内容仅供参考|本播客所述投资相关内容).*")),
    # Investing, advanced
    feed("aqr-perspectives", "Cliff's Perspectives · AQR", "https://www.aqr.com/Insights/Perspectives",
         Site("Cliff Asness", lister=list_page("https://www.aqr.com/Insights/Perspectives", "/Insights/Perspectives/",
                                               "div.article-page-body__wrapper",
                                               date=".article-page__header__article-date"))),
    feed("verdad", "Verdad Research", "https://verdadcap.com/archive",
         Site("Verdad", "https://verdadcap.com/archive/rss.xml")),
    feed("alpha-architect", "Alpha Architect", "https://alphaarchitect.com/blog/",
         Site("Alpha Architect", "https://alphaarchitect.com/feed/")),
    feed("elm-wealth", "Elm Wealth", "https://elmwealth.com/",
         Site("Elm Wealth", "https://www.elmwealth.com/feed/")),
    feed("behavioural-investment", "Behavioural Investment", "https://behaviouralinvestment.com/",
         Site("Joe Wiggins", "https://behaviouralinvestment.com/feed/")),
    feed("lyn-alden", "Lyn Alden", "https://www.lynalden.com/",
         Site("Lyn Alden", "https://www.lynalden.com/feed/", selector=".entry-content")),
]
