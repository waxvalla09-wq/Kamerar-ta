"""Direk kamerasını bir yöne çevirir ve kapanır.

    ros2 run igdir_vision look --ros-args -p donus:=0.0 -p egim:=-20.0
"""

from __future__ import annotations

import math
import time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState


def main() -> None:
    rclpy.init()
    node = Node("direk_bakisi")
    pan, tilt = (math.radians(float(node.declare_parameter(n, d).value)) for n, d in (("donus", 0.0), ("egim", -20.0)))
    pub = node.create_publisher(JointState, "/mast/command", 1)
    end = time.monotonic() + 30
    try:
        while rclpy.ok() and not pub.get_subscription_count():
            if time.monotonic() > end:
                node.get_logger().warning("Direk komutunu dinleyen düğüm yok. rover.launch.py çalışıyor mu?")
                return
            time.sleep(0.2)
        pub.publish(JointState(name=["mast_pan", "mast_tilt"], position=[pan, tilt]))
        time.sleep(0.5)  # mesaj gitmeden süreç kapanmasın
    except KeyboardInterrupt:
        pass
    finally:
        rclpy.try_shutdown()
