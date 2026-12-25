"""MERAK-5 görev düğümü. Mantığın tamamı `igdir.robot.mission` içindedir, burası onu ROS'a bağlar.

Komutlar `/mission/command` konusuna JSON olarak gelir:

    {"cmd": "start", "config": {"name": "Deneme", "energy_budget_wh": 8, "time_limit_s": 1200},
     "targets": [{"id": "A", "kind": "kil", "x": 3.0, "y": 1.5, "expected": 0.7}], "drill": false}
    {"cmd": "pause"}   {"cmd": "resume"}   {"cmd": "abort"}

Durum `/mission/status`, her karar `/merak5/decision`, tam kayıt `/mission/record` konusunda yayınlanır. Kayıt ayrıca
~/igdir-kayit klasörüne yazılır; platform kapalıyken biten görev de kaybolmaz.

Görev saati batarya mesajlarının zamanından ilerler. Böylece düğüm gerçek rover'da da simülasyonda da aynı çalışır ve
simülasyonun saniyede yüzlerce saat mesajını dinlemek zorunda kalmaz.
"""

from __future__ import annotations

import json
import math
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields
from pathlib import Path

import numpy as np
import rclpy
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped, Twist
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import OccupancyGrid
from rclpy.action import ActionClient
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from rclpy.time import Time
from sensor_msgs.msg import BatteryState, JointState
from std_msgs.msg import Bool, Float32, String
from tf2_ros import Buffer, TransformException, TransformListener

from igdir.core.gridworld import GridWorld
from igdir.core.mission import MissionConfig
from igdir.core.spec import SPEC
from igdir.robot.mission import FieldMission
from igdir_interfaces.action import CollectSample

LATCHED = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
CAPACITY_WH = SPEC["battery"]["nominal_v"] * SPEC["battery"]["capacity_ah"]
RECORDS = Path.home() / "igdir-kayit"
SEEN_RADIUS = 0.35  # verilen yerin bu kadar yakınındaki taş, hedef sayılır (m)
AHEAD, DOWN = -20.0, -42.0  # direk kamerası: yolda ileri, numunede aşağı bakar


def yaw_of(q) -> float:
    return math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))


