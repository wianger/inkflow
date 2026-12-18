"""Static snapshots of interactive figures.

Some sites draw their figures with scripts (D3 in an iframe on Transformer
Circuits, client-side SVG on Epoch AI); a feed reader runs none of that. Here a
headless Chromium opens the article, waits for the figures to render, and
screenshots each one. The figure's caption stays as text (so it gets
translated); the drawing becomes an image served from this site, with a link
to the interactive original.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
from html import escape
from pathlib import Path
from typing import TYPE_CHECKING

from .common import DATA_DIR

if TYPE_CHECKING:
    from playwright.sync_api import ViewportSize

SNAPSHOT_DIR = DATA_DIR / "snapshots"
VIEWPORT: ViewportSize = {"width": 800, "height": 1200}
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


def _avif(png: bytes) -> bytes:
    from PIL import Image, ImageChops

    im = Image.open(io.BytesIO(png)).convert("RGB")
    # Trim the empty margin (e.g. where a hidden caption was), keeping a little padding.
    bg = Image.new("RGB", im.size, im.getpixel((0, 0)))
    box = ImageChops.difference(im, bg).convert("L").point(lambda v: 255 if v > 12 else 0).getbbox()
    if box:
        pad = 16
        im = im.crop((max(box[0] - pad, 0), max(box[1] - pad, 0), min(box[2] + pad, im.width), min(box[3] + pad, im.height)))
    out = io.BytesIO()
    im.save(out, "AVIF", quality=60, speed=4)  # half the size of WebP at q85, no visible difference
    return out.getvalue()


def _save(feed: str, data: bytes) -> str:
    name = hashlib.sha1(data).hexdigest()[:16] + ".avif"
    path = SNAPSHOT_DIR / feed / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return f"snapshots/{feed}/{name}"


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

    def render(self, url: str, body: str, figures: str, feed: str, svg: bool = False) -> str:
        """The article body (`body` selector) as rendered in a browser, with
        each interactive figure (`figures` selector) replaced by a snapshot:
        the exported SVG when `svg` and the figure is a single SVG, otherwise
        a screenshot."""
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
                    exported = page.evaluate(_EXPORT_SVG, i) if svg else None
                    if exported:
                        shots.append(exported)
                        continue
                    page.evaluate(_CAPTIONS, [i, True])
                    shot = _save(feed, _avif(loc.screenshot(timeout=30_000)))
                    page.evaluate(_CAPTIONS, [i, False])
                    shots.append(shot)  # only now: an error above must append exactly one entry, below
                except Exception:
                    shots.append(None)
            html = page.evaluate(_REPLACE, body)
        finally:
            page.close()

        def figure(i: int) -> str:
            src = shots[i]
            if isinstance(src, dict):
                notes = "".join(f"<p>{escape(n)}</p>" for n in src["notes"])
                return f'{src["svg"]}{notes}<p><a href="{escape(url)}">View the interactive version ↗</a></p>'
            if src is None:
                return f'<p><a href="{escape(url)}">Interactive figure: view it in the original article ↗</a></p>'
            return (
                f'<img src="{escape(self.base)}/{src}" alt=""><p><a href="{escape(url)}">View the interactive version ↗</a></p>'
            )

        return re.sub(r'<snapshot-placeholder n="(\d+)"></snapshot-placeholder>', lambda m: figure(int(m.group(1))), html)


_REF = re.compile(r"\bsnapshots/[\w.-]+/[\w.-]+\.avif\b")


def prune(contents) -> int:
    """Delete snapshot images no cached entry refers to any more (left behind
    when an article is re-rendered). Returns how many."""
    used = {m for c in contents for m in _REF.findall(c)}
    gone = 0
    for f in SNAPSHOT_DIR.glob("*/*"):
        if f.is_file() and f"snapshots/{f.parent.name}/{f.name}" not in used:
            f.unlink()
            gone += 1
    return gone


def publish(public_dir: Path) -> None:
    """Copy snapshots into the site."""
    import shutil

    if SNAPSHOT_DIR.exists():
        shutil.copytree(SNAPSHOT_DIR, public_dir / "snapshots", dirs_exist_ok=True)
