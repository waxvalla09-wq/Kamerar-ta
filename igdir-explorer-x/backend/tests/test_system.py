"""Sistem sayfası: oturumlar, güvenlik denetimi, rover adresi, yedek ve denetim kaydı."""

from __future__ import annotations

import json
import socket
import sqlite3
import sys
import threading

import pytest
from fastapi.testclient import TestClient
from websockets.sync.server import serve

from igdir import cli
from igdir.server import system
from igdir.server.db import Database
from igdir.server.main import create_app
from igdir.server.security import COOKIE

from .conftest import HEADERS, PASSWORD, make_settings
from .test_live import FakeBridge, until

NEW = "yeni-parola-123"


def login(app, password: str = PASSWORD, **kw) -> TestClient:
    c = TestClient(app, headers=HEADERS, **kw)
    assert c.post("/api/auth/login", json={"password": password}).status_code == 200
    return c


def found(client, **kw) -> dict[str, dict]:
    return {c["id"]: c for c in client.get("/api/system/security", **kw).json()["checks"]}


def events(client, **params) -> list[str]:
    return [e["event"] for e in client.get("/api/auth/audit", params=params).json()]


@pytest.fixture
def bridge():
    b = FakeBridge()
    yield b
    b.close()


# ---------------------------------------------------------------------- oturumlar


def test_sessions_are_listed_and_closed(client):
    phone = login(client.app)
    phone.headers["User-Agent"] = "x"
    rows = client.get("/api/auth/sessions").json()
    assert len(rows) == 2 and [r["current"] for r in rows].count(True) == 1
    assert client.cookies[COOKIE] not in json.dumps(rows)
    mine, other = sorted(rows, key=lambda r: not r["current"])
    # Kimlik belirtecin ya da veritabanındaki özetin kendisi değildir
    assert not any(r["token_hash"].startswith(mine["id"]) for r in client.app.state.db.all("SELECT token_hash FROM sessions"))
    assert client.delete(f"/api/auth/sessions/{mine['id']}").status_code == 404, "kendi oturumu buradan kapanmaz"
    assert client.delete(f"/api/auth/sessions/{other['id']}").json() == {"closed": 1}
    assert phone.get("/api/system").status_code == 401 and client.get("/api/system").status_code == 200
    assert client.delete(f"/api/auth/sessions/{other['id']}").status_code == 404


def test_closing_other_sessions_drops_the_movement_permission(client):
    rt = client.app.state.runtime
    rt.armed = True
    assert client.delete("/api/auth/sessions").json() == {"closed": 0} and rt.armed, "kapanan oturum yoksa izin düşmez"
    others = [login(client.app) for _ in range(2)]
    assert client.delete("/api/auth/sessions").json() == {"closed": 2} and not rt.armed
    assert all(o.get("/api/system").status_code == 401 for o in others)
    last = client.get("/api/auth/audit").json()[0]
    assert (last["event"], last["detail"]) == ("hardware_disarmed", "Öteki oturumlar kapatıldı.")


def test_password_change_drops_the_movement_permission(client):
    client.app.state.runtime.armed = True
    assert client.post("/api/auth/password", json={"current": "yanlis", "new": NEW}).status_code == 400
    assert client.app.state.runtime.armed
    assert client.post("/api/auth/password", json={"current": PASSWORD, "new": NEW}).status_code == 200
    assert not client.app.state.runtime.armed


# ---------------------------------------------------------------------- güvenlik denetimi


def test_initial_password_is_reported_until_it_is_removed(tmp_path):
    with TestClient(create_app(make_settings(tmp_path)), headers=HEADERS) as c:
        c.post("/api/auth/login", json={"password": PASSWORD})
        first = c.get("/api/system/security").json()["checks"][0]
        assert (first["id"], first["level"]) == ("password", "warning") and "IGDIR_ADMIN_PASSWORD" in first["fix"], "uyarılar başta gelir"
        c.post("/api/auth/password", json={"current": PASSWORD, "new": NEW})
        assert found(c)["password"]["level"] == "info"
    with TestClient(create_app(make_settings(tmp_path, admin_password=None)), headers=HEADERS) as c:
        c.post("/api/auth/login", json={"password": NEW})
        assert found(c)["password"]["level"] == "success"


