"""Canlı kip: gerçek WebSocket üzerinden konuşan sahte bir rosbridge sunucusuyla denenir."""

from __future__ import annotations

import base64
import json
import math
import queue
import threading
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from websockets.sync.server import serve

from igdir.server import runtime

from .conftest import HEADERS, PASSWORD
from .test_api import wait_for


class FakeBridge:
    """rosbridge v2 protokolünün kullanılan kısmı: abonelikleri ve yayınları kaydeder, istenen mesajı gönderir."""

    def __init__(self):
        self.ops: queue.Queue[dict] = queue.Queue()
        self.log: list[dict] = []
        self.sock = None
        self.replies = {}  # konu -> komut gelince çalışan yanıt
        self.server = serve(self._client, "127.0.0.1", 0, max_size=None)
        self.url = f"ws://127.0.0.1:{self.server.socket.getsockname()[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _client(self, ws):
        self.sock = ws
        for raw in ws:
            m = json.loads(raw)
            self.log.append(m)
            if m["op"] == "publish" and (reply := self.replies.get(m["topic"])):
                reply(m["msg"])

    def close(self):
        self.server.shutdown()

    def send(self, topic, msg):
        self.sock.send(json.dumps({"op": "publish", "topic": topic, "msg": msg}))

    def text(self, topic, data):
        self.send(topic, {"data": json.dumps(data, ensure_ascii=False)})

    def sent(self, topic, op="publish"):
        return [m for m in list(self.log) if m["op"] == op and m.get("topic") == topic]

    def expect(self, topic, op="publish", count=1, limit=4.0):
        end = time.time() + limit
        while len(self.sent(topic, op)) < count:
            assert time.time() < end, f"{topic} için {op} gelmedi"
            time.sleep(0.02)
        return self.sent(topic, op)[-1]


def quat(yaw=0.0):
    return {"x": 0.0, "y": 0.0, "z": math.sin(yaw / 2), "w": math.cos(yaw / 2)}


def at(x, y, yaw=0.0, t=0.0):
    return {"header": {"frame_id": "map", "stamp": {"sec": int(t), "nanosec": round(t % 1 * 1e9)}}, "pose": {"position": {"x": x, "y": y, "z": 0.0}, "orientation": quat(yaw)}}


def odom(x, y, v=0.0, yaw=0.0, t=0.0):
    a = at(x, y, yaw, t)
    return {"header": a["header"], "pose": {"pose": a["pose"]}, "twist": {"twist": {"linear": {"x": v, "y": 0, "z": 0}, "angular": {"x": 0, "y": 0, "z": 0}}}}


@pytest.fixture
def bridge():
    b = FakeBridge()
    yield b
    b.close()


@pytest.fixture
def live(app_factory, bridge):
    with TestClient(app_factory(allow_hardware_commands=True, rosbridge_url=bridge.url), headers=HEADERS) as c:
        assert c.post("/api/auth/login", json={"password": PASSWORD}).status_code == 200
        c.post("/api/ops/mode", json={"mode": "live"})
        bridge.expect("/operator/link", "advertise")
        yield c


def arm(c):
    assert c.post("/api/ops/arm-hardware", json={"armed": True, "confirm": "ONAY"}).json()["armed"] is True


def until(read, limit=4.0):
    end = time.time() + limit
    while not (got := read()):
        assert time.time() < end, "beklenen durum oluşmadı"
        time.sleep(0.02)
    return got


