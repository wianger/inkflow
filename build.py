"""Inkflow (墨流): build full-text Chinese feeds into public/.

uv run build.py                    # update caches + write feeds
uv run build.py --no-fetch         # only regenerate feeds from data/
uv run build.py --only lmsys       # update one source
uv run build.py --dry-run lmsys    # try a source: no translation, nothing saved
uv run build.py --readme           # regenerate the feed tables in both READMEs
FEED_BASE_URL=https://you.github.io/inkflow uv run build.py
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import zipfile
from datetime import datetime, timedelta, timezone
from html import escape
from urllib.parse import quote

from rssbuild import dom, snapshots
from rssbuild.common import PUBLIC_DIR, REPORT, ROOT, Entry, NotArticle, load_cache, save_cache, session, text_length, write_atom
from rssbuild.sites import FEEDS, GROUPS, Feed, feed_by_name
from rssbuild.translate import translate_title

FEED_URL = "https://wianger.github.io/inkflow"  # where README links point
THEME = ("铅字", "qianzi")  # NetNewsWire theme: label, directory under theme/


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--only", choices=[f.name for f in FEEDS])
    ap.add_argument("--dry-run", choices=[f.name for f in FEEDS], metavar="FEED")
    ap.add_argument("-n", type=int, default=5, help="articles to try with --dry-run")
    ap.add_argument("--readme", action="store_true")
    args = ap.parse_args()
    if args.dry_run:
        return dry_run(feed_by_name(args.dry_run), args.n)
    if args.readme:
        for path, zh in (("README.md", False), ("README.zh-CN.md", True)):
            (ROOT / path).write_text(readme_with_tables((ROOT / path).read_text("utf-8"), zh), "utf-8")
        return

    base = os.environ.get("FEED_BASE_URL", "http://localhost:8000").rstrip("/")
    translate = bool(os.environ.get("DEEPSEEK_API_KEY"))
    if not translate:
        print("DEEPSEEK_API_KEY not set: English posts will stay untranslated")
    max_new = int(os.environ.get("MAX_NEW", "40"))
    fetch = not args.no_fetch
    if fetch and translate:
        try:  # a broken key or model name would fail every article and back them all off
            translate_title("Hello, world")
        except Exception as e:
            REPORT.problem = f"Translation API failed, nothing fetched this run: {e}"
            print(REPORT.problem)
            fetch = False

    published: dict[str, list[Entry]] = {}
    contents = []  # every cached article, to tell which snapshot files are still used
    for f in FEEDS:
        cache = load_cache(f.name)
        if fetch and args.only in (None, f.name):
            try:
                cache = f.update(cache, translate=translate, max_new=max_new)
            except Exception as e:  # one unreachable site must not take the other feeds down
                print(f"[{f.name}] update FAILED, keeping the cached feed: {type(e).__name__}: {e}")
                REPORT.listing_failed(f.name, f"{type(e).__name__}: {e}")
            finally:
                save_cache(f.name, cache)
        contents += [e.content for e in cache.values() if e.content]
        entries = sorted((e for e in cache.values() if f.ready(e, translate)), key=lambda e: e.published, reverse=True)
        published[f.name] = entries
        write_atom(PUBLIC_DIR / f"{f.name}.xml", title=f.title, site=f.home, self_url=f"{base}/{f.name}.xml", entries=entries)

    shutil.copytree(ROOT / "fonts", PUBLIC_DIR / "fonts", dirs_exist_ok=True)
    shutil.copy(ROOT / "assets" / "logo.svg", PUBLIC_DIR / "logo.svg")
    # TEMP: AVIF check in NetNewsWire
    shutil.copytree(ROOT / "assets" / "avif-test", PUBLIC_DIR / "avif-test", dirs_exist_ok=True)
    if pruned := snapshots.prune(contents):
        print(f"removed {pruned} unused snapshot files")
    snapshots.publish(PUBLIC_DIR)
    install = write_theme(base)
    write_opml(PUBLIC_DIR / "feeds.opml", base)
    write_index(PUBLIC_DIR / "index.html", published, base, install)

    summary = REPORT.markdown({f.name: len(published[f.name]) for f in FEEDS})
    print(summary)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(summary)


def dry_run(f: Feed, n: int) -> None:
    """Fetch and clean a few articles without translating or saving anything,
    and show what came out: to check a new site or a changed rule."""
    s = session()
    items = f.list_items(s)
    print(f"{f.name}: {len(items)} listed after filters (limit {f.site.limit})")
    items = items[:n]
    if f.site.snapshot:
        items = f._render_snapshots(items, {}, print)
    for it in items:
        try:
            body = f.process(s, it, translate=False)[0]
        except NotArticle as e:
            print(f"  left out {it.link}: {e}")
            continue
        except Exception as e:
            print(f"  FAILED {it.link}: {type(e).__name__}: {e}")
            continue
        doc = dom.body(body)
        counts = {tag: len(doc.css(tag)) for tag in ("math", "img", "pre")}
        for node in doc.css("pre, code, math"):
            if node.parent is not None:
                node.decompose()
        # TeX that didn't become MathML (a price like "$15" is not flagged).
        leftovers = re.findall(
            r".{0,30}(?:\$[^$\s][^$]{0,60}?[\\^_{][^$]*?\$|\$\$|\\\(|\\\[|\\begin\{).{0,30}", doc.text(separator=" ")
        )
        print(
            f"  {it.published[:10]} {text_length(body):6} chars  math {counts['math']:3}  "
            f"img {counts['img']:3}  pre {counts['pre']:3}  {it.title[:70]}"
        )
        for lo in leftovers[:3]:
            print(f"      unrendered? …{lo.strip()}…")


def grouped() -> list[tuple[str, list[Feed]]]:
    return [(g, [f for f in FEEDS if f.group == g]) for g in GROUPS]


def write_theme(base: str) -> str:
    """NetNewsWire theme zip, installable via netnewswire://theme/add?url=<zip>.
    Themes can't ship font files, so fonts are served from this site."""
    d = THEME[1]
    folder = f"{d.capitalize()}.nnwtheme"
    zip_path = PUBLIC_DIR / f"{folder}.zip"
    common = ROOT / "theme" / "common"
    css = (ROOT / "theme" / d / "fonts.css").read_text("utf-8") + "\n" + (common / "stylesheet.css").read_text("utf-8")
    css = css.replace("__FONT_BASE__", f"{base}/fonts")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{folder}/Info.plist", (ROOT / "theme" / d / "Info.plist").read_bytes())
        z.writestr(f"{folder}/stylesheet.css", css)
        for t in ("template.html", "template7.3.html"):
            z.writestr(f"{folder}/{t}", (common / t).read_bytes())
    return "netnewswire://theme/add?url=" + quote(f"{base}/{zip_path.name}", safe="")