class RosBody:
    """`igdir.robot.mission.Body` arayüzünün ROS karşılığı."""

    def __init__(self, node: Node) -> None:
        self.node = node
        self.on_cancel = lambda reason: None  # hedef bizden başka biri tarafından iptal edilince
        self._sync: tuple[float, float] | None = None  # son batarya mesajının zamanı ve geldiği an
        self._clock = 0.0
        self._used: tuple[float, float] | None = None
        self._charge: tuple[float, float] | None = None
        self._world: GridWorld | None = None
        self._stones: tuple[float, list[dict]] = (-math.inf, [])
        self._seen = ((math.inf, math.inf), (0.0, 0.0))  # son görülen taş: haritada ve odometri ekseninde
        self._nav, self._nav_goal, self._nav_seq = "done", None, 0
        self._arm, self._arm_goal, self._arm_seq = ("done", ""), None, 0
        self._tilt: float | None = None
        sub = node.create_subscription
        sub(Float32, "/battery/used_wh", lambda m: setattr(self, "_used", (self.now(), m.data)), 5)
        sub(BatteryState, "/battery_state", self._on_battery, 5)
        sub(OccupancyGrid, "/map", self._on_map, LATCHED)
        sub(String, "/stones", self._on_stones, 5)
        self.pub_cmd = node.create_publisher(Twist, "/cmd_vel_nav", 1)
        self.pub_mast = node.create_publisher(JointState, "/mast/command", 5)
        self.pub_event = node.create_publisher(String, "/events", 20)
        self.navigator = ActionClient(node, NavigateToPose, "/navigate_to_pose")
        self.collector = ActionClient(node, CollectSample, "/collect_sample")
        self.tf = Buffer()
        self.listener = TransformListener(self.tf, node)

    def now(self) -> float:
        if self._sync:
            self._clock = max(self._clock, self._sync[0] + time.monotonic() - self._sync[1])
        return self._clock

    # ---- ölçümler

    def _on_battery(self, m: BatteryState) -> None:
        stamp = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9
        if stamp < self._clock - 5:  # simülasyon baştan başladı
            self._clock = stamp
        self._sync = stamp, time.monotonic()
        self._charge = self.now(), m.percentage

    def _on_map(self, m: OccupancyGrid) -> None:
        i = m.info
        self._world = GridWorld(np.array(m.data, np.int8).reshape(i.height, i.width), i.resolution, (i.origin.position.x, i.origin.position.y))

    def _on_stones(self, m: String) -> None:
        try:
            d = json.loads(m.data)
            self._stones = (float(d["t"]), d["stones"])
        except (ValueError, KeyError, TypeError):
            pass

    def pose(self) -> tuple[float, float, float] | None:
        try:
            t = self.tf.lookup_transform("map", "base_footprint", Time())
        except TransformException:
            return None
        stamp = t.header.stamp.sec + t.header.stamp.nanosec * 1e-9
        if self.now() - stamp > 2.0:
            return None
        return t.transform.translation.x, t.transform.translation.y, yaw_of(t.transform.rotation)

    def energy(self) -> tuple[float, float] | None:
        now = self.now()
        if not self._used or not self._charge or now - self._used[0] > 3 or now - self._charge[0] > 3 or not math.isfinite(self._charge[1]):
            return None
        return self._used[1], self._charge[1] * CAPACITY_WH

    def knowledge(self):
        return self._world.knowledge() if self._world else None

    def sighting(self, x: float, y: float) -> tuple[float, float] | None:
        self._look(DOWN)
        at, stones = self._stones
        if self.now() - at > 1.5 or not stones:
            return None
        try:
            t = self.tf.lookup_transform("map", "odom", Time()).transform
        except TransformException:
            return None
        a = yaw_of(t.rotation)
        best = None
        for s in stones:
            px = t.translation.x + s["x"] * math.cos(a) - s["y"] * math.sin(a)
            py = t.translation.y + s["x"] * math.sin(a) + s["y"] * math.cos(a)
            gap = math.hypot(px - x, py - y)
            if gap < SEEN_RADIUS and (best is None or gap < best[0]):
                best = gap, (px, py), (s["x"], s["y"])
        if best is None:
            return None
        self._seen = best[1:]
        return best[1]

    def looked(self, since: float) -> bool:
        self._look(DOWN)
        return self._stones[0] > since

    # ---- hareket

    def _look(self, tilt: float) -> None:
        if self._tilt != tilt:
            self._tilt = tilt
            self.pub_mast.publish(JointState(name=["mast_pan", "mast_tilt"], position=[0.0, math.radians(tilt)]))

    def navigate(self, x: float, y: float, yaw: float) -> None:
        self._look(AHEAD)
        self._nav, self._nav_goal = "active", None
        self._nav_seq += 1
        seq = self._nav_seq
        if not self.navigator.server_is_ready():
            self._nav = "failed"
            return
        p = PoseStamped()
        p.header.frame_id = "map"
        p.pose.position.x, p.pose.position.y = x, y
        p.pose.orientation.z, p.pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)

        def accepted(f) -> None:
            h = f.result()
            if seq != self._nav_seq:  # hedef gönderilirken görev durdu
                if h.accepted:
                    h.cancel_goal_async()
                return
            if not h.accepted:
                self._nav = "failed"
                return
            self._nav_goal = h
            h.get_result_async().add_done_callback(finished)

        def finished(f) -> None:
            if seq != self._nav_seq:
                return
            status, self._nav_goal = f.result().status, None
            self._nav = "done" if status == GoalStatus.STATUS_SUCCEEDED else "failed"
            if status == GoalStatus.STATUS_CANCELED:
                self.on_cancel("Navigasyon hedefi iptal edildi.")

        self.navigator.send_goal_async(NavigateToPose.Goal(pose=p)).add_done_callback(accepted)

    def nav_state(self) -> str:
        return self._nav

    def drive(self, v: float, w: float) -> None:
        # Navigasyonun komutlarıyla aynı yoldan gider: hız yumuşatma ve çarpışma denetimi burada da geçerlidir
        m = Twist()
        m.linear.x, m.angular.z = v, w
        self.pub_cmd.publish(m)

    def collect(self, x: float, y: float, tube: int, drill: bool) -> None:
        self._arm, self._arm_goal = ("active", ""), None
        self._arm_seq += 1
        seq = self._arm_seq
        if not self.collector.server_is_ready():
            self._arm = "failed", "Kol düğümü çalışmıyor"
            return
        goal = CollectSample.Goal(tube=tube, drill=drill)
        goal.target.header.frame_id = "map"
        if (x, y) == self._seen[0]:
            # Haritadaki konum düzeltmeleri birkaç santim sıçrar. Kısa mesafede odometri daha tutarlıdır
            goal.target.header.frame_id, (x, y) = "odom", self._seen[1]
        goal.target.point.x, goal.target.point.y = float(x), float(y)

        def accepted(f) -> None:
            h = f.result()
            if seq != self._arm_seq:
                if h.accepted:
                    h.cancel_goal_async()
            elif not h.accepted:
                self._arm = "failed", "Kol meşgul"
            else:
                self._arm_goal = h
                h.get_result_async().add_done_callback(finished)

        def finished(f) -> None:
            if seq == self._arm_seq:
                r = f.result().result
                self._arm, self._arm_goal = ("done" if r.success else "failed", r.message), None

        self.collector.send_goal_async(goal).add_done_callback(accepted)

    def collect_state(self) -> tuple[str, str]:
        return self._arm

    def halt(self) -> None:
        self._nav_seq += 1
        self._arm_seq += 1
        for h in (self._nav_goal, self._arm_goal):
            if h:
                h.cancel_goal_async()
        self._nav_goal = self._arm_goal = None
        if self._nav == "active":
            self._nav = "failed"
        if self._arm[0] == "active":
            self._arm = "failed", "Durduruldu"
        self.drive(0.0, 0.0)

    def event(self, level: str, text: str, source: str) -> None:
        self.pub_event.publish(String(data=json.dumps({"level": level, "text": text, "source": source}, ensure_ascii=False)))
        if level in ("info", "success"):
            self.node.get_logger().info(text)
        else:
            self.node.get_logger().warning(text)