def test_rover_messages_reach_the_screen_and_gaps_stay_empty(live, bridge):
    with live.websocket_connect("/ws/telemetry") as ws:
        s = wait_for(ws, "state", cond=lambda m: m["data"] is not None)
        assert s["link"]["connected"] is True
        d = s["data"]
        assert d["pose"] is None and d["battery"] is None and d["wheels"] is None and d["estop"] is None and d["mission"] is None
        assert {a["code"] for a in d["alerts"]} == {"DATA"}

        bridge.send("/robot/source", {"data": "gazebo"})
        bridge.send("/odometry/filtered", odom(1, 1, 0.21))
        bridge.send("/robot/pose", at(3, -2, 0.5))
        bridge.send("/imu/data", {"orientation": {"x": 0.0, "y": math.sin(0.1 / 2), "z": 0.0, "w": math.cos(0.1 / 2)}})
        bridge.send("/battery_state", {"voltage": 11.4, "current": -2.0, "percentage": 0.5, "temperature": None})
        bridge.send("/battery/used_wh", {"data": 1.25})
        bridge.send("/estop", {"data": False})
        bridge.send("/ultrasonic/on_sol", {"range": 0.8})
        bridge.send("/joint_states", {"name": ["teker_sol_on", "kol_j2", "mast_pan", "mast_tilt"], "position": [2.0, math.radians(140), 0.5, None], "velocity": [1.5, 0, 0, 0]})
        # `byte` alanı köprüden base64 olarak gelir
        bridge.send("/diagnostics", {"status": [{"name": "sol kart", "level": base64.b64encode(b"\x02").decode(), "message": "Kart yanıt vermiyor", "values": [{"key": "yas", "value": "3 s"}]}]})
        bridge.send("/diagnostics", {"status": [{"name": "scan_filter: Heartbeat", "level": 0, "message": "Alive", "values": []}]})
        d = wait_for(ws, "state", cond=lambda m: m["data"] and len(m["data"]["diagnostics"] or []) == 2)["data"]
        assert d["source"] == "gazebo" and d["estop"] is False
        assert (d["pose"]["x"], d["pose"]["y"], d["pose"]["frame"]) == (3, -2, "map") and d["pose"]["yaw"] == pytest.approx(0.5, abs=1e-3)
        assert d["pose"]["pitch"] == pytest.approx(-0.1, abs=1e-3)  # platformda burun yukarı artı, ROS'ta eksi
        assert d["velocity"]["v"] == 0.21
        assert d["battery"] == {"soc": 0.5, "voltage": 11.4, "current": 2.0, "power": 22.8, "temp": None, "used_wh": 1.25, "remaining_wh": 55.5}
        assert d["wheels"]["rate"][0] == 1.5 and d["wheels"]["rate"][1] is None and d["wheels"]["current"] == [None] * 6
        assert d["arm"]["q"][1] == 140 and d["arm"]["q"][0] is None
        assert d["mast"] == {"pan": 28.6, "tilt": None, "auto": None}
        assert d["ranges"]["on_sol"] == 0.8 and d["ranges"]["on_sag"] is None
        assert d["diagnostics"][0]["level"] == 2 and any(a["code"] == "DIAG" and a["level"] == "critical" for a in d["alerts"])


def test_map_position_is_carried_forward_with_odometry(live, bridge):
    """Harita ekseni odometriye göre 90° dönük ve (10, 5) kaymış. Harita konumu iki odometri ölçümünün ortasında geldi."""
    pos = lambda: (live.app.state.runtime.ros.pose() or {})  # noqa: E731
    bridge.send("/odometry/filtered", odom(1.0, 0, yaw=0.1, t=7.0))
    bridge.send("/odometry/filtered", odom(2.0, 0, yaw=0.3, t=7.1))
    bridge.send("/robot/pose", at(10, 5 + 1.5, math.pi / 2 + 0.2, t=7.05))
    bridge.text("/stones", {"t": 7.05, "frame": "odom", "stones": [{"x": 3.0, "y": 1.0, "size": 0.03, "color": "#aa3322"}]})
    until(lambda: pos().get("frame") == "map")
    seen = until(lambda: (live.app.state.runtime.ros.snapshot() or {}).get("stones"))
    assert seen["frame"] == "map" and (seen["stones"][0]["x"], seen["stones"][0]["y"]) == pytest.approx((9, 8), abs=2e-3)
    p = pos()
    assert (p["x"], p["y"], p["yaw"]) == pytest.approx((10, 7, math.pi / 2 + 0.3), abs=2e-3)
    bridge.send("/odometry/filtered", odom(2.0, 1.0, yaw=0.3, t=7.2))
    until(lambda: pos()["x"] != p["x"])
    assert (pos()["x"], pos()["y"]) == pytest.approx((9, 7), abs=2e-3)


