"""Failed authentication attempts are throttled per IP (header, cookie, login)."""
import pytest

KEY = "correct-horse-battery-staple"
LIMIT = 3


@pytest.fixture
def keyed(app_main, monkeypatch):
    monkeypatch.setattr(app_main, "API_KEY", KEY)
    monkeypatch.setattr(app_main, "AUTH_FAIL_LIMIT", LIMIT)
    return app_main


def test_wrong_header_keys_are_throttled(keyed, client):
    for i in range(LIMIT):
        assert client.get("/folders/photos", headers={"X-Api-Key": f"guess{i}"}).status_code == 401
    r = client.get("/folders/photos", headers={"X-Api-Key": "guess-next"})
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    # While blocked, even the right key is not evaluated (no oracle for guesses)
    assert client.get("/folders/photos", headers={"X-Api-Key": KEY}).status_code == 429


def test_wrong_cookies_are_throttled(keyed, client):
    for i in range(LIMIT):
        client.cookies.set("homedrive_session", f"{i}.forged")
        assert client.get("/folders/photos").status_code == 401
    client.cookies.set("homedrive_session", "another.forged")
    assert client.get("/folders/photos").status_code == 429


def test_wrong_login_keys_are_throttled(keyed, client):
    for i in range(LIMIT):
        assert client.post("/auth/login", json={"key": f"guess{i}"}).status_code == 401
    assert client.post("/auth/login", json={"key": "guess-next"}).status_code == 429
    assert client.post("/auth/login", json={"key": KEY}).status_code == 429


def test_failures_are_shared_between_header_cookie_and_login(keyed, client):
    assert client.post("/auth/login", json={"key": "a"}).status_code == 401
    assert client.get("/folders/photos", headers={"X-Api-Key": "b"}).status_code == 401
    client.cookies.set("homedrive_session", "c.forged")
    assert client.get("/folders/photos").status_code == 401
    client.cookies.clear()
    assert client.get("/folders/photos", headers={"X-Api-Key": KEY}).status_code == 429


def test_repeating_the_same_stale_credential_counts_once(keyed, client):
    client.cookies.set("homedrive_session", "1.expired")
    for _ in range(LIMIT * 5):
        assert client.get("/folders/photos").status_code == 401
    client.cookies.clear()
    assert client.post("/auth/login", json={"key": KEY}).status_code == 200
    assert client.get("/folders/photos").status_code == 200


def test_requests_without_credentials_are_not_counted(keyed, client):
    for _ in range(LIMIT * 5):
        assert client.get("/folders/photos").status_code == 401
    assert client.get("/folders/photos", headers={"X-Api-Key": KEY}).status_code == 200


def test_failures_expire_after_window(keyed, client, monkeypatch):
    for i in range(LIMIT):
        client.get("/folders/photos", headers={"X-Api-Key": f"guess{i}"})
    assert client.get("/folders/photos", headers={"X-Api-Key": KEY}).status_code == 429

    real = keyed.time.monotonic
    monkeypatch.setattr(keyed.time, "monotonic", lambda: real() + keyed.AUTH_FAIL_WINDOW + 1)
    assert client.get("/folders/photos", headers={"X-Api-Key": KEY}).status_code == 200
    assert keyed._auth_fail_counters == {}


def test_successful_login_clears_failures(keyed, client):
    for i in range(LIMIT - 1):
        client.post("/auth/login", json={"key": f"guess{i}"})
    assert client.post("/auth/login", json={"key": KEY}).status_code == 200
    for i in range(LIMIT - 1):
        assert client.post("/auth/login", json={"key": f"other{i}"}).status_code == 401
    assert client.post("/auth/login", json={"key": KEY}).status_code == 200


def test_other_ips_are_not_affected(keyed, app_main):
    from fastapi.testclient import TestClient

    attacker = TestClient(app_main.app, client=("10.0.0.66", 5000))
    user = TestClient(app_main.app, client=("10.0.0.7", 5000))
    for i in range(LIMIT):
        attacker.get("/folders/photos", headers={"X-Api-Key": f"guess{i}"})
    assert attacker.get("/folders/photos", headers={"X-Api-Key": KEY}).status_code == 429
    assert user.get("/folders/photos", headers={"X-Api-Key": KEY}).status_code == 200


def test_no_throttle_when_auth_disabled(app_main, client):
    for _ in range(20):
        assert client.get("/folders/photos", headers={"X-Api-Key": "whatever"}).status_code == 200
