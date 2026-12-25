"""Gazebo'daki rover. `igdir.robot.rover.Rover` ile aynı arayüzü verir, bu yüzden öteki düğümler farkı görmez.

Teker, eklem, IMU, GNSS ve ultrasonik değerleri simülasyondan gelir. Gazebo'da batarya ve motor akımı yoktur; ikisi
platformun enerji modeliyle (`igdir.core.energy`) hesaplanır.

Zaman, IMU mesajlarının damgasından okunur. Simülasyon saati saniyede 250 mesajdır, dinlemek düğümü boşuna yorar.
"""

from __future__ import annotations

import math

import numpy as np
from builtin_interfaces.msg import Time
from rclpy.event_handler import PublisherEventCallbacks
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Imu, JointState, LaserScan, NavSatFix
from std_msgs.msg import Float64

from igdir.core.energy import Battery, MotorBank, drive_power, hotel_load, rolling_force
from igdir.core.spec import SPEC, WHEEL_NAMES
from igdir.core.world import REGOLITH, ROLLING
from igdir.robot import protocol as p
from igdir.robot.config import Config
from igdir.robot.nmea import Fix
from igdir.robot.odometry import Ramp
from igdir.robot.rover import JOINTS, MAX_WHEEL, Wheel, attitude

CRR = float(ROLLING[REGOLITH])  # platformun simülasyonundaki düz zeminle aynı direnç, enerji hesapları karşılaştırılabilsin
STEP = 0.05
G = 9.80665
HOME = {"taban": 0.0, "omuz": 0.0, "dirsek": 0.0, "bilek": 0.0, "donus": 0.0} | {
    i: float(j["home"]) for i, j in zip(("taban", "omuz", "dirsek", "bilek", "donus"), SPEC["arm"]["joints"])
}
LIMIT = {i: (j["min"], j["max"]) for i, j in zip(HOME, SPEC["arm"]["joints"])} | {
    "tutucu": (SPEC["arm"]["gripper"]["min_mm"], SPEC["arm"]["gripper"]["max_mm"]),
    "direk": (SPEC["mast"]["pan"]["min"], SPEC["mast"]["pan"]["max"]),
    "egim": (SPEC["mast"]["tilt"]["min"], SPEC["mast"]["tilt"]["max"]),
    "karusel": (-180, 180),
}