def test_silent_topics_go_blank(live, bridge, monkeypatch):
    monkeypatch.setattr("igdir.server.bridge.rosbridge.STALE_S", 0.4)
    bridge.send("/odometry/filtered", odom(1, 1))
    bridge.send("/estop", {"data": True})
    with live.websocket_connect("/ws/telemetry") as ws:
        s = wait_for(ws, "state", cond=lambda m: m["data"] and m["data"]["pose"])
        assert s["data"]["estop"] is True
        s = wait_for(ws, "state", cond=lambda m: m["data"] and not m["data"]["pose"])
        assert s["data"]["estop"] is None and s["data"]["velocity"] is None  # rover susunca durma bilgisi de bilinmez


def test_map_plan_and_events_are_forwarded(live, bridge):
    import zlib

    with live.websocket_connect("/ws/telemetry") as ws:
        wait_for(ws, "hello")
        bridge.send("/map", {"info": {"resolution": 0.05, "width": 3, "height": 2, "origin": {"position": {"x": -1.0, "y": -2.0, "z": 0}}}, "data": [-1, 0, 100, 0, 0, 50]})
        g = wait_for(ws, "grid", cond=lambda m: m["grid"])["grid"]
        assert (g["w"], g["h"], g["res"], g["x"], g["y"]) == (3, 2, 0.05, -1, -2)
        assert np.frombuffer(zlib.decompress(base64.b64decode(g["data"])), np.int8).tolist() == [-1, 0, 100, 0, 0, 50]
        bridge.send("/plan", {"poses": [at(i / 10, 0) for i in range(900)]})
        r = wait_for(ws, "route", cond=lambda m: m["points"])
        assert r["points"][0] == [0, 0] and r["points"][-1] == r["goal"] == [89.9, 0] and len(r["points"]) < 260
        # varınca rota silinir, giderken kalan yol bildirilir
        nav = lambda *states: bridge.send("/navigate_to_pose/_action/status", {"status_list": [{"status": s} for s in states]})  # noqa: E731
        nav(4, 2)
        bridge.send("/robot/pose", at(80, 1))
        n = wait_for(ws, "state", cond=lambda m: m["data"] and m["data"]["nav"])["data"]["nav"]
        assert n == {"goal": [89.9, 0], "remaining": pytest.approx(10.9, abs=0.3)}
        nav(4, 4)
        assert wait_for(ws, "route", cond=lambda m: m["points"] is None)["goal"] is None
        bridge.text("/events", {"level": "warning", "text": "Tekerlek sıkıştı.", "source": "KART"})
        e = wait_for(ws, "events", cond=lambda m: any(e["source"] == "KART" for e in m["events"]))
        assert e["events"][-1]["level"] == "warning"
        # bozuk mesaj bağlantıyı düşürmez
        bridge.send("/map", {"info": {}})
        bridge.send("/odometry/filtered", {"pose": None})
        bridge.send("/robot/source", {"data": "sanal"})
        assert wait_for(ws, "state", cond=lambda m: m["link"]["connected"])


