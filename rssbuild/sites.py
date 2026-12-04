"""Full-text sites translated to Chinese, one feed per site.

Each site gives its articles either through its RSS/Atom feed (full text in the
feed, or a page selector to fetch the full text from the article page) or, for
sites without a feed, through a list-page function. The site name becomes the
entry's author (the byline).

Math: LaTeX (MathJax-style, or WordPress latex.php images whose alt text is the
TeX) is rendered to MathML; MathML already in the page (KaTeX output) is kept.
"""

from __future__ import annotations

import json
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

from .common import Entry, clean_html, get, is_paid_preview, session, text_length
from .mathml import render_math
from .openai import svg_markup
from .translate import translate_article, translate_labels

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
    categories: list[str] = field(default_factory=list)


@dataclass
class Site:
    author: str
    feed: str | None = None
    limit: int = 10  # only the newest N items are considered
    selector: str | None = None  # take the full text from the article page instead of the feed
    join: bool = False  # the article is split over several `selector` blocks: join them all
    accept: str | None = None  # regex the link must match
    category: str | None = None  # regex one of the feed's categories (tags) for the item must fully match
    reject: str | None = None  # regex on the (original) title: announcements, sponsored posts, media reposts
    min_chars: int = 0  # entries with less (translated) text stay out of the feed
    snapshot: str | None = None  # selector of script-drawn figures: render the page and screenshot them
    snapshot_svg: bool = False  # export single-SVG figures as SVG (vector, translatable labels) instead
    rev: int = 0  # bump to rebuild this site's cached entries
    math: bool = False  # render LaTeX in the text
    dollars: bool = True  # with math: `$...$` is inline math (False for sites that write prices)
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
            categories=[(c.text or "").strip() for c in it.findall("category")],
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
            categories=[c.get("term", "").strip() for c in it.findall(f"{ATOM}category")],
        ))
    return items


def latex_images_to_tex(soup: BeautifulSoup) -> None:
    """WordPress renders $latex ...$ as <img src=".../latex.php?..." alt="TeX">."""
    for img in soup.find_all("img"):
        if "latex.php" in (img.get("src") or ""):
            tex = img.get("alt") or ""
            display = "displaymath" in (img.get("class") or []) or "\\displaystyle" in tex
            img.replace_with(f"\\[{tex}\\]" if display else f"\\({tex}\\)")
    # Distill-style <d-math block>…</d-math> (Transformer Circuits).
    for dm in soup.find_all("d-math"):
        tex = dm.get_text()
        dm.replace_with(f"\\[{tex}\\]" if dm.has_attr("block") else f"\\({tex}\\)")
    # WordPress KaTeX plugin: <span class="katex-eq" data-katex-display="false">TeX</span> (Colfax).
    for sp in soup.select("span.katex-eq"):
        tex = sp.get_text()
        sp.replace_with(f"\\[{tex}\\]" if sp.get("data-katex-display") == "true" else f"\\({tex}\\)")


def tidy(html: str, base_url: str, drop: list[str], math: bool, cut: str | None = None, dollars: bool = True) -> str:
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
    for svg in soup.find_all("svg", attrs={"data-chart": True}):  # exported chart (snapshots.py)
        kept.append(svg_markup(svg))
        svg.replace_with(f"\x00M{len(kept) - 1}\x00")
    clean_html(soup, base_url)
    out = soup.decode_contents()
    if math:
        out = render_math(out, dollars)
    out = re.sub(r"\x00M(\d+)\x00", lambda m: kept[int(m.group(1))], out)
    # Empty wrappers left behind by removed chrome.
    return re.sub(r"<(div|span|p)>\s*</\1>", "", out)


def select_body(soup: BeautifulSoup, selector: str, join: bool = False) -> str | None:
    """The largest block matching `selector`, or with `join` every outermost
    match in page order."""
    found = soup.select(selector)
    if not found:
        return None
    if join:
        outer = [t for t in found if not any(p in found for p in t.parents)]
        return "".join(t.decode() for t in outer)
    return max(found, key=lambda t: len(t.get_text())).decode_contents()


_SVG_TEXT = re.compile(r"(<(text|tspan)\b[^>]*>)([^<]*[A-Za-z]{2,}[^<]*)(</\2>)")