def test_https_is_judged_from_the_request(app_factory):
    with TestClient(app_factory(), headers=HEADERS) as c:
        c.post("/api/auth/login", json={"password": PASSWORD})
        assert found(c)["https"]["level"] == "info", "aynı bilgisayar"
        assert found(c, headers={"Host": "192.168.1.20:8000"})["https"]["level"] == "warning"
        c.base_url = "https://testserver"
        assert found(c)["https"]["level"] == "success"
    for secure, level in ((False, "warning"), (True, "success")):
        with TestClient(app_factory(trust_proxy=True, cookie_secure=secure), headers=HEADERS, base_url="https://testserver") as c:
            c.post("/api/auth/login", json={"password": PASSWORD})
            assert found(c)["proxy"]["level"] == "warning", "vekil bekleniyor ama istek doğrudan"
            c.base_url = "http://testserver"
            cookie = {"Cookie": f"{COOKIE}={c.cookies[COOKIE]}"}
            via = found(c, headers={"X-Forwarded-For": "10.0.0.5", "X-Forwarded-Proto": "https"} | cookie)
            assert via["https"]["level"] == level and "proxy" not in via


def test_failed_logins_and_loose_settings_are_reported(app_factory):
    with TestClient(app_factory(allow_hardware_commands=True, code_runner_enabled=False, session_idle_minutes=600), headers=HEADERS) as c:
        assert c.post("/api/auth/login", json={"password": "yanlis"}).status_code == 401
        c.post("/api/auth/login", json={"password": PASSWORD})
        d = found(c)
        assert d["attempts"]["level"] == "info" and "1 hatalı" in d["attempts"]["title"]
        assert (d["hardware"]["level"], d["code"]["level"], d["session"]["level"]) == ("info", "success", "warning")
        assert d["files"]["level"] == "success"
        c.app.state.settings.data_dir.joinpath("igdir.db").chmod(0o644)
        assert found(c)["files"]["level"] == "warning"


def test_options_never_show_the_password(client):
    d = client.get("/api/system/security").json()
    assert PASSWORD not in json.dumps(d)
    assert {o["name"]: o["value"] for o in d["options"]}["IGDIR_ADMIN_PASSWORD"] == "tanımlı"


def test_measures_are_real_and_complete(client):
    d = client.get("/api/system").json()
    assert d["version"] and d["ram_total_gb"] > 0 and d["disk_total_gb"] >= d["disk_free_gb"] >= 0 and d["mode"] == "demo"
    assert d["records"] == {"missions": 0, "scripts": 0, "purchases": 0, "guide_notes": 0}
    until(lambda: client.get("/api/system").json()["loop"] > 0)


# ---------------------------------------------------------------------- rover adresi


@pytest.mark.parametrize(("text", "url"), [
    ("192.168.1.50", "ws://192.168.1.50:9090"), (" rover.local:9091 ", "ws://rover.local:9091"), ("ws://10.0.0.2", "ws://10.0.0.2:9090"),
    ("wss://rover.example/kopru/", "wss://rover.example:443/kopru"), ("ws://[fe80::1]:9090", "ws://[fe80::1]:9090"), ("ROVER.local", "ws://rover.local:9090"),
])
def test_address_is_completed(text, url):
    assert system.rover_url(text) == url


@pytest.mark.parametrize("text", ["", "http://192.168.1.50", "ws://", "ws://a:99999", "ws://a:0", "ws://ali:sifre@rover", "ws://rover?x=1", "rover yok", "file:///etc/passwd", "-rover", "ws://a:kapi"])
def test_bad_address_is_refused(client, text):
    with pytest.raises(ValueError):
        system.rover_url(text)
    assert client.post("/api/system/rover/test", json={"url": text}).status_code == 422