def test_scan_is_measured_from_the_middle_of_the_rover(live, bridge):
    """LiDAR gövdenin 12 cm gerisinde. Montajda 90° dönük takılmışsa rover'ın modeli bunu bildirir."""
    rays = [None] * 360
    rays[180] = 1.12  # açı 0: LiDAR'ın önü
    msg = {"angle_min": -math.pi, "angle_increment": math.tau / 360, "range_max": 12.0, "ranges": rays}
    bridge.send("/scan", msg)
    ros = live.app.state.runtime.ros
    scan = until(ros.scan)
    assert {i: r for i, r in enumerate(scan) if r > 0} == {120: 100}  # 240 ışında 120: rover'ın önü
    until(lambda: (ros.snapshot() or {}).get("obstacle"))
    assert ros.snapshot()["obstacle"] == {"distance": 1.0, "bearing": 0, "level": "slow"}
    bridge.send("/tf_static", {"transforms": [{"child_frame_id": "lidar_link", "transform": {"translation": {"x": 0.0, "y": 0.0, "z": 0.2}, "rotation": quat(math.pi / 2)}}]})
    scan = until(lambda: (s := ros.scan())[120] < 0 and s)
    assert {i: r for i, r in enumerate(scan) if r > 0} == {180: 112}  # artık solda
    assert ros.snapshot()["obstacle"] == {"distance": None, "bearing": None, "level": "clear"}


def test_commands_report_a_lost_link(live, bridge):
    arm(live)
    assert live.post("/api/rover/mast", json={"auto": True}).json()["detail"]["code"] == "live_mode"
    assert live.post("/api/rover/mast", json={"pan": 90, "tilt": 0}).status_code == 200
    assert bridge.expect("/mast/command")["msg"]["position"] == pytest.approx([math.pi / 2, 0])
    bridge.server.shutdown()
    bridge.sock.close()
    until(lambda: not live.get("/api/ops/link").json()["connected"])
    r = live.post("/api/rover/stop")
    assert r.status_code == 503 and r.json()["detail"]["code"] == "no_link"
    assert live.post("/api/rover/estop").status_code == 503


def test_goal_needs_permission_and_map_position(live, bridge, monkeypatch):
    goal = lambda: live.post("/api/rover/goal", json={"x": 2, "y": 3})  # noqa: E731
    assert goal().json()["detail"]["code"] == "not_armed"
    arm(live)
    assert goal().json()["detail"]["code"] == "goal_rejected"
    bridge.send("/odometry/filtered", odom(0, 0))
    bridge.send("/robot/pose", at(2, 1))
    until(lambda: (live.app.state.runtime.ros.pose() or {}).get("frame") == "map")
    monkeypatch.setattr(runtime, "ANSWER_S", 0.2)  # navigasyon çalışmıyor: komut gider, yanıt gelmez
    assert goal().json()["detail"]["code"] == "nav_silent"
    assert live.app.state.runtime.live_route()["goal"] is None
    monkeypatch.setattr(runtime, "ANSWER_S", 3)
    bridge.replies["/goal_pose"] = lambda _: bridge.send("/navigate_to_pose/_action/status", {"status_list": [{"status": 1}]})
    assert goal().status_code == 200
    m = bridge.expect("/goal_pose")["msg"]
    assert m["header"]["frame_id"] == "map" and m["pose"]["position"]["y"] == 3
    assert (m["pose"]["orientation"]["z"], m["pose"]["orientation"]["w"]) == pytest.approx((quat(math.pi / 2)["z"], quat(math.pi / 2)["w"]))
    for status in (2, 4):  # sürüyor, vardı
        bridge.send("/navigate_to_pose/_action/status", {"status_list": [{"status": status}]})
    until(lambda: any(e["text"] == "Hedefe varıldı." for e in live.app.state.runtime.live_events))
    assert live.app.state.runtime.live_route()["goal"] is None
    bridge.text("/mission/status", {"status": "active", "phase": "navigate"})
    until(lambda: goal().status_code == 409)
    assert goal().json()["detail"]["code"] == "mission_active"


def test_operator_signal_follows_the_permission(live, bridge):
    time.sleep(0.3)
    assert not bridge.sent("/operator/link")
    arm(live)
    bridge.expect("/operator/link", count=2)
    live.post("/api/rover/estop")
    assert bridge.expect("/estop_request")["msg"]["data"] is True
    assert bridge.expect("/cmd_vel")["msg"]["linear"]["x"] == 0
    assert live.get("/api/ops/link").json()["armed"] is False
    n = len(bridge.sent("/operator/link"))
    time.sleep(1.3)
    assert len(bridge.sent("/operator/link")) == n


