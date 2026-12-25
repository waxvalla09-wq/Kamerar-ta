from __future__ import annotations

import secrets
from pathlib import Path

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from igdir.server import security
from igdir.server.config import Settings
from igdir.server.main import create_app

PASSWORD = "test-" + secrets.token_hex(8)
HEADERS = {"X-Requested-With": "igdir"}


@pytest.fixture(autouse=True, scope="session")
def _fast_hash():
    """Testlerde Argon2 maliyetini düşürür; algoritma aynıdır."""
    original = security.AuthService.__init__

    def init(self, db, settings, hasher=None):
        original(self, db, settings, hasher or PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1))

    security.AuthService.__init__ = init
    yield
    security.AuthService.__init__ = original


def make_settings(tmp_path: Path, **kw) -> Settings:
    base = {
        "admin_password": PASSWORD, "admin_password_hash": None, "data_dir": tmp_path / "var", "static_dir": tmp_path / "dist", "_env_file": None,
        "rosbridge_url": "ws://127.0.0.1:9",  # kapalı kapı: testler, bilgisayarda açık duran gerçek köprüye bağlanmasın
    }
    return Settings(**(base | kw))


@pytest.fixture
def app_factory(tmp_path):
    def make(**kw):
        return create_app(make_settings(tmp_path, **kw))

    return make


@pytest.fixture
def anon(app_factory):
    with TestClient(app_factory(), headers=HEADERS) as c:
        yield c


@pytest.fixture
def client(anon):
    r = anon.post("/api/auth/login", json={"password": PASSWORD})
    assert r.status_code == 200, r.text
    yield anon
