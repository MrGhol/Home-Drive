import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_debug_endpoints_hidden_by_default(app_main, client):
    paths = {getattr(r, "path", "") for r in app_main.app.routes}
    assert not any(p.startswith("/debug") for p in paths)
    assert client.get("/debug/thumbnail/photos/x.jpg").status_code == 404
    assert client.delete("/debug/thumbnail/photos/x.jpg").status_code in (404, 405)


def test_debug_endpoints_enabled_with_flag(tmp_path):
    env = dict(os.environ, HOMEDRIVE_DEBUG="1", MEDIA_DIR=str(tmp_path / "media"),
               PYTHONPATH=str(ROOT))
    env.pop("MEDIA_API_KEY", None)
    code = "import main; print(sorted(r.path for r in main.app.routes if r.path.startswith('/debug')))"
    out = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env,
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert "/debug/thumbnail/{file_path:path}" in out.stdout


def test_browse_error_is_generic(app_main, client, monkeypatch):
    album = app_main.PHOTOS_DIR / "Album"
    album.mkdir()
    (album / "a.jpg").write_bytes(b"x")

    def boom(_path):
        raise RuntimeError("secret internal detail C:\\private\\path")

    monkeypatch.setattr(app_main, "mime_type_for", boom)
    r = client.get("/folders/browse", params={"path": "photos/Album"})
    assert r.status_code == 500
    assert "secret" not in r.text
    assert "private" not in r.text
    assert r.json()["detail"] == "Could not list folder."


def test_browse_traversal_is_400_not_500(client):
    r = client.get("/folders/browse", params={"path": "../../"})
    assert r.status_code == 400


def test_browse_works(app_main, client):
    album = app_main.PHOTOS_DIR / "Album"
    album.mkdir()
    (album / "a.jpg").write_bytes(b"x")
    body = client.get("/folders/browse", params={"path": "photos/Album"}).json()
    assert [f["name"] for f in body["files"]] == ["a.jpg"]


def test_unhandled_exception_is_generic(app_main, client, monkeypatch):
    def boom(*_a, **_k):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(app_main, "get_index", boom)
    r = client.get("/search", params={"q": "x"})
    assert r.status_code == 500
    assert "secret" not in r.text
