"""Anthropic Research (anthropic.com/research, incl. engineering posts):
no official feed -> scrape + translate to Chinese."""

from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from bs4 import BeautifulSoup

from .common import Entry, clean_html, get, session, text_length
from .translate import translate_article

NAME = "anthropic-research"
TITLE = "Anthropic Research"
SITE = "https://www.anthropic.com/research"
BASE = "https://www.anthropic.com"
SITEMAP = "https://www.anthropic.com/sitemap.xml"
FEED_LIMIT = None  # keep every article in the feed
PARALLEL_ARTICLES = 3

_PATH_RE = re.compile(r"^/research/(?!team/)[a-z0-9][a-z0-9-]*$")
_HREF_RE = re.compile(r'href="(/research/[a-z0-9][a-z0-9-]*)"')
_LOC_RE = re.compile(r"<loc>https://www\.anthropic\.com(/research/[^<]+)</loc>\s*(?:<lastmod>([^<]+)</lastmod>)?")


def keep(e: Entry) -> bool:
    """Feed only real articles, not abstract-only paper stubs (their full text
    lives on transformer-circuits.pub or arXiv)."""
    return text_length(e.content) >= 600


def list_articles(s) -> list[str]:
    """All /research/<slug> pages, newest first as far as we can tell:
    the index page (newest posts) first, then the sitemap by lastmod."""
    paths: list[str] = []
    for p in _HREF_RE.findall(get(s, SITE).text) + _HREF_RE.findall(get(s, BASE + "/engineering").text):
        if _PATH_RE.match(p) and p not in paths:
            paths.append(p)
    locs = sorted(_LOC_RE.findall(get(s, SITEMAP).text), key=lambda x: x[1] or "", reverse=True)
    for p, _ in locs:
        if _PATH_RE.match(p) and p not in paths:
            paths.append(p)
    return [BASE + p for p in paths]


def fetch_article(s, url: str) -> tuple[str, str, str]:
    soup = BeautifulSoup(get(s, url).text, "html.parser")
    title = soup.find("meta", property="og:title")["content"].strip()
    pub = soup.find("meta", property="article:published_time")
    published = pub["content"] if pub else soup.find("time")["datetime"]
    body = soup.find(attrs={"data-article-body": True})
    if body is None:
        raise LookupError(f"no article body in {url}")

    # Authors / acknowledgements live in a sibling section after the body.
    extra = ""
    for h in soup.find_all(["h2", "h3"]):
        if h.get_text(strip=True) == "Acknowledgements":
            rich = h.find_next(attrs={"data-component": "RichTextWrapper"})
            if rich:
                clean_html(rich, url)
                extra = "<h3>Acknowledgements</h3>" + "".join(str(c) for c in rich.contents)
            break

    clean_html(body, url)
    # Unwrap layout-only <div>/<span> so the translator sees clean blocks.
    for t in body.find_all(["div", "span", "section"]):
        t.unwrap()
    return title, published, "".join(str(c) for c in body.contents) + extra


def update(cache: dict[str, Entry], translate: bool = True, max_new: int = 40, log=print) -> dict[str, Entry]:
    s = session()
    # Re-process entries cached without translation once a key is available.
    todo = [u for u in list_articles(s) if not (u in cache and (cache[u].translated or not translate))][:max_new]
    log(f"[anthropic] {len(todo)} articles to process")
    lock = threading.Lock()

    def work(url: str) -> None:
        try:
            title_en, published, content_en = fetch_article(s, url)
        except LookupError as e:  # page without an article body: remember, don't retry
            log(f"[anthropic] skip: {e}")
            with lock:
                cache[url] = Entry(id=url, title="", link=url, published="", content="", translated=True)
            return
        except Exception as e:
            log(f"[anthropic] FAILED {url}: {e}")
            return
        try:
            if translate:
                title_zh, content = translate_article(title_en, content_en, log=lambda *_: None)
                title = f"{title_zh}｜{title_en}"
            else:
                title, content = title_en, content_en
        except Exception as e:
            log(f"[anthropic] FAILED translating {url}: {e}")
            return
        log(f"[anthropic] {published[:10]} {title}")
        with lock:
            cache[url] = Entry(id=url, title=title, link=url, published=published, content=content, translated=translate)
        time.sleep(0.5)

    with ThreadPoolExecutor(PARALLEL_ARTICLES) as pool:
        list(pool.map(work, todo))
    return cache
