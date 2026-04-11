def _make_files(app_main, names):
    album = app_main.PHOTOS_DIR / "Album"
    album.mkdir(exist_ok=True)
    for n in names:
        (album / n).write_bytes(b"x")
    app_main._rebuild_index()


def test_empty_query_returns_nothing(app_main, client):
    _make_files(app_main, ["beach.jpg", "city.jpg"])
    for url in ("/search", "/search?q=", "/search?q=%20%20"):
        body = client.get(url).json()
        assert body["files"] == []
        assert body["total"] == 0


def test_query_matches_case_insensitively(app_main, client):
    _make_files(app_main, ["Beach_1.jpg", "beach_2.jpg", "city.jpg"])
    body = client.get("/search?q=BEACH").json()
    assert body["total"] == 2
    assert sorted(f["name"] for f in body["files"]) == ["Beach_1.jpg", "beach_2.jpg"]


def test_limit_is_applied_and_capped(app_main, client):
    _make_files(app_main, [f"img_{i}.jpg" for i in range(5)])
    body = client.get("/search?q=img&limit=2").json()
    assert body["total"] == 5
    assert len(body["files"]) == 2

    body = client.get("/search?q=img&limit=100000").json()
    assert body["limit"] == app_main.SEARCH_MAX_LIMIT

    body = client.get("/search?q=img").json()
    assert body["limit"] == app_main.SEARCH_DEFAULT_LIMIT
