import io
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image


def test_video_route_reaches_video_handler(app_main, client, monkeypatch):
    (app_main.VIDEOS_DIR / "clip.mp4").write_bytes(b"not really a video")
    # With ffmpeg "missing", only the video handler answers 501; the generic
    # image route would have produced a placeholder thumbnail (200) or 404.
    monkeypatch.setattr(app_main.shutil, "which", lambda name: None)
    r = client.get("/thumbnail/video/videos/clip.mp4")
    assert r.status_code == 501
    assert "ffmpeg" in r.json()["detail"]


def test_video_route_missing_file_is_404(client):
    assert client.get("/thumbnail/video/videos/missing.mp4").status_code == 404


def test_image_thumbnail(app_main, client):
    album = app_main.PHOTOS_DIR / "Album"
    album.mkdir()
    Image.new("RGB", (800, 600), (200, 30, 30)).save(album / "red.jpg")
    r = client.get("/thumbnail/photos/Album/red.jpg")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(r.content)) as im:
        assert max(im.size) <= 320


def _find_ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


@pytest.mark.skipif(_find_ffmpeg() is None, reason="ffmpeg not available")
def test_real_video_thumbnail(app_main, client, monkeypatch, tmp_path):
    ffmpeg = _find_ffmpeg()
    # main.py calls plain "ffmpeg", so expose the binary under that name on PATH.
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    shutil.copy(ffmpeg, bin_dir / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg"))
    monkeypatch.setenv("PATH", str(bin_dir) + os.pathsep + os.environ.get("PATH", ""))

    video = app_main.VIDEOS_DIR / "tiny.mp4"
    subprocess.run(
        [ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i",
         "testsrc=size=160x120:rate=10:duration=1", "-pix_fmt", "yuv420p", str(video)],
        check=True, timeout=60,
    )
    r = client.get("/thumbnail/video/videos/tiny.mp4")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(r.content)) as im:
        im.load()
        assert im.format == "WEBP"
        assert im.size[0] > 0 and im.size[1] > 0