class GazeboRover:
    def __init__(self, node: Node, cfg: Config) -> None:
        self.node, self.config = node, cfg
        self.boards: dict = {}
        self.stamp: Time | None = None
        self._joint: dict[str, tuple[float, float]] = {}
        self._imu: Imu | None = None
        self._fix: NavSatFix | None = None
        self._range: dict[str, float] = {}
        self._at: dict[str, float] = {}
        self._want = (0.0, 0.0, 0.0)  # v, w, geçerlilik sonu
        self._ramp = Ramp()
        self._estop = False
        self._servo = HOME | {"tutucu": 0.0, "direk": 0.0, "egim": 0.0, "karusel": 0.0}
        self._goal = dict(self._servo)
        self._out = {"isik": 0, "matkap": 0}
        self._battery, self._motors = Battery(), MotorBank()

        sub = node.create_subscription
        sub(JointState, "/gz/eklemler", self._on_joints, qos_profile_sensor_data)
        sub(Imu, "/gz/imu", self._on_imu, qos_profile_sensor_data)
        sub(NavSatFix, "/gz/gnss", lambda m: self._keep("gnss", "_fix", m), qos_profile_sensor_data)
        for n in SPEC["geometry"]["ultrasonic"]:
            sub(LaserScan, f"/gz/ultrasonik_{n}", lambda m, n=n: self._on_range(n, m), qos_profile_sensor_data)
        quiet = PublisherEventCallbacks(use_default_callbacks=False)
        self._pub_wheel = [node.create_publisher(Float64, f"/gz/teker/{w}", 1, event_callbacks=quiet) for w in WHEEL_NAMES]
        names = [j["joint"] for j in JOINTS if j["id"] != "tutucu"] + ["parmak_sol", "parmak_sag"]
        self._pub_servo = {n: node.create_publisher(Float64, f"/gz/servo/{n}", 1, event_callbacks=quiet) for n in names}

    # ---- simülasyondan gelenler

    def now(self) -> float:
        return self.stamp.sec + self.stamp.nanosec * 1e-9 if self.stamp else 0.0

    def _on_imu(self, m: Imu) -> None:
        self.stamp = m.header.stamp
        self._keep("imu", "_imu", m)

    def _keep(self, name: str, field: str, m) -> None:
        setattr(self, field, m)
        self._at[name] = self.now()

    def _fresh(self, name: str, age: float) -> bool:
        return self.now() - self._at.get(name, -math.inf) < age

    def _on_joints(self, m: JointState) -> None:
        vel = m.velocity or [0.0] * len(m.name)
        self._joint = {n: (a, v) for n, a, v in zip(m.name, m.position, vel)}
        self._at["eklem"] = self.now()

    def _on_range(self, name: str, m: LaserScan) -> None:
        near = [r for r in m.ranges if math.isfinite(r)]
        self._range[name] = min(near) if near else math.inf
        self._at[name] = self.now()

    # ---- 20 Hz: motor ve servo sürücüsünün yaptığı iş

    def tick(self) -> None:
        v, w, until = self._want
        if self.now() > until or self._estop:
            v = w = 0.0
        if self._estop:
            self._ramp.v = self._ramp.w = 0.0
        v, w = self._ramp.step(v, w, STEP)
        half = self.config.track_effective / 2
        speeds = [(v - w * half) / self.config.wheel_radius] * 3 + [(v + w * half) / self.config.wheel_radius] * 3
        k = min(1.0, MAX_WHEEL / max(*map(abs, speeds), 1e-9))
        for pub, x in zip(self._pub_wheel, speeds):
            pub.publish(Float64(data=x * k))

        moving = False
        for j in JOINTS:
            id, step = j["id"], j["speed"] * STEP
            if id == "tutucu":
                step = 70 * STEP  # mm/s
            gap = self._goal[id] - self._servo[id]
            if gap and not self._estop:
                moving = True
                self._servo[id] += math.copysign(min(abs(gap), step), gap)
            value = self._servo[id]
            if id == "tutucu":
                for n in ("parmak_sol", "parmak_sag"):
                    self._pub_servo[n].publish(Float64(data=value / 2000))
            else:
                self._pub_servo[j["joint"]].publish(Float64(data=math.radians(value)))

        imu = self.imu()
        slope = math.radians(attitude(imu["quat"])[1]) if imu else 0.0
        driving = abs(v) + abs(w) > 0.01
        power = drive_power(v, w, CRR, slope, G) + hotel_load(moving=driving, computing=True, lights=self._out["isik"] > 0, arm=moving or self._out["matkap"] > 0)
        self._battery.step(power, STEP, 22.0)
        self._motors.step(np.full(6, rolling_force(CRR, slope, G) / 6), driving, STEP, 22.0)

    # ---- komutlar

    def drive(self, v: float, w: float, hold: float = 0.3) -> None:
        self._want = (v, w, self.now() + hold)

    def halt(self) -> None:
        self._want = (0.0, 0.0, 0.0)

    def estop(self, active: bool = True) -> None:
        self._estop = active
        self.halt()

    def joints(self, targets: dict[str, float]) -> p.Result:
        if self._estop:
            return p.Result.ESTOP
        if any(not LIMIT[i][0] - 0.01 <= v <= LIMIT[i][1] + 0.01 for i, v in targets.items()):
            return p.Result.LIMIT
        self._goal |= targets
        return p.Result.OK

    def output(self, id: str, percent: int) -> p.Result:
        self._out[id] = percent
        return p.Result.OK

    def close(self) -> None:
        pass

    def missing(self) -> list:
        return []

    # ---- durum

    def flags(self) -> dict[p.Side, p.Flag]:
        f = p.Flag.ESTOP if self._estop else p.Flag(0)
        return {s: f for s in p.Side} if self._fresh("eklem", 1.0) else {}

    def wheels_now(self) -> list[Wheel | None]:
        if not self._fresh("eklem", 0.5) or f"teker_{WHEEL_NAMES[0]}" not in self._joint:
            return [None] * 6
        return [Wheel(*self._joint[f"teker_{n}"], float(self._motors.current[i])) for i, n in enumerate(WHEEL_NAMES)]

    def suspension(self) -> dict[str, float] | None:
        return {n: self._joint[n][0] for n in ("rocker_sol", "rocker_sag", "bogie_sol", "bogie_sag") if n in self._joint} or None

    def battery(self) -> dict[str, float]:
        b = self._battery
        return {"voltage": b.voltage, "current": b.current, "energy_wh": b.used_wh}

    def imu(self) -> dict | None:
        if not self._imu or not self._fresh("imu", 0.5):
            return None
        m = self._imu
        q = [m.orientation.w, m.orientation.x, m.orientation.y, m.orientation.z]
        w, x, y, z = q
        up = (2 * (x * z - w * y) * G, 2 * (y * z + w * x) * G, (1 - 2 * (x * x + y * y)) * G)
        a = (m.linear_acceleration.x, m.linear_acceleration.y, m.linear_acceleration.z)
        return {
            "quat": q, "gyro": [m.angular_velocity.x, m.angular_velocity.y, m.angular_velocity.z],
            "accel": [i - j for i, j in zip(a, up)], "calib": {"sistem": 3, "jiroskop": 3, "ivme": 3, "pusula": 3}, "temp": 22,
        }

    def ranges(self) -> dict[str, float | None]:
        return {n: self._range.get(n) if self._fresh(n, 1.0) else None for n in SPEC["geometry"]["ultrasonic"]}

    def arm(self) -> dict | None:
        """Hobi servolarında geri bildirim yoktur, gerçek rover da komut verilen açıyı bildirir. Burada da öyledir."""
        if not self._fresh("eklem", 0.5):
            return None
        moving = [i for i, v in self._goal.items() if v != self._servo[i]]
        return {"pos": dict(self._servo), "active": list(self._servo), "moving": moving, "isik": self._out["isik"], "matkap": self._out["matkap"]}

    def gnss(self) -> Fix | None:
        if not self._fix or not self._fresh("gnss", 3.0):
            return None
        return Fix(lat=self._fix.latitude, lon=self._fix.longitude, alt=self._fix.altitude, quality=1)
