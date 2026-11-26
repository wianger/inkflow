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

from rssbuild import anthropic, kexue, openai, snapshots
from rssbuild.rssfeed import ahead_of_ai
from rssbuild.sites import FEEDS as SITE_FEEDS
from rssbuild.common import PUBLIC_DIR, ROOT, load_cache, save_cache, write_atom

FEED_LIMIT = 30

SOURCES = {
    "kexue": kexue,
    "anthropic": anthropic,
    "openai": openai,
    "ahead-of-ai": ahead_of_ai,
    **{f.NAME: f for f in SITE_FEEDS},
}

# name, directory under theme/
THEMES = [("铅字", "qianzi")]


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
    contents = []  # every cached article, to tell which snapshot files are still used
    max_new = int(os.environ.get("MAX_NEW", "40"))
    for short, mod in SOURCES.items():
        kw = {} if mod is kexue else {"translate": translate, "max_new": max_new}
        cache = load_cache(mod.NAME)
        if not args.no_fetch and args.only in (None, short):
            try:
                cache = mod.update(cache, **kw)
            except Exception as e:  # one unreachable site must not take the other feeds down
                print(f"[{short}] update FAILED, keeping the cached feed: {type(e).__name__}: {e}")
            finally:
                save_cache(mod.NAME, cache)
        contents += [e.content for e in cache.values() if e.content]
        limit = getattr(mod, "FEED_LIMIT", FEED_LIMIT)
        # For translated sources, hold back entries until they are translated: readers
        # keep the first version they see, so an English entry would never be replaced.
        keep = getattr(mod, "keep", None)  # source-specific quality filter (stubs, notices)
        ready = lambda e: e.content and (mod is kexue or not translate or e.translated) and (keep is None or keep(e))
        entries = sorted(filter(ready, cache.values()), key=lambda e: e.published, reverse=True)[:limit]
        fname = f"{mod.NAME}.xml"
        write_atom(PUBLIC_DIR / fname, title=mod.TITLE, site=mod.SITE, self_url=f"{base}/{fname}", entries=entries)
        feeds.append((mod.TITLE, fname, len(entries)))

    # NetNewsWire themes, installable via netnewswire://theme/add?url=<zip>.
    # Themes can't ship font files, so fonts are served from this site by absolute URL;
    # each theme = its fonts.css + the shared stylesheet/templates.
    shutil.copytree(ROOT / "fonts", PUBLIC_DIR / "fonts", dirs_exist_ok=True)
    if pruned := snapshots.prune(contents):
        print(f"removed {pruned} unused snapshot files")
    snapshots.publish(PUBLIC_DIR)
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

    # All feeds in one OPML file, to subscribe in one go (NetNewsWire: Import Subscriptions).
    outlines = "\n".join(
        f'    <outline type="rss" text="{escape(t)}" title="{escape(t)}" xmlUrl="{escape(base)}/{escape(f)}"/>'
        for t, f, _ in feeds
    )
    (PUBLIC_DIR / "feeds.opml").write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<opml version="1.0">
  <head><title>全文订阅源</title></head>
  <body>
  <outline text="全文订阅源" title="全文订阅源">
{outlines}
  </outline>
  </body>
</opml>
""",
        "utf-8",
    )

    items = "\n".join(
        f'<li><a href="{escape(f)}">{escape(t)}</a> — {n} 篇<br><code>{escape(base)}/{escape(f)}</code></li>' for t, f, n in feeds
    )
    (PUBLIC_DIR / "index.html").write_text(
        f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Full-text feeds</title>
<style>body{{font:16px/1.7 -apple-system,"PingFang SC",sans-serif;max-width:40rem;margin:2rem auto;padding:0 16px}}code{{word-break:break-all;font-size:.85em}}li{{margin:.6em 0}}</style>
<h1>全文订阅源</h1>
<p>一次订阅全部：下载 <a href="feeds.opml" download>feeds.opml</a>，在 NetNewsWire 中导入（iPhone：设置 → 导入订阅；Mac：文件 → 导入订阅）。</p>
<ul>{items}</ul>
<h2>NetNewsWire 主题</h2>
<p>在装有 NetNewsWire 的 iPhone / Mac 上点击安装，然后在 设置 → 文章主题 中选择：</p><ul>{"".join(theme_links)}</ul>""",
        "utf-8",
    )
    print("wrote", ", ".join(f for _, f, _ in feeds))


if __name__ == "__main__":
    main()