def test_logout_drops_the_permission_and_stops(live, bridge):
    arm(live)
    live.post("/api/auth/logout")
    assert bridge.expect("/cmd_vel")["msg"] == {"linear": {"x": 0.0, "y": 0.0, "z": 0.0}, "angular": {"x": 0.0, "y": 0.0, "z": 0.0}}
    live.post("/api/auth/login", json={"password": PASSWORD})
    assert live.get("/api/ops/link").json()["armed"] is False


def test_closing_every_screen_drops_the_permission(live, bridge, monkeypatch):
    monkeypatch.setattr(runtime, "ALONE_S", 0.3)
    with live.websocket_connect("/ws/telemetry") as ws:
        wait_for(ws, "hello")
        arm(live)
        time.sleep(0.6)
        assert live.get("/api/ops/link").json()["armed"] is True
    until(lambda: live.get("/api/ops/link").json()["armed"] is False)
    assert bridge.expect("/cmd_vel")["msg"]["linear"]["x"] == 0


def test_driving_stops_when_keys_are_released(live, bridge):
    arm(live)
    with live.websocket_connect("/ws/telemetry") as ws:
        ws.send_text(json.dumps({"type": "drive", "v": 0.2, "w": 0.1}))
        until(lambda: any(m["msg"]["linear"]["x"] == 0.2 for m in bridge.sent("/cmd_vel")))
        t = time.time()
        until(lambda: bridge.sent("/cmd_vel")[-1]["msg"]["linear"]["x"] == 0)
        assert 0.3 < time.time() - t < 0.9


def test_mission_on_the_rover(live, bridge, monkeypatch):
    rows = [{"id": "A", "kind": "hematit", "x": 2.4, "y": 2.4, "expected": 0.55}, {"id": "B", "kind": "kil", "x": 6, "y": 1.8, "expected": 0.7}]
    assert live.put("/api/live/targets", json={"targets": rows + rows[:1]}).status_code == 422
    assert live.put("/api/live/targets", json={"targets": rows}).status_code == 200
    start = lambda **kw: live.post("/api/live/mission", json={"name": "Bahçe denemesi"} | kw)  # noqa: E731
    assert start().json()["detail"]["code"] == "not_armed"
    arm(live)
    monkeypatch.setattr(runtime, "ANSWER_S", 0.2)
    assert "mission.launch.py" in start().json()["detail"]["message"]  # görev düğümü çalışmıyor
    monkeypatch.setattr(runtime, "ANSWER_S", 3)
    bridge.replies["/mission/command"] = lambda _: bridge.text("/events", {"level": "warning", "text": "Görev komutu kabul edilmedi: Harita gelmedi.", "source": "GÖREV"})
    assert start().json()["detail"] == {"code": "mission_refused", "message": "Görev komutu kabul edilmedi: Harita gelmedi."}
    bridge.log.clear()
    status = {"id": "canli-7", "name": "Bahçe denemesi", "strategy": "merak5", "status": "active", "phase": "navigate", "target": "A", "home": [0, 0]}
    bridge.replies["/mission/command"] = lambda _: bridge.text("/mission/status", status)
    assert start(drill=True).status_code == 200
    bridge.replies.clear()
    cmd = json.loads(bridge.expect("/mission/command")["msg"]["data"])
    assert cmd["cmd"] == "start" and cmd["drill"] is True and [t["id"] for t in cmd["targets"]] == ["A", "B"]
    assert cmd["config"]["name"] == "Bahçe denemesi" and cmd["config"]["strategy"] == "merak5"
    assert start().json()["detail"]["code"] == "mission"  # ikinci görev başlamaz
    # Tam kayıt görev bitince gelir, o zamana kadar gelen kararlar gösterilir
    bridge.text("/merak5/decision", {"mission": "eski", "seq": 4})
    for seq in (1, 2, 2):
        bridge.text("/merak5/decision", {"mission": "canli-7", "seq": seq, "selected": "A"})
    record = until(lambda: (r := live.get("/api/missions/canli-7").json())["detail"]["decisions"][1:] and r)
    assert record["mode"] == "live" and [d["seq"] for d in record["detail"]["decisions"]] == [1, 2] and record["detail"]["home"] == [0, 0]
    assert live.get("/api/missions/eski").status_code == 404
    live.post("/api/ops/arm-hardware", json={"armed": False})
    assert live.post("/api/live/mission/pause").status_code == 200  # durdurmak için izin gerekmez
    assert json.loads(bridge.expect("/mission/command", count=2)["msg"]["data"]) == {"cmd": "pause"}
    assert live.post("/api/live/mission/resume").json()["detail"]["code"] == "not_armed"
    assert live.post("/api/missions", json={}).status_code == 409  # demo görevi canlı kipte başlamaz


