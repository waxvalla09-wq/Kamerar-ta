"""Sahte rover: rosbridge protokolünü konuşur, komutlara uyar, ROS 2 gerektirmez.

Canlı operasyon ekranı bununla ROS kurulmadan da denenebilir; testler ve Yazılım Merkezi de bunu kullanır:

    cd backend && uv run python -m igdir.robot.fake

Ardından Canlı operasyon sayfasında canlı kipe geçin. Kendini her zaman simülasyon ("sanal") olarak bildirir. `--kaynak`
yalnız testlerde, ekranın gerçek donanım görünümünü sınamak içindir.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import math
import time
from collections import defaultdict, deque
from dataclasses import fields
from typing import Any

import cv2
import numpy as np

from ..core.gridworld import GridWorld
from ..core.mission import MissionConfig
from ..core.planner import STYLE_BY_ID, CostMap
from ..core.spec import SPEC, WHEEL_NAMES
from .mission import FieldMission

HZ = 20
ARM = [f"kol_{j['id']}" for j in SPEC["arm"]["joints"]]
HOME = [math.radians(j["home"]) for j in SPEC["arm"]["joints"]]
STONES = {(2.6, 2.2): "#a03c28", (3.0, -2.9): "#cdb34a", (6.4, 2.0): "#6b86a8"}
STAMP0 = {"sec": 0, "nanosec": 0}


def field(wall: bool = True) -> np.ndarray:
    """10 x 10 m alan, 5 cm çözünürlük: çevre duvarı ve ortada 3 m'lik engel."""
    g = np.zeros((200, 200), dtype=np.int8)
    g[:3] = g[-3:] = 100
    g[:, :3] = g[:, -3:] = 100
    if wall:
        g[60:120, 100:104] = 100
    return g


class Fake:
    """Nav2'nin ve kolun yerine geçen, planlanan yolu sabit hızla izleyen rover."""

    def __init__(self) -> None:
        self.world = GridWorld(field(), 0.05, (-2.0, -5.0))
        self.x, self.y, self.yaw = 0.0, 0.0, 0.0
        self.used, self.left = 3.0, 80.0
        self.path: list = []
        self.state = "done"
        self.cmd = (0.0, 0.0)
        self.arm = ("done", "")
        self.arm_left = 0.0
        self.stones: dict[tuple[float, float], tuple[float, float]] = {}
        self.events: list[tuple[str, str]] = []
        self.blind = False
        self.fail_nav = 0
        self.dither = False  # Nav2 varışta yönünü bir türlü tutturamıyor
        self.fail_arm = 0
        self.tubes: list[int] = []
        self.slip = 0  # tutucunun boş kapanacağı deneme sayısı
        self.dark = False  # kamera görüntüsü yok
        self.burn = 0.0012  # Wh/s

    def pose(self):
        return None if self.blind else (self.x, self.y, self.yaw)

    def energy(self):
        return self.used, self.left

    def knowledge(self):
        return self.world.knowledge()

    def navigate(self, x, y, yaw):
        self.cmd = (0.0, 0.0)
        if self.fail_nav:
            self.fail_nav -= 1
            self.state = "failed"
            return
        r = CostMap(self.knowledge()).tree(self.x, self.y, STYLE_BY_ID["dengeli"]).route(x, y)
        assert r is not None
        self.path, self.goal_yaw, self.state = [tuple(p) for p in r.points], yaw, "active"

    def nav_state(self):
        return self.state

    def drive(self, v, w):
        self.cmd = (v, w)

    def sighting(self, x, y):
        return next((s for s in self.stones.values() if math.dist(s, (x, y)) < 0.35 and math.dist(s, (self.x, self.y)) < 1.6), None)

    def looked(self, since):
        return not self.dark

    def collect(self, x, y, tube, drill):
        self.drilled, self.at = drill, (x, y)
        bx = (x - self.x) * math.cos(self.yaw) + (y - self.y) * math.sin(self.yaw)
        by = -(x - self.x) * math.sin(self.yaw) + (y - self.y) * math.cos(self.yaw)
        self.reach = (bx, by)
        self.tubes.append(tube)
        self.arm, self.arm_left = ("active", ""), 20.0

    def collect_state(self):
        return self.arm

    def halt(self):
        self.path, self.cmd = [], (0.0, 0.0)
        self.state = "failed" if self.state == "active" else self.state

    def event(self, level, text, source):
        self.events.append((level, text))

    def step(self, dt: float = 0.2) -> None:
        self.used += self.burn * dt
        self.left -= self.burn * dt
        if self.state == "active":
            go = 0.3 * dt
            while go > 0 and self.path:
                d = math.dist((self.x, self.y), self.path[0])
                if d <= go:
                    self.x, self.y = self.path.pop(0)
                    go -= d
                else:
                    self.x += (self.path[0][0] - self.x) * go / d
                    self.y += (self.path[0][1] - self.y) * go / d
                    go = 0
            if not self.path:
                self.yaw = self.goal_yaw + 0.2  # Nav2 yönü tam tutturmaz
                self.state = "active" if self.dither else "done"
        v, w = self.cmd
        self.yaw += w * dt
        self.x += v * math.cos(self.yaw) * dt
        self.y += v * math.sin(self.yaw) * dt
        if self.arm[0] == "active":
            self.arm_left -= dt
            if self.arm_left <= 0:
                self.arm = ("failed", "Numune kolun erişimi dışında") if self.fail_arm else ("done", "")
                if not self.fail_arm and not self.slip:
                    self.stones = {k: v for k, v in self.stones.items() if math.dist(v, self.at) > 0.05}
                self.fail_arm, self.slip = max(self.fail_arm - 1, 0), max(self.slip - 1, 0)


