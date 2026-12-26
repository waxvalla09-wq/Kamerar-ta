"""ROS 2 bağlantısı: rosbridge_suite WebSocket istemcisi (rosbridge v2 JSON protokolü).

Gelen konular, demo simülasyonuyla aynı alan adlarına çevrilir. Fark şudur: gelmeyen ya da bayatlayan
alanlar None olur. Canlı kipte hiçbir değer tahmin edilmez veya simülasyondan doldurulmaz.

Görüntü konularına yalnız izleyen varken abone olunur, Wi-Fi boşuna dolmasın.
"""

from __future__ import annotations

import asyncio
import base64
import errno
import json
import logging
import math
import socket
import time
import zlib
from collections import Counter, deque
from typing import Any, Callable

import numpy as np
import websockets

from ...core.sensors import LIDAR_RANGE, LIDAR_RAYS, corridor_clearance
from ...core.spec import SPEC, WHEEL_NAMES

log = logging.getLogger("igdir.ros")
STALE_S = 2.0
#: Denetimler saniyede bir gelir, bu kadar süre yenilenmeyen denetim listeden düşer
CHECK_S = 5.0
WHEEL_JOINTS = [f"teker_{n}" for n in WHEEL_NAMES]
ARM_JOINTS = [f"kol_{j['id']}" for j in SPEC["arm"]["joints"]]

