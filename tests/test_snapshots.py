import io
import unittest

from PIL import Image, ImageDraw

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


if __name__ == "__main__":
    unittest.main()
