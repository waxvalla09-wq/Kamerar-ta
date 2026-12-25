"""Numune alma eylemi: `/collect_sample` (igdir_interfaces/action/CollectSample).

Hareketin duruşları `igdir.robot.collect` içindedir. Düğüm hedefi gövde eksenine çevirir, duruşları sırayla gönderir ve
her birine varılmasını bekler. Servolarda geri bildirim olmadığı için "varıldı", kartın gönderdiği açının hedefe ulaşması
demektir. Tutucunun numuneyi gerçekten kavradığını ölçen bir sensör yoktur.

Süreler `/joint_states` mesajlarının zamanıyla ölçülür; yavaş akan simülasyonda da matkap gerektiği kadar döner.
"""

from __future__ import annotations

import math
import time
from collections.abc import Iterator
from contextlib import contextmanager

import rclpy
import tf2_geometry_msgs
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.duration import Duration
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.time import Time
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool, Float32
from tf2_ros import Buffer, TransformException, TransformListener

from igdir.core.arm import Unreachable
from igdir.core.spec import SPEC
from igdir.robot.collect import fold, plan
from igdir_interfaces.action import CollectSample

NAME = {j["id"]: j["joint"] for j in SPEC["servos"]["joints"]}
MOVE_LIMIT_S = 15.0
SILENCE_S = 2.0


class Interrupted(Exception):
    """Hareket yarıda kesildi. Metni eylemin sonucuna yazılır."""


def ros(id: str, value: float) -> float:
    return value / 1000 if id == "tutucu" else math.radians(value)


class Arm(Node):
    def __init__(self) -> None:
        super().__init__("igdir_arm")
        self.group = group = ReentrantCallbackGroup()
        self._now: dict[str, float] = {}
        self._stamp = 0.0
        self._heard = 0.0
        self._estop = False
        self._busy = False
        self.pub = self.create_publisher(JointState, "/arm/command", 5)
        self.drill = self.create_publisher(Float32, "/drill", 1)
        self.create_subscription(Bool, "/estop", lambda m: setattr(self, "_estop", m.data), 5, callback_group=group)
        self.server = ActionServer(self, CollectSample, "/collect_sample", self._execute, callback_group=group, goal_callback=self._accept, cancel_callback=lambda _: CancelResponse.ACCEPT)

    def _on_joints(self, m: JointState) -> None:
        self._now.update(zip(m.name, m.position))
        self._stamp, self._heard = m.header.stamp.sec + m.header.stamp.nanosec * 1e-9, time.monotonic()

    @contextmanager
    def _listening(self) -> Iterator[Buffer]:
        """Eklem ve dönüşüm konuları yoğundur, yalnız numune alınırken dinlenir."""
        self._now.clear()
        self._heard = time.monotonic()
        tf = Buffer()
        joints = self.create_subscription(JointState, "/joint_states", self._on_joints, 5, callback_group=self.group)
        listener = TransformListener(tf, self)
        try:
            yield tf
        finally:
            listener.unregister()
            self.destroy_subscription(joints)

    def _accept(self, goal: CollectSample.Goal) -> GoalResponse:
        ok = not self._busy and 1 <= goal.tube <= 6
        return GoalResponse.ACCEPT if ok else GoalResponse.REJECT

    # ---------------------------------------------------------------- hareket

    def _pause(self, handle, seconds: float, drill: float) -> None:
        """Bekler. Bu sırada matkabı açık tutar, iptali ve acil durdurmayı izler."""
        end = self._stamp + seconds
        while True:
            if self._estop:
                raise Interrupted("Acil durdurma basıldı")
            if handle.is_cancel_requested:
                raise Interrupted("İptal edildi")
            if time.monotonic() - self._heard > SILENCE_S:
                raise Interrupted("Kol kartından veri gelmiyor")
            if drill:
                self.drill.publish(Float32(data=drill))
            if self._stamp >= end:
                return
            time.sleep(0.05)

    def _go(self, handle, joints: dict[str, float], drill: float) -> None:
        want = {NAME[i]: ros(i, v) for i, v in joints.items()}
        self.pub.publish(JointState(name=list(want), position=list(want.values())))
        end = self._stamp + MOVE_LIMIT_S
        while any(abs(self._now.get(n, math.inf) - v) > (0.001 if n == "kol_tutucu" else 0.01) for n, v in want.items()):
            if self._stamp > end:
                raise Interrupted("Kol istenen duruşa varamadı")
            self._pause(handle, 0.05, drill)

    def _execute(self, handle) -> CollectSample.Result:
        self._busy = True
        try:
            with self._listening() as tf:
                message = self._collect(handle, tf)
        except Interrupted as e:
            message = str(e)
        finally:
            self.drill.publish(Float32(data=0.0))
            self._busy = False
        if message:
            self.get_logger().warning(f"Numune alınamadı: {message}")
        if handle.is_cancel_requested:
            handle.canceled()
        elif message:
            handle.abort()
        else:
            handle.succeed()
        return CollectSample.Result(success=not message, message=message or "Numune tüpe bırakıldı")

    def _collect(self, handle, tf: Buffer) -> str | None:
        """Numuneyi alır. Sorun yoksa None, varsa nedenini döndürür."""
        g = handle.request
        try:
            t = tf.lookup_transform("base_footprint", g.target.header.frame_id or "base_footprint", Time(), Duration(seconds=2.0))
            point = tf2_geometry_msgs.do_transform_point(g.target, t).point
        except TransformException as e:
            return f"Hedefin yeri çevrilemedi: {e}"
        try:
            steps = plan(point.x, point.y, point.z, g.tube, g.drill)
        except Unreachable as e:
            return str(e)
        while not self._now:  # ilk eklem mesajı
            self._pause(handle, -1.0, 0.0)
            time.sleep(0.05)
        for i, s in enumerate(steps):
            handle.publish_feedback(CollectSample.Feedback(step=s.text, progress=i / len(steps)))
            try:
                self._go(handle, s.joints, s.drill)
                self._pause(handle, s.wait, s.drill)
            except Interrupted as e:
                if not self._estop:  # kol yerde ya da havada bırakılmaz, geri katlanır
                    self.pub.publish(JointState(name=[NAME[k] for k in fold()], position=[ros(k, v) for k, v in fold().items()]))
                return f"{s.text}: {e}"
        return None


def main() -> None:
    rclpy.init()
    node = Arm()
    executor = MultiThreadedExecutor(4)
    executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
