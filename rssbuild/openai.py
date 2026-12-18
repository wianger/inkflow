"""OpenAI Research: full articles, with Chinese translation.

The research index spans several collections, including product releases whose
RSS category isn't Research. Official sitemaps identify the articles; the RSS
supplies titles and publication dates. Fetch article HTML directly, falling back
to Jina Reader's full HTML or Markdown when the site blocks ordinary requests.
"""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

import niquests
from markdown_it import MarkdownIt

from . import dom
from .common import NotArticle, clean_html, get, page_html
from .mathml import render_math

FEED_URL = "https://openai.com/news/rss.xml"
READER_INTERVAL = 3.1  # pace anonymous Reader requests across workers
_reader_lock = threading.Lock()
_reader_last_request = 0.0

SITEMAPS = tuple(
    f"https://openai.com/sitemap.xml/{collection}/"
    for collection in ("research", "publication", "conclusion", "milestone", "release")
)
_LOC = "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
_PATH = re.compile(r"/index/[a-z0-9][a-z0-9-]*/?")
_ERROR_PAGE = re.compile(
    r"\b(?:500 Internal Server Error|502 Bad Gateway|503 Service Unavailable|404 Not Found|Page not found)\b"
    r"|Skip to main content",
    re.I,
)


def article_url(url: str) -> str:
    """Canonical English article URL; exclude indexes and localized copies."""
    parts = urlsplit(url.strip())
    if parts.scheme != "https" or parts.netloc != "openai.com" or not _PATH.fullmatch(parts.path):
        return ""
    return f"https://openai.com{parts.path.rstrip('/')}"


def list_article_urls(s) -> set[str]:
    urls = set()
    for sitemap in SITEMAPS:
        root = ET.fromstring(get(s, sitemap).content or b"")
        for loc in root.iter(_LOC):
            url = article_url(loc.text or "")
            if url:
                urls.add(url)
    if not urls:
        raise LookupError("no English OpenAI Research articles found in sitemaps")
    return urls


def list_articles(s) -> list[tuple[str, str, str]]:
    urls = list_article_urls(s)
    root = ET.fromstring(get(s, FEED_URL).content or b"")
    articles = {}
    for item in root.iter("item"):
        url = article_url(item.findtext("link") or "")
        date = item.findtext("pubDate")
        if url not in urls or not date:
            continue
        try:
            published = parsedate_to_datetime(date).isoformat()
        except TypeError, ValueError:  # one bad date must not fail the whole feed
            continue
        title = (item.findtext("title") or "").strip()
        articles[url] = (url, title, published)
    if not articles:
        raise LookupError("no OpenAI Research articles matched the official RSS")
    return sorted(articles.values(), key=lambda a: a[2], reverse=True)


# Charts colour their marks with CSS variables defined in the page's <style>,
# which readers never see, so the charts would render blank. Resolve them to
# concrete (light-theme) colours; text follows the reader's own text colour.
_CHART_COLORS = json.loads((Path(__file__).with_name("openai_chart_colors.json")).read_text("utf-8"))
_CHART_FIXED = {
    "--dotcom-chart-color-foreground": "currentColor",
    "--dotcom-chart-color-secondary-foreground": "color-mix(in srgb, currentColor 15%, transparent)",
    "--dotcom-chart-color-background": "var(--background-color, transparent)",
}
_CSS_VAR_DEF = re.compile(r"(--[\w-]+)\s*:\s*([^;{}]+)")
_HIDDEN_MARK = re.compile(r'<g\b[^>]*\brole-mark\b[^>]*?(\s*style="\s*opacity:\s*0;?\s*")[^>]*>')
_CSS_VAR_USE = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,[^()]*)?\)")


def page_chart_colors(page: dom.Node) -> dict[str, str]:
    colors = dict(_CHART_COLORS)
    seen = set()
    for style in page.css("style"):
        for name, value in _CSS_VAR_DEF.findall(style.text()):
            if "chart" in name and name not in seen:  # first definition = light theme
                seen.add(name)
                colors[name] = value.strip()
    return colors


