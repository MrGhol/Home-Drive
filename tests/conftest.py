"""Shared fixtures.

main.py reads its configuration at import time, so the environment is
prepared here *before* it is imported: MEDIA_DIR points at a throw-away
temporary directory (the real media folder is never touched) and the working
directory is switched while importing so server_id.txt is created there too.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_TMP = Path(tempfile.mkdtemp(prefix="homedrive-tests-"))
os.environ["MEDIA_DIR"] = str(_TMP / "media")
os.environ.pop("MEDIA_API_KEY", None)
os.environ.pop("HOMEDRIVE_DEBUG", None)

_cwd = os.getcwd()
os.chdir(_TMP)
try:
    import main  # noqa: E402
finally:
    os.chdir(_cwd)

from fastapi.testclient import TestClient  # noqa: E402

assert main.BASE_DIR == (_TMP / "media").resolve(), "tests must never use the real media folder"


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture
def app_main(monkeypatch):
    """The main module with clean media folders, no API key and fresh limiters."""
    for d in (main.PHOTOS_DIR, main.VIDEOS_DIR, main.THUMB_DIR):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    monkeypatch.setattr(main, "API_KEY", None)
    main._ip_counters.clear()
    main._write_ip_counters.clear()
    main._auth_fail_counters.clear()
    main._search_index.clear()
    main._index_built_at = 0.0
    return main


@pytest.fixture
def client(app_main):
    # No context manager: the lifespan (mDNS registration) is not started.
    return TestClient(app_main.app, raise_server_exceptions=False)


@pytest.fixture
def media_dir():
    return _TMP / "media"
