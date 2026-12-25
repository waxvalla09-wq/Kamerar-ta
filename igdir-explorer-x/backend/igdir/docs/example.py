"""MERAK-5 raporundaki örnek görevi üretir: python -m igdir.docs.example

Görev sabit tohumludur, aynı kodla hep aynı sonucu verir. Karar motoru değişirse yeniden çalıştırılır.
"""

from __future__ import annotations

import json
from typing import Any

from ..core.mission import MissionConfig
from ..core.simulation import run_headless
from ..core.spec import DATA_DIR, LIMITS
from ..core.world import HAZARD_KINDS, SAMPLE_KINDS, WorldParams

SEED, NOISE = 2026, 7
FILE = DATA_DIR / "example_mission.json"


def make() -> dict[str, Any]:
    sim = run_headless(WorldParams(seed=SEED), MissionConfig(name="Örnek görev"), seed=NOISE)
    m, w = sim.mission, sim.world
    assert m
    decisions = []
    for d in m.decisions:
        rows = [{k: c[k] for k in ("id", "name", "score", "single", "horizon", "p_best", "rejected", "verdict", "criteria", "belief", "need", "plan")} | {"length": c["route"]["length"] if c["route"] else None} for c in d["candidates"]]
        decisions.append({k: d[k] for k in ("seq", "t", "trigger", "position", "selected", "kept_current", "route", "alternatives", "plan", "confidence", "explanation", "counterfactual", "constraints", "memory_size")} | {"candidates": rows})
    summary = m.summary() | {"id": "ornek"}
    return {
        "seed": SEED, "noise": NOISE, "summary": summary, "decisions": decisions, "track": [[round(x, 2), round(y, 2)] for x, y in m.track], "base": list(w.base),
        "targets": [{"id": q.id, "name": SAMPLE_KINDS[q.kind]["name"], "x": round(q.x, 2), "y": round(q.y, 2)} for q in w.samples],
        "rocks": [[round(float(r["x"]), 2), round(float(r["y"]), 2), round(float(r["r"]), 2)] for r in w.rocks if r["h"] > LIMITS["max_step"]],
        "hazards": [{"id": z.id, "name": HAZARD_KINDS[z.kind], "x": round(z.x, 2), "y": round(z.y, 2), "r": round(z.r, 2)} for z in w.hazards],
    }


if __name__ == "__main__":
    FILE.write_text(json.dumps(make(), ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(FILE, FILE.stat().st_size, "bayt")
