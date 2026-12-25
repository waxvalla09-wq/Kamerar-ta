"""Görüntü düğümlerinin ortak parçaları."""

from __future__ import annotations

import threading
from collections.abc import Callable

import cv2
import numpy as np
import rclpy
from geometry_msgs.msg import Transform
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import CompressedImage, Image


def matrix(t: Transform) -> np.ndarray:
    """4x4 dönüşüm."""
    x, y, z, w = t.rotation.x, t.rotation.y, t.rotation.z, t.rotation.w
    out = np.eye(4)
    out[:3, :3] = [[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]
    out[:3, 3] = t.translation.x, t.translation.y, t.translation.z
    return out


def to_bgr(m: Image) -> np.ndarray:
    a = np.frombuffer(m.data, np.uint8).reshape(m.height, m.step)[:, : m.width * 3].reshape(m.height, m.width, 3)
    return a[..., ::-1] if m.encoding == "rgb8" else a


def to_jpeg(image: np.ndarray, stamp, frame: str, quality: int = 80) -> CompressedImage:
    m = CompressedImage(format="jpeg", data=cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes())
    m.header.stamp, m.header.frame_id = stamp, frame
    return m


class VisionNode(Node):
    """Görüntü döngüsü `work` içinde dönen düğüm."""

    def work(self) -> None:
        raise NotImplementedError

    def report(self, error: str | None, fine: str) -> None:
        if error:
            self.get_logger().warning(error)
        else:
            self.get_logger().info(fine)


def run(make: Callable[[], VisionNode]) -> None:
    """ROS çağrıları arka planda döner, düğümün `work` döngüsü ana iş parçacığında çalışır."""
    rclpy.init()
    node = make()
    executor = MultiThreadedExecutor(2)
    executor.add_node(node)

    def spin() -> None:
        try:
            executor.spin()
        except ExternalShutdownException:
            pass

    thread = threading.Thread(target=spin, daemon=True)
    thread.start()
    try:
        node.work()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        rclpy.try_shutdown()
        thread.join(timeout=2.0)
