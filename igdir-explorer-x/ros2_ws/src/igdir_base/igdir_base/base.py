"""Donanım düğümü: kontrol kartları ile ROS arasındaki tek kapı.

`kaynak` parametresi rover'ın nereden geldiğini seçer:
  donanim  USB'ye takılı iki ESP32 (varsayılan)
  sanal    bilgisayarda çalışan kart yazılımı, `igdir.robot.virtual`
  gazebo   simülasyondaki rover, `igdir_base.gazebo`

Hız önceliği `igdir.robot.arbiter` içindedir. `/cmd_vel` operatörün, `/cmd_vel_auto` navigasyonun komutudur. Ölçülmeyen
değer yayınlanmaz: kart takılı değilse ilgili konu susar, nedeni `/diagnostics` içinde yazar.
"""

from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path

import psutil
import rclpy
from action_msgs.srv import CancelGoal
from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from geometry_msgs.msg import PoseStamped, Twist
from nav_msgs.msg import Odometry as OdometryMsg
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.event_handler import PublisherEventCallbacks
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from rclpy.time import Time
from sensor_msgs.msg import BatteryState, Imu, JointState, NavSatFix, NavSatStatus, Range
from std_msgs.msg import Bool, Float32, Float32MultiArray, String
from tf2_ros import Buffer, TransformException, TransformListener

from igdir.core.energy import charge_from_voltage
from igdir.core.spec import SPEC, WHEEL_NAMES
from igdir.robot import config
from igdir.robot import protocol as p
from igdir.robot.arbiter import Arbiter
from igdir.robot.collect import fold
from igdir.robot.link import LinkError, candidates, find
from igdir.robot.odometry import Odometry
from igdir.robot.rover import FLAGS, Rover, attitude, flag_text

LATCHED = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
JOINT_NAME = {j["id"]: j["joint"] for j in SPEC["servos"]["joints"]}
JOINT_ID = {v: k for k, v in JOINT_NAME.items()}
FOLDED = {JOINT_NAME[k]: v for k, v in fold().items() if k != "tutucu"}
SUSPENSION = ["rocker_sol", "rocker_sag", "bogie_sol", "bogie_sag"]
SONAR_MIN, SONAR_MAX = 0.2, SPEC["sensors"]["ultrasonic"]["range"]
G = 9.80665
#: Motoru ilgilendirmeyen bayraklar hata değil uyarı sayılır
SERIOUS = p.Flag.STALL_FRONT | p.Flag.STALL_MIDDLE | p.Flag.STALL_REAR | p.Flag.LOW_BATTERY | p.Flag.NO_CURRENT | p.Flag.ENCODER


def to_ros(id: str, value: float) -> float:
    """Eklem değeri: kartta derece (tutucuda mm), ROS'ta radyan (tutucuda m)."""
    return value / 1000 if id == "tutucu" else math.radians(value)


def from_ros(id: str, value: float) -> float:
    return value * 1000 if id == "tutucu" else math.degrees(value)


def gravity(quat: list[float]) -> list[float]:
    """Dünya ekseninde yukarı bakan 1 g'nin gövde eksenindeki karşılığı."""
    w, x, y, z = quat
    return [2 * (x * z - w * y) * G, 2 * (y * z + w * x) * G, (1 - 2 * (x * x + y * y)) * G]


def computer_temperature() -> float:
    try:
        return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    except (OSError, ValueError):
        return math.nan