#: ROS eyleminin durum kodları: 1-3 sürüyor, sonrası bitti
NAV_STATUS = "/navigate_to_pose/_action/status"
NAV_END = {4: "done", 5: "canceled", 6: "failed"}
ULTRASONIC = list(SPEC["geometry"]["ultrasonic"])
LIDAR = SPEC["geometry"]["lidar"]
CAPACITY_WH = SPEC["battery"]["nominal_v"] * SPEC["battery"]["capacity_ah"]
#: Konu -> (mesaj tipi, iki mesaj arası en az süre, ms)
SUBSCRIPTIONS: dict[str, tuple[str, int]] = {
    "/odometry/filtered": ("nav_msgs/msg/Odometry", 50),
    "/robot/pose": ("geometry_msgs/msg/PoseStamped", 100),
    "/scan": ("sensor_msgs/msg/LaserScan", 200),
    "/battery_state": ("sensor_msgs/msg/BatteryState", 500),
    "/joint_states": ("sensor_msgs/msg/JointState", 50),
    "/motors/temperature": ("std_msgs/msg/Float32MultiArray", 500),
    "/motors/current": ("std_msgs/msg/Float32MultiArray", 200),
    "/system/stats": ("std_msgs/msg/Float32MultiArray", 1000),
    "/fix": ("sensor_msgs/msg/NavSatFix", 1000),
    "/imu/data": ("sensor_msgs/msg/Imu", 200),
    **{f"/ultrasonic/{n}": ("sensor_msgs/msg/Range", 200) for n in ULTRASONIC},
    "/battery/used_wh": ("std_msgs/msg/Float32", 1000),
    "/estop": ("std_msgs/msg/Bool", 0),
    "/robot/source": ("std_msgs/msg/String", 0),
    "/tf_static": ("tf2_msgs/msg/TFMessage", 0),
    "/diagnostics": ("diagnostic_msgs/msg/DiagnosticArray", 0),
    "/map": ("nav_msgs/msg/OccupancyGrid", 5000),
    "/plan": ("nav_msgs/msg/Path", 1000),
    NAV_STATUS: ("action_msgs/msg/GoalStatusArray", 0),
    "/detections": ("std_msgs/msg/String", 250),
    "/stones": ("std_msgs/msg/String", 500),
    "/events": ("std_msgs/msg/String", 0),
    "/mission/status": ("std_msgs/msg/String", 500),
    "/merak5/decision": ("std_msgs/msg/String", 0),
    "/mission/record": ("std_msgs/msg/String", 0),
}
CAMERAS = {
    "ros-on": ("Ön kamera", "/camera/image_raw/compressed"),
    "ros-direk": ("Direk kamerası, sol göz", "/stereo/left/image_raw/compressed"),
    "ros-kol": ("Kol kamerası", "/arm_camera/image_raw/compressed"),
}
IMAGE_TOPIC = {topic: id for id, (_, topic) in CAMERAS.items()}
ADVERTISEMENTS = {
    "/cmd_vel": "geometry_msgs/msg/Twist",
    "/goal_pose": "geometry_msgs/msg/PoseStamped",
    "/estop_request": "std_msgs/msg/Bool",
    "/arm/command": "sensor_msgs/msg/JointState",
    "/mast/command": "sensor_msgs/msg/JointState",
    "/light": "std_msgs/msg/Float32",
    "/mission/command": "std_msgs/msg/String",
    "/operator/link": "std_msgs/msg/Bool",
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


def _stamp(m: dict[str, Any]) -> float:
    s = m["header"]["stamp"]
    return s["sec"] + s["nanosec"] * 1e-9


def _json(text: Any) -> Any:
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def explain(e: Exception) -> str:
    """Bağlantı hatasının operatöre söylenecek nedeni."""
    if advice := getattr(e, "advice", None):  # web sürümünde nedeni tarayıcı katmanı söyler
        return advice
    if isinstance(e, TimeoutError):
        return "Adres yanıt vermedi. Rover kapalı ya da başka bir ağda olabilir."
    if isinstance(e, socket.gaierror):
        return "Bu ad ağda bulunamadı."
    if isinstance(e, ConnectionRefusedError):
        return "Bilgisayar açık ama bu kapıda köprü çalışmıyor."
    if isinstance(e, websockets.InvalidHandshake):
        return "Bu kapıdaki program ROS 2 köprüsü değil."
    if isinstance(e, OSError) and e.errno in (errno.EHOSTUNREACH, errno.ENETUNREACH):
        return "Bu adrese giden yol yok. Aynı ağda mısınız?"
    if isinstance(e, OSError) and "Multiple exceptions" in str(e):  # ad birden çok adrese çözüldü, hiçbiri açılmadı
        return "Bilgisayar açık ama bu kapıda köprü çalışmıyor."
    return f"{type(e).__name__}: {e}"[:200]


async def probe(url: str) -> dict[str, Any]:
    """Köprüye kısa süre bağlanır ve rover yazılımının yayın yapıp yapmadığına bakar."""
    began = time.monotonic()
    try:
        async with websockets.connect(url, open_timeout=4, close_timeout=1, proxy=None) as ws:
            ms = round((time.monotonic() - began) * 1000)
            await ws.send(json.dumps({"op": "subscribe", "id": "igdir:probe", "topic": "/robot/source", "type": "std_msgs/msg/String"}))
            source = None
            try:
                async with asyncio.timeout(2.5):
                    async for raw in ws:
                        m = _json(raw)
                        if isinstance(m, dict) and m.get("topic") == "/robot/source":
                            source = m["msg"]["data"]
                            break
            except (TimeoutError, KeyError, TypeError):
                pass
            return {"ok": True, "ms": ms, "source": source, "error": None}
    except (OSError, websockets.WebSocketException) as e:
        return {"ok": False, "ms": None, "source": None, "error": explain(e)}


class RosBridge:
    def __init__(
        self, url: str, on_event: Callable[[str, str, str], None] | None = None, on_record: Callable[[dict[str, Any]], None] | None = None,
        on_arrival: Callable[[str], None] | None = None,
    ):
        self.url = url
        #: Açıkken rover'a "operatör burada" sinyali gider. Sinyal kesilince rover otonom sürüşü durdurur
        self.operator = False
        self.connected = False
        self.error: str | None = None
        self._ws: Any = None
        self._task: asyncio.Task | None = None
        self._msgs: dict[str, tuple[float, dict[str, Any]]] = {}
        self._checks: dict[str, tuple[float, dict[str, Any]]] = {}  # denetim adı -> geliş zamanı ve sonuç
        self._times: dict[str, deque[float]] = {t: deque(maxlen=20) for t in SUBSCRIPTIONS}
        self._event = on_event or (lambda level, text, source: None)
        self._record = on_record or (lambda record: None)
        self._arrival = on_arrival or (lambda result: None)
        self._viewers: Counter[str] = Counter()
        self.frames: dict[str, tuple[float, bytes]] = {}
        self.decision: dict[str, Any] | None = None
        self.decision_rev = 0
        self.decisions: list[dict[str, Any]] = []  # süren görevin bütün kararları, görev kaydı gelene kadar
        self.map: dict[str, Any] | None = None
        self.map_rev = 0
        self.plan: list[list[float]] | None = None
        self.plan_rev = 0
        self.navigating = False
        self._travel: tuple[float, float, float] | None = None  # son konum ve bağlantıdan beri gidilen yol
        self._track: deque[tuple[float, float, float, float]] = deque(maxlen=60)  # odometri: zaman, x, y, yön
        self._shift: tuple[float, float, float] | None = None  # odometri ekseninin haritadaki yeri
        self._lidar = (float(LIDAR["x"]), float(LIDAR["y"]), 0.0)  # LiDAR'ın rover üzerindeki yeri ve yönü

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
        self.decisions = []
        self._forget()

    def _forget(self) -> None:
        """Bağlantı kapanınca eski ölçümler ekranda kalmaz."""
        self._msgs.clear()
        self._checks.clear()
        self.frames.clear()
        self.decision, self.map, self.plan, self._travel, self._shift = None, None, None, None, None
        self.navigating = False
        self._track.clear()
        self.decision_rev += 1
        self.map_rev += 1
        self.plan_rev += 1

    async def _run(self) -> None:
        delay = 1.0
        while True:
            try:
                async with websockets.connect(self.url, max_size=64 * 1024 * 1024, open_timeout=5, ping_interval=10, proxy=None) as ws:
                    self._ws = ws
                    for topic, (kind, throttle) in SUBSCRIPTIONS.items():
                        await self._subscribe(topic, kind, throttle)
                    for id in [i for i, n in self._viewers.items() if n > 0]:
                        await self._subscribe(CAMERAS[id][1], "sensor_msgs/msg/CompressedImage", 66)
                    for topic, kind in ADVERTISEMENTS.items():
                        await ws.send(json.dumps({"op": "advertise", "id": f"igdir:{topic}", "topic": topic, "type": kind}))
                    self.connected, self.error, delay = True, None, 1.0
                    self._event("success", f"ROS 2 köprüsüne bağlanıldı: {self.url}", "ROS 2")
                    beat = asyncio.create_task(self._heartbeat(), name="rosbridge-heartbeat")
                    try:
                        async for raw in ws:
                            self._receive(raw)
                    except asyncio.CancelledError:
                        await ws.close()
                        raise
                    finally:
                        beat.cancel()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # ağ, protokol veya el sıkışma hatası: yeniden denenir
                self.error = explain(e)
            if self.connected:
                self._event("critical", "ROS 2 köprüsü bağlantısı koptu.", "ROS 2")
            self.connected, self._ws = False, None
            self._forget()
            await asyncio.sleep(delay)
            delay = min(delay * 1.7, 10.0)

    async def _subscribe(self, topic: str, kind: str, throttle: int) -> None:
        # Olaylar, kayıtlar ve denetimler sıraya girer, ölçümlerin yalnız en yenisi gelir
        queue = 20 if topic in ("/events", "/mission/record", "/merak5/decision", "/diagnostics") else 1
        await self._ws.send(json.dumps({"op": "subscribe", "id": f"igdir:{topic}", "topic": topic, "type": kind, "throttle_rate": throttle, "queue_length": queue}))

    async def _heartbeat(self) -> None:
        """Saniyede bir gönderilir. Kesilirse rover en geç 5 saniyede otonom sürüşü bırakıp durur."""
        while True:
            if self.operator:
                try:
                    await self.publish("/operator/link", {"data": True})
                except (ConnectionError, OSError, websockets.ConnectionClosed):
                    return
            await asyncio.sleep(1.0)

    def _receive(self, raw: str | bytes) -> None:
        try:
            m = json.loads(raw)
        except ValueError:
            return
        topic = m.get("topic")
        if m.get("op") == "status" and m.get("level") in ("error", "warning"):
            log.warning("rosbridge: %s", m.get("msg"))
            return
        msg = m.get("msg")
        if m.get("op") != "publish" or not isinstance(msg, dict):
            return
        now = time.time()
        if topic in IMAGE_TOPIC:
            try:
                self.frames[IMAGE_TOPIC[topic]] = now, base64.b64decode(msg.get("data", ""))
            except ValueError:
                pass
            return
        if topic not in SUBSCRIPTIONS:
            return
        self._times[topic].append(now)
        try:
            msg = getattr(self, "_on" + topic.replace("/", "_"), lambda m: m)(msg)
        except (KeyError, TypeError, ValueError, IndexError) as e:
            log.warning("%s mesajı okunamadı: %s: %s", topic, type(e).__name__, e)
            return
        self._msgs[topic] = (now, msg)

    # Bazı konular geldiği anda işlenir. Yöntem adı konu adından türer.

    def _on_merak5_decision(self, m: dict[str, Any]) -> dict[str, Any]:
        d = json.loads(m["data"])
        self.decisions = [q for q in self.decisions if q.get("mission") == d.get("mission") and q["seq"] < d["seq"]] + [d]
        self.decision = d
        self.decision_rev += 1
        return {}

    def _on_map(self, m: dict[str, Any]) -> dict[str, Any]:
        i = m["info"]
        cells = np.array(m["data"], np.int16).clip(-1, 100).astype(np.int8)
        w, h = int(i["width"]), int(i["height"])
        if len(cells) != w * h:
            raise ValueError("harita boyutu uyuşmuyor")
        p = i["origin"]["position"]
        self.map = {"w": w, "h": h, "res": round(float(i["resolution"]), 4), "x": float(p["x"]), "y": float(p["y"]), "data": base64.b64encode(zlib.compress(cells.tobytes(), 6)).decode()}
        self.map_rev += 1
        return {}

    def _on_plan(self, m: dict[str, Any]) -> dict[str, Any]:
        pts = [[round(float(p["pose"]["position"][k]), 2) for k in "xy"] for p in m["poses"]]
        self.plan = pts[:: max(len(pts) // 200, 1)] + pts[-1:] if pts else None
        self.plan_rev += 1
        return {}

    def _on_navigate_to_pose__action_status(self, m: dict[str, Any]) -> dict[str, Any]:
        """Nav2'nin hedef listesi. Yol yalnız gerektiğinde yeniden hesaplandığı için varış buradan anlaşılır."""
        states = [int(s["status"]) for s in m["status_list"]]
        active = any(s in (1, 2, 3) for s in states)
        if self.navigating and not active:
            self.plan = None
            self.plan_rev += 1
            self._arrival(NAV_END.get(states[-1] if states else 0, "canceled"))
        self.navigating = active
        return {}

    def _on_diagnostics(self, m: dict[str, Any]) -> dict[str, Any]:
        """Konuyu birçok düğüm yayımlar, her mesajda yalnız kendi denetimleri vardır."""
        now = time.time()
        for s in m["status"]:
            level = int.from_bytes(base64.b64decode(s["level"])) if isinstance(s.get("level"), str) else int(s.get("level", 0))
            self._checks[s["name"]] = now, {"name": s["name"], "level": level, "text": s.get("message", ""), "values": [[v.get("key", ""), v.get("value", "")] for v in s.get("values", [])][:12]}
        return {}

    def _on_events(self, m: dict[str, Any]) -> dict[str, Any]:
        d = json.loads(m["data"])
        level = d.get("level")
        self._event(level if level in ("info", "success", "warning", "critical") else "info", str(d["text"])[:300], str(d.get("source", "ROVER"))[:20])
        return {}

    def _on_mission_record(self, m: dict[str, Any]) -> dict[str, Any]:
        self._record(json.loads(m["data"]))
        return {}

    def _on_odometry_filtered(self, m: dict[str, Any]) -> dict[str, Any]:
        p = m["pose"]["pose"]["position"]
        x, y = float(p["x"]), float(p["y"])
        px, py, total = self._travel or (x, y, 0.0)
        step = math.hypot(x - px, y - py)
        self._travel = (x, y, total + step if step < 1.0 else total)  # sıçrama yol sayılmaz
        self._track.append((_stamp(m), x, y, euler(m["pose"]["pose"]["orientation"])[2]))
        return m

    def _on_robot_pose(self, m: dict[str, Any]) -> dict[str, Any]:
        """Haritadaki konum saniyede birkaç kez gelir. Odometrinin o andaki değeriyle eşleştirilip kayma bulunur,
        aradaki kareler odometriden hesaplanır."""
        t, p, yaw = _stamp(m), m["pose"]["position"], euler(m["pose"]["orientation"])[2]
        older = next((o for o in reversed(self._track) if o[0] <= t), None)
        newer = next((o for o in self._track if o[0] > t), None)
        if older is None or t - older[0] > 0.3:
            self._shift = None
            return m
        k = (t - older[0]) / (newer[0] - older[0]) if newer else 0.0
        a = older[3] + (math.remainder(newer[3] - older[3], math.tau) * k if newer else 0.0)
        x, y = (older[i] + ((newer[i] - older[i]) * k if newer else 0.0) for i in (1, 2))
        turn = math.remainder(yaw - a, math.tau)
        c, s = math.cos(turn), math.sin(turn)
        self._shift = float(p["x"]) - c * x + s * y, float(p["y"]) - s * x - c * y, turn
        return m

    def _on_tf_static(self, m: dict[str, Any]) -> dict[str, Any]:
        """LiDAR'ın montaj yeri. Dönüklüğü kalibrasyonda ölçülür ve rover'ın modelinden gelir."""
        for t in m["transforms"]:
            if t["child_frame_id"] == "lidar_link":
                at = t["transform"]
                self._lidar = float(at["translation"]["x"]), float(at["translation"]["y"]), euler(at["rotation"])[2]
        return {}

    # ------------------------------------------------------------------ kameralar

    async def watch(self, id: str) -> None:
        self._viewers[id] += 1
        if self._viewers[id] == 1 and self.connected:
            await self._subscribe(CAMERAS[id][1], "sensor_msgs/msg/CompressedImage", 66)

    async def unwatch(self, id: str) -> None:
        self._viewers[id] = max(self._viewers[id] - 1, 0)
        if self._viewers[id] == 0:
            self.frames.pop(id, None)
            if self.connected and self._ws:
                topic = CAMERAS[id][1]
                try:
                    await self._ws.send(json.dumps({"op": "unsubscribe", "id": f"igdir:{topic}", "topic": topic}))
                except (OSError, websockets.ConnectionClosed):
                    pass

    # ------------------------------------------------------------------ yayın

    async def publish(self, topic: str, msg: dict[str, Any]) -> None:
        if not self._ws or not self.connected:
            raise ConnectionError("ROS 2 köprüsü bağlı değil.")
        await self._ws.send(json.dumps({"op": "publish", "topic": topic, "msg": msg}))

    async def drive(self, v: float, w: float) -> None:
        await self.publish("/cmd_vel", {"linear": {"x": v, "y": 0.0, "z": 0.0}, "angular": {"x": 0.0, "y": 0.0, "z": w}})

    async def goal(self, x: float, y: float) -> None:
        """Rover hedefe, geldiği yöne bakarak varır. Harita konumu bilinmiyorsa hedef verilemez."""
        at = self.pose()
        if at is None or at["frame"] != "map":
            raise ValueError("Rover'ın haritadaki yeri bilinmiyor. Rover'da navigasyon açık mı?")
        yaw = math.atan2(y - at["y"], x - at["x"])
        await self.publish("/goal_pose", {
            # Zaman 0: navigasyon en yeni konumu kullanır, iki bilgisayarın saati farklı olabilir
            "header": {"stamp": {"sec": 0, "nanosec": 0}, "frame_id": "map"},
            "pose": {"position": {"x": x, "y": y, "z": 0.0}, "orientation": {"x": 0.0, "y": 0.0, "z": math.sin(yaw / 2), "w": math.cos(yaw / 2)}},
        })

    async def light(self, level: float) -> None:
        await self.publish("/light", {"data": level})

    async def mission(self, command: dict[str, Any]) -> None:
        await self.publish("/mission/command", {"data": json.dumps(command, ensure_ascii=False)})

    async def request_estop(self, active: bool) -> None:
        await self.publish("/estop_request", {"data": active})

    async def joints(self, topic: str, names: list[str], positions: list[float]) -> None:
        await self.publish(topic, {"name": names, "position": positions, "velocity": [], "effort": []})

    # ------------------------------------------------------------------ durum

    def _fresh(self, topic: str, max_age: float = STALE_S) -> dict[str, Any] | None:
        hit = self._msgs.get(topic)
        return hit[1] if hit and time.time() - hit[0] < max_age else None

    def heard(self, topic: str, since: float) -> bool:
        """Bu andan sonra konudan mesaj geldi mi?"""
        hit = self._msgs.get(topic)
        return bool(hit and hit[0] >= since)

    @property
    def alive(self) -> bool:
        """Rover'ın temel düğümü konuşuyor mu?"""
        return self.connected and any(self._fresh(t) for t in ("/joint_states", "/odometry/filtered", "/diagnostics"))

    def pose(self) -> dict[str, Any] | None:
        """Navigasyon açıksa haritadaki yer, değilse odometri. Eğim IMU'dan okunur, füzyon düğümü düzlemde çalışır."""
        at = self._fresh("/robot/pose")
        od = self._fresh("/odometry/filtered")
        if not at and not od:
            return None
        p = at["pose"] if at else od["pose"]["pose"]  # type: ignore[index]
        q, yaw = p["position"], euler(p["orientation"])[2]
        x, y = float(q["x"]), float(q["y"])
        if at and od and self._shift:
            (dx, dy, turn), (_, ox, oy, a) = self._shift, self._track[-1]
            c, s = math.cos(turn), math.sin(turn)
            x, y, yaw = dx + c * ox - s * oy, dy + s * ox + c * oy, math.remainder(a + turn, math.tau)
        pitch = roll = None
        if imu := self._fresh("/imu/data"):
            roll, pitch, _ = euler(imu["orientation"])
        return {
            "x": _finite(x), "y": _finite(y), "z": _finite(q["z"]), "yaw": _finite(yaw, 4),
            "pitch": _finite(-pitch, 4) if pitch is not None else None, "roll": _finite(roll, 4), "frame": "map" if at else "odom",
        }

    def progress(self, at: dict[str, Any] | None) -> dict[str, Any] | None:
        """Süren gidişin hedefi ve yolda kalan uzaklık"""
        if not self.plan or not self.navigating:
            return None
        pts, left = np.array(self.plan), None
        if at and at["frame"] == "map":
            gap = np.hypot(pts[:, 0] - at["x"], pts[:, 1] - at["y"])
            i = int(gap.argmin())
            left = round(float(gap[i] + np.hypot(*np.diff(pts[i:], axis=0).T).sum()), 1)
        return {"goal": self.plan[-1], "remaining": left}

    def mission_status(self) -> dict[str, Any] | None:
        hit = self._fresh("/mission/status", 5.0)
        d = _json(hit.get("data")) if hit else None
        return d if isinstance(d, dict) else None

    @property
    def source(self) -> str | None:
        """Rover'ın bildirdiği veri kaynağı: donanim, sanal ya da gazebo"""
        hit = self._msgs.get("/robot/source")
        return hit[1].get("data") if hit and self.alive else None

    def topics(self) -> list[dict[str, Any]]:
        now = time.time()
        out = []
        for topic, (kind, _) in SUBSCRIPTIONS.items():
            ts = self._times[topic]
            hz = (len(ts) - 1) / (ts[-1] - ts[0]) if len(ts) > 1 and ts[-1] > ts[0] and now - ts[-1] < STALE_S else 0.0
            out.append({"topic": topic, "type": kind, "hz": round(hz, 1), "age": round(now - ts[-1], 1) if ts else None})
        return out

    def status(self) -> dict[str, Any]:
        return {"connected": self.connected, "url": self.url, "error": self.error, "topics": self.topics(), "commands": [{"topic": t, "type": k} for t, k in ADVERTISEMENTS.items()]}

    def _doing(self, velocity: dict[str, Any] | None) -> str:
        """Rover'ın ne yaptığı, bildirdiği görevden, navigasyondan ve ölçülen hızdan çıkarılır."""
        if (self.mission_status() or {}).get("status") == "active":
            return "mission"
        if self.navigating:
            return "goal"
        moving = velocity and (abs(velocity["v"] or 0) > 0.01 or abs(velocity["w"] or 0) > 0.02)
        return "moving" if moving else "idle"

    def _vision(self, topic: str) -> dict[str, Any] | None:
        hit = self._fresh(topic)
        d = _json(hit.get("data")) if hit else None
        return d if isinstance(d, dict) else None

    def stones(self, at: dict[str, Any] | None) -> dict[str, Any] | None:
        """Kameranın yerde gördüğü taşlar. Rover onları odometri ekseninde bildirir, haritadaki yerleri burada bulunur."""
        d = self._vision("/stones")
        if not d or d.get("frame") != "odom" or not at or at["frame"] != "map":
            return d
        if not self._shift:
            return None
        dx, dy, turn = self._shift
        c, s = math.cos(turn), math.sin(turn)
        rows = [q | {"x": round(dx + c * q["x"] - s * q["y"], 3), "y": round(dy + s * q["x"] + c * q["y"], 3)} for q in d["stones"]]
        return d | {"frame": "map", "stones": rows}

    def scan(self) -> list[int] | None:
        """LaserScan mesajı, arayüzün beklediği 240 ışınlık santimetre dizisine çevrilir. Uzaklıklar LiDAR'dan değil
        rover'ın ortasından ölçülür, yansıma olmayan yön -1'dir."""
        s = self._fresh("/scan")
        if not s or not s.get("ranges"):
            return None
        r = np.array(s["ranges"], float)  # köprü sonsuz ve sayı olmayan ölçümü null gönderir
        x0, y0, turn = self._lidar
        a = float(s.get("angle_min", -math.pi)) + turn + np.arange(len(r)) * float(s.get("angle_increment") or 0)
        ok = np.isfinite(r) & (r > 0) & (r <= float(s.get("range_max") or LIDAR_RANGE))
        x, y = x0 + r[ok] * np.cos(a[ok]), y0 + r[ok] * np.sin(a[ok])
        k = np.round((np.arctan2(y, x) + math.pi) / math.tau * LIDAR_RAYS).astype(int) % LIDAR_RAYS
        out = np.full(LIDAR_RAYS, np.inf)
        np.minimum.at(out, k, np.hypot(x, y))
        return np.where(np.isfinite(out), np.round(out * 100), -1).astype(int).tolist()

    def snapshot(self) -> dict[str, Any] | None:
        """Demo anlık görüntüsüyle aynı biçim. Verisi olmayan alanlar None döner."""
        if not self.connected:
            return None
        od, js = self._fresh("/odometry/filtered"), self._fresh("/joint_states")
        bat, fix = self._fresh("/battery_state", 5.0), self._fresh("/fix", 5.0)
        temp, cur = self._fresh("/motors/temperature", 5.0), self._fresh("/motors/current")
        sysm, stop = self._fresh("/system/stats", 5.0), self._msgs.get("/estop") if self.alive else None
        used = self._fresh("/battery/used_wh", 5.0)
        # Köprü, sayı olmayan ölçümü (NaN) null gönderir
        joints = {k: v for k, v in zip(js.get("name", []), js.get("position", [])) if v is not None} if js else {}
        speeds = dict(zip(js.get("name", []), js.get("velocity", []))) if js else {}

        velocity = None
        if od:
            tw = od["twist"]["twist"]
            velocity = {"v": _finite(tw["linear"]["x"]), "w": _finite(tw["angular"]["z"]), "limit": None}
        battery = None
        if bat:
            v, a, soc = _finite(bat.get("voltage"), 2), _finite(bat.get("current"), 2), _finite(bat.get("percentage"), 4)
            battery = {"soc": soc, "voltage": v, "current": abs(a) if a is not None else None, "power": round(abs(v * a), 1) if v is not None and a is not None else None, "temp": _finite(bat.get("temperature"), 1), "used_wh": _finite(used["data"], 2) if used else None, "remaining_wh": round(soc * CAPACITY_WH, 1) if soc is not None else None}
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
        mast = {k: _finite(math.degrees(joints[f"mast_{k}"]), 1) if f"mast_{k}" in joints else None for k in ("pan", "tilt")} | {"auto": None} if {"mast_pan", "mast_tilt"} & joints.keys() else None
        stats = sysm["data"] if sysm else []
        now = time.time()
        cam_ok = any(now - ts < STALE_S for ts, _ in self.frames.values())
        ranges = {n: _finite(m["range"], 2) if (m := self._fresh(f"/ultrasonic/{n}")) else None for n in ULTRASONIC}
        scan, pose = self.scan(), self.pose()
        obstacle, lim = None, SPEC["limits"]
        if scan:
            d, a = corridor_clearance(np.where(np.array(scan) < 0, LIDAR_RANGE, np.array(scan) / 100), 0.37)
            near = d < LIDAR_RANGE - 1e-6
            obstacle = {"distance": round(d, 2) if near else None, "bearing": round(math.degrees(a)) if near else None, "level": "stop" if d < lim["obstacle_stop"] else "slow" if d < lim["obstacle_slow"] else "clear"}
        alerts = []
        if stop and stop[1].get("data"):
            alerts.append({"level": "critical", "code": "ESTOP", "text": "Donanım acil durdurması etkin."})
        if battery and battery["soc"] is not None and battery["soc"] < 0.25:
            alerts.append({"level": "critical" if battery["soc"] < 0.1 else "warning", "code": "BAT", "text": f"Batarya düşük: %{battery['soc'] * 100:.0f}"})
        for name, ok in (("Odometri", od), ("LiDAR", scan), ("Batarya", bat)):
            if not ok:
                alerts.append({"level": "warning", "code": "DATA", "text": f"{name} verisi gelmiyor."})
        checks = [c for at, c in self._checks.values() if time.time() - at < CHECK_S] if self.connected else []
        for c in checks:
            if c["level"] in (1, 2):
                alerts.append({"level": "critical" if c["level"] == 2 else "warning", "code": "DIAG", "text": f"{c['name']}: {c['text']}"})
        return {
            "t": now, "mode": self._doing(velocity), "source": self.source,
            "estop": bool(stop[1].get("data")) if stop else None, "night": None, "safety": None,
            "pose": pose, "suspension": None, "wheels": wheels, "velocity": velocity, "odometer": round(self._travel[2], 2) if self._travel and od else None, "battery": battery,
            "computer": {"cpu": _finite(stats[0], 1), "ram": _finite(stats[1], 1), "temp": _finite(stats[2], 1)} if len(stats) >= 3 else None,
            "devices": {"camera": "ok" if cam_ok else "none" if any(self._viewers.values()) else "idle", "lidar": "ok" if scan else "none", "imu": "ok" if self._fresh("/imu/data") else "none", "gnss": "ok" if fix else "none", "arm": "ok" if arm else "none"},
            "comms": None,
            "gnss": {"lat": _finite(fix.get("latitude"), 7), "lon": _finite(fix.get("longitude"), 7), "alt": _finite(fix.get("altitude"), 1), "sats": None} if fix else None,
            "arm": arm, "mast": mast,
            "obstacle": obstacle,
            "ranges": ranges, "detections": self._vision("/detections"), "stones": self.stones(pose), "diagnostics": checks or None,
            "terrain": None, "nav": self.progress(pose), "explored": None, "mission": self.mission_status(), "alerts": alerts,
        }