def translate_chart_text(html: str) -> str:
    """Translate the labels inside exported charts (translate_article leaves
    SVG alone)."""
    charts = re.findall(r"<svg\b[^>]*data-chart[^>]*>.*?</svg>", html, flags=re.S)
    labels = sorted({m.group(3).strip() for c in charts for m in _SVG_TEXT.finditer(c)})
    if not labels:
        return html
    zh = translate_labels(labels)

    def fix(chart: re.Match) -> str:
        return _SVG_TEXT.sub(lambda m: m.group(1) + escape(zh.get(m.group(3).strip(), m.group(3)), quote=False) + m.group(4),
                             chart.group(0))

    return re.sub(r"<svg\b[^>]*data-chart[^>]*>.*?</svg>", fix, html, flags=re.S)


def page_body(s, url: str, selector: str, join: bool = False) -> str:
    body = select_body(BeautifulSoup(get(s, url).content, "html.parser"), selector, join)
    if body is None:
        raise LookupError(f"no {selector!r} on the page")
    return body


@dataclass
class MultiSource:
    NAME: str
    TITLE: str
    SITE: str
    SITES: list[Site]
    FEED_LIMIT: int = 50
    PARALLEL: int = 2

    def keep(self, e: Entry) -> bool:
        site = next((x for x in self.SITES if x.author == e.author), None)
        return site is None or text_length(e.content) >= site.min_chars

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
            if site.category:
                items = [i for i in items if any(re.fullmatch(site.category, c) for c in i.categories)]
            if site.reject:
                items = [i for i in items if not re.search(site.reject, i.title)]
                # Also drop ones cached before the filter existed (title is "中文｜English").
                for k, e in list(cache.items()):
                    if e.author == site.author and re.search(site.reject, e.title.split("｜")[-1]):
                        del cache[k]
            for it in items[: site.limit]:
                if is_paid_preview(it.html):  # paid post: only a teaser in the feed
                    cache.pop(it.id, None)
                    continue
                e = cache.get(it.id)
                if not (e and (e.translated or not translate) and e.rev >= site.rev):
                    todo.append((site, it))
        todo.sort(key=lambda t: t[1].published, reverse=True)
        todo = todo[:max_new]
        log(f"[{self.NAME}] {len(todo)} articles to process")
        todo = self._render_snapshots(todo, log)
        lock = threading.Lock()

        def work(job: tuple[Site, Item]) -> None:
            site, it = job
            try:
                if site.snapshot:
                    raw = it.html  # rendered with snapshots by _render_snapshots
                elif site.selector:
                    raw = page_body(s, it.link, site.selector, site.join)
                else:
                    raw = it.html
                body = tidy(raw, it.link, site.drop, site.math, site.cut, site.dollars)
                if len(BeautifulSoup(body, "html.parser").get_text(strip=True)) < 200:
                    raise ValueError("article body is (nearly) empty")
                title = it.title
                if translate and site.translate:
                    title_zh, body = translate_article(it.title, body, log=lambda *_: None)
                    body = translate_chart_text(body)
                    title = f"{title_zh}｜{it.title}"
            except Exception as ex:
                log(f"[{self.NAME}] FAILED {it.link}: {ex}")
                return
            log(f"[{self.NAME}] {it.published[:10]} {site.author}: {title}")
            with lock:
                cache[it.id] = Entry(id=it.id, title=title, link=it.link, published=it.published,
                                     content=body, translated=translate, author=site.author, rev=site.rev)

        with ThreadPoolExecutor(self.PARALLEL) as pool:
            list(pool.map(work, todo))
        return cache

    def _render_snapshots(self, todo: list[tuple[Site, Item]], log) -> list[tuple[Site, Item]]:
        """Fetch snapshot sites' articles through a browser, one at a time
        (Playwright's sync API is single-threaded). Failures wait for the next run."""
        jobs = [(site, it) for site, it in todo if site.snapshot]
        if not jobs:
            return todo
        from .snapshots import Snapshotter

        failed = set()
        shooter = Snapshotter()
        try:
            for site, it in jobs:
                try:
                    it.html = shooter.render(it.link, site.selector or "body", site.snapshot, self.NAME,
                                             svg=site.snapshot_svg)
                except Exception as ex:
                    log(f"[{self.NAME}] FAILED rendering {it.link}: {ex}")
                    failed.add(it.id)
        finally:
            shooter.close()
        return [(site, it) for site, it in todo if it.id not in failed]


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
              date: str | None = None, join: bool = False) -> Callable[[object], list[Item]]:
    """Lister for a site without a feed: links under `link_prefix` on the index
    page (newest first), then each article page for its title, date (see
    published_on; `date` is a selector for where the site writes it) and body
    (largest match of `body`)."""

    def lister(s) -> list[Item]:
        listing = BeautifulSoup(get(s, index).content, "html.parser")
        links = []
        for a in listing.select(f'a[href*="{link_prefix}"]'):
            url = urljoin(index, a["href"]).split("#")[0]
            if url.rstrip("/") != index.rstrip("/") and url not in links:
                links.append(url)
        items = []
        for url in links[:max_pages]:
            page = BeautifulSoup(get(s, url).content, "html.parser")
            og = page.find("meta", property="og:title")
            title = og["content"].strip() if og else page.title.get_text(strip=True)
            published = published_on(page, date)
            html = select_body(page, body, join)
            if not published or html is None:
                continue
            items.append(Item(id=url, title=title, link=url, published=published, html=html))
        items.sort(key=lambda i: i.published, reverse=True)
        return items

    return lister


