import pytest


@pytest.mark.parametrize("name", ["%20", "%20%20", ".", "%2E%2E"])
def test_delete_rejects_root_like_names(app_main, client, name):
    (app_main.PHOTOS_DIR / "Keep").mkdir()
    r = client.delete(f"/folders/photos/{name}")
    # "." may be normalised away by the client, leaving an unroutable DELETE (405)
    assert r.status_code in (400, 404, 405)
    assert app_main.PHOTOS_DIR.is_dir()
    assert (app_main.PHOTOS_DIR / "Keep").is_dir()


@pytest.mark.parametrize("new_name", [" ", "..", ".", "a/b", ""])
def test_rename_rejects_bad_targets(app_main, client, new_name):
    (app_main.PHOTOS_DIR / "Src").mkdir()
    r = client.put("/folders/photos/Src", json={"new_name": new_name})
    assert r.status_code == 400
    assert (app_main.PHOTOS_DIR / "Src").is_dir()
    assert app_main.PHOTOS_DIR.is_dir()


def test_rename_from_root_rejected(app_main, client):
    r = client.put("/folders/photos/%20", json={"new_name": "Moved"})
    assert r.status_code in (400, 404)
    assert app_main.PHOTOS_DIR.is_dir()
    assert not (app_main.PHOTOS_DIR / "Moved").exists()


def test_create_rename_delete_happy_path(app_main, client):
    assert client.post("/folders/photos/Trip").status_code == 201
    assert client.put("/folders/photos/Trip", json={"new_name": "Trip 2026"}).status_code == 200
    assert (app_main.PHOTOS_DIR / "Trip 2026").is_dir()
    assert client.delete("/folders/photos/Trip 2026").status_code == 200
    assert not (app_main.PHOTOS_DIR / "Trip 2026").exists()
    assert app_main.PHOTOS_DIR.is_dir()


def test_write_endpoints_are_rate_limited(app_main, client, monkeypatch):
    monkeypatch.setattr(app_main, "WRITE_RATE_LIMIT", 2)
    assert client.post("/folders/photos/One").status_code == 201
    assert client.post("/folders/photos/Two").status_code == 201
    assert client.post("/folders/photos/Three").status_code == 429
    assert not (app_main.PHOTOS_DIR / "Three").exists()
    # Reads use the separate, more generous limiter
    assert client.get("/folders/photos").status_code == 200
