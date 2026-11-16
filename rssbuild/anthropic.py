"""Anthropic Engineering blog: scrape (no official feed) + translate to Chinese."""

from __future__ import annotations

import re
import time

from bs4 import BeautifulSoup

from .common import Entry, clean_html, get, session
from .translate import translate_article

NAME = "anthropic-engineering"
TITLE = "Anthropic Engineering（中文）"
SITE = "https://www.anthropic.com/engineering"
BASE = "https://www.anthropic.com"

# Articles listed on /engineering live under /research/<slug>.
_LINK_RE = re.compile(r'href="(/(?:research|engineering)/(?!team/)[a-z0-9][a-z0-9-]+)"')


def list_articles(s) -> list[str]:
    html = get(s, SITE).text
    seen: list[str] = []
    for path in _LINK_RE.findall(html):
        if path not in seen:
            seen.append(path)
    return [BASE + p for p in seen]


def fetch_article(s, url: str) -> tuple[str, str, str]:
    soup = BeautifulSoup(get(s, url).text, "html.parser")
    title = soup.find("meta", property="og:title")["content"].strip()
    pub = soup.find("meta", property="article:published_time")
    published = pub["content"] if pub else soup.find("time")["datetime"]
    body = soup.find(attrs={"data-article-body": True})
    if body is None:
        raise RuntimeError(f"no article body in {url}")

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
    new = 0
    for url in list_articles(s):
        # Re-process entries cached without translation once a key is available.
        if url in cache and (cache[url].translated or not translate):
            continue
        if new >= max_new:
            break
        try:
            title_en, published, content_en = fetch_article(s, url)
            log(f"[anthropic] {title_en}")
            if translate:
                title_zh, content_zh = translate_article(title_en, content_en, log=log)
                title = f"{title_zh}｜{title_en}"
                note = f'<p><em>机器翻译自 <a href="{url}">{title_en}</a>（DeepSeek）</em></p><hr/>'
                content = note + content_zh
            else:
                title, content = title_en, content_en
        except Exception as e:
            log(f"[anthropic] FAILED {url}: {e}")
            continue
        cache[url] = Entry(id=url, title=title, link=url, published=published, content=content, translated=translate)
        new += 1
        time.sleep(1)
    return cache
