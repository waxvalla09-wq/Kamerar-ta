"""Rocker-bogie süspansiyon çözücüsü ve skid-steer sürüş kinematiği."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .spec import SPEC, TRACK, WHEEL_RADIUS
from .world import World

_G = SPEC["geometry"]
XF, XM, XR = _G["wheel_x"]["front"], _G["wheel_x"]["middle"], _G["wheel_x"]["rear"]
PX, PZ = _G["rocker_pivot"]["x"], _G["rocker_pivot"]["z"]
BX, BZ = _G["bogie_pivot"]["x"], _G["bogie_pivot"]["z"]

# Nominal konumda pivotlara göre uzaklıklar
_FB_DX = XF - BX  # ön teker göbeği ile bogie pivotu arası yatay
_FB_DZ = WHEEL_RADIUS - BZ
_FB_LEN = math.hypot(_FB_DX, _FB_DZ)
_FB_ANG = math.atan2(-_FB_DZ, _FB_DX)
_BOGIE_SPAN = XM - XR
_BOGIE_DROP = BZ - WHEEL_RADIUS

WHEEL_X = np.array([XF, XM, XR, XF, XM, XR])
WHEEL_Y = np.array([TRACK / 2] * 3 + [-TRACK / 2] * 3)
_CONTACT_DX = np.array([-0.07, -0.035, 0.0, 0.035, 0.07])
_CONTACT_DZ = np.sqrt(WHEEL_RADIUS**2 - _CONTACT_DX**2)


@dataclass
class Suspension:
    z: float  # gövde pivot ekseninin dünya yüksekliği
    pitch: float
    roll: float
    rocker: tuple[float, float]  # gövdeye göre sol, sağ
    bogie: tuple[float, float]  # rocker'a göre sol, sağ
    hub_z: np.ndarray  # altı teker göbeğinin yüksekliği


def _asin(v: float) -> float:
    return math.asin(max(-1.0, min(1.0, v)))


def solve_side(hf: float, hm: float, hr: float) -> tuple[float, float, float]:
    """Teker göbeği yüksekliklerinden (rocker açısı, bogie açısı, pivot yüksekliği). Açılar mutlak, burun yukarı artı."""
    beta = _asin((hm - hr) / _BOGIE_SPAN)
    hb = 0.5 * (hm + hr) + _BOGIE_DROP * math.cos(beta)
    rho = _FB_ANG + _asin((hf - hb) / _FB_LEN)
    pivot = hb - (BX - PX) * math.sin(rho) + (PZ - BZ) * math.cos(rho)
    return rho, beta, pivot


def settle(world: World, x: float, y: float, yaw: float, near: np.ndarray) -> Suspension:
    """Rover'ı araziye oturtur: altı tekerin tamamı zemine değer, gövde eğimi diferansiyelle ortalanır."""
    c, s = math.cos(yaw), math.sin(yaw)
    wx = x + c * WHEEL_X - s * WHEEL_Y
    wy = y + s * WHEEL_X + c * WHEEL_Y
    px = (wx[:, None] + c * _CONTACT_DX).ravel()
    py = (wy[:, None] + s * _CONTACT_DX).ravel()
    h = world.drive_height(px, py, near).reshape(6, 5) + _CONTACT_DZ
    hub = h.max(axis=1)
    rl, bl, pl = solve_side(hub[0], hub[1], hub[2])
    rr, br, pr = solve_side(hub[3], hub[4], hub[5])
    pitch = 0.5 * (rl + rr)
    roll = math.atan2(pl - pr, TRACK)
    return Suspension(0.5 * (pl + pr), pitch, roll, (rl - pitch, rr - pitch), (bl - rl, br - rr), hub)


def wheel_speeds(v: float, w: float) -> tuple[float, float]:
    """Gövde hızından sol ve sağ teker açısal hızları (rad/s)."""
    return (v - w * TRACK / 2) / WHEEL_RADIUS, (v + w * TRACK / 2) / WHEEL_RADIUS


def body_velocity(left: float, right: float) -> tuple[float, float]:
    vl, vr = left * WHEEL_RADIUS, right * WHEEL_RADIUS
    return 0.5 * (vl + vr), (vr - vl) / TRACK


def wheel_loads(pitch: float, roll: float, mass: float, g: float) -> np.ndarray:
    """Yarı statik teker yükleri (N). Eğimde yük aşağı taraftaki tekerlere kayar."""
    total = mass * g * math.cos(pitch) * math.cos(roll)
    cog = PZ  # ağırlık merkezi yaklaşık pivot yüksekliğinde kabul edilir
    fx = -math.tan(pitch) * cog / (XF - XR) * 2
    fy = -math.tan(roll) * cog / TRACK * 2
    weight = (1 + fx * np.sign(WHEEL_X)) * (1 + fy * np.sign(WHEEL_Y))
    weight = np.maximum(weight, 0.05)
    return total * weight / weight.sum()