class MissionNode(Node):
    def __init__(self) -> None:
        super().__init__("merak5")
        self.body = RosBody(self)
        self.field = FieldMission(self.body, executor=ThreadPoolExecutor(1))
        self.body.on_cancel = self.field.pause
        self.pub_status = self.create_publisher(String, "/mission/status", 5)
        self.pub_decision = self.create_publisher(String, "/merak5/decision", LATCHED)
        self.pub_record = self.create_publisher(String, "/mission/record", LATCHED)
        self._decided = 0
        self._stored: tuple[str, str] | None = None
        self.create_subscription(String, "/mission/command", self._on_command, 5)
        self.create_subscription(String, "/autonomy/interrupted", lambda m: self.field.pause(m.data), 5)
        self.create_subscription(Bool, "/estop", lambda m: m.data and self.field.pause("Acil durdurma etkin."), 5)
        self._source: str | None = None
        self.create_subscription(String, "/robot/source", lambda m: setattr(self, "_source", m.data), LATCHED)
        self.create_timer(0.2, self._tick)
        self.create_timer(1.0, self._report)

    def _on_command(self, m: String) -> None:
        now = self.body.now()
        try:
            d = json.loads(m.data)
            cmd = d["cmd"]
            if cmd == "start":
                known = {f.name for f in fields(MissionConfig)} - {"targets"}
                self.field.start(MissionConfig(**{k: v for k, v in (d.get("config") or {}).items() if k in known}), d["targets"], now, bool(d.get("drill")))
                self._decided = 0
            elif cmd == "pause":
                self.field.pause("Operatör duraklattı.")
            elif cmd == "resume":
                self.field.resume(now)
            elif cmd == "abort":
                self.field.abort()
            else:
                raise ValueError(f"Bilinmeyen komut: {cmd}")
        except (ValueError, KeyError, TypeError) as e:
            text = f"Görev komutu kabul edilmedi: {e}" if not isinstance(e, KeyError) else f"Görev komutunda {e} alanı eksik."
            self.body.event("warning", text, "GÖREV")
        self._report()

    def _tick(self) -> None:
        self.field.step(self.body.now())
        m = self.field.mission
        if m and len(m.decisions) != self._decided:
            self._decided = len(m.decisions)
            if self.field.decision:
                self.pub_decision.publish(String(data=json.dumps({"mission": m.id} | self.field.decision, ensure_ascii=False)))
        if m and (key := (m.id, m.status)) != self._stored and m.status in ("completed", "failed", "aborted"):
            self._stored = key
            self._save()

    def _report(self) -> None:
        if status := self.field.status():
            self.pub_status.publish(String(data=json.dumps(status, ensure_ascii=False)))

    def _save(self) -> None:
        record = self.field.record()
        assert record
        record |= {"ended_at": round(time.time(), 1), "source": self._source}  # donanim, sanal ya da gazebo
        text = json.dumps(record, ensure_ascii=False)
        self.pub_record.publish(String(data=text))
        try:
            RECORDS.mkdir(exist_ok=True)
            name = re.sub(r"[^\w-]+", "-", record["summary"]["name"]).strip("-") or "gorev"
            (RECORDS / f"{name}-{record['id']}.json").write_text(text, encoding="utf-8")
        except OSError as e:
            self.body.event("warning", f"Görev kaydı diske yazılamadı: {e}", "GÖREV")


def main() -> None:
    rclpy.init()
    node = MissionNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.field.abort("Görev düğümü kapandı.")
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
