import io

from PIL import Image, ImageDraw

from rssbuild import snapshots


def test_margins_are_trimmed():
    im = Image.new("RGB", (400, 300), "white")
    ImageDraw.Draw(im).rectangle((100, 200, 199, 249), fill="black")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    out = Image.open(io.BytesIO(snapshots._avif(buf.getvalue())))
    assert out.format == "AVIF"
    assert out.size == (132, 82)  # 100x50 box + 16px padding each side


def test_prune_keeps_referenced_files(tmp_path, monkeypatch):
    shots = tmp_path / "snapshots"
    for f in (shots / "tc/a.avif", shots / "tc/b.avif"):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x")
    monkeypatch.setattr(snapshots, "SNAPSHOT_DIR", shots)
    assert snapshots.prune(['<img src="https://x/rss/snapshots/tc/a.avif">']) == 1
    assert [p.name for p in shots.rglob("*.avif")] == ["a.avif"]