def write_opml(path, base: str) -> None:
    """All feeds in one file, one folder per group, to subscribe in one go."""
    folders = []
    for group, fs in grouped():
        rows = "\n".join(
            f'      <outline type="rss" text="{escape(f.title)}" title="{escape(f.title)}" '
            f'xmlUrl="{escape(base)}/{f.name}.xml" htmlUrl="{escape(f.home)}"/>'
            for f in fs
        )
        folders.append(f'    <outline text="{escape(group)}" title="{escape(group)}">\n{rows}\n    </outline>')
    path.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
  <head><title>墨流 Inkflow</title></head>
  <body>
{chr(10).join(folders)}
  </body>
</opml>
""",
        "utf-8",
    )


INDEX_CSS = """
:root{--bg:#fbfaf7;--fg:#2b2b2b;--muted:#8a8780;--line:#e6e2da;--link:#1f5fa8;--accent:#c8372d;--code:#f0ede6}
@media (prefers-color-scheme:dark){:root{--bg:#1b1a18;--fg:#e6e2da;--muted:#9a968e;--line:#33312d;--link:#7fb0e8;--accent:#e0675c;--code:#26241f}}
body{background:var(--bg);color:var(--fg);font:16px/1.65 -apple-system,"PingFang SC","Helvetica Neue",sans-serif;max-width:44rem;margin:0 auto;padding:2.5rem 16px 4rem}
header{display:flex;gap:16px;align-items:center;margin-bottom:1.5rem}
header img{width:72px;height:72px}
h1{font-size:1.7rem;margin:0;line-height:1.2} h1 small{font-size:.6em;color:var(--muted);font-weight:500;margin-left:.3em}
.tag{margin:.2rem 0 0;color:var(--muted)}
h2{font-size:1.05rem;margin:2.2rem 0 .2rem;padding-bottom:.3rem;border-bottom:1px solid var(--line)}
ul{list-style:none;padding:0;margin:0} li{padding:.8em 0;border-bottom:1px solid var(--line)} li:last-child{border-bottom:0}
a{color:var(--link);text-decoration:none} a:hover{text-decoration:underline}
.name{font-weight:600}
.n{color:var(--muted);font-size:.85em;margin-left:.5em}
.desc{margin:.1em 0 0;font-size:.92em}
.latest{margin:.15em 0 0;font-size:.85em;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.url{display:flex;gap:.5em;align-items:center;margin-top:.3em}
.url code{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:.78em;color:var(--muted)}
.url button{flex:none;font:inherit;font-size:.78em;color:var(--link);background:var(--code);border:0;border-radius:6px;padding:.2em .7em;cursor:pointer}
.box{background:var(--code);border-radius:10px;padding:.9rem 1.1rem;margin:1rem 0}
.box b{color:var(--accent)}
"""

INDEX_JS = """
document.addEventListener('click', e => {
  const b = e.target.closest('button[data-url]'); if (!b) return;
  const done = () => { b.textContent = '已复制'; setTimeout(() => b.textContent = '复制', 1500); };
  if (navigator.clipboard) navigator.clipboard.writeText(b.dataset.url).then(done, () => {});
});
"""


def write_index(path, published: dict[str, list[Entry]], base: str, install: str) -> None:
    sections = []
    for group, fs in grouped():
        rows = []
        for f in fs:
            entries = published[f.name]
            url = f"{base}/{f.name}.xml"
            latest = (
                (
                    f'<p class="latest">最新：{escape(entries[0].published[:10])} '
                    f'<a href="{escape(entries[0].link)}">{escape(entries[0].title)}</a></p>'
                )
                if entries
                else ""
            )
            rows.append(
                f'<li><a class="name" href="{escape(f.home)}">{escape(f.title)}</a><span class="n">{len(entries)} 篇</span>'
                f'<p class="desc">{escape(f.desc)}</p>{latest}'
                f'<div class="url"><code>{escape(url)}</code><button data-url="{escape(url)}">复制</button></div></li>'
            )
        sections.append(f"<h2>{escape(group)}</h2><ul>{''.join(rows)}</ul>")
    built = datetime.now(timezone(timedelta(hours=8)))
    path.write_text(
        f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>墨流 Inkflow</title>
<link rel="icon" href="logo.svg" type="image/svg+xml">
<style>{INDEX_CSS}</style>
<header><img src="logo.svg" alt=""><div><h1>墨流<small>Inkflow</small></h1>
<p class="tag">{len(FEEDS)} 个全文中文订阅源 · 公式预渲染 · 每日更新<br>更新于 {built:%Y-%m-%d %H:%M}（北京时间）</p></div></header>
<div class="box"><b>一次订阅全部</b>：下载 <a href="feeds.opml" download>feeds.opml</a>，在 NetNewsWire 中导入（iPhone：设置 → 导入订阅；Mac：文件 → 导入订阅）。订阅源会按下面的分组放进文件夹。</div>
{"".join(sections)}
<h2>NetNewsWire 主题</h2>
<p>在装有 NetNewsWire 的 iPhone / Mac 上点击安装，然后在 设置 → 文章主题 中选择：</p>
<ul><li><a href="{escape(install)}">安装「{THEME[0]}」</a>（<a href="{THEME[1].capitalize()}.nnwtheme.zip">zip</a>）</li></ul>
<script>{INDEX_JS}</script>
</html>
""",
        "utf-8",
    )


# --- README tables ----------------------------------------------------------------------------


def readme_tables(zh: bool) -> str:
    out = []
    for group, fs in grouped():
        out.append(f"### {group if zh else GROUPS[group]}\n")
        out.append("| 订阅源 | 内容 | 订阅 |" if zh else "| Source | What | Feed |")
        out.append("|---|---|---|")
        for f in fs:
            out.append(
                f"| [{f.title.replace('|', '\\|')}]({f.home}) | {f.desc if zh else f.desc_en} | "
                f"[`{f.name}.xml`]({FEED_URL}/{f.name}.xml) |"
            )
        out.append("")
    return "\n".join(out)


def readme_with_tables(text: str, zh: bool) -> str:
    text = re.sub(
        r"(<!-- feeds:start -->\n).*?(<!-- feeds:end -->)",
        lambda m: m.group(1) + "\n" + readme_tables(zh) + "\n" + m.group(2),
        text,
        flags=re.S,
    )
    return re.sub(r"(badge/(?:feeds|订阅源)-)\d+", lambda m: f"{m.group(1)}{len(FEEDS)}", text)


if __name__ == "__main__":
    main()