def quat(yaw: float) -> dict[str, float]:
    return {"x": 0.0, "y": 0.0, "z": math.sin(yaw / 2), "w": math.cos(yaw / 2)}


class Rover(Fake):
    """Testlerdeki gövde, yolu izlerken gittiği yöne döner."""

    def step(self, dt=0.05):
        x, y, going = self.x, self.y, self.state == "active"
        super().step(dt)
        if going and self.state == "active" and math.dist((x, y), (self.x, self.y)) > 1e-6:
            self.yaw = math.atan2(self.y - y, self.x - x)


class SahteRover:
    def __init__(self, source: str = "sanal", speed: float = 1.0) -> None:
        self.source, self.speed = source, speed
        self.body = Rover()
        self.body.stones = {k: k for k in STONES}
        self.body.event = lambda level, text, source: self.say("/events", {"level": level, "text": text, "source": source})
        self.field = FieldMission(self.body)
        self.clients: dict[Any, set[str]] = {}
        self.latched: dict[str, dict] = {}
        self.queue: deque[tuple[str, dict]] = deque()
        self.clock = 0.0
        self.travel = 0.0
        self.estop = False
        self.joints = dict(zip(ARM, HOME)) | {"kol_tutucu": 0.024, "mast_pan": 0.0, "mast_tilt": 0.0}
        self.want = dict(self.joints)
        self.manual_until = 0.0
        self.goal: tuple[float, float] | None = None
        self.nav_status = 0
        self.decided = 0
        self.recorded = ""
        self.got: dict[str, int] = defaultdict(int)
        self.walls = field() >= 65
        self.send("/map", self.map(), latch=True)
        self.send("/robot/source", {"data": source}, latch=True)
        self.send("/estop", {"data": False}, latch=True)
        self.send("/tf_static", {"transforms": [{"child_frame_id": "lidar_link", "transform": {"translation": {"x": -0.12, "y": 0.0, "z": 0.6}, "rotation": quat(0)}}]}, latch=True)

    # ------------------------------------------------------------------ köprü

    def send(self, topic: str, msg: dict, latch: bool = False) -> None:
        if latch:
            self.latched[topic] = msg
        self.queue.append((topic, msg))

    def say(self, topic: str, data: Any, latch: bool = False) -> None:
        self.send(topic, {"data": json.dumps(data, ensure_ascii=False)}, latch)

    async def client(self, ws) -> None:
        from websockets.exceptions import ConnectionClosed

        topics: set[str] = set()
        self.clients[ws] = topics
        try:
            async for raw in ws:
                m = json.loads(raw)
                topic = m.get("topic", "")
                if m["op"] == "subscribe":
                    topics.add(topic)
                    if topic in self.latched:
                        await ws.send(json.dumps({"op": "publish", "topic": topic, "msg": self.latched[topic]}))
                elif m["op"] == "unsubscribe":
                    topics.discard(topic)
                elif m["op"] == "publish":
                    self.got[topic] += 1
                    self.command(topic, m["msg"])
        except ConnectionClosed:
            pass
        finally:
            del self.clients[ws]

    def command(self, topic: str, m: dict) -> None:
        b = self.body
        if topic == "/cmd_vel":
            v, w = m["linear"]["x"], m["angular"]["z"]
            # Operatör dokununca otonom sürüş bırakılır, gerçek rover'daki öncelikle aynı
            if self.field.active:
                self.field.pause("Operatör kumandayı aldı.")
            self.cancel()
            b.drive(*((0.0, 0.0) if self.estop else (v, w)))
            self.manual_until = time.monotonic() + 0.5
        elif topic == "/goal_pose" and not self.estop:
            p = m["pose"]["position"]
            q = m["pose"]["orientation"]
            b.navigate(p["x"], p["y"], 2 * math.atan2(q["z"], q["w"]))
            self.goal = (p["x"], p["y"])
            self.nav(2)
            pts = [(b.x, b.y), *b.path]
            self.send("/plan", {"poses": [{"pose": {"position": {"x": x, "y": y, "z": 0.0}}} for x, y in pts]})
        elif topic == "/estop_request":
            self.estop = m["data"]
            self.cancel()
            b.halt()
            if self.field.active:
                self.field.pause("Acil durdurma.")
            self.send("/estop", {"data": self.estop}, latch=True)
            self.say("/events", {"level": "critical" if self.estop else "info", "text": "Acil durdurma etkin." if self.estop else "Acil durdurma kaldırıldı.", "source": "GÜVENLİK"})
        elif topic in ("/arm/command", "/mast/command"):
            self.want |= {k: v for k, v in zip(m["name"], m["position"]) if k in self.want}
        elif topic == "/mission/command":
            self.mission(json.loads(m["data"]))

    def mission(self, c: dict) -> None:
        try:
            if c["cmd"] == "start":
                known = {f.name for f in fields(MissionConfig)}
                self.field.start(MissionConfig(**{k: v for k, v in c["config"].items() if k in known}), c["targets"], self.clock, c.get("drill", False))
                self.decided = 0
            elif c["cmd"] == "pause":
                self.field.pause("Operatör duraklattı.")
            elif c["cmd"] == "resume":
                self.field.resume(self.clock)
            else:
                self.field.abort("Operatör bitirdi.")
        except ValueError as e:
            self.say("/events", {"level": "warning", "text": f"Görev komutu kabul edilmedi: {e}", "source": "GÖREV"})

    def nav(self, status: int) -> None:
        self.nav_status = status
        self.send("/navigate_to_pose/_action/status", {"status_list": [{"status": status}]})

    def cancel(self) -> None:
        if self.goal:
            self.goal = None
            self.body.halt()
            self.nav(5)

    # ------------------------------------------------------------------ dünya

    def map(self) -> dict:
        g = field()
        out = np.where(g > 0, 100, 0).astype(int)
        # Duvarın arkası bilinmiyor
        out[:2], out[-2:], out[:, :2], out[:, -2:] = -1, -1, -1, -1
        return {"info": {"resolution": 0.05, "width": g.shape[1], "height": g.shape[0], "origin": {"position": {"x": -2.0, "y": -5.0, "z": 0.0}}}, "data": out.ravel().tolist()}

    def scan(self) -> list[float | None]:
        b = self.body
        a = b.yaw - math.pi + np.arange(360) * math.tau / 360
        r = np.arange(0.15, 12, 0.04)
        x0, y0 = b.x - 0.12 * math.cos(b.yaw), b.y - 0.12 * math.sin(b.yaw)
        i = ((x0 + np.outer(np.cos(a), r) + 2.0) / 0.05).astype(int)
        j = ((y0 + np.outer(np.sin(a), r) + 5.0) / 0.05).astype(int)
        h, w = self.walls.shape
        inside = (i >= 0) & (j >= 0) & (i < w) & (j < h)
        hit = np.zeros(i.shape, bool)
        hit[inside] = self.walls[j[inside], i[inside]]
        first = hit.argmax(1)
        return [round(float(r[k]), 3) if hit[n, k] else None for n, k in enumerate(first)]

    def picture(self, name: str) -> dict:
        b = self.body
        img = np.zeros((360, 640, 3), np.uint8)
        horizon = 150
        img[:horizon] = (70, 52, 38)
        img[horizon:] = (58, 74, 96)
        for k in range(1, 9):
            cv2.line(img, (0, horizon + int(210 / k)), (640, horizon + int(210 / k)), (78, 96, 120), 1)
        for x, y in b.stones.values():
            fx, fy = (x - b.x) * math.cos(b.yaw) + (y - b.y) * math.sin(b.yaw), -(x - b.x) * math.sin(b.yaw) + (y - b.y) * math.cos(b.yaw)
            if fx > 0.4 and abs(fy) < fx:
                cv2.circle(img, (int(320 - 320 * fy / fx), int(horizon + 90 / fx)), max(int(30 / fx), 2), (60, 90, 190), -1)
        cv2.putText(img, f"SAHTE ROVER {name}  {self.clock:.1f} s", (14, 344), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (220, 230, 235), 1, cv2.LINE_AA)
        return {"format": "jpeg", "data": base64.b64encode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1]).decode()}

    def step(self, dt: float) -> None:
        b = self.body
        if b.cmd != (0.0, 0.0) and not self.field.active and time.monotonic() > self.manual_until:
            b.drive(0.0, 0.0)
        x, y = b.x, b.y
        if not self.estop:
            b.step(dt)
        self.clock += dt
        self.travel += math.dist((x, y), (b.x, b.y))
        for k, v in self.want.items():
            d = v - self.joints[k]
            lim = (0.05 if k == "kol_tutucu" else 1.2) * dt
            self.joints[k] += math.copysign(min(abs(d), lim), d)
        if self.goal and b.state != "active":
            self.nav(4 if b.state == "done" else 6)
            self.goal = None
        self.field.step(self.clock)

    def publish(self, n: int, v: float, w: float) -> None:
        b, t = self.body, time.time()
        stamp = {"sec": int(t), "nanosec": int(t % 1 * 1e9)}
        pose = {"position": {"x": b.x, "y": b.y, "z": 0.0}, "orientation": quat(b.yaw)}
        self.send("/odometry/filtered", {"header": {"stamp": stamp}, "pose": {"pose": pose}, "twist": {"twist": {"linear": {"x": v}, "angular": {"z": w}}}})
        names = list(self.joints)
        turn = self.travel / SPEC["wheel"]["radius"]
        self.send("/joint_states", {"name": names + [f"teker_{k}" for k in WHEEL_NAMES], "position": list(self.joints.values()) + [turn] * 6, "velocity": [0.0] * len(names) + [v / 0.1] * 6})
        if n % 2 == 0:
            self.send("/robot/pose", {"header": {"stamp": stamp, "frame_id": "map"}, "pose": pose})
        if n % 4 == 0:
            self.send("/scan", {"angle_min": -math.pi, "angle_increment": math.tau / 360, "range_max": 12.0, "ranges": self.scan()})
            self.send("/imu/data", {"orientation": quat(b.yaw)})
            busy = abs(v) * 2 + abs(w)
            self.send("/motors/current", {"data": [round(0.25 + busy * k, 2) for k in (1, 1.1, 0.95, 1.05, 1, 1.15)]})
            for k, d in {"on_sol": 1.42, "on_sag": 1.61, "arka_sol": 2.3, "arka_sag": None}.items():
                self.send(f"/ultrasonic/{k}", {"range": d})
        if n % 10 == 0:
            capacity = SPEC["battery"]["nominal_v"] * SPEC["battery"]["capacity_ah"]
            soc = b.left / capacity
            self.send("/battery_state", {"voltage": 10.2 + 2.3 * soc, "current": -(1.1 + abs(v) * 6), "percentage": soc, "temperature": None})
            self.send("/battery/used_wh", {"data": b.used})
            self.say("/stones", {"t": t, "frame": "odom", "stones": [{"x": x, "y": y, "size": 0.03, "color": STONES[k]} for k, (x, y) in b.stones.items() if math.dist((x, y), (b.x, b.y)) < 3.0]})
            self.say("/detections", {"t": t, "detections": [{"id": "k1", "kind": "kaya", "label": "Kaya", "box": [0.3, 0.42, 0.1, 0.12], "conf": 0.81, "distance": 2.4, "bearing": 0.1}], "ms": 41.0, "method": "OpenCV DNN", "size": [640, 360], "hfov": 110})
            if status := self.field.status():
                self.say("/mission/status", status)
            m = self.field.mission
            if m and len(m.decisions) != self.decided and self.field.decision:
                self.decided = len(m.decisions)
                self.say("/merak5/decision", {"mission": m.id} | self.field.decision, latch=True)
            if m and m.status not in ("active", "paused") and m.id != self.recorded:
                self.recorded = m.id
                self.say("/mission/record", self.field.record() | {"ended_at": t, "source": self.source}, latch=True)
        if n % 20 == 0:
            self.send("/system/stats", {"data": [31.0, 44.0, 56.0]})
            row = lambda name, level, text, **kw: {"name": name, "level": base64.b64encode(bytes([level])).decode(), "message": text, "values": [{"key": k, "value": v} for k, v in kw.items()]}  # noqa: E731
            self.send("/diagnostics", {"status": [row("Sol kart", 0, "Çalışıyor", gerilim="11,6 V", yazılım="1.0"), row("Sağ kart", 0, "Çalışıyor", gerilim="11,6 V", yazılım="1.0"), row("GNSS", 1, "Uydu bekleniyor", uydu="3")]})
            # Gerçek rover'da konuyu birden çok düğüm yayımlar
            self.send("/diagnostics", {"status": [row("scan_filter: Heartbeat", 0, "Alive")]})

    async def loop(self) -> None:
        from websockets.exceptions import ConnectionClosed  # saha modeli websockets kurulu olmadan da kullanılabilsin

        n, nxt = 0, time.monotonic()
        images = {"/camera/image_raw/compressed": "ON", "/stereo/left/image_raw/compressed": "DIREK", "/arm_camera/image_raw/compressed": "KOL"}
        while True:
            x, y, yaw = self.body.x, self.body.y, self.body.yaw
            self.step(self.speed / HZ)
            v = math.dist((x, y), (self.body.x, self.body.y)) * HZ / self.speed
            if (self.body.x - x) * math.cos(yaw) + (self.body.y - y) * math.sin(yaw) < 0:
                v = -v
            self.publish(n, v, math.remainder(self.body.yaw - yaw, math.tau) * HZ / self.speed)
            if n % 3 == 0:
                for topic, name in images.items():
                    if any(topic in t for t in self.clients.values()):
                        self.send(topic, self.picture(name))
            out, self.queue = self.queue, deque()
            for topic, msg in out:
                text = None
                for ws, topics in list(self.clients.items()):
                    if topic in topics:
                        text = text or json.dumps({"op": "publish", "topic": topic, "msg": msg})
                        try:
                            await ws.send(text)
                        except ConnectionClosed:
                            pass
            n += 1
            nxt += 1 / HZ
            await asyncio.sleep(max(nxt - time.monotonic(), 0.001))


async def run(port: int, source: str, speed: float) -> None:
    from websockets.asyncio.server import serve

    rover = SahteRover(source, speed)
    async with serve(rover.client, "127.0.0.1", port, max_size=None):
        print(f"Sahte rover ws://127.0.0.1:{port} adresinde", flush=True)
        await rover.loop()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--port", type=int, default=9090)
    p.add_argument("--kaynak", choices=("sanal", "gazebo", "donanim"), default="sanal", help="yalnız testler için")
    p.add_argument("--hiz", type=float, default=1.0, help="zaman ölçeği")
    a = p.parse_args()
    asyncio.run(run(a.port, a.kaynak, a.hiz))
