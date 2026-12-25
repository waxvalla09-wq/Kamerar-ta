"""Ön kamerada kaya ve numune alanı algılama (OpenCV DNN). Sonuç /detections konusunda JSON olarak yayınlanır.

Ağ simülasyon görüntüleriyle eğitildi. Gerçek arazide sonucu yalnız bilgi amaçlıdır; engelden kaçınma LiDAR, stereo ve
ultrasonik ölçümle yapılır, numunenin yeri `stereo` düğümünden gelir.
"""

from __future__ import annotations

import json
import time

import cv2
import numpy as np
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CompressedImage
from std_msgs.msg import String

from igdir.core.spec import SPEC
from igdir.core.vision import CameraView, Detector
from igdir.robot import config

from .util import VisionNode, run


class DetectorNode(VisionNode):
    def __init__(self) -> None:
        super().__init__("algilama")
        self.rate = float(self.declare_parameter("hiz", 2.0).value)
        front = SPEC["geometry"]["front_camera"]
        fov = float(self.declare_parameter("yatay_aci", config.load().camera_front_hfov).value)
        self.view = CameraView(hfov=fov, tilt=front["tilt_deg"], height=front["z"], forward=front["x"])
        self.detector = Detector()
        self.pub = self.create_publisher(String, "/detections", 5)
        self._frame: CompressedImage | None = None
        self.create_subscription(CompressedImage, "/camera/image_raw/compressed", lambda m: setattr(self, "_frame", m), qos_profile_sensor_data)

    def work(self) -> None:
        while rclpy.ok():
            t0, (m, self._frame) = time.monotonic(), (self._frame, None)
            if m is not None:
                image = cv2.imdecode(np.frombuffer(bytes(m.data), np.uint8), cv2.IMREAD_COLOR)
                if image is not None:
                    found = self.detector.detect(image, self.view) | {"t": m.header.stamp.sec + m.header.stamp.nanosec * 1e-9, "hfov": self.view.hfov}
                    self.pub.publish(String(data=json.dumps(found, ensure_ascii=False)))
            time.sleep(max(1 / self.rate - (time.monotonic() - t0), 0.02))


def main() -> None:
    run(DetectorNode)
