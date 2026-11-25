"""Sources that already have an RSS feed: re-publish with Chinese translation.

- Ahead of AI (Substack): feed carries full text -> clean + translate the body.
"""

from __future__ import annotations

import threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from html import escape
from typing import Callable

from bs4 import BeautifulSoup

from .common import Entry, clean_html, get, is_paid_preview, session
from .translate import translate_article

CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"


@dataclass
class RSSSource:
    NAME: str
    TITLE: str
    SITE: str
    FEED_URL: str
    full_text: bool  # True: translate content:encoded; False: translate the summary only
    accept: Callable[[ET.Element], bool] = lambda item: True
    drop_selectors: list[str] = field(default_factory=list)
    FEED_LIMIT: int | None = None
    PARALLEL: int = 3

    def _body(self, item: ET.Element, link: str) -> str:
        if not self.full_text:
            summary = (item.findtext("description") or "").strip()
            return f"<p>{escape(BeautifulSoup(summary, 'html.parser').get_text())}</p>"
        soup = BeautifulSoup(item.findtext(CONTENT) or item.findtext("description") or "", "html.parser")
        for sel in self.drop_selectors:
            for t in soup.select(sel):
                t.decompose()
        clean_html(soup, link)
        return str(soup)

    def update(self, cache: dict[str, Entry], translate: bool = True, max_new: int = 40, log=print) -> dict[str, Entry]:
        root = ET.fromstring(get(session(), self.FEED_URL).content)
        todo = []
        for item in root.iter("item"):
            link = (item.findtext("link") or "").strip()
            guid = (item.findtext("guid") or link).strip()
            if not link or not self.accept(item):
                continue
            if is_paid_preview(item.findtext(CONTENT) or ""):  # paid post: only a teaser in the feed
                cache.pop(guid, None)
                continue
            if guid in cache and (cache[guid].translated or not translate):
                continue
            todo.append((guid, link, item))
        todo = todo[:max_new]
        log(f"[{self.NAME}] {len(todo)} articles to process")
        lock = threading.Lock()

        def work(job) -> None:
            guid, link, item = job
            title_en = (item.findtext("title") or "").strip()
            published = parsedate_to_datetime(item.findtext("pubDate")).isoformat()
            try:
                body = self._body(item, link)
                if translate:
                    title_zh, body = translate_article(title_en, body, log=lambda *_: None)
                    title = f"{title_zh}｜{title_en}"
                else:
                    title = title_en
            except Exception as e:
                log(f"[{self.NAME}] FAILED {link}: {e}")
                return
            if not self.full_text:
                body += f'<p><a href="{escape(link)}">阅读原文 →</a></p>'
            log(f"[{self.NAME}] {published[:10]} {title}")
            with lock:
                cache[guid] = Entry(id=guid, title=title, link=link, published=published, content=body, translated=translate)

        with ThreadPoolExecutor(self.PARALLEL) as pool:
            list(pool.map(work, todo))
        return cache


ahead_of_ai = RSSSource(
    NAME="ahead-of-ai",
    TITLE="Ahead of AI",
    SITE="https://magazine.sebastianraschka.com/",
    FEED_URL="https://magazine.sebastianraschka.com/feed",
    full_text=True,
    # Substack chrome: subscribe widgets, buttons, image "expand" overlays, <picture> sources.
    drop_selectors=[
        ".subscription-widget-wrap", ".subscription-widget", ".subscribe-widget",
        ".button-wrapper", ".captioned-button-wrap", ".image-link-expand",
        ".post-ufi", ".share-dialog", "source",
    ],
)

