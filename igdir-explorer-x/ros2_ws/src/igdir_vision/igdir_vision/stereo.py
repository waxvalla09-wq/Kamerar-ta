"""Direkteki stereo kamera: alçak engel taraması, numune taşları ve kalibrasyon görüntüsü.

Yayınlar:
  /stereo/scan                       LiDAR'ın göremediği alçak engeller, 360 yönlü tarama biçiminde
  /stereo/distance                   görüntünün ortasındaki uzaklık (m), kalibrasyon denetimi için
  /stones                            zeminden rengiyle ayrılan taşlar, odom ekseninde (JSON)
  /stereo/left/image_raw/compressed  izleyen varsa sol gözün görüntüsü
  /stereo/{left,right}/image_raw     cameracalibrator bağlanınca iki gözün gri görüntüsü

`aygit` stereo kameranın yolu ya da "gazebo"dur. Gazebo'da derinlik doğrudan simülasyondan gelir, sonrası aynıdır.
Kalibrasyon yoksa derinlik hesaplanmaz, düğüm yalnız görüntü verir.
"""

from __future__ import annotations

import json
import math
import time

import cv2
import numpy as np
import rclpy
from rclpy.duration import Duration
from rclpy.qos import DurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import CameraInfo, CompressedImage, Image, LaserScan
from sensor_msgs.srv import SetCameraInfo
from std_msgs.msg import Bool, Float32, String
from tf2_ros import Buffer, TransformException, TransformListener

from igdir.robot import depth as dp
from igdir.robot.mjpeg import Camera
from igdir.robot.stones import find_stones

from .util import VisionNode, matrix, run, to_bgr, to_jpeg

FRAME = "stereo_sol_optik"


