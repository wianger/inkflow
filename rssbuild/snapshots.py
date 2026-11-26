"""Static snapshots of interactive figures.

Some sites draw their figures with scripts (D3 in an iframe on Transformer
Circuits, client-side SVG on Epoch AI); a feed reader runs none of that. Here a
headless Chromium opens the article, waits for the figures to render, and
screenshots each one. The figure's caption stays as text (so it gets
translated); the drawing becomes an image served from this site, with a link
to the interactive original.

A figure that is an iframe with its own document (`srcdoc`, Transformer
Circuits) can instead stay interactive: that document is hosted on this site
and embedded, sized for a phone-width reader (see `_FIT`). The screenshot is
the fallback.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
from html import escape
from pathlib import Path

from .common import DATA_DIR

SNAPSHOT_DIR = DATA_DIR / "snapshots"
VIEWPORT = {"width": 800, "height": 1200}
SETTLE_MS = 8000  # figures render after load; there is no reliable "done" signal

# Mark target figures, hide captions, and hand back how many there are.
_MARK = """(sel) => {
  // Cookie banners, sticky headers and the like would cover the figures.
  for (const e of document.querySelectorAll('body *')) {
    const pos = getComputedStyle(e).position;
    if (pos === 'fixed' || pos === 'sticky') e.style.setProperty('display', 'none', 'important');
  }
  const figs = [...document.querySelectorAll(sel)].filter(f => {
    if (f.parentElement && f.parentElement.closest(sel)) return false;  // nested: the outer one is shot
    const r = f.getBoundingClientRect();
    if (r.width < 100 || r.height < 60) return false;
    // Already static: an image and nothing drawn by script.
    return f.querySelector('iframe, svg, canvas') || !f.querySelector('img');
  });
  figs.forEach((f, i) => f.setAttribute('data-snap', i));
  return figs.length;
}"""

_CAPTIONS = """([i, hide]) => {
  const f = document.querySelector(`[data-snap="${i}"]`);
  for (const c of f.querySelectorAll('figcaption')) c.style.visibility = hide ? 'hidden' : '';
}"""

# For figures that are one script-drawn <svg> (Epoch AI): a standalone copy of
# that SVG with computed styles inlined, so it renders the same without the
# site's CSS. Dark text becomes currentColor (follows the reader's theme) and a
# page-coloured background is dropped. HTML notes under the chart come along as
# text. Returns {svg, notes} or null when the figure isn't a single SVG.
_EXPORT_SVG = r"""(i) => {
  const f = document.querySelector(`[data-snap="${i}"]`);
  const svgs = [...f.querySelectorAll('svg')].filter(s => {
    const r = s.getBoundingClientRect(); return r.width > 200 && r.height > 100;
  });
  if (svgs.length !== 1 || f.querySelector('canvas, iframe')) return null;
  const src = svgs[0], r = src.getBoundingClientRect();
  const PROPS = ['fill', 'fill-opacity', 'stroke', 'stroke-width', 'stroke-opacity', 'stroke-dasharray',
    'stroke-linecap', 'stroke-linejoin', 'opacity', 'font-family', 'font-size', 'font-weight', 'font-style',
    'letter-spacing', 'text-anchor', 'dominant-baseline', 'visibility', 'transform'];
  const rgb = c => {
    const m = /rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\)/.exec(c);
    if (!m || (m[4] !== undefined && +m[4] === 0)) return null;
    return [+m[1], +m[2], +m[3]];
  };
  const grey = c => Math.max(...c) - Math.min(...c) < 30;
  const lum = c => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
  // Black / dark grey ink (text, axes, connector lines, dots) follows the theme;
  // coloured data keeps its colour, light greys (grid) stay.
  const dark = v => { const c = rgb(v); return !!c && grey(c) && lum(c) < 110; };
  const light = v => { const c = rgb(v); return !!c && grey(c) && lum(c) > 200; };
  const clone = src.cloneNode(true);
  const a = [src, ...src.querySelectorAll('*')], b = [clone, ...clone.querySelectorAll('*')];
  a.forEach((el, k) => {
    const cs = getComputedStyle(el), out = b[k];
    if (cs.display === 'none' || cs.visibility === 'hidden') { out.remove(); return; }
    out.removeAttribute('class'); out.removeAttribute('style');
    for (const p of PROPS) {
      let v = cs.getPropertyValue(p);
      if (!v || v === 'none' && p !== 'fill' && p !== 'stroke') continue;
      if (p === 'transform' && !el.getAttribute('transform') && v === 'none') continue;
      if (p === 'transform') continue;  // the attribute already carries it
      if (p === 'font-family') continue;  // the site's web font isn't on the reader's device; set once below
      if ((p === 'fill' || p === 'stroke') && dark(v)) v = 'currentColor';
      // A light outline behind text is a halo against the page; on a dark page it's a blot.
      if (p === 'stroke' && ['text', 'tspan'].includes(el.tagName) && light(v)) v = 'none';
      // Light grey rules and grid lines: a faint tint of the text colour in either theme.
      if (p === 'stroke' && ['line', 'path', 'polyline'].includes(el.tagName) && light(v)) {
        out.style.setProperty('stroke', 'color-mix(in srgb, currentColor 18%, transparent)');
        continue;
      }
      out.setAttribute(p, v);
    }
  });
  // A full-size light background rect would glare in dark mode.
  for (const rect of clone.querySelectorAll('rect')) {
    const w = +rect.getAttribute('width'), h = +rect.getAttribute('height');
    const fill = rect.getAttribute('fill') || '';
    if (w >= r.width * 0.95 && h >= r.height * 0.95 && /rgb\(2[45]\d, 2[45]\d, 2[45]\d\)/.test(fill)) rect.remove();
  }
  clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  // Labels may hang outside the SVG box (left axis numbers): fit the view to the drawing.
  const bb = src.getBBox();
  const x0 = Math.floor(Math.min(0, bb.x)) - 2, y0 = Math.floor(Math.min(0, bb.y)) - 2;
  const x1 = Math.ceil(Math.max(r.width, bb.x + bb.width)) + 2, y1 = Math.ceil(Math.max(r.height, bb.y + bb.height)) + 2;
  clone.setAttribute('viewBox', `${x0} ${y0} ${x1 - x0} ${y1 - y0}`);
  clone.setAttribute('width', x1 - x0); clone.setAttribute('height', y1 - y0);
  clone.setAttribute('data-chart', '1');
  clone.setAttribute('font-family', '-apple-system, "PingFang SC", "Helvetica Neue", sans-serif');
  const notes = [...f.querySelectorAll('.footnote')].map(n => n.innerText.trim()).filter(Boolean);
  return {svg: clone.outerHTML, notes};
}"""

# A figure drawn in its own iframe document: hand back that document and the
# iframe's width on the article page. null when it isn't one.
_SRCDOC = """(i) => {
  const f = document.querySelector(`[data-snap="${i}"]`);
  const frames = f.querySelectorAll('iframe');
  if (frames.length !== 1 || !frames[0].hasAttribute('srcdoc')) return null;
  return {doc: frames[0].getAttribute('srcdoc'), width: Math.round(frames[0].getBoundingClientRect().width)};
}"""

# Injected into a hosted figure document. Most figures size themselves to the
# window and are left alone. One whose visible drawing overflows a phone-width
# frame is laid out at its article width and shrunk to fit (a transform doesn't
# re-run the figure's layout; CSS zoom isn't applied in iOS iframes). The
# overflow is measured on visible boxes, clipped by their scroll containers
# (scrollWidth counts invisible leftovers). Figures draw after loading their
# data, so the check repeats while the page changes during the first seconds,
# then the scale stays fixed (interactions don't rescale; iOS fires resize
# while scrolling). Sticky legends would float over the drawing: they stay put.
_FIT = """<base href="{base}" target="_blank">
<style>html,body{{margin:0;overflow:hidden}}body{{transform-origin:0 0}}</style>
<script>
(function(){{
  var wide = false, scale = 1, timer = 0, settled = false, lastW = 0;
  function extent(el, clip){{
    var cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.opacity === '0') return 0;
    var r = el.getBoundingClientRect(), m = 0;
    if (r.width && r.height && cs.visibility !== 'hidden') m = Math.min(r.right, clip);
    if (cs.overflowX !== 'visible' && el !== document.body) clip = Math.min(clip, r.right);
    for (var c = el.firstElementChild; c; c = c.nextElementSibling) m = Math.max(m, extent(c, clip));
    return m;
  }}
  function unstick(){{
    for (var e of document.body.querySelectorAll('*')) {{
      var p = getComputedStyle(e).position;
      if (p === 'sticky' || p === 'fixed') e.style.setProperty('position', 'static', 'important');
    }}
  }}
  function fit(){{
    var b = document.body;
    if (settled && window.innerWidth === lastW) return;
    lastW = window.innerWidth;
    var right = extent(b, Infinity) / scale;
    if (!wide && right > window.innerWidth + 1) {{ wide = true; b.style.width = '{w}px'; right = extent(b, Infinity); }}
    if (!wide) return;
    var s = Math.min(1, window.innerWidth / Math.max(right, 1));
    if (Math.abs(s - scale) > 0.002) {{ scale = s; b.style.transform = 'scale(' + s + ')'; }}
  }}
  function later(){{ if (!settled) {{ clearTimeout(timer); timer = setTimeout(fit, 150); }} }}
  addEventListener('load', function(){{
    unstick(); fit();
    setTimeout(function(){{ unstick(); fit(); }}, 1000);
    setTimeout(function(){{ unstick(); fit(); settled = true; }}, 6000);
    new MutationObserver(later).observe(document.body, {{childList: true, subtree: true, attributes: true}});
  }});
  addEventListener('resize', function(){{ if (settled) fit(); else later(); }});
}})();
</script>"""

# Height of a hosted figure as drawn: shrunk figures by their box, others by content.
_HEIGHT = "(() => { const b = document.body; return b.style.transform ? b.getBoundingClientRect().height : b.scrollHeight; })()"

FIGURE_DIR = DATA_DIR / "figures"
PHONE_WIDTH = 358  # reading column on a typical iPhone
# The reader sizes an embedded frame from its width/height attributes (height =
# column width x H/W); this much extra keeps font differences from clipping it.
HEIGHT_SLACK = 1.03

# Replace each snapshot figure's drawing with a placeholder, keeping captions.
_REPLACE = """(sel) => {
  for (const f of document.querySelectorAll('[data-snap]')) {
    const caps = [...f.querySelectorAll('figcaption')];
    const fig = document.createElement('figure');
    const ph = document.createElement('snapshot-placeholder');
    ph.setAttribute('n', f.getAttribute('data-snap'));
    fig.appendChild(ph);
    for (const c of caps) fig.appendChild(c);
    f.replaceWith(fig);
  }
  return document.querySelector(sel).innerHTML;
}"""


def _webp(png: bytes) -> bytes:
    from PIL import Image

    from PIL import ImageChops

    im = Image.open(io.BytesIO(png)).convert("RGB")
    # Trim the empty margin (e.g. where a hidden caption was), keeping a little padding.
    bg = Image.new("RGB", im.size, im.getpixel((0, 0)))
    box = ImageChops.difference(im, bg).convert("L").point(lambda v: 255 if v > 12 else 0).getbbox()
    if box:
        pad = 16
        im = im.crop((max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, im.width), min(box[3] + pad, im.height)))
    out = io.BytesIO()
    im.save(out, "WEBP", quality=85, method=6)
    return out.getvalue()


def _save(feed: str, data: bytes, ext: str = "webp", root: Path = SNAPSHOT_DIR) -> str:
    name = hashlib.sha1(data).hexdigest()[:16] + "." + ext
    path = root / feed / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return f"{root.name}/{feed}/{name}"


class Snapshotter:
    """One browser for a whole run; call `render` per article, then `close`."""

    def __init__(self) -> None:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch()
        self.base = os.environ.get("FEED_BASE_URL", "http://localhost:8000").rstrip("/")

    def close(self) -> None:
        self._browser.close()
        self._pw.stop()

    def _embed(self, url: str, doc: str, width: int, feed: str) -> dict:
        """Host a figure's own document and size the frame for it."""
        inject = _FIT.format(base=escape(url), w=width)
        doc = doc.replace("<head>", "<head>" + inject, 1) if "<head>" in doc else inject + doc
        rel = _save(feed, doc.encode(), "html", FIGURE_DIR)
        # Its height in a phone-width frame, laid out as the reader will.
        hosted = FIGURE_DIR.parent / rel
        wrapper = hosted.with_name("_measure.html")
        wrapper.write_text(f'<iframe src="{hosted.name}" width="{PHONE_WIDTH}" height="6000" style="border:0"></iframe>')
        page = self._browser.new_page(viewport={"width": PHONE_WIDTH + 32, "height": 800})
        try:
            page.goto(wrapper.resolve().as_uri(), wait_until="load", timeout=120_000)
            # Wait for the figure to finish drawing (data loads over the network).
            height, same = 0.0, 0
            for _ in range(40):
                page.wait_for_timeout(1000)
                h = page.frames[1].evaluate(_HEIGHT)
                same = same + 1 if abs(h - height) < 1 else 0
                height = h
                if same >= 3 and _ >= 7:  # after the fit script has settled (6 s)
                    break
        finally:
            page.close()
            wrapper.unlink(missing_ok=True)
        if not 20 < height < 6000:
            raise ValueError(f"implausible figure height {height}")
        return {"embed": rel, "height": round(height * HEIGHT_SLACK)}

    def render(self, url: str, body: str, figures: str, feed: str, svg: bool = False, embed: bool = False) -> str:
        """The article body (`body` selector) as rendered in a browser, with
        each interactive figure (`figures` selector) replaced by: the figure
        itself, hosted here, when `embed` and it is an iframe document; the
        exported SVG when `svg` and it is a single SVG; otherwise a screenshot."""
        page = self._browser.new_page(viewport=VIEWPORT, device_scale_factor=2)
        try:
            page.goto(url, wait_until="load", timeout=180_000)
            page.wait_for_timeout(SETTLE_MS)
            if page.query_selector(body) is None:
                raise LookupError(f"no {body!r} on the rendered page")
            count = page.evaluate(_MARK, f"{body} {figures}")
            shots: list[str | dict | None] = []
            for i in range(count):
                loc = page.locator(f'[data-snap="{i}"]')
                try:
                    loc.scroll_into_view_if_needed(timeout=10_000)
                    page.wait_for_timeout(800)  # lazy figures draw when they come into view
                    own = page.evaluate(_SRCDOC, i) if embed else None
                    if own:
                        try:
                            shots.append(self._embed(url, own["doc"], own["width"], feed))
                            continue
                        except Exception:
                            pass  # fall back to a screenshot
                    exported = page.evaluate(_EXPORT_SVG, i) if svg else None
                    if exported:
                        shots.append(exported)
                        continue
                    page.evaluate(_CAPTIONS, [i, True])
                    shots.append(_save(feed, _webp(loc.screenshot(timeout=30_000))))
                    page.evaluate(_CAPTIONS, [i, False])
                except Exception:
                    shots.append(None)
            html = page.evaluate(_REPLACE, body)
        finally:
            page.close()

        def figure(i: int) -> str:
            src = shots[i]
            if isinstance(src, dict) and "embed" in src:
                # data-embed: kept through cleaning and translation (sites.tidy, translate.py)
                return (f'<iframe data-embed src="{escape(self.base)}/{src["embed"]}" width="{PHONE_WIDTH}" '
                        f'height="{src["height"]}" scrolling="no" style="display:block;border:0;width:100%"></iframe>'
                        f'<p><a href="{escape(url)}">View it in the original article ↗</a></p>')
            if isinstance(src, dict):
                notes = "".join(f"<p>{escape(n)}</p>" for n in src["notes"])
                return (f'{src["svg"]}{notes}'
                        f'<p><a href="{escape(url)}">View the interactive version ↗</a></p>')
            if src is None:
                return f'<p><a href="{escape(url)}">Interactive figure: view it in the original article ↗</a></p>'
            return (f'<img src="{escape(self.base)}/{src}" alt="">'
                    f'<p><a href="{escape(url)}">View the interactive version ↗</a></p>')

        return re.sub(r'<snapshot-placeholder n="(\d+)"></snapshot-placeholder>', lambda m: figure(int(m.group(1))), html)


_REF = re.compile(r"\b(?:snapshots|figures)/[\w.-]+/[\w.-]+\.(?:webp|html)\b")


def prune(contents) -> int:
    """Delete snapshot images and hosted figures no cached entry refers to any
    more (left behind when an article is re-rendered). Returns how many."""
    used = {m for c in contents for m in _REF.findall(c)}
    gone = 0
    for root in (SNAPSHOT_DIR, FIGURE_DIR):
        for f in root.glob("*/*") if root.exists() else ():
            if f.is_file() and f"{root.name}/{f.parent.name}/{f.name}" not in used:
                f.unlink()
                gone += 1
    return gone


def publish(public_dir: Path) -> None:
    """Copy snapshots into the site."""
    import shutil

    if SNAPSHOT_DIR.exists():
        shutil.copytree(SNAPSHOT_DIR, public_dir / "snapshots", dirs_exist_ok=True)
    if FIGURE_DIR.exists():  # hosted interactive figures
        shutil.copytree(FIGURE_DIR, public_dir / "figures", dirs_exist_ok=True)
