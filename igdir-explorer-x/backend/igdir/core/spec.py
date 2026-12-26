"""Rover tanımı. Tek doğruluk kaynağı: data/rover_spec.json (arayüz de aynı dosyayı kullanır)."""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=1)
def load_spec() -> dict[str, Any]:
    return json.loads((DATA_DIR / "rover_spec.json").read_text(encoding="utf-8"))


SPEC = load_spec()

WHEEL_RADIUS: float = SPEC["wheel"]["radius"]
TRACK: float = SPEC["geometry"]["track"]
MASS: float = round(sum(m["kg"] for m in SPEC["mass_budget"]), 2)
LIMITS: dict[str, float] = SPEC["limits"]

# Tekerlek sırası bütün sistemde aynıdır (telemetri, URDF, 3D model).
WHEEL_NAMES = ("sol_on", "sol_orta", "sol_arka", "sag_on", "sag_orta", "sag_arka")


def suspension_cuts() -> list[dict[str, Any]]:
    """Süspansiyonun kutu profil kesim listesi (milimetre). 3B model aynı düğüm paylarını kullanır."""
    g, s = SPEC["geometry"], SPEC["geometry"]["suspension"]
    t = s["trim"]
    pivot, knee = (g["rocker_pivot"]["x"], g["rocker_pivot"]["z"]), (s["knee"]["x"], s["knee"]["z"])
    front, rear = (g["wheel_x"]["front"], WHEEL_RADIUS), (g["bogie_pivot"]["x"], g["bogie_pivot"]["z"])
    middle = (g["wheel_x"]["middle"], WHEEL_RADIUS)

    def cut(name: str, a: tuple[float, float], b: tuple[float, float], trim: float, count: int) -> dict[str, Any]:
        return {"name": name, "length_mm": round((math.dist(a, b) - trim) * 1000), "count": count}

    return [
        cut("Rocker ön kol, üst", pivot, knee, t["pivot"] + t["knee"], 2),
        cut("Rocker ön kol, alt", knee, front, t["knee"] + t["hub"], 2),
        cut("Rocker arka kol", pivot, rear, t["pivot"] + t["rear"], 2),
        cut("Bogie kolu", rear, middle, t["bogie"] + t["hub"], 4),
        {"name": "Diferansiyel çubuğu", "length_mm": round(s["differential"] * 1000), "count": 1},
    ]


def chassis_cuts() -> list[dict[str, Any]]:
    """Şasinin sigma profil kesim listesi (milimetre)."""
    c = SPEC["geometry"]["chassis"]
    return [
        {"name": "Boy profili", "length_mm": round(c["rail"] * 1000), "count": 4},
        {"name": "Ara profil", "length_mm": round(c["cross"] * 1000), "count": 4},
        {"name": "Dikme", "length_mm": round(c["post"] * 1000), "count": 4},
    ]


#: Testere ağzının her kesimde götürdüğü pay
KERF_MM = 3
BAR_MM = 1000


def _nest(cuts: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Parçaları 1 m'lik boylara yerleştirir: önce uzunlar, her parça sığdığı ilk boya."""
    bars: list[list[dict[str, Any]]] = []
    for piece in sorted((c for c in cuts for _ in range(c["count"])), key=lambda c: -c["length_mm"]):
        row = {"name": piece["name"], "length_mm": piece["length_mm"]}
        for bar in bars:
            if sum(p["length_mm"] + KERF_MM for p in bar) + piece["length_mm"] <= BAR_MM:
                bar.append(row)
                break
        else:
            bars.append([row])
    return bars


def cutting_plan() -> dict[str, Any]:
    """Profil ve sac kesim planı. Malzeme listesindeki boylar bu plana göre seçildi."""
    c, body = SPEC["geometry"]["chassis"], SPEC["geometry"]["body"]
    rail, wide = round(c["rail"] * 1000), round((c["cross"] + 2 * c["profile"]) * 1000)
    plate = round(c["plate"] * 1000)
    return {
        "bar_mm": BAR_MM,
        "kerf_mm": KERF_MM,
        "sets": [
            {"item": "profil_2020", "title": "Şasi, 20 x 20 sigma profil", "step": "sasi", "cuts": chassis_cuts(), "bars": _nest(chassis_cuts())},
            {"item": "profil_kol", "title": "Süspansiyon, 20 x 20 x 1,5 kutu profil", "step": "rocker", "cuts": suspension_cuts(), "bars": _nest(suspension_cuts())},
        ],
        "plates": [
            {"id": "guverte", "name": "Üst güverte", "size_mm": [rail, round(body["width"] * 1000) - 4], "thick_mm": plate, "count": 1},
            {"id": "taban", "name": "Taban plakası", "size_mm": [rail, wide], "thick_mm": plate, "count": 1},
            {"id": "mil", "name": "Mil plakası", "size_mm": [62, round((c["high"] - c["low"] + c["profile"]) * 1000)], "thick_mm": plate, "count": 2},
            {"id": "gnss", "name": "GNSS diski", "size_mm": [72, 72], "thick_mm": plate, "count": 1},
        ],
    }
