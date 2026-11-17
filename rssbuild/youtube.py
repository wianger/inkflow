"""YouTube channels merged into one feed: each video gets an inline player and a
translated description; the channel name is the entry's author.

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
_CJK = re.compile(r"[\u3400-\u9fff]")
_URL = re.compile(r"https?://[^\s<>()]+[^\s<>().,;:!?'\"]")


def player(video_id: str, vertical: bool = False) -> str:
    # NetNewsWire strips position/aspect-ratio from wrapper elements, so the iframe
    # carries its own size: with width/height attributes NetNewsWire sets
    # aspect-ratio on the iframe itself and lets the height follow the width.
    src = f"https://www.youtube-nocookie.com/embed/{video_id}?playsinline=1&rel=0"
    w, h, width = (315, 560, "315px") if vertical else (560, 315, "100%")
    return (
        f'<p class="video"><iframe src="{escape(src)}" width="{w}" height="{h}" '
        f'style="display:block;width:{width};margin:0 auto;border:0" '
        'allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen '
        'referrerpolicy="strict-origin-when-cross-origin"></iframe></p>'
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
    SITE: str
    CHANNELS: dict[str, str]  # channel name -> channel id (the "UC..." id)
    FEED_LIMIT: int = 100
    PARALLEL: int = 3

    def update(self, cache: dict[str, Entry], translate: bool = True, max_new: int = 40, log=print) -> dict[str, Entry]:
        s = session()
        todo = []
        for name, channel_id in self.CHANNELS.items():
            url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
            try:
                root = ET.fromstring(get(s, url).content)
            except Exception as ex:  # one broken channel shouldn't stop the others
                log(f"[{self.NAME}] FAILED channel {name}: {ex}")
                continue
            for e in root.findall("a:entry", NS):
                vid = e.findtext("yt:videoId", "", NS)
                if vid and not (vid in cache and (cache[vid].translated or not translate)):
                    todo.append((name, e))
        todo.sort(key=lambda t: t[1].findtext("a:published", "", NS), reverse=True)
        todo = todo[:max_new]
        log(f"[{self.NAME}] {len(todo)} videos to process")
        lock = threading.Lock()

        def work(job: tuple[str, ET.Element]) -> None:
            channel, e = job
            vid = e.findtext("yt:videoId", "", NS)
            title_en = e.findtext("a:title", "", NS).strip()
            link = e.find("a:link", NS).get("href")
            desc = description_html(e.findtext("media:group/media:description", "", NS))
            try:
                # Channels that already title in Chinese (often bilingual) stay as they are.
                if translate and not _CJK.search(title_en):
                    title_zh, desc = translate_article(title_en, desc or f"<p>{escape(title_en)}</p>", log=lambda *_: None)
                    title = f"{title_zh}｜{title_en}"
                else:
                    title = title_en
            except Exception as ex:
                log(f"[{self.NAME}] FAILED {link}: {ex}")
                return
            published = e.findtext("a:published", "", NS)
            log(f"[{self.NAME}] {published[:10]} {channel}: {title}")
            with lock:
                cache[vid] = Entry(id=vid, title=title, link=link, published=published,
                                   content=player(vid, "/shorts/" in link) + desc, translated=translate,
                                   author=channel)

        with ThreadPoolExecutor(self.PARALLEL) as pool:
            list(pool.map(work, todo))
        return cache


youtube = YouTubeSource(
    NAME="youtube",
    TITLE="YouTube",
    SITE="https://www.youtube.com/",
    CHANNELS={
        "3Blue1Brown": "UCYO_jab_esuFRV4b17AJtAw",
        "Marques Brownlee": "UCBJycsmduvYEL83R_U4JriQ",
        "Clear English with Eric": "UCK9jE3K7nc5IPNYk-fc_BOw",
        "Linus Tech Tips": "UCXuqSBlHAE6Xw-yeJA0Tunw",
        "Foyege": "UC9BOkPw7IAaVO4_bU6tcJTA",
        "許藍方博士 Dr. Gracie": "UCsc1dZtJfAsWegx-Ri7BElw",
        "Two Minute Papers": "UCbfYPyITQ-7l4upoX8nvctg",
        "Dwarkesh Patel": "UCXl4i9dYBrFOabk0xGmbkRA",
    },
)
