import time

import pytest

KEY = "correct-horse-battery-staple"


@pytest.fixture
def keyed(app_main, monkeypatch):
    monkeypatch.setattr(app_main, "API_KEY", KEY)
    (app_main.PHOTOS_DIR / "Album").mkdir()
    (app_main.PHOTOS_DIR / "Album" / "a.txt").write_text("hello")
    return app_main


def test_no_key_configured_allows_access(client):
    assert client.get("/folders/photos").status_code == 200


def test_login_reports_disabled_without_key(client):
    r = client.post("/auth/login", json={"key": "anything"})
    assert r.status_code == 200
    assert r.json() == {"auth": "disabled"}


def test_missing_key_rejected(keyed, client):
    assert client.get("/folders/photos").status_code == 401


def test_wrong_key_rejected(keyed, client):
    r = client.get("/folders/photos", headers={"X-Api-Key": "nope"})
    assert r.status_code == 401


def test_header_key_accepted(keyed, client):
    r = client.get("/folders/photos", headers={"X-Api-Key": KEY})
    assert r.status_code == 200
    assert r.json()[0]["name"] == "Album"


def test_query_param_key_rejected(keyed, client):
    assert client.get(f"/folders/photos?api_key={KEY}").status_code == 401
    assert client.get(f"/media/photos/Album/a.txt?api_key={KEY}").status_code == 401


def test_login_wrong_key(keyed, client):
    r = client.post("/auth/login", json={"key": "nope"})
    assert r.status_code == 401
    assert "homedrive_session" not in r.cookies


def test_cookie_session(keyed, client):
    r = client.post("/auth/login", json={"key": KEY})
    assert r.status_code == 200
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "samesite=strict" in set_cookie
    assert KEY not in r.headers["set-cookie"]

    # Cookie alone authenticates API calls and plain <img>/<video> style GETs
    assert client.get("/folders/photos").status_code == 200
    media = client.get("/media/photos/Album/a.txt")
    assert media.status_code == 200
    assert media.content == b"hello"

    client.post("/auth/logout")
    assert client.get("/folders/photos").status_code == 401


def test_tampered_or_expired_cookie_rejected(keyed, client):
    good = keyed.make_session_token()
    expires, sig = good.split(".", 1)
    forged = f"{int(expires) + 1000}.{sig}"
    client.cookies.set("homedrive_session", forged)
    assert client.get("/folders/photos").status_code == 401

    past = int(time.time()) - 10
    expired = f"{past}.{keyed._session_signature(past)}"
    client.cookies.set("homedrive_session", expired)
    assert client.get("/folders/photos").status_code == 401

    client.cookies.set("homedrive_session", "garbage")
    assert client.get("/folders/photos").status_code == 401


def test_cookie_invalid_after_key_change(keyed, client, monkeypatch):
    client.post("/auth/login", json={"key": KEY})
    monkeypatch.setattr(keyed, "API_KEY", "a-new-key")
    assert client.get("/folders/photos").status_code == 401


def test_health_is_public(keyed, client):
    assert client.get("/health").status_code == 200
