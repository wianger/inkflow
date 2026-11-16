"""科学空间 (spaces.ac.cn): full text + MathML from a summary-only feed."""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from .common import Entry, clean_html, get, session
from .mathml import render_math

NAME = "kexue"
TITLE = "科学空间|Scientific Spaces（全文）"
SITE = "https://spaces.ac.cn/"
FEED_URL = "https://spaces.ac.cn/feed"


def fetch_article(s, url: str) -> str:
    # The site answers the first cookie-less request with 403 / a JS redirect
    # and sets a cookie; the session's retry then gets the real page.
    for _ in range(4):
        r = get(s, url, tries=4)
        r.encoding = "utf-8"
        if 'id="PostContent"' in r.text:
            break
        time.sleep(2)
    else:
        raise RuntimeError(f"could not get article body from {url}")

    soup = BeautifulSoup(r.text, "html.parser")
    body = soup.find(id="PostContent")
    # Everything from the "转载到请包括本文地址" footer onward is boilerplate.
    for p in body.find_all("p"):
        if "转载到请包括本文地址" in p.get_text():
            for sib in list(p.find_next_siblings()):
                sib.decompose()
            p.decompose()
            break
    # Heading permalinks: <h2>基础回顾<a href="#基础回顾"> #</a></h2>
    for a in body.select("h1 a, h2 a, h3 a, h4 a"):
        if (a.get("href") or "").startswith("#"):
            a.decompose()
    clean_html(body, url)
    inner = "".join(str(c) for c in body.contents)
    return render_math(inner)


def update(cache: dict[str, Entry], log=print) -> dict[str, Entry]:
    s = session()
    root = ET.fromstring(get(s, FEED_URL).content)
    for item in root.iter("item"):
        link = item.findtext("link").strip()
        guid = (item.findtext("guid") or link).strip()
        if guid in cache:
            continue
        title = item.findtext("title").strip()
        log(f"[kexue] fetching {title}")
        try:
            content = fetch_article(s, link)
        except Exception as e:  # keep going; retry next run
            log(f"[kexue] FAILED {link}: {e}")
            continue
        published = parsedate_to_datetime(item.findtext("pubDate")).isoformat()
        cache[guid] = Entry(id=guid, title=title, link=link, published=published, content=content)
        time.sleep(1)
    return cache