def test_mission_record_is_stored_once(live, bridge):
    summary = {"name": "Bahçe denemesi", "strategy": "merak5", "status": "completed", "samples": [{"id": "A", "confirmed": True}]}
    record = {"id": "canli-1", "ended_at": 1_700_000_000.0, "source": "gazebo", "summary": summary, "detail": {"track": [[0, 0]], "decisions": [], "log": []}}
    bridge.text("/mission/record", record)
    row = until(lambda: next((m for m in live.get("/api/missions").json() if m["id"] == "canli-1"), None))
    assert row["mode"] == "live" and row["world"] == {"source": "gazebo"} and row["summary"]["samples"][0]["confirmed"] is True
    bridge.text("/mission/record", record | {"summary": summary | {"name": "değişti"}})
    bridge.text("/mission/record", record | {"id": "canli-2"})
    until(lambda: any(m["id"] == "canli-2" for m in live.get("/api/missions").json()))
    assert live.get("/api/missions/canli-1").json()["name"] == "Bahçe denemesi"


def test_camera_topics_are_subscribed_only_while_watched(live, bridge):
    topic = "/camera/image_raw/compressed"
    assert [s["id"] for s in live.get("/api/cameras").json() if s["kind"] == "ros2"] == ["ros-on", "ros-direk", "ros-kol"]
    assert not bridge.sent(topic, "subscribe")
    portal, hub = live.portal, live.app.state.runtime.cameras

    async def watch():
        got, stream = [], hub.stream("ros-on")
        async for part in stream:
            got.append(part)
            if len(got) == 2:
                await stream.aclose()
                return got

    def feed():
        bridge.expect(topic, "subscribe")
        for i in range(2):
            bridge.send(topic, {"format": "jpeg", "data": base64.b64encode(b"kare%d" % i).decode()})
            time.sleep(0.15)

    t = threading.Thread(target=feed)
    t.start()
    parts = portal.call(watch)
    t.join()
    assert b"kare0" in parts[0] and b"kare1" in parts[1]
    bridge.expect(topic, "unsubscribe")
    assert live.get("/api/cameras/ros-yok/stream").status_code == 404


def test_connection_loss_is_reported_and_clears_the_screen(live, bridge):
    with live.websocket_connect("/ws/telemetry") as ws:
        bridge.send("/map", {"info": {"resolution": 0.05, "width": 1, "height": 1, "origin": {"position": {"x": 0, "y": 0, "z": 0}}}, "data": [0]})
        wait_for(ws, "grid", cond=lambda m: m["grid"])
        bridge.sock.close()
        seen = {}
        while not (m := json.loads(ws.receive_text()))["type"] == "state" or m["link"]["connected"]:
            seen[m["type"]] = m
        assert m["data"] is None and seen["grid"]["grid"] is None
        assert any("koptu" in e["text"] for e in seen["events"]["events"])
        assert wait_for(ws, "state", cond=lambda m: m["link"]["connected"], limit=200)  # kendiliğinden yeniden bağlanır