def test_address_is_kept_and_can_go_back_to_the_file(tmp_path):
    with TestClient(create_app(make_settings(tmp_path)), headers=HEADERS) as c:
        c.post("/api/auth/login", json={"password": PASSWORD})
        assert c.get("/api/system/rover").json() | {"error": None} == {"url": "ws://127.0.0.1:9", "default": "ws://127.0.0.1:9", "custom": False, "connected": False, "source": None, "error": None}
        assert c.put("/api/system/rover", json={"url": "192.168.1.50"}).json()["custom"]
        assert c.put("/api/system/rover", json={"url": "ws://a b"}).status_code == 422
    with TestClient(create_app(make_settings(tmp_path)), headers=HEADERS) as c:
        c.post("/api/auth/login", json={"password": PASSWORD})
        assert c.get("/api/system/rover").json()["url"] == "ws://192.168.1.50:9090"
        assert events(c, group="rover") == ["rover_address"]
        for back in ("", "127.0.0.1:9"):  # boş bırakmak da dosyadaki adresi yazmak da aynı sonucu verir
            c.put("/api/system/rover", json={"url": "10.0.0.9"})
            d = c.put("/api/system/rover", json={"url": back}).json()
            assert d["url"] == d["default"] and not d["custom"]


def test_new_address_reconnects_in_live_mode(client, bridge):
    rt = client.app.state.runtime
    client.post("/api/ops/mode", json={"mode": "live"})
    until(lambda: rt.ros.error)
    assert "köprü çalışmıyor" in rt.ros.error
    rt.armed = True
    client.put("/api/system/rover", json={"url": bridge.url})
    until(lambda: rt.ros.connected)
    assert rt.ros.error is None and not rt.armed, "adres değişince hareket izni düşer"
    bridge.expect("/robot/source", "subscribe")


def test_probe_tells_what_answers(client):
    def rover(ws):
        for raw in ws:
            if json.loads(raw)["op"] == "subscribe":
                ws.send(json.dumps({"op": "publish", "topic": "/robot/source", "msg": {"data": "sanal"}}))

    with serve(rover, "127.0.0.1", 0) as s:
        threading.Thread(target=s.serve_forever, daemon=True).start()
        port = s.socket.getsockname()[1]
        d = client.post("/api/system/rover/test", json={"url": f"127.0.0.1:{port}"}).json()
        assert d["ok"] and d["source"] == "sanal" and d["ms"] >= 0 and d["error"] is None
        s.shutdown()
    with socket.create_server(("127.0.0.1", 0)) as web:  # WebSocket bilmeyen bir program

        def answer():
            c, _ = web.accept()
            c.recv(2000)
            c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")
            c.close()

        threading.Thread(target=answer, daemon=True).start()
        d = client.post("/api/system/rover/test", json={"url": f"127.0.0.1:{web.getsockname()[1]}"}).json()
        assert not d["ok"] and "ROS 2 köprüsü değil" in d["error"]
    d = client.post("/api/system/rover/test", json={"url": "127.0.0.1:9"}).json()
    assert not d["ok"] and "köprü çalışmıyor" in d["error"]
    assert client.get("/api/system/rover").json()["custom"] is False, "sınama adresi değiştirmez"


# ---------------------------------------------------------------------- yedek


def test_backup_holds_the_work_but_no_secrets(client, tmp_path):
    db = client.app.state.db
    db.run("INSERT INTO scripts (id, name, code, updated_at) VALUES ('s1', 'Örnek', 'print(1)', 1)")
    r = client.get("/api/system/backup")
    assert r.headers["content-disposition"].startswith('attachment; filename="igdir-explorer-x-yedek-') and r.content.startswith(b"SQLite format 3")
    stored = db.one("SELECT password_hash FROM credentials")["password_hash"]
    token = db.one("SELECT token_hash FROM sessions")["token_hash"]
    assert stored.encode() not in r.content and token.encode() not in r.content and PASSWORD.encode() not in r.content
    file = tmp_path / "y.db"
    file.write_bytes(r.content)
    c = sqlite3.connect(file)
    assert [c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in system.PRIVATE] == [0, 0, 0, 0]
    assert c.execute("SELECT code FROM scripts").fetchone()[0] == "print(1)"
    c.close()
    assert "backup" in events(client, group="guvenlik")


