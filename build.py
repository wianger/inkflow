"""Inkflow (墨流): build full-text Chinese feeds into public/.

    uv run build.py                 # update caches + write feeds
    uv run build.py --no-fetch      # only regenerate feeds from data/
    FEED_BASE_URL=https://you.github.io/inkflow uv run build.py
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

# How feeds are grouped on the subscribe page and in the OPML file (as folders).
GROUPS = [
    ("AI 实验室", ["anthropic-research", "openai-research", "deepmind", "thinking-machines", "epoch-ai",
                  "transformer-circuits", "hazy-research", "ai-futures-project"]),
    ("研究者博客", ["kexue", "lilianweng", "sander-dieleman", "francis-bach", "gregory-gundersen", "karpathy",
                  "terence-tao", "ahead-of-ai", "interconnects", "horace-he"]),
    ("GPU 与加速器", ["chips-and-cheese", "nvidia-technical-blog", "colfax-research", "tri-dao", "gau-nernst", "vllm-blog", "lmsys"]),
    ("播客文字稿", ["dwarkesh", "conversations-with-tyler", "80000-hours"]),
    ("投资", ["howard-marks", "damodaran", "morgan-housel", "of-dollars-and-data", "a-wealth-of-common-sense",
            "aqr-perspectives", "verdad", "alpha-architect", "elm-wealth", "behavioural-investment"]),
]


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
        feeds.append((mod.NAME, mod.TITLE, fname, len(entries)))

    # NetNewsWire themes, installable via netnewswire://theme/add?url=<zip>.
    # Themes can't ship font files, so fonts are served from this site by absolute URL;
    # each theme = its fonts.css + the shared stylesheet/templates.
    shutil.copytree(ROOT / "fonts", PUBLIC_DIR / "fonts", dirs_exist_ok=True)
    shutil.copy(ROOT / "assets" / "logo.svg", PUBLIC_DIR / "logo.svg")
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

    grouped = group_feeds(feeds)
    write_opml(PUBLIC_DIR / "feeds.opml", grouped, base)
    write_index(PUBLIC_DIR / "index.html", grouped, base, theme_links)
    print("wrote", ", ".join(f for _, _, f, _ in feeds))


def group_feeds(feeds: list[tuple[str, str, str, int]]) -> list[tuple[str, list[tuple[str, str, str, int]]]]:
    by_name = {f[0]: f for f in feeds}
    out = [(g, [by_name[n] for n in names if n in by_name]) for g, names in GROUPS]
    listed = {n for _, names in GROUPS for n in names}
    rest = [f for f in feeds if f[0] not in listed]
    return [(g, fs) for g, fs in out + [("其他", rest)] if fs]


def write_opml(path, grouped, base: str) -> None:
    """All feeds in one file, one folder per group, to subscribe in one go
    (NetNewsWire: Import Subscriptions)."""
    folders = []
    for group, fs in grouped:
        rows = "\n".join(f'      <outline type="rss" text="{escape(t)}" title="{escape(t)}" xmlUrl="{escape(base)}/{escape(f)}"/>'
                         for _, t, f, _ in fs)
        folders.append(f'    <outline text="{escape(group)}" title="{escape(group)}">\n{rows}\n    </outline>')
    path.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<opml version="1.0">
  <head><title>墨流 Inkflow</title></head>
  <body>
{chr(10).join(folders)}
  </body>
</opml>
""", "utf-8")


def write_index(path, grouped, base: str, theme_links: list[str]) -> None:
    sections = []
    for group, fs in grouped:
        rows = "".join(
            f'<li><a href="{escape(f)}">{escape(t)}</a><span class="n">{n} 篇</span>'
            f'<code>{escape(base)}/{escape(f)}</code></li>' for _, t, f, n in fs)
        sections.append(f"<h2>{escape(group)}</h2><ul>{rows}</ul>")
    total = sum(len(fs) for _, fs in grouped)
    path.write_text(f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>墨流 Inkflow</title>
<link rel="icon" href="logo.svg" type="image/svg+xml">
<style>
:root{{--bg:#fbfaf7;--fg:#2b2b2b;--muted:#8a8780;--line:#e6e2da;--link:#1f5fa8;--accent:#c8372d;--code:#f0ede6}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1b1a18;--fg:#e6e2da;--muted:#9a968e;--line:#33312d;--link:#7fb0e8;--accent:#e0675c;--code:#26241f}}}}
body{{background:var(--bg);color:var(--fg);font:16px/1.7 -apple-system,"PingFang SC","Helvetica Neue",sans-serif;max-width:42rem;margin:0 auto;padding:2.5rem 16px 4rem}}
header{{display:flex;gap:16px;align-items:center;margin-bottom:1.5rem}}
header img{{width:72px;height:72px}}
h1{{font-size:1.7rem;margin:0;line-height:1.2}} h1 small{{font-size:.6em;color:var(--muted);font-weight:500;margin-left:.3em}}
.tag{{margin:.2rem 0 0;color:var(--muted)}}
h2{{font-size:1.05rem;margin:2.2rem 0 .4rem;padding-bottom:.3rem;border-bottom:1px solid var(--line)}}
ul{{list-style:none;padding:0;margin:0}} li{{margin:.75em 0}}
a{{color:var(--link);text-decoration:none}} a:hover{{text-decoration:underline}}
.n{{color:var(--muted);font-size:.85em;margin-left:.5em}}
code{{display:block;word-break:break-all;font-size:.78em;color:var(--muted)}}
.box{{background:var(--code);border-radius:10px;padding:.9rem 1.1rem;margin:1rem 0}}
.box b{{color:var(--accent)}}
</style>
<header><img src="logo.svg" alt=""><div><h1>墨流<small>Inkflow</small></h1>
<p class="tag">{total} 个全文中文订阅源 · 公式预渲染 · 每日更新</p></div></header>
<div class="box"><b>一次订阅全部</b>：下载 <a href="feeds.opml" download>feeds.opml</a>，在 NetNewsWire 中导入（iPhone：设置 → 导入订阅；Mac：文件 → 导入订阅）。订阅源会按下面的分组放进文件夹。</div>
{"".join(sections)}
<h2>NetNewsWire 主题</h2>
<p>在装有 NetNewsWire 的 iPhone / Mac 上点击安装，然后在 设置 → 文章主题 中选择：</p><ul>{"".join(theme_links)}</ul>
</html>
""", "utf-8")


if __name__ == "__main__":
    main()
