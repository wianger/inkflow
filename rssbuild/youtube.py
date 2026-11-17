"""YouTube channels: the official feed, with an inline player and a translated description.

The player is youtube-nocookie with an explicit referrer policy, which was
checked to play inside NetNewsWire on iPhone.
"""

from __future__ import annotations

import re
import threading
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from html import escape

from .common import Entry, get, session
from .translate import translate_article

NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}
_URL = re.compile(r"https?://[^\s<>()]+[^\s<>().,;:!?'\"]")


def player(video_id: str, vertical: bool = False) -> str:
    src = f"https://www.youtube-nocookie.com/embed/{video_id}?playsinline=1&rel=0"
    shape = "aspect-ratio:9/16;max-width:360px;margin:0 auto 1em" if vertical else "aspect-ratio:16/9;margin:0 0 1em"
    return (
        f'<div class="video" style="position:relative;{shape}">'
        f'<iframe src="{escape(src)}" style="position:absolute;inset:0;width:100%;height:100%;border:0" '
        'allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
        'referrerpolicy="strict-origin-when-cross-origin"></iframe></div>'
    )


def description_html(text: str) -> str:
    """Plain-text description -> paragraphs, line breaks kept, URLs linked."""

    def line(s: str) -> str:
        out, pos = [], 0
        for m in _URL.finditer(s):
            out += [escape(s[pos:m.start()]), f'<a href="{escape(m.group(0))}">{escape(m.group(0))}</a>']
            pos = m.end()
        return "".join(out) + escape(s[pos:])

    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    return "".join("<p>" + "<br>".join(line(l) for l in p.splitlines()) + "</p>" for p in paras)


@dataclass
class YouTubeSource:
    NAME: str
    TITLE: str
    CHANNEL_ID: str
    PARALLEL: int = 3

    @property
    def SITE(self) -> str:
        return f"https://www.youtube.com/channel/{self.CHANNEL_ID}"

    def update(self, cache: dict[str, Entry], translate: bool = True, max_new: int = 40, log=print) -> dict[str, Entry]:
        url = f"https://www.youtube.com/feeds/videos.xml?channel_id={self.CHANNEL_ID}"
        root = ET.fromstring(get(session(), url).content)
        todo = []
        for e in root.findall("a:entry", NS):
            vid = e.findtext("yt:videoId", "", NS)
            if vid and not (vid in cache and (cache[vid].translated or not translate)):
                todo.append(e)
        todo = todo[:max_new]
        log(f"[{self.NAME}] {len(todo)} videos to process")
        lock = threading.Lock()

        def work(e: ET.Element) -> None:
            vid = e.findtext("yt:videoId", "", NS)
            title_en = e.findtext("a:title", "", NS).strip()
            link = e.find("a:link", NS).get("href")
            desc = description_html(e.findtext("media:group/media:description", "", NS))
            try:
                if translate:
                    title_zh, desc = translate_article(title_en, desc or f"<p>{escape(title_en)}</p>", log=lambda *_: None)
                    title = f"{title_zh}｜{title_en}"
                else:
                    title = title_en
            except Exception as ex:
                log(f"[{self.NAME}] FAILED {link}: {ex}")
                return
            published = e.findtext("a:published", "", NS)
            log(f"[{self.NAME}] {published[:10]} {title}")
            with lock:
                cache[vid] = Entry(id=vid, title=title, link=link, published=published,
                                   content=player(vid, "/shorts/" in link) + desc, translated=translate)

        with ThreadPoolExecutor(self.PARALLEL) as pool:
            list(pool.map(work, todo))
        return cache


three_blue_one_brown = YouTubeSource(NAME="3blue1brown", TITLE="3Blue1Brown", CHANNEL_ID="UCYO_jab_esuFRV4b17AJtAw")