def resolve_chart_colors(markup: str, colors: dict[str, str]) -> str:
    def value(name: str, depth: int = 0) -> str:
        if name in _CHART_FIXED:
            return _CHART_FIXED[name]
        v = colors.get(name, "currentColor")
        return _CSS_VAR_USE.sub(lambda m: value(m[1], depth + 1), v) if depth < 5 else "currentColor"

    markup = _CSS_VAR_USE.sub(lambda m: value(m[1]) if "chart" in m[1] else m[0], markup)
    # Vega marks start transparent and fade in by script; the page is captured
    # before that, so show them.
    return _HIDDEN_MARK.sub(lambda m: m[0].replace(m[1], ""), markup)


CHART_MIN_WIDTH = 600  # px; narrower and the chart labels become unreadable
_SIZING = re.compile(r"(?:^|;)\s*(?:(?:min-|max-)?width|height)\s*:[^;]*", re.I)


def svg_markup(svg: dom.Node) -> str:
    """Charts are exported at a fixed pixel width (e.g. 900px). Scale them to the
    column, but no narrower than CHART_MIN_WIDTH: on a phone the chart scrolls
    sideways inside its own box, like a wide formula, instead of shrinking its
    labels to a few pixels. Small SVGs (icons) only get capped at the column."""
    attrs = svg.attrs
    style = _SIZING.sub("", attrs.get("style") or "").strip().strip(";")
    style = style + ";" if style else ""
    box = (attrs.get("viewBox") or attrs.get("viewbox") or "").replace(",", " ").split()
    try:
        width = float(box[2]) if len(box) == 4 else float(attrs.get("width") or 0)
    except ValueError:
        width = 0
    if width < 400:
        attrs["style"] = style + "max-width:100%;height:auto"
        return svg.html or ""
    attrs["style"] = style + f"width:100%;min-width:{min(width, CHART_MIN_WIDTH):.0f}px;max-width:{width:.0f}px;height:auto"
    return (
        f'<div class="chart-scroll" style="overflow-x:auto;overflow-y:hidden;-webkit-overflow-scrolling:touch">{svg.html}</div>'
    )


def mark_missing_charts(article: dom.Node, url: str, note: str) -> None:
    """Some charts are drawn by page scripts only when scrolled into view, so the
    fetched page has just their caption. Point to the original instead."""
    media = "img, svg, math, table, video, iframe, picture, canvas"
    for figure in article.css("figure"):
        if figure.css_first(media) is not None or "<openai-figure-" in (figure.html or ""):
            continue
        caption = figure.css_first("figcaption")
        rest = dom.text(figure).replace(dom.text(caption), "") if caption is not None else dom.text(figure)
        if rest.strip():
            continue
        dom.prepend_html(figure, f'<p class="chart-missing"><a href="{escape(url)}">{escape(note)}</a></p>')


# Vega-Lite charts. The page draws them in the browser (lazily, when scrolled
# into view), so a fetched page often has only an empty placeholder
# <div id="linkId">. The full spec and theme are in the Next.js payload; render
# them to static SVG with Vega in node instead.
_NEXT_CHUNK = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')
_THEME_TOKEN = re.compile(r"theme(\d+)(?:_([a-z]+))?|(light|dark)_([a-z]+)")
_SHADE = {"light": 4, "dark": 2}  # light_blue == theme4_blue, as the site's charts use them
VEGA_CONFIG = {
    "background": None,
    "font": '-apple-system, "Helvetica Neue", "PingFang SC", sans-serif',
    "view": {"stroke": None},
    "axis": {
        "labelColor": "currentColor",
        "titleColor": "currentColor",
        "domainColor": "currentColor",
        "tickColor": "currentColor",
        "gridColor": "color-mix(in srgb, currentColor 15%, transparent)",
        "labelFontSize": 12,
        "titleFontSize": 12,
        "titleFontWeight": "normal",
    },
    "legend": {"labelColor": "currentColor", "titleColor": "currentColor", "labelFontSize": 12, "orient": "bottom"},
    "header": {"labelColor": "currentColor", "titleColor": "currentColor"},
    "text": {"color": "currentColor"},
    "rule": {"color": "currentColor"},
}


