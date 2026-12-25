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
