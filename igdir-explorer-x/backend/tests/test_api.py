import json
import time

import pytest


def wait_for(ws, kind, limit=400, cond=lambda m: True):
    for _ in range(limit):
        m = json.loads(ws.receive_text())
        if m["type"] == kind and cond(m):
            return m
    raise AssertionError(f"{kind} mesajı gelmedi")


def test_telemetry_is_labelled_demo_and_moves_with_drive(client):
    with client.websocket_connect("/ws/telemetry") as ws:
        first = wait_for(ws, "state")
        assert first["mode"] == "demo" and first["link"] is None
        x0 = first["data"]["pose"]["x"]
        for _ in range(25):
            ws.send_text(json.dumps({"type": "drive", "v": 0.4, "w": 0}))
            s = wait_for(ws, "state")
        assert s["data"]["mode"] == "manual"
        assert s["data"]["pose"]["x"] != x0


def test_deadman_stops_rover_when_commands_stop(client):
    with client.websocket_connect("/ws/telemetry") as ws:
        for _ in range(10):
            ws.send_text(json.dumps({"type": "drive", "v": 0.4, "w": 0}))
            wait_for(ws, "state")
        s = wait_for(ws, "state", cond=lambda m: m["data"]["mode"] == "idle" and m["data"]["velocity"]["v"] == 0)
        assert s


def test_live_mode_never_shows_simulated_values(client):
    assert client.post("/api/ops/mode", json={"mode": "live"}).json()["mode"] == "live"
    with client.websocket_connect("/ws/telemetry") as ws:
        s = wait_for(ws, "state")
        assert s["mode"] == "live"
        assert s["link"]["connected"] is False
        assert s["data"] is None
    assert client.post("/api/missions", json={}).status_code == 409
    r = client.post("/api/rover/goal", json={"x": 1, "y": 1})
    assert r.json()["detail"]["code"] == "hardware_locked"
    assert client.post("/api/rover/estop").status_code == 503


def test_hardware_needs_server_flag_and_typed_confirmation(app_factory):
    from fastapi.testclient import TestClient

    from .conftest import HEADERS, PASSWORD

    with TestClient(app_factory(allow_hardware_commands=True), headers=HEADERS) as c:
        c.post("/api/auth/login", json={"password": PASSWORD})
        assert c.post("/api/ops/arm-hardware", json={"armed": True, "confirm": "ONAY"}).status_code == 409
        c.post("/api/ops/mode", json={"mode": "live"})
        assert c.post("/api/ops/arm-hardware", json={"armed": True, "confirm": "evet"}).status_code == 400
        assert c.post("/api/ops/arm-hardware", json={"armed": True, "confirm": "ONAY"}).json()["armed"] is True
        assert c.post("/api/ops/mode", json={"mode": "demo"}).json()["armed"] is False


def test_mission_runs_and_is_saved(client):
    client.post("/api/rover/env", json={"timescale": 8})
    m = client.post("/api/missions", json={"name": "Deneme", "energy_budget_wh": 3}).json()
    assert m["status"] == "active"
    assert client.post("/api/missions", json={}).status_code == 409
    time.sleep(1.5)
    assert client.get(f"/api/missions/{m['id']}").json()["detail"]["decisions"]
    client.post("/api/missions/current/abort")
    time.sleep(0.3)
    rows = client.get("/api/missions").json()
    assert rows[0]["id"] == m["id"] and rows[0]["status"] == "aborted"
    assert client.delete(f"/api/missions/{m['id']}").status_code == 200


def test_goal_rejects_unreachable_and_outside(client):
    assert client.post("/api/rover/goal", json={"x": 500, "y": 0}).status_code == 409
    assert client.post("/api/rover/goal", json={"x": -20, "y": -20}).status_code == 200


def test_world_generation_changes_revision(client):
    a = client.get("/api/world").json()
    client.post("/api/world", json={"seed": 77, "samples": 4})
    b = client.get("/api/world").json()
    assert b["rev"] == a["rev"] + 1 and len(b["samples"]) == 4


def test_what_if_evaluation_respects_weights(client):
    d = client.post("/api/merak5/evaluate", json={"weights": {"science": 1}}).json()
    assert d["weights"]["science"] == 1
    assert client.post("/api/merak5/evaluate", json={"weights": {"science": 0}}).status_code == 422


def test_arm_inverse_kinematics_endpoint(client):
    ok = client.post("/api/rover/arm", json={"tip": [0.6, 0.11, 0.1]})
    assert ok.status_code == 200
    assert ok.json()["tip"] == pytest.approx([0.6, 0.11, 0.1], abs=0.002)
    assert client.post("/api/rover/arm", json={"tip": [3, 0, 0]}).json()["detail"]["code"] == "unreachable"
