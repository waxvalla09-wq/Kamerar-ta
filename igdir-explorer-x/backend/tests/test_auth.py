import sqlite3
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from igdir.server.security import COOKIE

from .conftest import HEADERS, PASSWORD, make_settings

PROTECTED = ["/api/system", "/api/world", "/api/missions", "/api/merak5/profiles", "/api/ops/link", "/api/cameras", "/api/auth/audit"]


@pytest.mark.parametrize("path", PROTECTED)
def test_data_requires_login(anon, path):
    r = anon.get(path)
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "no_session"


def test_login_sets_strict_httponly_cookie(anon):
    r = anon.post("/api/auth/login", json={"password": PASSWORD})
    cookie = r.headers["set-cookie"].lower()
    assert r.status_code == 200
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert PASSWORD not in r.text
    assert anon.get("/api/system").status_code == 200


def test_wrong_password_reports_remaining_attempts(anon):
    r = anon.post("/api/auth/login", json={"password": "yanlis"})
    assert r.status_code == 401
    assert r.json()["detail"]["code"] == "bad_password"
    assert "4 deneme" in r.json()["detail"]["message"]


def test_lockout_blocks_even_correct_password(anon):
    codes = [anon.post("/api/auth/login", json={"password": f"x{i}"}).status_code for i in range(5)]
    assert codes == [401, 401, 401, 401, 429]
    r = anon.post("/api/auth/login", json={"password": PASSWORD})
    assert r.status_code == 429
    assert int(r.headers["retry-after"]) > 0


def test_lockout_expires(anon):
    for i in range(5):
        anon.post("/api/auth/login", json={"password": f"x{i}"})
    anon.app.state.db.run("UPDATE login_failures SET ts = ts - 31")
    assert anon.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200


def test_password_never_stored_in_plaintext(client, tmp_path):
    raw = b"".join(p.read_bytes() for p in (tmp_path / "var").iterdir())
    assert PASSWORD.encode() not in raw
    row = sqlite3.connect(tmp_path / "var" / "igdir.db").execute("SELECT password_hash FROM credentials").fetchone()
    assert row[0].startswith("$argon2id$")


def test_session_token_is_stored_hashed(client):
    token = client.cookies[COOKIE]
    rows = client.app.state.db.all("SELECT token_hash FROM sessions")
    assert rows and all(r["token_hash"] != token for r in rows)


def test_logout_invalidates_session(client):
    token = client.cookies[COOKIE]
    assert client.post("/api/auth/logout").status_code == 200
    client.cookies.set(COOKIE, token)
    assert client.get("/api/system").status_code == 401


def test_idle_session_expires_and_reads_do_not_extend_it(client):
    db = client.app.state.db
    db.run("UPDATE sessions SET last_seen = last_seen - 29 * 60")
    before = db.one("SELECT last_seen FROM sessions")["last_seen"]
    assert client.get("/api/system").status_code == 200
    assert db.one("SELECT last_seen FROM sessions")["last_seen"] == before
    db.run("UPDATE sessions SET last_seen = last_seen - 2 * 60")
    assert client.get("/api/system").status_code == 401


def test_keepalive_extends_but_absolute_limit_holds(client):
    db = client.app.state.db
    db.run("UPDATE sessions SET last_seen = last_seen - 20 * 60")
    assert client.post("/api/auth/keepalive").json()["session"]["seconds_left"] > 29 * 60
    db.run("UPDATE sessions SET created_at = ?", (time.time() - 13 * 3600,))
    assert client.post("/api/auth/keepalive").status_code == 401


def test_csrf_rejects_foreign_origin_and_missing_header(client):
    assert client.post("/api/rover/stop", headers={"Origin": "https://kotu.example"}).status_code == 403
    assert client.post("/api/rover/stop", headers={"X-Requested-With": ""}).status_code == 403
    assert client.post("/api/rover/stop", headers={"Origin": "http://testserver"}).status_code == 200


def test_change_password_closes_other_sessions(client, app_factory):
    other = TestClient(client.app, headers=HEADERS)
    assert other.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
    assert client.post("/api/auth/password", json={"current": "yanlis", "new": "yeni-parola-123"}).status_code == 400
    assert client.post("/api/auth/password", json={"current": PASSWORD, "new": "kisa"}).status_code == 400
    assert client.post("/api/auth/password", json={"current": PASSWORD, "new": "yeni-parola-123"}).status_code == 200
    assert client.get("/api/system").status_code == 200
    assert other.get("/api/system").status_code == 401
    assert other.post("/api/auth/login", json={"password": PASSWORD}).status_code == 401
    assert other.post("/api/auth/login", json={"password": "yeni-parola-123"}).status_code == 200


def test_changed_password_survives_restart_with_old_env(tmp_path):
    from igdir.server.main import create_app

    with TestClient(create_app(make_settings(tmp_path)), headers=HEADERS) as c:
        c.post("/api/auth/login", json={"password": PASSWORD})
        c.post("/api/auth/password", json={"current": PASSWORD, "new": "yeni-parola-123"})
    with TestClient(create_app(make_settings(tmp_path)), headers=HEADERS) as c:
        assert c.post("/api/auth/login", json={"password": PASSWORD}).status_code == 401
        assert c.post("/api/auth/login", json={"password": "yeni-parola-123"}).status_code == 200


def test_login_closed_when_password_not_configured(app_factory):
    with TestClient(app_factory(admin_password=None), headers=HEADERS) as c:
        assert c.get("/api/auth/session").json()["configured"] is False
        assert c.post("/api/auth/login", json={"password": ""}).status_code == 503


def test_websocket_needs_session_and_same_origin(anon):
    with pytest.raises(WebSocketDisconnect) as e:
        with anon.websocket_connect("/ws/telemetry") as ws:
            ws.receive_text()
    assert e.value.code == 4401
    anon.post("/api/auth/login", json={"password": PASSWORD})
    with pytest.raises(WebSocketDisconnect):
        with anon.websocket_connect("/ws/telemetry", headers={"Origin": "https://kotu.example"}) as ws:
            ws.receive_text()


def test_security_headers(anon):
    h = anon.get("/api/auth/session").headers
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"
    assert h["cache-control"] == "no-store"
