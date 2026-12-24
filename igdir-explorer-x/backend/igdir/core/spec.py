"""Rover tanımı. Tek doğruluk kaynağı: data/rover_spec.json (arayüz de aynı dosyayı kullanır)."""

from __future__ import annotations

import json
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