def test_restore_replaces_the_work_and_keeps_the_password(tmp_path, monkeypatch, capsys):
    old = Database(tmp_path / "eski.db")
    old.run("INSERT INTO scripts (id, name, code, updated_at) VALUES ('s1', 'Eski', 'x', 1)")
    old.run("INSERT INTO audit (ts, event) VALUES (1, 'eski')")
    file = tmp_path / "yedek.db"
    file.write_bytes(system.backup(old))
    settings = make_settings(tmp_path)
    with TestClient(create_app(settings), headers=HEADERS) as c:
        c.app.state.db.run("INSERT INTO scripts (id, name, code, updated_at) VALUES ('s2', 'Yeni', 'y', 2)")
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    monkeypatch.setattr(sys, "argv", ["igdir", "restore", str(file)])
    cli.main()
    assert "0 görev, 1 betik" in capsys.readouterr().out
    kept = list(settings.data_dir.glob("*.onceki.db"))
    assert len(kept) == 1 and Database(kept[0]).one("SELECT name FROM scripts")["name"] == "Yeni"
    with TestClient(create_app(settings), headers=HEADERS) as c:
        assert c.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
        assert [r["name"] for r in c.app.state.db.all("SELECT name FROM scripts")] == ["Eski"]
        assert "eski" not in events(c) and "restore_cli" in events(c)


def test_restore_refuses_other_files_and_changes_nothing(tmp_path):
    db = Database(tmp_path / "x.db")
    db.run("INSERT INTO scripts (id, name, code, updated_at) VALUES ('s2', 'Yeni', 'y', 2)")
    junk = tmp_path / "a.db"
    junk.write_bytes(b"bu bir veritabani degil" * 100)
    other = tmp_path / "b.db"
    c = sqlite3.connect(other)
    c.execute("CREATE TABLE baska (a)")
    c.commit()
    c.close()
    broken = tmp_path / "c.db"  # zorunlu sütunu boş kayıt: yarıda kalan aktarım geri alınmalı
    c = sqlite3.connect(broken)
    c.executescript("CREATE TABLE missions (id); CREATE TABLE settings (key, value); CREATE TABLE scripts (id, name, code, updated_at); INSERT INTO scripts VALUES ('s9', NULL, 'z', 3);")
    c.close()
    for file in (junk, other, broken, tmp_path / "yok.db"):
        with pytest.raises(ValueError):
            system.restore(db, file)
    assert [r["name"] for r in db.all("SELECT name FROM scripts")] == ["Yeni"]


# ---------------------------------------------------------------------- denetim kaydı


def test_audit_is_filtered_and_paged(client):
    for _ in range(3):
        client.post("/api/rover/estop")
        client.post("/api/rover/estop/release")
    assert events(client, group="rover") == ["estop_release", "estop"] * 3
    assert events(client, group="guvenlik") == ["login_ok"]
    first = client.get("/api/auth/audit", params={"limit": 4}).json()
    rest = client.get("/api/auth/audit", params={"limit": 4, "before": first[-1]["id"]}).json()
    assert len(first) == 4 and [e["event"] for e in first + rest] == events(client)
    assert all(e["ip"] == "testclient" for e in first)
    assert client.get("/api/auth/audit", params={"group": "yok"}).status_code == 422
    client.post("/api/ops/mode", json={"mode": "demo"})
    assert "mode" not in events(client), "aynı kip seçilince kayıt oluşmaz"