def list_lmsys(s) -> list[Item]:
    """LMSYS has no feed; its Next.js blog index embeds every post's slug,
    title and date as JSON (the <a> links there point at image folders)."""
    index = "https://www.lmsys.org/blog/"
    chunks = re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', get(s, index).text)
    text = "".join(json.loads(c) for c in chunks)  # each chunk is a JS string literal holding JSON
    items = []
    for m in re.finditer(r'"slug":"([^"]+)","title":("(?:[^"\\]|\\.)*")(?:(?!"slug").){0,2000}?"date":"([^"]+)"', text):
        slug, title, date = m.groups()
        url = urljoin(index, slug + "/")
        published = page_date(date)
        if published and all(i.id != url for i in items):
            items.append(Item(id=url, title=json.loads(title), link=url, published=published, html=""))
    items.sort(key=lambda i: i.published, reverse=True)
    return items


INFERENCE_PR = (r"Day[- ]?0|Recap|Consortium|Partnership|Meetup|Security Update|\bLaunch(es)?\b|in Production\b"
                r"|\bNIM\b|Hiring|Office Hours")

# --- feeds ---------------------------------------------------------------------

def feed(name: str, title: str, home: str, site: Site) -> MultiSource:
    return MultiSource(NAME=name, TITLE=title, SITE=home, SITES=[site])


