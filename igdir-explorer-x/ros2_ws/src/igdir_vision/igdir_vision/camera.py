"""Tek kamera: görüntüyü JPEG olarak yayınlar. İzleyen yokken kamera kapalıdır.

`aygit` /dev/video0 gibi bir yol ya da Gazebo'nun görüntü konusudur (/gz/...).
"""

from __future__ import annotations

import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CompressedImage, Image

from igdir.robot.mjpeg import Camera

from .util import VisionNode, run, to_bgr, to_jpeg


class CameraNode(VisionNode):
    def __init__(self) -> None:
        super().__init__("kamera")
        self.device = self.declare_parameter("aygit", "/dev/video0").value
        topic = self.declare_parameter("konu", "/camera/image_raw/compressed").value
        size = self.declare_parameter("genislik", 1280).value, self.declare_parameter("yukseklik", 720).value
        self.rate = float(self.declare_parameter("hiz", 15.0).value)
        self.frame = self.declare_parameter("eksen", "kamera_on_optik").value
        self.pub = self.create_publisher(CompressedImage, topic, 1)
        self.sim = self.device.startswith("/gz/")
        self.camera = None if self.sim else Camera(self.device, *size, self.rate)
        self._sub = None

    def _relay(self, m: Image) -> None:
        self.pub.publish(to_jpeg(to_bgr(m), m.header.stamp, self.frame))

    def work(self) -> None:
        count, error, due = 0, None, 0.0
        while rclpy.ok():
            watched = self.pub.get_subscription_count() > 0
            if self.sim:
                if watched and self._sub is None:
                    self._sub = self.create_subscription(Image, self.device, self._relay, qos_profile_sensor_data)
                elif not watched and self._sub is not None:
                    self.destroy_subscription(self._sub)
                    self._sub = None
                time.sleep(0.5)
                continue
            assert self.camera
            (self.camera.want.set if watched else self.camera.want.clear)()
            if self.camera.error != error:
                error = self.camera.error
                self.report(error, f"{self.device} çalışıyor")
            if not watched:
                time.sleep(0.2)
                continue
            if got := self.camera.wait(count):
                count = got[0]
                if time.monotonic() < due:  # kamera istenenden hızlı veriyorsa ara kareler atlanır
                    continue
                due = max(due + 1 / self.rate, time.monotonic() - 1 / self.rate)
                m = CompressedImage(format="jpeg", data=got[1])
                m.header.stamp, m.header.frame_id = self.get_clock().now().to_msg(), self.frame
                self.pub.publish(m)


def main() -> None:
    run(CameraNode)
