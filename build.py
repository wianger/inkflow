"""Build full-text feeds into public/.

    uv run build.py                 # update caches + write feeds
    uv run build.py --no-fetch      # only regenerate feeds from data/
    FEED_BASE_URL=https://you.github.io/rss uv run build.py
"""

from __future__ import annotations

import argparse
import os
import shutil
import zipfile
from html import escape
from urllib.parse import quote

from rssbuild import anthropic, kexue, openai
from rssbuild.rssfeed import ahead_of_ai
from rssbuild.common import PUBLIC_DIR, ROOT, load_cache, save_cache, write_atom

FEED_LIMIT = 30

SOURCES = {
    "kexue": kexue,
    "anthropic": anthropic,
    "openai": openai,
    "ahead-of-ai": ahead_of_ai,
}

# name, directory under theme/
THEMES = [("铅字", "qianzi")]


def write_youtube_test(base: str) -> None:
    """Temporary feed for checking which YouTube embed plays inside NetNewsWire."""
    from rssbuild.common import Entry

    vid = "V_uq3v6xK-4"
    box = '<div style="position:relative;aspect-ratio:16/9;margin:0 0 1em">{}</div>'
    frame = (
        '<iframe src="{}" style="position:absolute;inset:0;width:100%;height:100%;border:0" '
        'allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen{}></iframe>'
    )
    variants = [
        ("A", "youtube.com/embed", f"https://www.youtube.com/embed/{vid}?playsinline=1", ""),
        ("B", "youtube-nocookie + referrerpolicy", f"https://www.youtube-nocookie.com/embed/{vid}?playsinline=1",
         ' referrerpolicy="strict-origin-when-cross-origin"'),
        ("C", "embed + origin", f"https://www.youtube.com/embed/{vid}?playsinline=1&origin={base}",
         ' referrerpolicy="strict-origin-when-cross-origin"'),
        ("D", "via this site's yt.html", f"{base}/yt.html?v={vid}", ""),
    ]
    entries = []
    for i, (key, label, src, extra) in enumerate(variants):
        entries.append(Entry(
            id=f"{base}/yt-test/{key}",
            title=f"测试 {key}：{label}",
            link=f"https://www.youtube.com/watch?v={vid}",
            published=f"2026-11-17T00:0{i}:00Z",
            content=f"<p>方式 {key}（{label}）</p>" + box.format(frame.format(src, extra)),
        ))
    entries.reverse()
    write_atom(PUBLIC_DIR / "youtube-test.xml", title="YouTube 播放测试", site="https://www.youtube.com/@3blue1brown",
               self_url=f"{base}/youtube-test.xml", entries=entries)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--only", choices=list(SOURCES))
    args = ap.parse_args()

    base = os.environ.get("FEED_BASE_URL", "http://localhost:8000").rstrip("/")
    translate = bool(os.environ.get("DEEPSEEK_API_KEY"))
    if not translate:
        print("DEEPSEEK_API_KEY not set: English posts will stay untranslated")

    feeds = []
    max_new = int(os.environ.get("MAX_NEW", "40"))
    for short, mod in SOURCES.items():
        kw = {} if mod is kexue else {"translate": translate, "max_new": max_new}
        cache = load_cache(mod.NAME)
        if not args.no_fetch and args.only in (None, short):
            try:
                cache = mod.update(cache, **kw)
            finally:
                save_cache(mod.NAME, cache)
        limit = getattr(mod, "FEED_LIMIT", FEED_LIMIT)
        # For translated sources, hold back entries until they are translated: readers
        # keep the first version they see, so an English entry would never be replaced.
        ready = lambda e: e.content and (mod is kexue or not translate or e.translated)
        entries = sorted(filter(ready, cache.values()), key=lambda e: e.published, reverse=True)[:limit]
        fname = f"{mod.NAME}.xml"
        write_atom(PUBLIC_DIR / fname, title=mod.TITLE, site=mod.SITE, self_url=f"{base}/{fname}", entries=entries)
        feeds.append((mod.TITLE, fname, len(entries)))

    # NetNewsWire themes, installable via netnewswire://theme/add?url=<zip>.
    # Themes can't ship font files, so fonts are served from this site by absolute URL;
    # each theme = its fonts.css + the shared stylesheet/templates.
    shutil.copytree(ROOT / "fonts", PUBLIC_DIR / "fonts", dirs_exist_ok=True)
    shutil.copytree(ROOT / "static", PUBLIC_DIR, dirs_exist_ok=True)
    write_youtube_test(base)
    common = ROOT / "theme" / "common"
    theme_links = []
    for label, d in THEMES:
        folder = f"{d.capitalize()}.nnwtheme"
        zip_path = PUBLIC_DIR / f"{folder}.zip"
        css = (ROOT / "theme" / d / "fonts.css").read_text("utf-8") + "\n" + (common / "stylesheet.css").read_text("utf-8")
        css = css.replace("__FONT_BASE__", f"{base}/fonts")
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{folder}/Info.plist", (ROOT / "theme" / d / "Info.plist").read_bytes())
            z.writestr(f"{folder}/stylesheet.css", css)
            for t in ("template.html", "template7.3.html"):
                z.writestr(f"{folder}/{t}", (common / t).read_bytes())
        install = "netnewswire://theme/add?url=" + quote(f"{base}/{zip_path.name}", safe="")
        theme_links.append(f'<li><a href="{escape(install)}">安装「{label}」</a>（<a href="{escape(zip_path.name)}">zip</a>）</li>')

    items = "\n".join(
        f'<li><a href="{escape(f)}">{escape(t)}</a> — {n} 篇<br><code>{escape(base)}/{escape(f)}</code></li>' for t, f, n in feeds
    )
    (PUBLIC_DIR / "index.html").write_text(
        f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Full-text feeds</title>
<style>body{{font:16px/1.7 -apple-system,"PingFang SC",sans-serif;max-width:40rem;margin:2rem auto;padding:0 16px}}code{{word-break:break-all;font-size:.85em}}li{{margin:.6em 0}}</style>
<h1>全文订阅源</h1><ul>{items}</ul>
<h2>NetNewsWire 主题</h2>
<p>在装有 NetNewsWire 的 iPhone / Mac 上点击安装，然后在 设置 → 文章主题 中选择：</p><ul>{"".join(theme_links)}</ul>""",
        "utf-8",
    )
    print("wrote", ", ".join(f for _, f, _ in feeds))


if __name__ == "__main__":
    main()
