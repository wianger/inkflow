import io
import unittest

from PIL import Image, ImageDraw

from rssbuild import snapshots
from rssbuild.snapshots import _webp


class SnapshotTest(unittest.TestCase):
    def test_margins_are_trimmed(self):
        im = Image.new("RGB", (400, 300), "white")
        ImageDraw.Draw(im).rectangle((100, 200, 199, 249), fill="black")
        buf = io.BytesIO()
        im.save(buf, "PNG")
        out = Image.open(io.BytesIO(_webp(buf.getvalue())))
        self.assertEqual(out.format, "WEBP")
        self.assertEqual(out.size, (132, 82))  # 100x50 box + 16px padding each side

    def test_prune_keeps_referenced_files(self):
        import tempfile
        from pathlib import Path
        from unittest import mock

        with tempfile.TemporaryDirectory() as d:
            shots, figs = Path(d, "snapshots"), Path(d, "figures")
            for f in (shots / "tc/a.webp", shots / "tc/b.webp", figs / "tc/c.html", figs / "tc/d.html"):
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text("x")
            content = '<img src="https://x/rss/snapshots/tc/a.webp"><iframe src="https://x/rss/figures/tc/c.html">'
            with mock.patch.object(snapshots, "SNAPSHOT_DIR", shots), mock.patch.object(snapshots, "FIGURE_DIR", figs):
                self.assertEqual(snapshots.prune([content]), 2)
            self.assertEqual(sorted(p.name for p in Path(d).rglob("*.*")), ["a.webp", "c.html"])


if __name__ == "__main__":
    unittest.main()