def page_vega_charts(html: str) -> list[dict]:
    """[{"dotcomConfig": {...linkId, theme, minWidth...}, "vegaLiteSpec": {...}}]"""
    try:
        payload = "".join(json.loads(f'"{m}"') for m in _NEXT_CHUNK.findall(html))
    except ValueError:
        return []
    # Some pages arrive with the string '$' in chart expressions mangled into
    # '/script> (a "$'" replacement pattern applied upstream); restore it.
    payload = payload.replace("'/script>", "'$'")
    decoder, charts = json.JSONDecoder(), []
    rows = _flight_rows(payload)
    for m in re.finditer(r'(?:"id":"([\w-]+)",(?:"anchorId":"([\w-]+)",)?)?"data":(?=\{"dotcomConfig")', payload):
        try:
            chart = _resolve_refs(decoder.raw_decode(payload, m.end())[0], rows)
        except ValueError:
            continue
        # The placeholder is <div id=...> with the linkId, the component id or
        # anchor id, or "chart-" + component id, depending on the page.
        slots = [chart["dotcomConfig"].get("linkId"), m[1], m[2], m[1] and f"chart-{m[1]}"]
        chart["slots"] = list(dict.fromkeys(x for x in slots if x))
        if isinstance(chart.get("vegaLiteSpec"), dict) and chart["slots"]:
            charts.append(chart)
    return charts


def _flight_rows(payload: str) -> dict[str, object]:
    """React Flight rows ("1df:<json>\n" or "1df:T<hex byte length>,<text>"):
    repeated values in a spec are sent once and referenced as "$1df". Text rows
    have no terminating newline, so walk the rows in order."""
    rows, pos, row = {}, 0, re.compile(r"([0-9a-f]+):(?:T([0-9a-f]+),)?")
    data = payload.encode()
    # Work on bytes, since text row lengths count UTF-8 bytes.
    while pos < len(data):
        m = row.match(data[pos : pos + 40].decode("utf-8", "ignore"))
        if not m:
            nl = data.find(b"\n", pos)
            if nl < 0:
                break
            pos = nl + 1
            continue
        start = pos + len(m[0].encode())
        if m[2]:
            end = start + int(m[2], 16)
            rows[m[1]] = data[start:end].decode("utf-8", "ignore")
            pos = end
            continue
        nl = data.find(b"\n", start)
        end = len(data) if nl < 0 else nl
        try:
            rows[m[1]] = json.loads(data[start:end])
        except ValueError:
            pass
        pos = end + 1
    return rows


def _resolve_refs(value, rows: dict, depth: int = 0):
    if isinstance(value, dict):
        return {k: _resolve_refs(v, rows, depth) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_refs(v, rows, depth) for v in value]
    if isinstance(value, str) and value.startswith("$"):
        if value.startswith("$$"):
            return value[1:]  # an escaped literal "$..."
        m = re.fullmatch(r"\$([0-9a-f]+)", value)
        if m and m[1] in rows and depth < 10:
            return _resolve_refs(rows[m[1]], rows, depth + 1)
    return value


def theme_colors(spec, theme, tokens=None) -> object:
    """Replace the site's colour tokens (theme1, theme4_blue, light_blue, ...)
    with colours. `tokens` (dataColorTokens) names the colours of theme1..N."""

    def color(token: str) -> str:
        m = _THEME_TOKEN.fullmatch(token)
        if not m:
            return token
        n, family = (int(m[1]), m[2]) if m[1] else (_SHADE[m[3]], m[4])
        if not family and tokens:
            named = _THEME_TOKEN.fullmatch(tokens[min(n, len(tokens)) - 1] or "")
            # Only follow a token that names a colour family, so lists that
            # refer to each other (theme1 -> theme2 -> theme1) can't loop.
            if named and (named[2] or named[4]):
                return color(named[0])
        if isinstance(theme, dict):
            light = theme.get("light") or {}
            if not family and light.get("fill"):
                fills = light["fill"]
                return fills[min(n, len(fills)) - 1]
        if not family:
            family = theme if isinstance(theme, str) and theme else "multi"
        return _CHART_COLORS.get(f"--dotcom-chart-theme-{family}-{n}-ink", "currentColor")

    if isinstance(spec, dict):
        return {k: theme_colors(v, theme, tokens) for k, v in spec.items()}
    if isinstance(spec, list):
        return [theme_colors(v, theme, tokens) for v in spec]
    return color(spec) if isinstance(spec, str) else spec


