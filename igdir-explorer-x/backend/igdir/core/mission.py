"""Görev kaydı ve karar yöntemleri. Simülasyon ile gerçek rover aynı kaydı ve aynı kuralları kullanır."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .merak5 import HORIZON_WEIGHT, PROFILES, Context, Merak5, normalize_weights

STRATEGIES = {
    "merak5": "MERAK-5",
    "nearest": "En yakın hedef",
    "science": "En yüksek değer",
    "random": "Rastgele",
}
APPROACH = 0.56  # rover merkezinin numuneye duruş uzaklığı (m)


@dataclass
class MissionConfig:
    name: str = "Keşif görevi"
    strategy: str = "merak5"
    profile: str = "dengeli"
    weights: dict[str, float] | None = None
    energy_budget_wh: float = 8.0
    time_limit_s: float = 1200.0
    reserve: float = 0.15
    risk_max: float = 0.25
    horizon_weight: float = HORIZON_WEIGHT
    targets: list[str] | None = None  # None: bütün hedefler

    def validated(self) -> "MissionConfig":
        if self.strategy not in STRATEGIES:
            raise ValueError("Bilinmeyen strateji.")
        if self.profile not in PROFILES:
            raise ValueError("Bilinmeyen ağırlık profili.")
        if self.weights:
            self.weights = normalize_weights(self.weights)
        self.name = (self.name or "Keşif görevi").strip()[:80]
        self.energy_budget_wh = float(np.clip(self.energy_budget_wh, 0.5, 100))
        self.time_limit_s = float(np.clip(self.time_limit_s, 60, 4 * 3600))
        self.reserve = float(np.clip(self.reserve, 0, 1))
        self.risk_max = float(np.clip(self.risk_max, 0.01, 1))
        self.horizon_weight = float(np.clip(self.horizon_weight, 0, 0.8))
        return self


@dataclass
class Mission:
    config: MissionConfig
    t0: float
    energy0: float
    distance0: float
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = "active"  # active | paused | completed | aborted | failed
    phase: str = "evaluate"  # evaluate | navigate | align | sample | return
    target: str | None = None
    decisions: list[dict[str, Any]] = field(default_factory=list)
    samples: list[dict[str, Any]] = field(default_factory=list)
    incidents: list[dict[str, Any]] = field(default_factory=list)
    log: list[dict[str, Any]] = field(default_factory=list)
    track: list[tuple[float, float]] = field(default_factory=list)
    expected_value: float | None = None
    returned: bool = False
    elapsed: float = 0.0
    energy_used: float = 0.0
    distance: float = 0.0
    end_reason: str | None = None

    def success(self) -> dict[str, float]:
        """Görev başarı yüzdesi: 60 bilimsel kazanım + 20 üsse dönüş + 20 güvenlik.

        Gerçek rover'da numunenin değerini ölçen bir aygıt yoktur. Orada kazanım, hedefe gidilirken beklenen değerdir.
        """
        got = sum(s["expected"] if s["value"] is None else s["value"] for s in self.samples)
        ref = self.expected_value or 0.0
        science = 60.0 * min(got / ref, 1.0) if ref > 0 else 0.0
        home = 20.0 if self.returned else 0.0
        safety = 20.0 * max(0.0, 1 - 0.25 * len(self.incidents)) if self.samples or self.returned else 0.0
        return {"science": round(science, 1), "home": home, "safety": round(safety, 1), "total": round(science + home + safety, 1)}

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.config.name,
            "strategy": self.config.strategy,
            "strategy_name": STRATEGIES[self.config.strategy],
            "profile": self.config.profile,
            "status": self.status,
            "phase": self.phase,
            "phase_name": PHASE_NAMES.get(self.phase, ""),
            "target": self.target,
            "elapsed": round(self.elapsed, 1),
            "time_limit": self.config.time_limit_s,
            "energy_used": round(self.energy_used, 3),
            "energy_budget": self.config.energy_budget_wh,
            "distance": round(self.distance, 2),
            "samples": self.samples,
            "incidents": self.incidents,
            "success": self.success(),
            "returned": self.returned,
            "decision_count": len(self.decisions),
            "measured": all(s["value"] is not None for s in self.samples),
            "end_reason": self.end_reason,
        }


PHASE_NAMES = {
    "evaluate": "Karar veriliyor",
    "navigate": "Hedefe ilerliyor",
    "align": "Hedefe hizalanıyor",
    "sample": "Numune alınıyor",
    "return": "Üsse dönüyor",
}


def decide(engine: Merak5, ctx: Context, strategy: str, first: bool, rng: np.random.Generator) -> dict[str, Any]:
    """MERAK-5 kararı. Kıyas stratejileri de aynı kısıtlar ve aynı rota planlayıcıyla çalışır."""
    if strategy != "merak5" and not first:
        ctx.horizon_weight = 0.0  # ufuk planı kıyas stratejilerinde yalnızca başarı referansı için gerekir
    d = engine.evaluate(ctx)
    d["reference_plan"] = d["plan"]
    if strategy == "merak5" or not d["selected"]:
        return d
    ok = [c for c in d["candidates"] if not c["rejected"]]
    if ctx.current and any(c["id"] == ctx.current for c in ok):
        pick = next(c for c in ok if c["id"] == ctx.current)
    elif strategy == "nearest":
        pick = min(ok, key=lambda c: c["route"]["length"])
    elif strategy == "science":
        pick = max(ok, key=lambda c: c["belief"]["mean"])
    else:
        pick = ok[int(rng.integers(len(ok)))]
    for c in ok:
        c["status"] = "selected" if c is pick else "eligible"
    d["selected"], d["route"] = pick["id"], pick["route"]["points"]
    d["route_summary"] = {k: v for k, v in pick["route"].items() if k != "points"}
    d["alternatives"], d["plan"] = [], [pick["id"]]
    d["explanation"] = [f"{STRATEGIES[strategy]} stratejisi hedef {pick['id']} noktasını seçti. MERAK-5 puanı kullanılmadı."]
    return d
