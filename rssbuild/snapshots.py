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


def _save(feed: str, data: bytes) -> str:
    name = hashlib.sha1(data).hexdigest()[:16] + ".webp"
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

    def render(self, url: str, body: str, figures: str, feed: str) -> str:
        """The article body (`body` selector) as rendered in a browser, with
        each interactive figure (`figures` selector) replaced by a snapshot."""
        page = self._browser.new_page(viewport=VIEWPORT, device_scale_factor=2)
        try:
            page.goto(url, wait_until="load", timeout=180_000)
            page.wait_for_timeout(SETTLE_MS)
            if page.query_selector(body) is None:
                raise LookupError(f"no {body!r} on the rendered page")
            count = page.evaluate(_MARK, f"{body} {figures}")
            shots: list[str | None] = []
            for i in range(count):
                loc = page.locator(f'[data-snap="{i}"]')
                try:
                    loc.scroll_into_view_if_needed(timeout=10_000)
                    page.wait_for_timeout(800)  # lazy figures draw when they come into view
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
            if src is None:
                return f'<p><a href="{escape(url)}">Interactive figure: view it in the original article ↗</a></p>'
            return (f'<img src="{escape(self.base)}/{src}" alt="">'
                    f'<p><a href="{escape(url)}">View the interactive version ↗</a></p>')

        return re.sub(r'<snapshot-placeholder n="(\d+)"></snapshot-placeholder>', lambda m: figure(int(m.group(1))), html)


def publish(public_dir: Path) -> None:
    """Copy snapshots into the site."""
    import shutil

    if SNAPSHOT_DIR.exists():
        shutil.copytree(SNAPSHOT_DIR, public_dir / "snapshots", dirs_exist_ok=True)
