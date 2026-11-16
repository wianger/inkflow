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

from rssbuild import anthropic, kexue
from rssbuild.common import PUBLIC_DIR, ROOT, load_cache, save_cache, write_atom

FEED_LIMIT = 30


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--only", choices=["kexue", "anthropic"])
    args = ap.parse_args()

    base = os.environ.get("FEED_BASE_URL", "http://localhost:8000").rstrip("/")
    translate = bool(os.environ.get("DEEPSEEK_API_KEY"))
    if not translate:
        print("DEEPSEEK_API_KEY not set: Anthropic posts will stay in English")

    feeds = []
    max_new = int(os.environ.get("MAX_NEW", "40"))
    for mod, kw in ((kexue, {}), (anthropic, {"translate": translate, "max_new": max_new})):
        short = "kexue" if mod is kexue else "anthropic"
        cache = load_cache(mod.NAME)
        if not args.no_fetch and args.only in (None, short):
            try:
                cache = mod.update(cache, **kw)
            finally:
                save_cache(mod.NAME, cache)
        limit = getattr(mod, "FEED_LIMIT", FEED_LIMIT)
        entries = sorted((e for e in cache.values() if e.content), key=lambda e: e.published, reverse=True)[:limit]
        fname = f"{mod.NAME}.xml"
        write_atom(PUBLIC_DIR / fname, title=mod.TITLE, site=mod.SITE, self_url=f"{base}/{fname}", entries=entries)
        feeds.append((mod.TITLE, fname, len(entries)))

    # NetNewsWire theme, installable via netnewswire://theme/add?url=<zip>.
    # Themes can't ship font files, so fonts are served from this site by absolute URL.
    shutil.copytree(ROOT / "fonts", PUBLIC_DIR / "fonts", dirs_exist_ok=True)
    theme_dir = ROOT / "theme" / "Qianzi.nnwtheme"
    zip_path = PUBLIC_DIR / "Qianzi.nnwtheme.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(theme_dir.rglob("*")):
            data = p.read_bytes()
            if p.name == "stylesheet.css":
                data = data.replace(b"__FONT_BASE__", f"{base}/fonts".encode())
            z.writestr(str(p.relative_to(theme_dir.parent)), data)
    theme_url = f"{base}/{zip_path.name}"
    install = "netnewswire://theme/add?url=" + quote(theme_url, safe="")

    items = "\n".join(
        f'<li><a href="{escape(f)}">{escape(t)}</a> — {n} 篇<br><code>{escape(base)}/{escape(f)}</code></li>' for t, f, n in feeds
    )
    (PUBLIC_DIR / "index.html").write_text(
        f"""<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Full-text feeds</title>
<style>body{{font:16px/1.7 -apple-system,"PingFang SC",sans-serif;max-width:40rem;margin:2rem auto;padding:0 16px}}code{{word-break:break-all;font-size:.85em}}li{{margin:.6em 0}}</style>
<h1>全文订阅源</h1><ul>{items}</ul>
<h2>NetNewsWire 主题</h2>
<p>在装有 NetNewsWire 的 iPhone / Mac 上点击：<a href="{escape(install)}">安装「铅字」主题</a>，
然后在 设置 → 文章主题 中选择它。（或下载 <a href="{escape(zip_path.name)}">zip</a> 手动导入）</p>""",
        "utf-8",
    )
    print("wrote", ", ".join(f for _, f, _ in feeds))


if __name__ == "__main__":
    main()
