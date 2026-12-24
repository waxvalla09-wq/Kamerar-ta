"""ROS 2 bağlantısı: rosbridge_suite WebSocket istemcisi (rosbridge v2 JSON protokolü).

Gelen konular, demo simülasyonuyla aynı alan adlarına çevrilir. Fark şudur: gelmeyen ya da bayatlayan
alanlar None olur. Canlı kipte hiçbir değer tahmin edilmez veya simülasyondan doldurulmaz.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import math
import time
from collections import deque
from typing import Any, Callable

import websockets

from ...core.spec import SPEC, WHEEL_NAMES

log = logging.getLogger("igdir.ros")
STALE_S = 2.0
WHEEL_JOINTS = [f"teker_{n}" for n in WHEEL_NAMES]
ARM_JOINTS = [f"kol_{j['id']}" for j in SPEC["arm"]["joints"]]

SUBSCRIPTIONS: dict[str, tuple[str, int]] = {
    "/odometry/filtered": ("nav_msgs/msg/Odometry", 50),
    "/scan": ("sensor_msgs/msg/LaserScan", 200),
    "/battery_state": ("sensor_msgs/msg/BatteryState", 500),
    "/joint_states": ("sensor_msgs/msg/JointState", 50),
    "/motors/temperature": ("std_msgs/msg/Float32MultiArray", 500),
    "/motors/current": ("std_msgs/msg/Float32MultiArray", 200),
    "/system/stats": ("std_msgs/msg/Float32MultiArray", 1000),
    "/fix": ("sensor_msgs/msg/NavSatFix", 1000),
    "/imu/data": ("sensor_msgs/msg/Imu", 200),
    "/camera/image_raw/compressed": ("sensor_msgs/msg/CompressedImage", 66),
    "/estop": ("std_msgs/msg/Bool", 0),
    "/mission/status": ("std_msgs/msg/String", 500),
    "/merak5/decision": ("std_msgs/msg/String", 0),
}
ADVERTISEMENTS = {
    "/cmd_vel": "geometry_msgs/msg/Twist",
    "/goal_pose": "geometry_msgs/msg/PoseStamped",
    "/estop_request": "std_msgs/msg/Bool",
    "/arm/command": "sensor_msgs/msg/JointState",
    "/mast/command": "sensor_msgs/msg/JointState",
}


def euler(q: dict[str, float]) -> tuple[float, float, float]:
    """Kuaterniyondan (roll, pitch, yaw). ROS sırası: x, y, z, w."""
    x, y, z, w = (float(q.get(k, 0.0)) for k in "xyzw")
    roll = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    pitch = math.asin(max(-1.0, min(1.0, 2 * (w * y - z * x))))
    yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return roll, pitch, yaw


def _finite(v: Any, digits: int = 3) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, digits) if math.isfinite(f) else None


class RosBridge:
    def __init__(self, url: str, on_event: Callable[[str, str, str], None] | None = None):
        self.url = url
        self.connected = False
        self.error: str | None = None
        self._ws: Any = None
        self._task: asyncio.Task | None = None
        self._msgs: dict[str, tuple[float, dict[str, Any]]] = {}
        self._times: dict[str, deque[float]] = {t: deque(maxlen=20) for t in SUBSCRIPTIONS}
        self._event = on_event or (lambda level, text, source: None)
        self.frame: bytes | None = None
        self.frame_ts = 0.0
        self.decision: dict[str, Any] | None = None
        self.decision_rev = 0

    # ------------------------------------------------------------------ bağlantı

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run(), name="rosbridge")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self.connected = False
        self._msgs.clear()
        self.frame = None

    async def _run(self) -> None:
        delay = 1.0
        while True:
            try:
                async with websockets.connect(self.url, max_size=16 * 1024 * 1024, open_timeout=5, ping_interval=10, proxy=None) as ws:
                    self._ws = ws
                    for topic, (kind, throttle) in SUBSCRIPTIONS.items():
                        await ws.send(json.dumps({"op": "subscribe", "id": f"igdir:{topic}", "topic": topic, "type": kind, "throttle_rate": throttle, "queue_length": 1}))
                    for topic, kind in ADVERTISEMENTS.items():
                        await ws.send(json.dumps({"op": "advertise", "id": f"igdir:{topic}", "topic": topic, "type": kind}))
                    self.connected, self.error, delay = True, None, 1.0
                    self._event("success", f"ROS 2 köprüsüne bağlanıldı: {self.url}", "ROS 2")
                    async for raw in ws:
                        self._receive(raw)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # ağ, protokol veya el sıkışma hatası: yeniden denenir
                self.error = f"{type(e).__name__}: {e}"[:200]
            if self.connected:
                self._event("critical", "ROS 2 köprüsü bağlantısı koptu.", "ROS 2")
            self.connected, self._ws = False, None
            await asyncio.sleep(delay)
            delay = min(delay * 1.7, 10.0)

    def _receive(self, raw: str | bytes) -> None:
        try:
            m = json.loads(raw)
        except ValueError:
            return
        topic = m.get("topic")
        if m.get("op") == "status" and m.get("level") in ("error", "warning"):
            log.warning("rosbridge: %s", m.get("msg"))
            return
        if m.get("op") != "publish" or topic not in SUBSCRIPTIONS or not isinstance(m.get("msg"), dict):
            return
        now = time.time()
        msg = m["msg"]
        self._times[topic].append(now)
        if topic == "/camera/image_raw/compressed":
            try:
                self.frame, self.frame_ts = base64.b64decode(msg.get("data", "")), now
            except ValueError:
                return
            msg = {"format": msg.get("format")}
        elif topic == "/merak5/decision":
            try:
                self.decision = json.loads(msg.get("data", ""))
                self.decision_rev += 1
            except ValueError:
                return
        self._msgs[topic] = (now, msg)

    # ------------------------------------------------------------------ yayın

    async def publish(self, topic: str, msg: dict[str, Any]) -> None:
        if not self._ws or not self.connected:
            raise ConnectionError("ROS 2 köprüsü bağlı değil.")
        await self._ws.send(json.dumps({"op": "publish", "topic": topic, "msg": msg}))

    async def drive(self, v: float, w: float) -> None:
        await self.publish("/cmd_vel", {"linear": {"x": v, "y": 0.0, "z": 0.0}, "angular": {"x": 0.0, "y": 0.0, "z": w}})

    async def goal(self, x: float, y: float) -> None:
        now = time.time()
        await self.publish("/goal_pose", {
            "header": {"stamp": {"sec": int(now), "nanosec": int(now % 1 * 1e9)}, "frame_id": "map"},
            "pose": {"position": {"x": x, "y": y, "z": 0.0}, "orientation": {"x": 0.0, "y": 0.0, "z": 0.0, "w": 1.0}},
        })

    async def request_estop(self, active: bool) -> None:
        await self.publish("/estop_request", {"data": active})

    async def joints(self, topic: str, names: list[str], positions: list[float]) -> None:
        await self.publish(topic, {"name": names, "position": positions, "velocity": [], "effort": []})

    # ------------------------------------------------------------------ durum

    def _fresh(self, topic: str, max_age: float = STALE_S) -> dict[str, Any] | None:
        hit = self._msgs.get(topic)
        return hit[1] if hit and time.time() - hit[0] < max_age else None

    def topics(self) -> list[dict[str, Any]]:
        now = time.time()
        out = []
        for topic, (kind, _) in SUBSCRIPTIONS.items():
            ts = self._times[topic]
            hz = (len(ts) - 1) / (ts[-1] - ts[0]) if len(ts) > 1 and ts[-1] > ts[0] and now - ts[-1] < STALE_S else 0.0
            out.append({"topic": topic, "type": kind, "hz": round(hz, 1), "age": round(now - ts[-1], 1) if ts else None})
        return out

    def status(self) -> dict[str, Any]:
        return {"connected": self.connected, "url": self.url, "error": self.error, "topics": self.topics()}

    def scan(self) -> list[int] | None:
        """LaserScan mesajını, arayüzün beklediği 240 ışınlık santimetre dizisine çevirir."""
        s = self._fresh("/scan")
        if not s or not s.get("ranges"):
            return None
        n = SPEC["sensors"]["lidar"]["rays"]
        out = [-1] * n
        a, step = float(s.get("angle_min", -math.pi)), float(s.get("angle_increment", 0) or 0)
        rmax = float(s.get("range_max", 12.0))
        for i, r in enumerate(s["ranges"]):
            if r is None or not math.isfinite(r) or r <= 0 or r > rmax:
                continue
            ang = math.atan2(math.sin(a + i * step), math.cos(a + i * step))
            k = int((ang + math.pi) / (2 * math.pi) * n) % n
            cm = int(r * 100)
            if out[k] < 0 or cm < out[k]:
                out[k] = cm
        return out

    def snapshot(self) -> dict[str, Any] | None:
        """Demo anlık görüntüsüyle aynı biçim. Verisi olmayan alanlar None döner."""
        if not self.connected:
            return None
        od, js = self._fresh("/odometry/filtered"), self._fresh("/joint_states")
        bat, fix = self._fresh("/battery_state", 5.0), self._fresh("/fix", 5.0)
        temp, cur = self._fresh("/motors/temperature", 5.0), self._fresh("/motors/current")
        sysm, stop = self._fresh("/system/stats", 5.0), self._msgs.get("/estop")
        joints = dict(zip(js.get("name", []), js.get("position", []))) if js else {}
        speeds = dict(zip(js.get("name", []), js.get("velocity", []))) if js else {}

        pose = velocity = None
        if od:
            p, tw = od["pose"]["pose"], od["twist"]["twist"]
            roll, pitch, yaw = euler(p["orientation"])
            pose = {"x": _finite(p["position"]["x"]), "y": _finite(p["position"]["y"]), "z": _finite(p["position"]["z"]), "yaw": _finite(yaw, 4), "pitch": _finite(-pitch, 4), "roll": _finite(roll, 4)}
            velocity = {"v": _finite(tw["linear"]["x"]), "w": _finite(tw["angular"]["z"]), "limit": None}
        battery = None
        if bat:
            v, a = _finite(bat.get("voltage"), 2), _finite(bat.get("current"), 2)
            battery = {"soc": _finite(bat.get("percentage"), 4), "voltage": v, "current": abs(a) if a is not None else None, "power": round(abs(v * a), 1) if v is not None and a is not None else None, "temp": _finite(bat.get("temperature"), 1), "used_wh": None, "remaining_wh": None}
        wheels = None
        if temp or cur or any(j in joints for j in WHEEL_JOINTS):
            wheels = {
                "angle": [_finite(joints.get(j)) for j in WHEEL_JOINTS], "rate": [_finite(speeds.get(j)) for j in WHEEL_JOINTS],
                "temp": [_finite(v, 1) for v in temp["data"][:6]] if temp else [None] * 6,
                "current": [_finite(v, 2) for v in cur["data"][:6]] if cur else [None] * 6, "slip": None,
            }
        arm = None
        if any(j in joints for j in ARM_JOINTS):
            arm = {"q": [_finite(math.degrees(joints[j]), 1) if j in joints else None for j in ARM_JOINTS], "gripper": _finite(joints["kol_tutucu"] * 1000, 1) if "kol_tutucu" in joints else None, "tip": None, "busy": None, "drilling": None, "step": None}
        mast = {"pan": _finite(math.degrees(joints["mast_pan"]), 1), "tilt": _finite(math.degrees(joints["mast_tilt"]), 1), "auto": None} if "mast_pan" in joints and "mast_tilt" in joints else None
        stats = sysm["data"] if sysm else []
        mission = None
        if ms := self._fresh("/mission/status", 5.0):
            try:
                mission = json.loads(ms.get("data", ""))
            except ValueError:
                mission = None
        cam_ok = time.time() - self.frame_ts < STALE_S
        scan = self.scan()
        front = None
        if scan:
            n = len(scan)
            pts = [(c / 100 * math.cos(-math.pi + 2 * math.pi * i / n), c / 100 * math.sin(-math.pi + 2 * math.pi * i / n)) for i, c in enumerate(scan) if c > 0]
            ahead = [x for x, y in pts if x > 0.05 and abs(y) < 0.37]
            front = min(ahead) if ahead else None
        lim = SPEC["limits"]
        alerts = []
        if stop and stop[1].get("data"):
            alerts.append({"level": "critical", "code": "ESTOP", "text": "Donanım acil durdurması etkin."})
        if battery and battery["soc"] is not None and battery["soc"] < 0.25:
            alerts.append({"level": "critical" if battery["soc"] < 0.1 else "warning", "code": "BAT", "text": f"Batarya düşük: %{battery['soc'] * 100:.0f}"})
        for name, ok in (("Odometri", od), ("LiDAR", scan), ("Batarya", bat)):
            if not ok:
                alerts.append({"level": "warning", "code": "DATA", "text": f"{name} verisi gelmiyor."})
        return {
            "t": time.time(), "mode": "live", "estop": bool(stop[1].get("data")) if stop else None, "night": None, "safety": None,
            "pose": pose, "suspension": None, "wheels": wheels, "velocity": velocity, "odometer": None, "battery": battery,
            "computer": {"cpu": _finite(stats[0], 1), "ram": _finite(stats[1], 1), "temp": _finite(stats[2], 1)} if len(stats) >= 3 else None,
            "devices": {"camera": "ok" if cam_ok else "none", "lidar": "ok" if scan else "none", "imu": "ok" if self._fresh("/imu/data") else "none", "gnss": "ok" if fix else "none", "arm": "ok" if arm else "none"},
            "comms": None,
            "gnss": {"lat": _finite(fix.get("latitude"), 7), "lon": _finite(fix.get("longitude"), 7), "alt": _finite(fix.get("altitude"), 1), "sats": None} if fix else None,
            "arm": arm, "mast": mast,
            "obstacle": {"distance": round(front, 2) if front else None, "bearing": None, "level": "stop" if front and front < lim["obstacle_stop"] else "slow" if front and front < lim["obstacle_slow"] else "clear"} if scan else None,
            "terrain": None, "nav": None, "explored": None, "mission": mission, "alerts": alerts,
        }