class StereoNode(VisionNode):
    def __init__(self) -> None:
        super().__init__("stereo")
        device = self.declare_parameter("aygit", "/dev/video2").value
        size = self.declare_parameter("genislik", 2560).value, self.declare_parameter("yukseklik", 720).value
        self.rate = float(self.declare_parameter("hiz", 5.0).value)
        self.sim = device == "gazebo"
        self.pub_scan = self.create_publisher(LaserScan, "/stereo/scan", qos_profile_sensor_data)
        self.pub_distance = self.create_publisher(Float32, "/stereo/distance", 5)
        self.pub_stones = self.create_publisher(String, "/stones", 5)
        self.pub_view = self.create_publisher(CompressedImage, "/stereo/left/image_raw/compressed", 1)
        self.tf = Buffer()
        self.tf_listener = TransformListener(self.tf, self)
        self.camera: Camera | None = None
        self.stereo: dp.Stereo | None = None
        self._warned = 0.0
        self._folded = True
        self.create_subscription(Bool, "/arm/folded", lambda m: setattr(self, "_folded", m.data), QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        if self.sim:
            self._parts: dict[str, Image] = {}
            self._info: CameraInfo | None = None
            self.create_subscription(Image, "/gz/derinlik/renk", lambda m: self._parts.__setitem__("renk", m), qos_profile_sensor_data)
            self.create_subscription(Image, "/gz/derinlik/derinlik", lambda m: self._parts.__setitem__("derinlik", m), qos_profile_sensor_data)
            self.create_subscription(CameraInfo, "/gz/derinlik/bilgi", lambda m: setattr(self, "_info", m), qos_profile_sensor_data)
            return
        self.camera = Camera(device, *size, 15.0)
        self.camera.want.set()
        self.pair = dp.load_calibration() or {}
        self._use_calibration()
        self.pub_raw = [self.create_publisher(Image, f"/stereo/{e}/image_raw", 2) for e in ("left", "right")]
        for eye in ("left", "right"):
            self.create_service(SetCameraInfo, f"/{eye}_camera/set_camera_info", lambda q, r, eye=eye: self._calibrate(eye, q, r))

    # ---------------------------------------------------------------- kalibrasyon

    def _use_calibration(self) -> None:
        if len(self.pair) < 2:
            self.get_logger().warning("Stereo kamera kalibre edilmemiş, derinlik hesaplanmıyor. Kılavuzun 13. adımına bakın.")
            return
        try:
            self.stereo = dp.Stereo(self.pair["left"], self.pair["right"])
            self.get_logger().info(f"Stereo kalibrasyonu yüklendi, iki göz arası {self.stereo.baseline * 1000:.1f} mm")
        except (ValueError, cv2.error) as e:
            self.get_logger().error(str(e))

    def _calibrate(self, eye: str, q: SetCameraInfo.Request, r: SetCameraInfo.Response) -> SetCameraInfo.Response:
        i = q.camera_info
        self.pair[eye] = dp.Calibration(i.width, i.height, np.reshape(i.k, (3, 3)), np.array(i.d), np.reshape(i.r, (3, 3)), np.reshape(i.p, (3, 4)))
        r.success, r.status_message = True, "Kaydedildi"
        if len(self.pair) == 2:
            r.status_message = f"Kaydedildi: {dp.save_calibration(self.pair)}"
            self._use_calibration()
        return r

    # ---------------------------------------------------------------- döngü

    def work(self) -> None:
        count, error, period = 0, None, 1 / self.rate
        last = None
        while rclpy.ok():
            t0 = time.monotonic()
            if self.sim:
                color, depth, info = self._parts.get("renk"), self._parts.get("derinlik"), self._info
                if color and depth and info and color.header.stamp == depth.header.stamp and color.header.stamp != last:
                    last = color.header.stamp
                    d = np.frombuffer(depth.data, np.float32).reshape(depth.height, depth.width)
                    image = to_bgr(color)
                    if self.pub_view.get_subscription_count():
                        self.pub_view.publish(to_jpeg(image, last, FRAME))
                    self._process(image, np.where(np.isfinite(d), d, np.nan), info.k[0], (info.k[2], info.k[5]), last)
                time.sleep(0.02)
                continue
            assert self.camera
            if self.camera.error != error:
                error = self.camera.error
                self.report(error, "Stereo kamera çalışıyor")
            got = self.camera.wait(count)
            if not got:
                continue
            count, stamp = got[0], self.get_clock().now().to_msg()
            watched, wanted = self.pub_view.get_subscription_count() > 0, any(p.get_subscription_count() for p in self.pub_raw)
            if self.stereo or watched or wanted:
                both = cv2.imdecode(np.frombuffer(got[1], np.uint8), cv2.IMREAD_COLOR)
                if both is not None:
                    half = both.shape[1] // 2
                    left, right = both[:, :half], both[:, half:]
                    if watched:
                        self.pub_view.publish(to_jpeg(left, stamp, FRAME, 75))
                    if wanted:
                        self._raw(left, right, stamp)
                    if self.stereo:
                        s = self.stereo
                        self._process(s.rectify(left), s.depth(left, right), s.f, s.c, stamp)
            time.sleep(max(period - (time.monotonic() - t0), 0.0))

    def _raw(self, left: np.ndarray, right: np.ndarray, stamp) -> None:
        """Gri gönderilir: renkli iki kare Wi-Fi'a sığmaz, kalibrasyon da rengi kullanmaz."""
        for pub, eye, image in zip(self.pub_raw, ("sol", "sag"), (left, right)):
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            m = Image(height=gray.shape[0], width=gray.shape[1], encoding="mono8", step=gray.shape[1], data=gray.tobytes())
            m.header.stamp, m.header.frame_id = stamp, f"stereo_{eye}_optik"
            pub.publish(m)

    def _process(self, image: np.ndarray, depth: np.ndarray, f: float, c: tuple[float, float], stamp) -> None:
        h, w = depth.shape
        middle = depth[int(h * 0.45) : int(h * 0.55), int(w * 0.45) : int(w * 0.55)]
        if np.isfinite(middle).mean() > 0.3:
            self.pub_distance.publish(Float32(data=float(np.nanmedian(middle))))
        try:
            wait = Duration(seconds=0.3)
            eye = matrix(self.tf.lookup_transform("base_footprint", FRAME, Time.from_msg(stamp), wait).transform)
            odom = matrix(self.tf.lookup_transform("odom", "base_footprint", Time.from_msg(stamp), wait).transform)
        except TransformException as e:
            if time.monotonic() - self._warned > 10:
                self._warned = time.monotonic()
                self.get_logger().warning(f"Dönüşüm bekleniyor: {e}")
            return
        if self._folded:  # açık kol engel gibi görünür
            self._scan(depth, f, c, eye, stamp)
        rows = []
        for s in find_stones(image, f, c, eye):
            q = odom @ (s.x, s.y, 0.0, 1.0)
            rows.append({"x": round(float(q[0]), 3), "y": round(float(q[1]), 3), "size": round(s.size, 3), "color": s.color})
        self.pub_stones.publish(String(data=json.dumps({"t": stamp.sec + stamp.nanosec * 1e-9, "frame": "odom", "stones": rows})))

    def _scan(self, depth: np.ndarray, f: float, c: tuple[float, float], eye: np.ndarray, stamp) -> None:
        m = LaserScan(angle_min=-math.pi, angle_max=math.pi - 2 * math.pi / dp.BINS, angle_increment=2 * math.pi / dp.BINS, range_min=0.05, range_max=dp.REACH)
        m.header.stamp, m.header.frame_id = stamp, "base_footprint"
        # Işın her dilimin ortasını gösterir
        m.angle_min += math.pi / dp.BINS
        m.angle_max += math.pi / dp.BINS
        m.ranges = dp.scan(dp.cloud(depth, f, c) @ eye[:3, :3].T + eye[:3, 3]).tolist()
        self.pub_scan.publish(m)


def main() -> None:
    run(StereoNode)