def render_vega(items: list[dict]) -> list[str | None]:
    if not items:
        return []
    root = Path(__file__).resolve().parent.parent
    proc = subprocess.run(
        ["node", str(root / "rssbuild" / "vega2svg.mjs")],
        input=json.dumps({"items": items, "config": VEGA_CONFIG}).encode(),
        capture_output=True,
        cwd=root,
        timeout=300,
    )
    if proc.returncode:
        return [None] * len(items)
    return json.loads(proc.stdout)


def rebuild_vega_charts(article: dom.Node, html: str) -> int:
    jobs = []
    for chart in page_vega_charts(html):
        config = chart["dotcomConfig"]
        # Some pages put the same id on the <figure> and on the placeholder inside
        # it; take the innermost, so the caption survives.
        slot = next((t[-1] for t in (article.css(f'[id="{i}"]') for i in chart["slots"]) if t), None)
        if slot is None or any(slot.mem_id == used.mem_id for used, _, _ in jobs):
            continue  # not in the article body, or a repeat of a chart already queued
        spec = theme_colors(dict(chart["vegaLiteSpec"]), config.get("theme"), config.get("dataColorTokens"))
        assert isinstance(spec, dict)
        title = spec.pop("title", None)
        width = int(config.get("minWidth") or CHART_MIN_WIDTH)
        height = int(width / config["aspectRatio"]) if config.get("aspectRatio") else int(config.get("minHeight") or 400)
        job = {"spec": spec, "width": width, "height": height}
        if config.get("labelCharLimit"):
            # The site wraps long category labels in script; do it in Vega.
            n = int(config["labelCharLimit"])
            job["config"] = {
                "axisBand": {
                    "labelLimit": 0,
                    "labelExpr": (f"split(trim(replace(datum.label, regexp('(.{{1,{n}}})(\\\\s+|$)', 'g'), '$1\\n')), '\\n')"),
                }
            }
        jobs.append((slot, title, job))
    svgs = render_vega([job for _, _, job in jobs])
    done = 0
    for (slot, title, _), svg in zip(jobs, svgs, strict=True):
        if not svg:
            continue
        # Keep the title as text outside the SVG, so it gets translated.
        if isinstance(title, dict):
            title, subtitle = title.get("text"), title.get("subtitle")
        else:
            subtitle = None
        parts = []
        for text, tag in ((title, "strong"), (subtitle, "span")):
            text = " ".join(text) if isinstance(text, list) else text
            if text:
                parts.append(f"<p><{tag}>{escape(text)}</{tag}></p>")
        dom.replace_html(slot, "".join(parts) + re.sub(r"^<svg\b", '<svg data-vega="1"', svg.strip(), count=1))
        done += 1
    return done


VIDEO_NOTE = "▶ Watch the video"


def vimeo_thumbnail(embed: str) -> str | None:
    try:
        r = niquests.get("https://vimeo.com/api/oembed.json", params={"url": embed, "width": "1280"}, timeout=20)
        r.raise_for_status()
        return r.json().get("thumbnail_url")
    except niquests.RequestException, ValueError:
        return None


