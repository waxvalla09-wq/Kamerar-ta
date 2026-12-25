"""Enerji, batarya ve motor ısınma modelleri."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .spec import MASS, SPEC, TRACK, WHEEL_RADIUS

_D = SPEC["drive"]
_L = SPEC["loads_w"]
_B = SPEC["battery"]

# Li-Po hücre açık devre gerilimi (V), doluluk oranına göre. Tipik üretici eğrisinin parçalı doğrusal hâlidir.
_SOC = np.array([0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
_OCV = np.array([3.27, 3.55, 3.66, 3.72, 3.76, 3.79, 3.83, 3.89, 3.96, 4.04, 4.12, 4.2])


def rolling_force(crr: float, slope_along: float, g: float, mass: float = MASS) -> float:
    """Hareket yönündeki direnç kuvveti (N). slope_along radyan, yokuş yukarı artı."""
    return mass * g * (crr * math.cos(slope_along) + math.sin(slope_along))


def drive_power(v: float, w: float, crr: float, slope_along: float, g: float) -> float:
    """Tahrik için bataryadan çekilen güç (W). Geri kazanım yoktur."""
    linear = max(0.0, rolling_force(crr, slope_along if v >= 0 else -slope_along, g) * abs(v))
    # Skid-steer dönüşte tekerler yana sürtünür: moment = mu * W * L / 4
    scrub = 0.55 * MASS * g * (0.72 / 4) * abs(w)
    return (linear + scrub) / _D["efficiency"]


def hotel_load(*, moving: bool, computing: bool, lights: bool, lidar: bool = True, cameras: bool = True, arm: bool = False) -> float:
    p = _L["computer_busy"] if (computing or moving) else _L["computer_idle"]
    p += _L["controllers"] + _L["comms"]
    p += _L["lidar"] if lidar else 0
    p += _L["cameras"] if cameras else 0
    p += _L["lights"] if lights else 0
    p += _L["arm_active"] if arm else 0
    return p


@dataclass
class Battery:
    soc: float = 0.96
    capacity_wh: float = _B["nominal_v"] * _B["capacity_ah"]
    temp: float = 24.0
    voltage: float = 12.4
    current: float = 0.0
    used_wh: float = 0.0

    def step(self, power_w: float, dt: float, ambient: float) -> None:
        ocv = float(np.interp(self.soc, _SOC, _OCV)) * _B["cells"]
        r = _B["internal_resistance"]
        disc = max(ocv * ocv - 4 * r * power_w, 0.0)
        self.current = (ocv - math.sqrt(disc)) / (2 * r)
        self.voltage = ocv - self.current * r
        wh = power_w * dt / 3600
        self.used_wh += wh
        self.soc = max(0.0, self.soc - wh / self.capacity_wh)
        heat = self.current**2 * r - (self.temp - ambient) * 0.55
        self.temp += heat * dt / 900

    @property
    def remaining_wh(self) -> float:
        return self.soc * self.capacity_wh


def charge_from_voltage(voltage: float, current: float) -> float:
    """Ölçülen gerilim ve çekilen akımdan doluluk kestirimi (0-1). Yük altındaki düşüm geri eklenir."""
    cell = (voltage + current * _B["internal_resistance"]) / _B["cells"]
    return float(np.interp(cell, _OCV, _SOC))


@dataclass
class MotorBank:
    """Altı motorun akım ve sıcaklık durumu."""

    temp: np.ndarray = field(default_factory=lambda: np.full(6, 24.0))
    current: np.ndarray = field(default_factory=lambda: np.zeros(6))

    def step(self, forces: np.ndarray, moving: bool, dt: float, ambient: float) -> None:
        torque = np.abs(forces) * WHEEL_RADIUS
        i = torque / _D["motor_kt_out"] + (_D["motor_no_load_current"] if moving else 0.0)
        self.current = np.minimum(i, _D["motor_stall_current"])
        heat = self.current**2 * _D["motor_resistance"]
        self.temp += (heat - (self.temp - ambient) / _D["thermal_resistance"]) * dt / _D["thermal_capacity"]


def sizing_report() -> dict[str, float]:
    """Motor ve batarya boyutlandırma hesabı. Mekanik tasarım belgesi ve testler bu değerleri kullanır."""
    g = 9.81
    lim = SPEC["limits"]
    worst = math.radians(lim["max_slope_deg"])
    f_slope = rolling_force(0.15, worst, g)
    f_flat = rolling_force(0.11, 0.0, g)
    t_wheel = f_slope * WHEEL_RADIUS / 6
    # motor_kt_out: Pololu 4755'in durma torku (34 kg·cm) ile durma ve boşta akımının farkından
    stall = _D["motor_kt_out"] * (_D["motor_stall_current"] - _D["motor_no_load_current"])
    flat_w = drive_power(0.35, 0.0, 0.11, 0.0, g) + hotel_load(moving=True, computing=True, lights=False)
    usable = _B["nominal_v"] * _B["capacity_ah"] * 0.8
    return {
        "mass_kg": MASS,
        "force_flat_n": round(f_flat, 1),
        "force_slope_n": round(f_slope, 1),
        "torque_per_wheel_nm": round(t_wheel, 2),
        "torque_per_wheel_kgcm": round(t_wheel / 0.0980665, 1),
        "motor_stall_nm": round(stall, 2),
        "stall_margin": round(stall / t_wheel, 2),
        "avg_power_flat_w": round(flat_w, 1),
        "battery_wh": round(_B["nominal_v"] * _B["capacity_ah"], 1),
        "usable_wh": round(usable, 1),
        "endurance_h": round(usable / flat_w, 2),
        "range_km": round(usable / flat_w * 0.35 * 3.6, 2),
        "stall_current_total_a": round(_D["motor_stall_current"] * 6, 1),
        "track_m": TRACK,
    }