class Base(Node):
    def __init__(self) -> None:
        super().__init__("igdir_base")
        self.kind = self.declare_parameter("kaynak", "donanim").value
        self.cfg = config.load()
        self.virtual = None
        self._notes: list[str] = []
        self._closing = threading.Event()
        if self.kind == "gazebo":
            from .gazebo import GazeboRover

            self.rover = GazeboRover(self, self.cfg)
            self.now = self.rover.now  # simülasyon gerçek zamandan yavaş akabilir
        elif self.kind in ("donanim", "sanal"):
            if self.kind == "sanal":
                from igdir.robot.virtual import Virtual

                self.virtual = Virtual()
            self.rover = Rover([], self.cfg)
            self.now = time.monotonic  # saat ağdan düzeltilince geriye sıçrayabilir
            threading.Thread(target=self._seek, name="kart arama", daemon=True).start()
        else:
            raise ValueError(f"Bilinmeyen kaynak: {self.kind} (donanim, sanal ya da gazebo)")

        self.arbiter = Arbiter()
        self.odometry = Odometry(self.cfg.wheel_radius, self.cfg.track_effective)
        self._tick_at: float | None = None
        self.failure: Exception | None = None
        self._charge: float | None = None
        self._drill_until = 0.0
        self._estop: bool | None = None
        self._folded: bool | None = None
        self._source = ""
        self._seen: dict[str, set[str]] = {}

        # Karttan yanıt bekleyen komutlar ayrı grupta çalışır, 50 Hz döngüsünü bekletmez
        slow = MutuallyExclusiveCallbackGroup()
        sub = self.create_subscription
        sub(Twist, "/cmd_vel", lambda m: self.arbiter.manual(m.linear.x, m.angular.z, self.now()), 1)
        sub(Twist, "/cmd_vel_auto", lambda m: self.arbiter.auto(m.linear.x, m.angular.z, self.now()), 1)
        sub(Bool, "/operator/link", lambda m: self.arbiter.link(m.data, self.now()), 1)
        sub(Bool, "/estop_request", self._on_estop, 5, callback_group=slow)
        sub(JointState, "/arm/command", self._on_joints, 5, callback_group=slow)
        sub(JointState, "/mast/command", self._on_joints, 5, callback_group=slow)
        sub(Float32, "/drill", self._on_drill, 1, callback_group=slow)
        sub(Float32, "/light", lambda m: self._output("isik", m.data), 1, callback_group=slow)

        # Varsayılan yayıncı olayları kapalıdır: rclpy her mesajda hepsini baştan tarar ve işlemciyi boşuna yorar
        quiet = PublisherEventCallbacks(use_default_callbacks=False)

        def pub(kind: type, topic: str, qos: int | QoSProfile):
            return self.create_publisher(kind, topic, qos, event_callbacks=quiet)

        self.pub_joints = pub(JointState, "/joint_states", 10)
        self.pub_odom = pub(OdometryMsg, "/odom", 10)
        self.pub_imu = pub(Imu, "/imu/data", 10)
        self.pub_battery = pub(BatteryState, "/battery_state", 5)
        self.pub_used = pub(Float32, "/battery/used_wh", 5)
        self.pub_current = pub(Float32MultiArray, "/motors/current", 5)
        self.pub_fix = pub(NavSatFix, "/fix", 5)
        self.pub_range = {n: pub(Range, f"/ultrasonic/{n}", 5) for n in SPEC["geometry"]["ultrasonic"]}
        self.pub_estop = pub(Bool, "/estop", LATCHED)
        self.pub_folded = pub(Bool, "/arm/folded", LATCHED)
        self.pub_stats = pub(Float32MultiArray, "/system/stats", 5)
        self.pub_source = pub(String, "/robot/source", LATCHED)
        self.pub_diag = pub(DiagnosticArray, "/diagnostics", 5)
        self.pub_pose = pub(PoseStamped, "/robot/pose", 5)
        self.pub_event = pub(String, "/events", 20)
        self.pub_interrupt = pub(String, "/autonomy/interrupted", 5)
        self.cancel = self.create_client(CancelGoal, "/navigate_to_pose/_action/cancel_goal")
        self.tf = Buffer()
        self.tf_listener: TransformListener | None = None

        self.create_timer(0.25, self._drill_guard, callback_group=slow)
        self.pub_source.publish(String(data=self.kind))
        psutil.cpu_percent()
        self._loop = threading.Thread(target=self._run, name="döngü", daemon=True)
        self._loop.start()

    def _run(self) -> None:
        """Ölçüm ve sürüş döngüsü. ROS zamanlayıcısı değil ayrı iş parçacığıdır: mesajlar yoğunken de hızı düşmez."""
        jobs = [(0.02, self._drive), (0.05, self._joints), (0.2, self._slow), (1.0, self._status)]
        if self.kind == "gazebo":
            jobs.append((0.05, self.rover.tick))
        due, last = [0.0] * len(jobs), 0.0
        try:
            while not self._closing.is_set():
                now = self.now()
                if self.kind == "gazebo" and now == last:  # simülasyon henüz ilerlemedi
                    self._closing.wait(0.004)
                    continue
                if now < last:  # simülasyon baştan başladı
                    due = [now] * len(jobs)
                last = now
                for i, (period, job) in enumerate(jobs):
                    if now >= due[i]:
                        due[i] = max(due[i] + period, now + period / 2)
                        job()
                self._closing.wait(max(min(due) - self.now(), 0.001))
        except Exception as e:  # döngüsüz düğüm çalışıyor görünmesin: kapanır, launch yeniden başlatır
            if rclpy.ok():
                self.failure = e
                rclpy.try_shutdown()

    # ---------------------------------------------------------------- kartlar

    def _seek(self) -> None:
        """Eksik kartı arar. Kablosu çıkan kart yeniden takılınca düğümü yeniden başlatmak gerekmez."""
        while not self._closing.is_set():
            missing = self.rover.missing()
            if missing:
                ports = self.virtual.ports if self.virtual else self.cfg.boards or candidates()
                used = {b.port for b in self.rover.boards.values() if not b.lost}
                links, notes = find([x for x in ports if x not in used]) if set(ports) - used else ([], [])
                for link in links:
                    if link.side in missing:
                        self.rover.attach(link)
                        missing.remove(link.side)
                        self.event("success", f"{link.side.label.capitalize()} kart bağlandı: {link.port}", "KART")
                    else:
                        notes.append(f"{link.port}: iki kart da kendini {link.side.label if link.side is not None else 'tanımsız'} olarak bildiriyor. Birine öteki tarafın yazılımını yükleyin.")
                        link.close()
                notes += [f"{s.label.capitalize()} kart takılı değil." for s in missing]
                for n in notes:
                    if n not in self._notes:
                        self.event("warning", n, "KART")
                self._notes = notes
            self._closing.wait(2.0)

    def stamp(self):
        """Mesajlara yazılan zaman: simülasyonda simülasyonun, rover'da bilgisayarın saati."""
        return self.rover.stamp if self.kind == "gazebo" else self.get_clock().now().to_msg()

    def event(self, level: str, text: str, source: str) -> None:
        self.pub_event.publish(String(data=json.dumps({"level": level, "text": text, "source": source}, ensure_ascii=False)))
        if level in ("info", "success"):
            self.get_logger().info(text)
        else:
            self.get_logger().warning(text)

    # ---------------------------------------------------------------- komutlar

    def _on_estop(self, m: Bool) -> None:
        try:
            self.rover.estop(m.data)
            self.event("critical" if m.data else "success", "Acil durdurma etkin." if m.data else "Acil durdurma kaldırıldı.", "GÜVENLİK")
        except LinkError as e:
            self.event("critical", str(e), "GÜVENLİK")

    def _on_joints(self, m: JointState) -> None:
        unknown = [n for n in m.name if n not in JOINT_ID]
        if unknown or len(m.name) != len(m.position) or not all(map(math.isfinite, m.position)):
            self.event("warning", f"Eklem komutu geçersiz: {', '.join(unknown) or 'ad ve konum sayısı tutmuyor'}", "KOL")
            return
        try:
            r = self.rover.joints({JOINT_ID[n]: from_ros(JOINT_ID[n], x) for n, x in zip(m.name, m.position)})
            if r != p.Result.OK:
                self.event("warning", f"Eklem komutu reddedildi: {r.text}", "KOL")
        except LinkError as e:
            self.event("warning", str(e), "KOL")

    def _output(self, id: str, level: float) -> None:
        try:
            r = self.rover.output(id, round(min(max(level, 0.0), 1.0) * 100))
            if r != p.Result.OK:
                self.event("warning", f"{'Matkap' if id == 'matkap' else 'Işık'}: {r.text}", "KOL")
        except LinkError as e:
            self.event("warning", str(e), "KOL")

    def _on_drill(self, m: Float32) -> None:
        self._drill_until = self.now() + 1.0 if m.data > 0 else 0.0
        self._output("matkap", m.data)

    def _drill_guard(self) -> None:
        """Matkap komutu yenilenmezse kapanır: komutu veren düğüm çökerse matkap dönmeye devam etmez."""
        if self._drill_until and self.now() > self._drill_until:
            self._drill_until = 0.0
            self._output("matkap", 0.0)

    # ---------------------------------------------------------------- 50 Hz

    def _drive(self) -> None:
        now = self.now()
        dt, self._tick_at = now - self._tick_at if self._tick_at is not None else 0.0, now
        imu = self.rover.imu()
        tilt = max(map(abs, attitude(imu["quat"])[:2])) if imu else 0.0
        flags = self.rover.flags()
        stopped = any(f & p.Flag.ESTOP for f in flags.values()) if flags else None
        v, w = self.arbiter.output(now, bool(stopped), tilt)
        self.rover.drive(v, w)
        if reason := self.arbiter.interrupted():
            self.pub_interrupt.publish(String(data=reason))
            self.event("warning", f"Otonom sürüş kesildi. {reason}", "GÜVENLİK")
            if self.cancel.service_is_ready():
                self.cancel.call_async(CancelGoal.Request())  # boş istek bütün hedefleri iptal eder
        if stopped is not None and stopped != self._estop:
            self._estop = stopped
            self.pub_estop.publish(Bool(data=stopped))
        elif stopped is None:
            self._estop = None

        stamp = self.stamp()
        wheels = self.rover.wheels_now()
        if self.odometry.update([x and x.angle for x in wheels], dt, [x and x.speed for x in wheels]):
            o, m = self.odometry, OdometryMsg()
            m.header.stamp, m.header.frame_id, m.child_frame_id = stamp, "odom", "base_footprint"
            m.pose.pose.position.x, m.pose.pose.position.y = o.x, o.y
            m.pose.pose.orientation.z, m.pose.pose.orientation.w = math.sin(o.yaw / 2), math.cos(o.yaw / 2)
            m.twist.twist.linear.x, m.twist.twist.angular.z = o.v, o.w
            # Teker odometrisinde dönüş kayma yüzünden zayıftır; EKF yönü IMU'dan alır
            for i, c in ((0, 0.02), (7, 0.02), (14, 1e6), (21, 1e6), (28, 1e6), (35, 0.2)):
                m.pose.covariance[i] = c
            for i, c in ((0, 0.0025), (7, 0.0025), (14, 1e6), (21, 1e6), (28, 1e6), (35, 0.05)):
                m.twist.covariance[i] = c
            self.pub_odom.publish(m)
        if imu:
            m, q = Imu(), imu["quat"]
            m.header.stamp, m.header.frame_id = stamp, "imu_link"
            m.orientation.w, m.orientation.x, m.orientation.y, m.orientation.z = q
            m.angular_velocity.x, m.angular_velocity.y, m.angular_velocity.z = imu["gyro"]
            up = gravity(q)
            m.linear_acceleration.x, m.linear_acceleration.y, m.linear_acceleration.z = (a + b for a, b in zip(imu["accel"], up))
            for i in (0, 4, 8):
                m.orientation_covariance[i], m.angular_velocity_covariance[i], m.linear_acceleration_covariance[i] = 0.003, 0.0004, 0.05
            self.pub_imu.publish(m)

    # ---------------------------------------------------------------- 20 Hz

    def _joints(self) -> None:
        m = JointState()
        m.header.stamp = self.stamp()
        for name, x in zip(WHEEL_NAMES, self.rover.wheels_now()):
            if x:
                m.name.append(f"teker_{name}")
                m.position.append(x.angle)
                m.velocity.append(x.speed)
        if arm := self.rover.arm():
            for id, value in arm["pos"].items():
                m.name.append(JOINT_NAME[id])
                m.position.append(to_ros(id, value))
                m.velocity.append(0.0)
            # Açık kol kameranın önüne girer; stereo tarama kolu engel saymasın diye bu bilgiyi dinler
            folded = all(abs(arm["pos"][JOINT_ID[n]] - v) < 5 for n, v in FOLDED.items())
            if folded != self._folded:
                self._folded = folded
                self.pub_folded.publish(Bool(data=folded))
        if angles := self.rover.suspension():
            for name, a in angles.items():
                m.name.append(name)
                m.position.append(a)
                m.velocity.append(0.0)
        if m.name:
            self.pub_joints.publish(m)

    # ---------------------------------------------------------------- 5 Hz

    def _slow(self) -> None:
        stamp = self.stamp()
        for name, d in self.rover.ranges().items():
            if d is None:
                continue
            m = Range(radiation_type=Range.ULTRASOUND, field_of_view=0.52, min_range=SONAR_MIN, max_range=SONAR_MAX)
            m.header.stamp, m.header.frame_id = stamp, f"ultrasonik_{name}_link"
            m.range = min(d, SONAR_MAX)  # yankı yoksa en uzun ölçüm yayınlanır, harita katmanı o koniyi temizler
            self.pub_range[name].publish(m)
        wheels = self.rover.wheels_now()
        if any(wheels):
            self.pub_current.publish(Float32MultiArray(data=[x.current if x else math.nan for x in wheels]))
        if b := self.rover.battery():
            level = charge_from_voltage(b["voltage"], b["current"])
            self._charge = level if self._charge is None else self._charge + (level - self._charge) * 0.02
            m = BatteryState(voltage=b["voltage"], current=-b["current"], percentage=self._charge, temperature=math.nan, charge=math.nan, capacity=math.nan, present=True)
            m.header.stamp = stamp
            m.design_capacity = SPEC["battery"]["capacity_ah"]
            m.power_supply_status = BatteryState.POWER_SUPPLY_STATUS_DISCHARGING
            m.power_supply_technology = BatteryState.POWER_SUPPLY_TECHNOLOGY_LIPO
            self.pub_battery.publish(m)
            self.pub_used.publish(Float32(data=b["energy_wh"]))
        else:
            self._charge = None
        if not self.tf_listener:
            return
        try:
            found = self.tf.lookup_transform("map", "base_footprint", Time())
            t, m = found.transform, PoseStamped()
            m.header.stamp, m.header.frame_id = found.header.stamp, "map"  # ölçümün kendi zamanı: platform bunu odometriyle eşleştirir
            m.pose.position.x, m.pose.position.y, m.pose.orientation = t.translation.x, t.translation.y, t.rotation
            self.pub_pose.publish(m)
        except TransformException:
            pass  # rover haritada henüz konumlanmadı

    # ---------------------------------------------------------------- 1 Hz

    def _status(self) -> None:
        stamp = self.stamp()
        if self._estop is not None:
            self.pub_estop.publish(Bool(data=self._estop))
        # Dönüşümler yoğun bir konudur, yalnız harita varken (SLAM ya da navigasyon) dinlenir
        mapped = self.count_publishers("/map") > 0
        if mapped and not self.tf_listener:
            self.tf_listener = TransformListener(self.tf, self)
        elif not mapped and self.tf_listener:
            self.tf_listener.unregister()
            self.tf_listener = None
            self.tf.clear()
        self.pub_stats.publish(Float32MultiArray(data=[psutil.cpu_percent(), psutil.virtual_memory().percent, computer_temperature()]))
        fix = self.rover.gnss()
        if fix and fix.quality and fix.lat is not None and fix.lon is not None:
            m = NavSatFix(latitude=fix.lat, longitude=fix.lon, altitude=fix.alt if fix.alt is not None else math.nan)
            m.header.stamp, m.header.frame_id = stamp, "gnss_link"
            m.status = NavSatStatus(status=NavSatStatus.STATUS_FIX, service=NavSatStatus.SERVICE_GPS)
            if fix.hdop:
                var = (fix.hdop * 2.5) ** 2
                m.position_covariance = [var, 0.0, 0.0, 0.0, var, 0.0, 0.0, 0.0, var * 4]
                m.position_covariance_type = NavSatFix.COVARIANCE_TYPE_APPROXIMATED
            self.pub_fix.publish(m)
        if self.kind != "gazebo":
            # Süspansiyon açısını ölçen sensör yok. RViz tekerleri çizebilsin diye düz zemin duruşu verilir
            still = JointState(name=SUSPENSION, position=[0.0] * 4)
            still.header.stamp = stamp
            self.pub_joints.publish(still)
        self._diagnostics(stamp)

    def _diagnostics(self, stamp) -> None:
        out = DiagnosticArray()
        out.header.stamp = stamp

        def add(name: str, level: bytes, message: str, **values: object) -> None:
            out.status.append(DiagnosticStatus(name=name, level=level, message=message, hardware_id="igdir", values=[KeyValue(key=k, value=str(v)) for k, v in values.items()]))

        ok, warn, error = DiagnosticStatus.OK, DiagnosticStatus.WARN, DiagnosticStatus.ERROR
        flags = self.rover.flags()
        for side, link in self.rover.boards.items():
            name, f = f"{side.label.capitalize()} kart", flags.get(side)
            text = flag_text(f) if f is not None else []
            if link.lost:
                add(name, error, "bağlantı koptu", port=link.port)
            elif f is None:
                add(name, error, "durum verisi gelmiyor", port=link.port)
            else:
                add(name, error if f & SERIOUS else warn if text else ok, ", ".join(text) or "çalışıyor", port=link.port)
            # Yeni çıkan sorun bir kez olay olarak da bildirilir
            for t in set(text) - self._seen.get(name, set()):
                if t != FLAGS[p.Flag.LIMITED]:
                    self.event("critical" if f & SERIOUS else "warning", f"{name}: {t}", "KART")
            self._seen[name] = set(text)
        for n in self._notes:
            add("Kart arama", error, n)
        if imu := self.rover.imu():
            low = [k for k, v in imu["calib"].items() if v < 2 and k != "pusula"]
            add("IMU", warn if low else ok, f"kalibrasyon düşük: {', '.join(low)}" if low else "çalışıyor", **imu["calib"], sicaklik=imu["temp"])
        add("Sürüş", ok, self.arbiter.source)
        self.pub_diag.publish(out)

    def close(self) -> None:
        self._closing.set()
        self._loop.join(timeout=1.0)
        self.rover.halt()
        time.sleep(0.1)
        self.rover.close()
        if self.virtual:
            self.virtual.close()


def main() -> None:
    rclpy.init()
    node = Base()
    executor = MultiThreadedExecutor(2)
    executor.add_node(node)
    try:
        executor.spin()
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.close()
        node.destroy_node()
        rclpy.try_shutdown()
    if node.failure:
        raise node.failure


if __name__ == "__main__":
    main()