def rebuild_videos(article: dom.Node, html: str, url: str) -> int:
    """Videos are mounted by script into empty [data-video-container] boxes; the
    payload has their embed URLs, in page order. Readers can't play them, so
    show the video's thumbnail linking to it."""
    boxes = article.css("[data-video-container]")
    twitch_boxes = article.css('[style*="--twitch-embed-aspect-ratio"]')
    if not boxes and not twitch_boxes:
        return 0
    try:
        payload = "".join(json.loads(f'"{m}"') for m in _NEXT_CHUNK.findall(html))
    except ValueError:
        return 0
    done = 0
    # Twitch past broadcasts: link to the video at the embedded timestamp.
    streams = re.findall(r'"data":\{"videoId":"(\d+)","time":"(\w*)"[^\n]{0,400}?"reactComponent":"TwitchDirectEmbed"', payload)
    if len(streams) == len(twitch_boxes):
        for box, (video, at) in zip(twitch_boxes, streams, strict=True):
            link = f"https://www.twitch.tv/videos/{video}" + (f"?t={at}" if at else "")
            dom.replace_html(box, f'<p data-video="1"><a href="{escape(link)}">{escape(VIDEO_NOTE)}</a></p>')
            done += 1
    embeds = list(dict.fromkeys(e.replace("&amp;", "&") for e in re.findall(r'"videoEmbedUrl":"([^"]+)"', payload)))
    if not boxes or len(embeds) != len(boxes):
        return done
    for box, embed in zip(boxes, embeds, strict=True):
        m = re.search(r"player\.vimeo\.com/video/(\d+)(?:\?h=(\w+))?", embed)
        link = f"https://vimeo.com/{m[1]}" + (f"/{m[2]}" if m[2] else "") if m else embed
        thumb = vimeo_thumbnail(embed) if m else None
        image = f'<img src="{escape(thumb)}" alt="">' if thumb else ""
        dom.replace_html(box, f'<p data-video="1"><a href="{escape(link)}">{image}{escape(VIDEO_NOTE)}</a></p>')
    return done + len(boxes)


def parse_article(html: str, url: str) -> str:
    page = dom.parse(html).root
    assert page is not None
    chart_colors = page_chart_colors(page)
    article = page.css_first("main > article")
    if article is None:
        raise LookupError(f"no article body in {url}")

    # The first block is a decorative hero. Keep its description and paper/code
    # links, while dropping artwork, the repeated title and audio/share controls.
    hero = next(iter(dom.elements(article)), None)
    if hero is not None and (hero.css_first("h1") or hero.css_first("[data-article-hero-actions]")):
        copy = hero.css("[data-article-hero-copy-region] p")
        lead = [p.html or "" for p in copy]
        for a in hero.css("a[href]"):
            if not any(dom.is_inside(a, p) for p in copy) and re.search(r"paper|github|\bcode\b|proof", dom.text(a), re.I):
                lead.append(f"<p>{a.html}</p>")
        dom.replace_html(hero, "<div>" + "".join(lead) + "</div>")

    for child in dom.elements(article):
        if any(dom.text(h) in {"Keep reading", "Related articles"} for h in child.css("h2, h3")):
            child.decompose()
    rebuild_vega_charts(article, html)
    rebuild_videos(article, html, url)
    for tag in article.css("nav, button, [data-read-aloud-ui], .sr-only, .katex-html"):
        if tag.parent is not None:
            tag.decompose()

    for script in article.css('script[type^="math/tex"]'):
        delimiters = (r"\[", r"\]") if "mode=display" in (script.attrs.get("type") or "") else (r"\(", r"\)")
        script.replace_with(delimiters[0] + script.text() + delimiters[1])

    # Preserve native MathML and chart SVGs through the shared HTML cleaner.
    # Small inline SVGs are link/control icons, rather than article figures.
    figures = []
    for tag in dom.outermost(article.css("math, svg, [data-video]")):
        if tag.tag == "svg" and not (tag.css_first("text") or any(p.tag == "figure" for p in _ancestors(tag))):
            tag.decompose()
            continue
        for script in tag.css("script"):
            script.decompose()
        for element in [tag, *dom.descendants(tag)]:
            for attr in [a for a in element.attrs.keys() if a.lower().startswith("on")]:
                del element.attrs[attr]
        markup = svg_markup(tag) if tag.tag == "svg" else tag.html or ""
        figures.append(resolve_chart_colors(markup, chart_colors))
        n = len(figures) - 1
        dom.replace_html(tag, f"<openai-figure-{n}></openai-figure-{n}>")

    mark_missing_charts(article, url, "Figure not available here: view it in the original article ↗")
    clean_html(article, url)
    article.unwrap_tags(["div", "span", "section"])  # not "article": that would unwrap the root itself
    for nested in article.css("article"):  # css() includes the node itself
        if nested.mem_id != article.mem_id:
            nested.unwrap()
    text = dom.text(article)
    if len(text) < 200:  # the page itself, without a body (e.g. a retired post)
        raise NotArticle(f"empty article body in {url}")
    # Error pages (e.g. a 500 served through Reader) are long enough to pass the
    # length check because of the site's navigation and footer; never cache them.
    if _ERROR_PAGE.search(text[:3000]):
        raise LookupError(f"error page instead of article body in {url}")
    content = render_math(article.inner_html or "")
    for i, figure in enumerate(figures):
        content = content.replace(f"<openai-figure-{i}></openai-figure-{i}>", figure)
    return content