# One feed per site.
FEEDS = [
    feed("lilianweng", "Lil'Log", "https://lilianweng.github.io/",
         Site("Lilian Weng", "https://lilianweng.github.io/posts/index.xml", selector=".post-content", math=True,
              drop=[".post-meta", "#TableOfContents", ".toc"])),
    feed("sander-dieleman", "Sander Dieleman", "https://sander.ai/",
         Site("Sander Dieleman", "https://sander.ai/feed.xml", math=True, rev=1)),
    feed("francis-bach", "Francis Bach · Machine Learning Research Blog", "https://francisbach.com/",
         Site("Francis Bach", "https://francisbach.com/feed/", math=True, reject=r"\bmy book\b", rev=1)),
    feed("gregory-gundersen", "Gregory Gundersen", "https://gregorygundersen.com/",
         Site("Gregory Gundersen", "https://gregorygundersen.com/feed.xml")),
    feed("karpathy", "Andrej Karpathy", "https://karpathy.bearblog.dev/",
         Site("Andrej Karpathy", "https://karpathy.bearblog.dev/feed/")),
    feed("thinking-machines", "Thinking Machines · Connectionism", "https://thinkingmachines.ai/blog/",
         Site("Thinking Machines", lister=list_page("https://thinkingmachines.ai/blog/", "/blog/", "article", 30))),
    feed("terence-tao", "陶哲轩 · What's new", "https://terrytao.wordpress.com/",
         Site("Terence Tao", "https://terrytao.wordpress.com/feed/", math=True, dollars=False,  # math comes as latex images; $ is money
              drop=["#jp-post-flair", ".sharedaddy", ".jp-relatedposts"],
              # job ads, book and site notices, link-only posts
              reject=r"\bpositions?\b|\bpostdoc|\bnow available\b|\bopinion pieces\b|\bbook\b|\bworkshop\b",
              min_chars=800)),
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
                                                "section.longform", 10), drop=[".post__sidebar"],
              reject=r"\bMy New Book\b")),
    feed("of-dollars-and-data", "Of Dollars And Data", "https://ofdollarsanddata.com/",
         Site("Nick Maggiulli", "https://ofdollarsanddata.com/feed/")),
    feed("a-wealth-of-common-sense", "A Wealth of Common Sense", "https://awealthofcommonsense.com/",
         Site("Ben Carlson", "https://awealthofcommonsense.com/feed/", selector=".entry-content",
              reject=r"^(Talk Your Book|Animal Spirits)\b")),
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
         Site("Elm Wealth", "https://www.elmwealth.com/feed/", math=True, dollars=False, rev=1,
              reject=r"^(CNBC|ETF Edge|Rational Reminder|Bloomberg|Podcast|Interview)\b|Podcast|Network:|Haghani (on|’s|'s)\b")),
    feed("behavioural-investment", "Behavioural Investment", "https://behaviouralinvestment.com/",
         Site("Joe Wiggins", "https://behaviouralinvestment.com/feed/")),
    # AI labs whose feeds carry only summaries (or that have no feed)
    feed("deepmind", "Google DeepMind Blog", "https://deepmind.google/blog/",
         Site("Google DeepMind", "https://deepmind.google/blog/rss.xml", selector="main",
              drop=["section.section-cover", "section.section--grey", "video", ".video"],
              # product launches, not research
              reject=r"\bGemini\b|\bGenie\b|\bis now available\b|\bVeo\b|\bImagen\b|\bcollaborat|\bpartner")),
    feed("epoch-ai", "Epoch AI", "https://epoch.ai/",
         Site("Epoch AI", "https://epoch.ai/atom.xml", selector=".content-body", snapshot="figure",
              snapshot_svg=True, rev=2)),
    feed("transformer-circuits", "Transformer Circuits", "https://transformer-circuits.pub/",
         Site("Anthropic Interpretability", "https://transformer-circuits.pub/feed.xml", selector="d-article", limit=6,
              math=True, snapshot="figure", rev=3)),
    feed("ai-futures-project", "AI Futures Project", "https://blog.ai-futures.org/",
         Site("AI Futures Project", "https://blog.ai-futures.org/feed", limit=20, drop=SUBSTACK_DROP,
              min_chars=1200)),  # short posts only link out or announce surveys
    feed("hazy-research", "Hazy Research", "https://hazyresearch.stanford.edu/blog",
         Site("Hazy Research", lister=list_page("https://hazyresearch.stanford.edu/blog", "/blog/20",
                                                "div[class^=Post_content]"))),
    feed("horace-he", "Thonk From First Principles · Horace He", "https://www.thonking.ai/",
         Site("Horace He", "https://www.thonking.ai/feed", drop=SUBSTACK_DROP)),
    # GPUs and other accelerators
    feed("chips-and-cheese", "Chips and Cheese", "https://chipsandcheese.com/",
         Site("Chips and Cheese", "https://chipsandcheese.com/feed", drop=SUBSTACK_DROP)),
    feed("nvidia-technical-blog", "NVIDIA Technical Blog · GPU 编程", "https://developer.nvidia.com/blog/",
         Site("NVIDIA", "https://developer.nvidia.com/blog/feed/", selector=".entry-content", math=True, dollars=False, rev=1,
              # GPU programming and performance only: most posts are product and platform news
              category=r"CUDA|CUDA-X|CUTLASS|cuBLAS|cuDNN|CUDA Tile|cuTile|NVFP4|Inference Performance|Nsight.*"
                       r"|NVLink|Tensor Cores?|Triton|PTX",
              reject=r"MLPerf|Kubernetes|\bAgents?\b|Agentic|\bDSX\b|Robot|Cosmos|\bGame|Q&A|Jetson|Holoscan"
                     r"|AI Factory|NeMo|Nemotron|Get Started|How to Run|^\d+ Ways\b|Build Local")),
    feed("colfax-research", "Colfax Research", "https://research.colfax-intl.com/",
         Site("Colfax Research", "https://research.colfax-intl.com/feed/", selector=".entry-content", math=True, rev=1,
              drop=[".sharedaddy", ".jp-relatedposts"])),
    feed("tri-dao", "Tri Dao", "https://tridao.me/blog/",
         Site("Tri Dao", "https://tridao.me/feed.xml", math=True)),
    feed("gau-nernst", "gau-nernst's blog", "https://gau-nernst.github.io/",
         Site("Thien Tran", "https://gau-nernst.github.io/index.xml", selector="article", math=True, drop=["header:has(> h1)", "nav"])),
    # Inference engines: deep systems posts, minus day-0 model support notes and partner/event PR.
    feed("vllm-blog", "vLLM Blog", "https://vllm.ai/blog",
         Site("vLLM", "https://vllm.ai/blog/rss.xml", limit=15, selector="article", math=True, dollars=False, min_chars=1000,
              drop=["header", "footer", ".lg\\:hidden"],
              reject=INFERENCE_PR)),
    feed("lmsys", "LMSYS Org Blog", "https://www.lmsys.org/blog/",
         Site("LMSYS", lister=list_lmsys, limit=15, selector="article", math=True, min_chars=1000,
              drop=["header", ".toc-mobile", "nav.toc"],  # some posts redirect to the Miles site (nav.toc)
              reject=INFERENCE_PR)),
]
