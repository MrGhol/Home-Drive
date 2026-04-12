"""Every relative path returned by the API uses forward slashes, on every OS,
so clients can put it straight into /media/... and /thumbnail/... URLs."""
import pytest


@pytest.fixture
def nested(app_main):
    album = app_main.PHOTOS_DIR / "Trip"
    (album / "Day 1").mkdir(parents=True)
    (album / "beach.jpg").write_bytes(b"x")
    (album / "Day 1" / "sunset.jpg").write_bytes(b"x")
    (app_main.VIDEOS_DIR / "2026").mkdir()
    (app_main.VIDEOS_DIR / "2026" / "clip.mp4").write_bytes(b"x")
    app_main._rebuild_index()
    return app_main


def _paths(files):
    return sorted(f["relpath"] for f in files)


def test_rel_posix_helper(app_main):
    p = app_main.PHOTOS_DIR / "Trip" / "Day 1" / "a.jpg"
    assert app_main.rel_posix(p) == "photos/Trip/Day 1/a.jpg"


def test_index_keys_use_forward_slashes(nested):
    keys = sorted(nested._search_index)
    assert keys == [
        "photos/Trip/Day 1/sunset.jpg",
        "photos/Trip/beach.jpg",
        "videos/2026/clip.mp4",
    ]
    assert all(nested._search_index[k]["relpath"] == k for k in keys)


def test_search_relpaths_use_forward_slashes(nested, client):
    body = client.get("/search?q=sunset").json()
    assert _paths(body["files"]) == ["photos/Trip/Day 1/sunset.jpg"]
    body = client.get("/search?q=clip").json()
    assert _paths(body["files"]) == ["videos/2026/clip.mp4"]


def test_search_relpath_is_usable_in_media_url(nested, client):
    rel = client.get("/search?q=sunset").json()["files"][0]["relpath"]
    r = client.get(f"/media/{rel}")
    assert r.status_code == 200
    assert r.content == b"x"


def test_browse_relpaths_use_forward_slashes(nested, client):
    body = client.get("/folders/browse?path=photos/Trip").json()
    assert [f["name"] for f in body["folders"]] == ["photos/Trip/Day 1"]
    assert body["folders"][0]["preview"] == "photos/Trip/Day 1/sunset.jpg"
    assert _paths(body["files"]) == ["photos/Trip/beach.jpg"]


def test_video_list_relpaths_use_forward_slashes(nested, client):
    body = client.get("/files/videos").json()
    assert _paths(body["files"]) == ["videos/2026/clip.mp4"]


def test_photo_list_and_folder_preview_use_forward_slashes(nested, client):
    body = client.get("/files/photos/Trip").json()
    assert _paths(body["files"]) == ["photos/Trip/beach.jpg"]
    folders = client.get("/folders/photos").json()
    assert folders[0]["preview"] == "photos/Trip/beach.jpg"


def test_upload_adds_forward_slash_index_entry(app_main, client):
    import io
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buf, format="PNG")
    r = client.post(
        "/upload/photos/Album",
        files={"file": ("pic.png", buf.getvalue(), "image/png")},
    )
    assert r.status_code == 201
    assert r.json()["relpath"] == "photos/Album/pic.png"
    app_main._index_built_at = float("inf")   # use the incremental index as-is
    hits = client.get("/search?q=pic").json()["files"]
    assert _paths(hits) == ["photos/Album/pic.png"]


def test_delete_file_removes_index_entry(nested, client):
    nested._index_built_at = float("inf")
    assert client.delete("/files/photos/Trip/Day 1/sunset.jpg").status_code == 200
    assert "photos/Trip/Day 1/sunset.jpg" not in nested._search_index
    assert client.get("/search?q=sunset").json()["files"] == []


def test_rename_and_delete_folder_update_index(nested, client):
    nested._index_built_at = float("inf")
    r = client.put("/folders/photos/Trip", json={"new_name": "Holiday"})
    assert r.status_code == 200
    assert sorted(k for k in nested._search_index if k.startswith("photos/")) == [
        "photos/Holiday/Day 1/sunset.jpg",
        "photos/Holiday/beach.jpg",
    ]
    assert client.delete("/folders/photos/Holiday").status_code == 200
    assert not any(k.startswith("photos/") for k in nested._search_index)
