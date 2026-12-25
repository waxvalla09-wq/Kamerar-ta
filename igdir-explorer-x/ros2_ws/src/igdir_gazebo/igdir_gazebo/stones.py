"""Gazebo'da numune taşlarını tutucuyla birlikte taşıyan düğüm.

Parmakların taşa değmesi fizik motoruyla çözülmez. Onun yerine tutucu kapandığı anda parmakların arasında gerçekten taş
var mı diye bakılır: varsa taş kolla gider ve tüpün üstünde bırakılınca kaybolur, yoksa tutucu boş kapanır. Görev düğümü
bunu bilmez; gerçek rover'daki gibi kamerayla bakıp anlar.
"""

from __future__ import annotations

import json
import math

import numpy as np
import rclpy
from geometry_msgs.msg import Pose
from nav_msgs.msg import Odometry
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from ros_gz_interfaces.msg import Entity
from ros_gz_interfaces.srv import DeleteEntity, SetEntityPose
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool, String

from igdir.core.arm import DROP, forward
from igdir_gazebo.worlds import STONE, places

ARM = [f"kol_j{i}" for i in range(1, 6)]
FINGER = 0.02  # parmak genişliği (m)
MOUTH = 0.016  # tüp ağzının yarıçapı (m)


class StoneNode(Node):
    def __init__(self) -> None:
        super().__init__("numune_taslari")
        world = str(self.declare_parameter("dunya", "saha").value)
        self.places = {k: np.array(v) for k, v in places(world).items()}
        self.held: str | None = None
        self._pose: tuple[np.ndarray, np.ndarray] | None = None
        self._width = 0.0  # tutucu açıklığı (m)
        self._open = 0.0  # kapanmadan önceki açıklık
        self._busy = None
        self._subs: list = []
        self.mover = self.create_client(SetEntityPose, f"/world/{world}/set_pose")
        self.remover = self.create_client(DeleteEntity, f"/world/{world}/remove")
        self.pub_event = self.create_publisher(String, "/events", 10)
        # Eklem ve konum mesajları yalnız kol açıkken dinlenir
        self.create_subscription(Bool, "/arm/folded", lambda m: self._watch(not m.data), QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))

    def _watch(self, on: bool) -> None:
        if on and not self._subs:
            self._subs = [
                self.create_subscription(Odometry, "/gz/gercek_konum", self._on_pose, qos_profile_sensor_data),
                self.create_subscription(JointState, "/joint_states", self._on_joints, 5),
            ]
        elif not on:
            for s in self._subs:
                self.destroy_subscription(s)
            self._subs = []

    def _on_pose(self, m: Odometry) -> None:
        p, q = m.pose.pose.position, m.pose.pose.orientation
        w, x, y, z = q.w, q.x, q.y, q.z
        r = np.array([
            [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
            [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
            [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
        ])
        self._pose = r, np.array([p.x, p.y, p.z])

    def _on_joints(self, m: JointState) -> None:
        at = dict(zip(m.name, m.position))
        if self._pose is None or "kol_tutucu" not in at or any(j not in at for j in ARM):
            return
        q = [math.degrees(at[j]) for j in ARM]
        tip = np.array(forward(q)["tip"])
        r, t = self._pose
        world = r @ tip + t
        last, self._width = self._width, at["kol_tutucu"]
        if self._width >= last:
            self._open = self._width
        grip = STONE[1] + 0.001
        if last > grip >= self._width:
            self._close(world, math.radians(q[0] + math.copysign(q[4], 1)) + math.atan2(r[1, 0], r[0, 0]))
        elif self.held and self._width > STONE[0] + 0.003:
            self._release(tip, world)
        if self.held and (self._busy is None or self._busy.done()):
            self._busy = self._put(self.held, world - (0, 0, 0.008))

    def _close(self, tip: np.ndarray, heading: float) -> None:
        """`heading`: tutucunun ileri yönü. Parmaklar buna dik açılıp kapanır."""
        c, s = math.cos(heading), math.sin(heading)
        found = None
        for name, p in self.places.items():
            d = p + (0, 0, STONE[2] / 2) - tip
            along, across = abs(d[0] * c + d[1] * s), abs(-d[0] * s + d[1] * c)
            gap = math.hypot(d[0], d[1])
            if found is None or gap < found[1]:
                found = name, gap, along < (FINGER + STONE[0]) / 2 - 0.004 and across < (self._open - STONE[1]) / 2 and abs(d[2]) < 0.02
        if found is None or tip[2] - self.places[found[0]][2] > 0.1:  # kol havadayken kapanması olağandır
            return
        name, gap, inside = found
        if inside:
            self.held = name
            self._say("info", f"Simülasyon: tutucu {name} taşını kavradı, sapma {gap * 1000:.0f} mm.")
        else:
            self._say("warning", f"Simülasyon: tutucu boş kapandı, en yakın taş {gap * 100:.1f} cm uzakta.")

    def _release(self, tip: np.ndarray, world: np.ndarray) -> None:
        name, self.held = self.held, None
        off = math.hypot(tip[0] - DROP[0], tip[1] - DROP[1])
        if off < MOUTH and tip[2] > DROP[2] - 0.03:
            self.places.pop(name)
            if self.remover.service_is_ready():
                self.remover.call_async(DeleteEntity.Request(entity=Entity(name=f"numune_{name}", type=Entity.MODEL)))
            self._say("info", f"Simülasyon: {name} taşı tüpe düştü.")
            return
        floor = self.places[name][2]
        self.places[name] = np.array([world[0], world[1], floor])
        self._put(name, self.places[name] + (0, 0, STONE[2] / 2))
        self._say("warning", f"Simülasyon: {name} taşı tüpün {off * 100:.0f} cm uzağına düştü.")

    def _put(self, name: str, at: np.ndarray):
        if not self.mover.service_is_ready():
            return None
        pose = Pose()
        pose.position.x, pose.position.y, pose.position.z = map(float, at)
        return self.mover.call_async(SetEntityPose.Request(entity=Entity(name=f"numune_{name}", type=Entity.MODEL), pose=pose))

    def _say(self, level: str, text: str) -> None:
        self.pub_event.publish(String(data=json.dumps({"level": level, "text": text, "source": "GAZEBO"}, ensure_ascii=False)))
        self.get_logger().info(text)


def main() -> None:
    rclpy.init()
    node = StoneNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()