def _ancestors(node: dom.Node):
    p = node.parent
    while p is not None:
        yield p
        p = p.parent


def parse_reader_markdown(text: str, url: str) -> str:
    """Reader's article extraction is full text, not an RSS summary."""
    source = re.search(r"^URL Source: (.+)$", text, re.M)
    _, separator, body = text.partition("\nMarkdown Content:\n")
    if not source or article_url(source[1]) != article_url(url) or not separator:
        raise LookupError(f"invalid Reader article response for {url}")
    if re.search(r"^Warning:.*(?:403|429|challenge)", text, re.M | re.I) or re.search(
        r"enable javascript and cookies|just a moment|verify you are human", body[:500], re.I
    ):
        raise LookupError(f"Reader returned a challenge for {url}")

    # Markdown escaping otherwise consumes the backslashes in \(...\).
    formulas = []

    def stash(match):
        formulas.append(match[0])
        return f"OPENAILATEXPLACEHOLDER{len(formulas) - 1}END"

    body = re.sub(r"\\\(.*?\\\)|\\\[.*?\\\]|\$\$.*?\$\$", stash, body, flags=re.S)
    html = MarkdownIt("commonmark", {"html": False}).enable("table").render(body)
    for i, formula in enumerate(formulas):
        html = html.replace(f"OPENAILATEXPLACEHOLDER{i}END", escape(formula))
    return parse_article(f"<main><article>{html}</article></main>", url)


def fetch_article(s, url: str) -> str:
    global _reader_last_request
    try:
        response = s.get(url + "/", timeout=30)
        response.raise_for_status()
        return parse_article(page_html(response), url)
    except NotArticle:
        raise
    except niquests.RequestException, LookupError:
        pass

    last = None
    for attempt in range(3):
        # One shared limiter covers all workers and retries.
        with _reader_lock:
            time.sleep(max(0, READER_INTERVAL - (time.monotonic() - _reader_last_request)))
            _reader_last_request = time.monotonic()
        headers = {} if attempt == 2 else {"X-Respond-With": "html", "X-Wait-For-Selector": "main article"}
        if attempt == 1:
            headers["X-No-Cache"] = "true"
        # The two URL forms have separate Reader caches. The HTTP origin
        # redirects to the same HTTPS article, and avoids stale challenge HTML.
        reader_url = url.replace("https://", "http://", 1) if attempt == 1 else url
        try:
            response = s.get("https://r.jina.ai/" + reader_url + "/", headers=headers, timeout=90)
            response.raise_for_status()
            text = page_html(response)
            return parse_reader_markdown(text, url) if attempt == 2 else parse_article(text, url)
        except (niquests.RequestException, LookupError) as e:  # incl. NotArticle: Reader may serve stale pages
            last = e
            if attempt < 2:
                time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"could not fetch full article {url}: {last}")


def list_items(s) -> list:
    """Lister for the pipeline (sites.Site): every research article the RSS dates."""
    from .sites import Item

    return [Item(id=url, title=title, link=url, published=published) for url, title, published in list_articles(s)]


def fetch_item(s, item) -> str:
    """Fetcher for the pipeline: the finished article body."""
    return fetch_article(s, item.link)
