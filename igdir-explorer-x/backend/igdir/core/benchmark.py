"""MERAK-5'in basit stratejilerle karşılaştırılması.

Bütün stratejiler aynı arazide, aynı rota planlayıcı, aynı kısıtlar ve aynı güvenlik katmanıyla çalışır.
Fark yalnızca hangi hedefin seçildiğidir. Olay üreteci de aynı tohumla başlar.
"""

from __future__ import annotations

import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Any

from .merak5 import HORIZON_WEIGHT
from .mission import STRATEGIES, MissionConfig
from .simulation import run_headless
from .spec import DATA_DIR
from .world import WorldParams

REFERENCE = DATA_DIR / "benchmark_reference.json"


def workers() -> int:
    return max(1, min((os.cpu_count() or 2) - 1, 6))


def jobs(seeds: list[int], *, energy: float = 8.0, time_limit: float = 1200.0, profile: str = "dengeli", strategies: tuple[str, ...] = tuple(STRATEGIES),
         horizon: float = HORIZON_WEIGHT) -> list[dict[str, Any]]:
    return [
        {"seed": s, "strategy": st, "energy": energy, "time_limit": time_limit, "profile": profile, "horizon": horizon}
        for s in seeds for st in strategies
    ]


def run_one(job: dict[str, Any]) -> dict[str, Any]:
    cfg = MissionConfig(strategy=job["strategy"], profile=job["profile"], energy_budget_wh=job["energy"], time_limit_s=job["time_limit"], horizon_weight=job["horizon"])
    sim = run_headless(WorldParams(seed=job["seed"]), cfg, seed=job["seed"] + 1)
    m = sim.mission
    assert m
    value = sum(s["value"] for s in m.samples)
    return {
        "seed": job["seed"], "strategy": job["strategy"], "status": m.status, "returned": m.returned, "value": round(value, 3), "samples": len(m.samples),
        "energy_wh": round(m.energy_used, 3), "distance_m": round(m.distance, 1), "time_s": round(m.elapsed), "incidents": len(m.incidents), "decisions": len(m.decisions),
    }


def _mean_ci(v: list[float]) -> tuple[float, float]:
    n = len(v)
    mean = sum(v) / n
    if n < 2:
        return mean, 0.0
    sd = math.sqrt(sum((a - mean) ** 2 for a in v) / (n - 1))
    return mean, 1.96 * sd / math.sqrt(n)


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out = []
    by_seed: dict[int, dict[str, dict]] = {}
    for r in rows:
        by_seed.setdefault(r["seed"], {})[r["strategy"]] = r
    for st, name in STRATEGIES.items():
        rs = [r for r in rows if r["strategy"] == st]
        if not rs:
            continue
        mean, ci = _mean_ci([r["value"] for r in rs])
        entry = {
            "strategy": st, "name": name, "runs": len(rs), "value": round(mean, 3), "value_ci": round(ci, 3),
            "samples": round(sum(r["samples"] for r in rs) / len(rs), 2), "energy_wh": round(sum(r["energy_wh"] for r in rs) / len(rs), 2),
            "value_per_wh": round(sum(r["value"] for r in rs) / max(sum(r["energy_wh"] for r in rs), 1e-9), 3),
            "distance_m": round(sum(r["distance_m"] for r in rs) / len(rs), 1), "incidents": round(sum(r["incidents"] for r in rs) / len(rs), 2),
            "return_rate": round(sum(r["returned"] for r in rs) / len(rs), 3),
        }
        if st != "merak5":
            # Eşleştirilmiş fark: aynı arazide MERAK-5 ne kadar fazla değer topladı?
            diff = [d["merak5"]["value"] - d[st]["value"] for d in by_seed.values() if "merak5" in d and st in d]
            if diff:
                dm, dc = _mean_ci(diff)
                entry |= {"gain": round(dm, 3), "gain_ci": round(dc, 3), "gain_pct": round(100 * dm / max(mean, 1e-9), 1), "wins": sum(x > 0.01 for x in diff), "losses": sum(x < -0.01 for x in diff), "significant": abs(dm) > dc}
        out.append(entry)
    return {"strategies": out, "runs": sorted(rows, key=lambda r: (r["seed"], r["strategy"]))}


def load_reference() -> dict[str, Any] | None:
    """Depoyla gelen kayıtlı kıyaslama sonucu (gerçek çalıştırma çıktısı)."""
    return json.loads(REFERENCE.read_text(encoding="utf-8")) if REFERENCE.exists() else None


if __name__ == "__main__":
    # Kayıtlı sonucu yeniler: python -m igdir.core.benchmark. Kütle, enerji modeli ya da karar motoru değişince çalıştırılır.
    params = {"seeds": 40, "first_seed": 100, "energy_budget_wh": 8.0, "time_limit_s": 1200.0, "profile": "dengeli"}
    todo = jobs(list(range(100, 140)))
    with ProcessPoolExecutor(max_workers=workers()) as pool:
        result = aggregate(list(pool.map(run_one, todo)))
    REFERENCE.write_text(json.dumps({"created_at": time.time(), "params": params, "result": result}, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps(result["strategies"], ensure_ascii=False, indent=1))
