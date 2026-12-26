"""Baskı parçalarının dayandığı rover ölçüleri (milimetre). Kaynak: rover_spec.json"""

from __future__ import annotations

import math

from ..core.spec import SPEC

G = SPEC["geometry"]
S = G["suspension"]
C = G["chassis"]


def mm(v: float) -> float:
    return round(v * 1000, 3)


TUBE = mm(S["tube"])
WALL = mm(S["wall"])
TRIM = {k: mm(v) for k, v in S["trim"].items()}
HORN = mm(S["horn"])
DIFF_X, DIFF_ARM, DIFF_BAR = mm(S["differential_x"]), mm(S["differential_arm"]), mm(S["differential"])

PIVOT = (mm(G["rocker_pivot"]["x"]), mm(G["rocker_pivot"]["z"]))
KNEE = (mm(S["knee"]["x"]), mm(S["knee"]["z"]))
BOGIE = (mm(G["bogie_pivot"]["x"]), mm(G["bogie_pivot"]["z"]))
WHEEL_R, WHEEL_W = mm(SPEC["wheel"]["radius"]), mm(SPEC["wheel"]["width"])
FRONT, MIDDLE, REAR = ((mm(G["wheel_x"][k]), WHEEL_R) for k in ("front", "middle", "rear"))
WHEEL_Y = mm(G["track"]) / 2
#: Kol düzlemleri: kutu profilin eksenindeki |y|
ROCKER_Y, BOGIE_Y = 206.5, 241.5

PROFILE = mm(C["profile"])
CX, CY, LOW, HIGH, PLATE = mm(C["x"]), mm(C["y"]), mm(C["low"]), mm(C["high"]), mm(C["plate"])
DECK = mm(G["body"]["bottom"] + G["body"]["height"])
BASE_TOP = LOW - PROFILE / 2


def unit(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    d = math.dist(a, b)
    return (b[0] - a[0]) / d, (b[1] - a[1]) / d


def angle(u: tuple[float, float]) -> float:
    return math.degrees(math.atan2(u[1], u[0]))


def along(p: tuple[float, float], u: tuple[float, float], t: float, side: float = 0) -> tuple[float, float]:
    """p noktasından u yönünde t, sola dik yönde side kadar ötesi"""
    return p[0] + u[0] * t - u[1] * side, p[1] + u[1] * t + u[0] * side
