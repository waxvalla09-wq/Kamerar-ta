"""MERAK-5 — Mission Evaluation, Risk Assessment and Knowledge Engine.

Keşif hedeflerini altı ölçütle puanlar, kısıtları aşanları eler, görev ufkuna bakar ve kararını açıklar.

Yöntem özeti
------------
1. Bilgi (Knowledge): Her hedefin bilimsel değeri bir olasılık dağılımıdır. Yörünge ölçümü, mineral
   türüne ait öğrenilmiş etki ve uzaktan gözlem Bayes kuralıyla birleştirilir. Bir numune alındığında
   aynı türden diğer hedeflerin beklentisi de güncellenir.
2. Risk (Risk Assessment): Rota üzerindeki olay olasılığı 1 - exp(-∫ risk ds) ile hesaplanır.
3. Değerlendirme (Mission Evaluation): Altı ölçüt sabit fiziksel referanslarla 0..1 aralığına çekilir ve
   ağırlıklı toplanır. Referanslar adaylara göre değişmediği için puanlar kararlar arasında karşılaştırılabilir.
4. Ufuk: Her aday için "önce buraya gidersem kalan bütçeyle ne kadar değer toplarım?" sorusu ışın aramasıyla
   yanıtlanır ve puana eklenir.
5. Güven: Bilimsel değer, risk ve ağırlıklar Monte Carlo ile oynatılır. Bir adayın en iyi çıkma oranı
   kararın güvenidir.

Motor FastAPI'den ve ROS 2'den bağımsızdır; ikisi de aynı sınıfı çağırır.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Iterable

import numpy as np

from .planner import STYLE_BY_ID, STYLES, CostMap, Route, RouteTree
from .sensors import Knowledge
from .text import tr
from .world import SAMPLE_KINDS

CRITERIA = ("science", "info", "risk", "energy", "time", "memory")
STRENGTHS = {
    "science": "yüksek bilimsel değer",
    "info": "geniş bilinmeyen alan",
    "risk": "düşük engel riski",
    "energy": "düşük enerji maliyeti",
    "time": "kısa süre",
    "memory": "daha önce incelenmemiş bölge",
}
CRITERION_NAMES = {
    "science": "Bilimsel değer",
    "info": "Bilinmeyen alan",
    "risk": "Engel riski",
    "energy": "Enerji",
    "time": "Süre",
    "memory": "Keşif hafızası",
}

PROFILES: dict[str, dict[str, Any]] = {
    "dengeli": {"name": "Dengeli", "weights": dict(zip(CRITERIA, (0.34, 0.12, 0.20, 0.14, 0.10, 0.10)))},
    "bilim": {"name": "Bilim öncelikli", "weights": dict(zip(CRITERIA, (0.48, 0.16, 0.12, 0.09, 0.07, 0.08)))},
    "guvenli": {"name": "Güvenlik öncelikli", "weights": dict(zip(CRITERIA, (0.24, 0.08, 0.36, 0.14, 0.08, 0.10)))},
    "enerji": {"name": "Enerji tasarrufu", "weights": dict(zip(CRITERIA, (0.26, 0.08, 0.16, 0.30, 0.12, 0.08)))},
}

KIND_SIGMA = 0.11  # mineral türü etkisinin önsel standart sapması
SITE_SIGMA = 0.10  # aynı türdeki noktalar arası değişkenlik
INFO_REF_M2 = 420.0
INFO_RADIUS = 6.0
SAMPLE_ENERGY_WH = 0.42  # kol + matkap, tipik numune döngüsü
SAMPLE_TIME_S = 38.0


@dataclass
class Target:
    id: str
    kind: str
    x: float
    y: float
    orbital: float
    orbital_sigma: float
    status: str = "open"  # open | sampled | failed
    remote: tuple[float, float] | None = None  # (ölçüm, sigma) — en iyi uzaktan gözlem
    measured: float | None = None
    failures: int = 0


@dataclass
class Visit:
    target: str
    kind: str
    x: float
    y: float
    value: float
    outcome: str  # sampled: değeri ölçüldü, collected: gerçek rover aldı ama değeri ölçülmedi
    t: float = 0.0


@dataclass
class Memory:
    """Geçmiş keşif hafızası. Görevler arasında veritabanında saklanır."""

    visits: list[Visit] = field(default_factory=list)

    def kind_effect(self, kind: str) -> tuple[float, float]:
        """Mineral türüne ait öğrenilmiş sapma: (ortalama, varyans)."""
        res = [v.value - SAMPLE_KINDS[kind]["base"] for v in self.visits if v.kind == kind and v.outcome == "sampled"]
        prec = 1 / KIND_SIGMA**2 + len(res) / SITE_SIGMA**2
        return (sum(res) / SITE_SIGMA**2) / prec, 1 / prec

    def sampled_count(self, kind: str) -> int:
        return sum(1 for v in self.visits if v.kind == kind and v.outcome in ("sampled", "collected"))

    def penalty(self, t: Target) -> float:
        """0: yeni alan, 1: iyi bilinen ya da başarısız olunmuş alan."""
        p = 0.0
        for v in self.visits:
            near = math.exp(-((v.x - t.x) ** 2 + (v.y - t.y) ** 2) / (2 * 9.0**2))
            p += near * (0.7 if v.kind == t.kind else 0.35)
        return min(1.0, p + 0.45 * t.failures)


def fuse(*obs: tuple[float, float]) -> tuple[float, float]:
    """Normal dağılımlı bağımsız tahminleri birleştirir: (ortalama, sigma) çiftleri."""
    w = sum(1 / s**2 for _, s in obs)
    return sum(m / s**2 for m, s in obs) / w, math.sqrt(1 / w)


def belief(t: Target, memory: Memory) -> tuple[float, float]:
    """Hedefin bilimsel değerine ilişkin güncel inanç: (ortalama, sigma)."""
    if t.measured is not None:
        return t.measured, 0.03
    shift, var = memory.kind_effect(t.kind)
    obs = [(SAMPLE_KINDS[t.kind]["base"] + shift, math.sqrt(var + SITE_SIGMA**2)), (t.orbital, t.orbital_sigma)]
    if t.remote:
        obs.append(t.remote)
    m, s = fuse(*obs)
    return min(max(m, 0.0), 1.0), s


# Birden çok hedefli planın puandaki payı. 1000-1023 tohumlu 24 arazide 0,22 / 0,35 / 0,50 / 0,65 denendi:
# 0,50 aynı arazide 0,22'den ortalama 0,18 ± 0,13 fazla bilimsel değer topladı (eşleştirilmiş, %95).
HORIZON_WEIGHT = 0.5


@dataclass
class Context:
    """Bir karar anında motorun gördüğü her şey."""

    know: Knowledge
    x: float
    y: float
    home: tuple[float, float]
    targets: list[Target]
    memory: Memory
    energy_wh: float  # görev için kalan enerji
    time_s: float  # görev için kalan süre
    reserve: float = 0.15  # dönüş için ayrılan emniyet payı
    risk_max: float = 0.25
    profile: str = "dengeli"
    weights: dict[str, float] | None = None
    horizon_weight: float = HORIZON_WEIGHT
    current: str | None = None
    night: bool = False
    trigger: str = "Değerlendirme istendi"


def normalize_weights(w: dict[str, float]) -> dict[str, float]:
    vals = {k: max(0.0, float(w.get(k, 0.0))) for k in CRITERIA}
    total = sum(vals.values())
    if total <= 0:
        raise ValueError("En az bir ağırlık sıfırdan büyük olmalı.")
    return {k: v / total for k, v in vals.items()}


class Merak5:
    SWITCH_MARGIN = 4.0  # süren hedefi bırakmak için gereken puan farkı

    def __init__(self, seed: int = 5):
        self._rng = np.random.default_rng(seed)

    # ------------------------------------------------------------------ yardımcılar

    @staticmethod
    def _info_gain(know: Knowledge, pts: np.ndarray) -> float:
        """Rotayı izlerken ilk kez görülecek alan (m²)."""
        w = know.world
        seen = know.explored.copy()
        before = int(seen.sum())
        step = max(int(3.0 / 0.25), 1)
        r = int(INFO_RADIUS / w.cell)
        yy, xx = np.mgrid[-r : r + 1, -r : r + 1]
        disk = xx * xx + yy * yy <= r * r
        for x, y in np.vstack([pts[::step], pts[-1:]]):
            j, i = w.to_cell(x, y)
            j0, j1, i0, i1 = max(j - r, 0), min(j + r + 1, w.m), max(i - r, 0), min(i + r + 1, w.m)
            seen[j0:j1, i0:i1] |= disk[j0 - j + r : j1 - j + r, i0 - i + r : i1 - i + r]
        return (int(seen.sum()) - before) * w.cell * w.cell

    @staticmethod
    def _verdict(norm: dict[str, float], mean: float) -> str:
        if norm["risk"] > 0.6:
            return "Riskli"
        if norm["energy"] > 0.4:
            return "Enerji maliyeti yüksek"
        if norm["memory"] > 0.45:
            return "Benzer alan incelendi"
        if norm["time"] > 0.45:
            return "Süre maliyeti yüksek"
        if mean >= 0.62:
            return "Bilimsel değer yüksek"
        if norm["info"] > 0.6:
            return "Bilinmeyen alan geniş"
        return "Dengeli aday"

    # ------------------------------------------------------------------ değerlendirme

    def evaluate(self, ctx: Context) -> dict[str, Any]:
        started = time.perf_counter()
        weights = normalize_weights(ctx.weights or PROFILES[ctx.profile]["weights"])
        cmap = CostMap(ctx.know, night=ctx.night)
        trees = {s.id: cmap.tree(ctx.x, ctx.y, s) for s in STYLES}
        home_tree = cmap.tree(*ctx.home, STYLE_BY_ID["guvenli"], reverse=True)
        back_now = home_tree.route(ctx.x, ctx.y)
        usable_e = max(ctx.energy_wh, 1e-6)
        usable_t = max(ctx.time_s, 1e-6)

        rows: list[dict[str, Any]] = []
        for t in ctx.targets:
            if t.status == "sampled":
                continue
            rows.append(self._score_target(ctx, t, weights, trees, home_tree, back_now, usable_e, usable_t))

        eligible = [r for r in rows if not r["rejected"]]
        self._add_horizon(ctx, cmap, eligible, usable_e, usable_t)
        self._add_confidence(eligible, weights, ctx.horizon_weight)
        eligible.sort(key=lambda r: -r["score"])
        rows = eligible + sorted((r for r in rows if r["rejected"]), key=lambda r: -r["score"])

        selected = eligible[0] if eligible else None
        kept = None
        if selected and ctx.current and selected["id"] != ctx.current:
            cur = next((r for r in eligible if r["id"] == ctx.current), None)
            if cur and selected["score"] - cur["score"] < self.SWITCH_MARGIN:
                kept, selected = selected, cur

        alternatives = self._alternatives(ctx, cmap, trees, selected) if selected else []
        explanation = [tr(line) for line in self._explain(ctx, rows, selected, kept, back_now)]
        counterfactual = self._counterfactual(eligible, selected, weights, ctx.horizon_weight)
        for r in rows:
            r["status"] = "selected" if selected and r["id"] == selected["id"] else ("rejected" if r["rejected"] else "eligible")
            route: Route | None = r.pop("_route")
            r["route"] = route.summary() | {"points": route.polyline(3)} if route else None
            r.pop("_back", None)
            r.pop("_norm", None)
            r.pop("_target", None)
        chosen = next((a for a in alternatives if a["chosen"]), None)
        return {
            "trigger": tr(ctx.trigger),
            "profile": ctx.profile,
            "weights": {k: round(v, 4) for k, v in weights.items()},
            "horizon_weight": ctx.horizon_weight,
            "constraints": {
                "energy_wh": round(ctx.energy_wh, 3),
                "time_s": round(ctx.time_s, 1),
                "reserve": ctx.reserve,
                "risk_max": ctx.risk_max,
                "return_wh": round(back_now.energy_wh, 3) if back_now else None,
            },
            "position": [round(ctx.x, 2), round(ctx.y, 2)],
            "candidates": rows,
            "selected": selected["id"] if selected else None,
            "kept_current": bool(kept),
            "route": chosen["points"] if chosen else None,
            "route_summary": {k: v for k, v in chosen.items() if k != "points"} if chosen else None,
            "alternatives": alternatives,
            "return_route": back_now.summary() | {"points": back_now.polyline(3)} if back_now else None,
            "plan": selected["plan"] if selected else [],
            "confidence": selected["p_best"] if selected else None,
            "explanation": explanation,
            "counterfactual": counterfactual,
            "memory_size": len(ctx.memory.visits),
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        }

    def _score_target(self, ctx: Context, t: Target, weights: dict[str, float], trees: dict[str, RouteTree],
                      home_tree: RouteTree, back_now: Route | None, usable_e: float, usable_t: float) -> dict[str, Any]:
        mean, sigma = belief(t, ctx.memory)
        novelty = max(0.35, 0.74 ** ctx.memory.sampled_count(t.kind))
        back = home_tree.route(t.x, t.y)
        now_wh = back_now.energy_wh if back_now else 0.0
        now_s = back_now.time_s if back_now else 0.0
        mem = ctx.memory.penalty(t)
        base = {
            "id": t.id, "kind": t.kind, "name": SAMPLE_KINDS[t.kind]["name"], "x": round(t.x, 2), "y": round(t.y, 2),
            "belief": {"mean": round(mean, 3), "sigma": round(sigma, 3), "observed": t.remote is not None},
            "failures": t.failures, "plan": [t.id], "p_best": 0.0, "horizon": 0.0, "_target": t,
        }

        best: dict[str, Any] | None = None
        for sid, tree in trees.items():
            route = tree.route(t.x, t.y)
            if route is None:
                continue
            extra_wh = max(0.0, (back.energy_wh if back else 0.0) - now_wh)
            extra_s = max(0.0, (back.time_s if back else 0.0) - now_s)
            info = self._info_gain(ctx.know, route.points)
            norm = {
                "science": mean * novelty,
                "info": 1 - math.exp(-info / INFO_REF_M2),
                "risk": min(route.risk / ctx.risk_max, 1.0),
                "energy": min((route.energy_wh + SAMPLE_ENERGY_WH + extra_wh) / usable_e, 1.0),
                "time": min((route.time_s + SAMPLE_TIME_S + extra_s) / usable_t, 1.0),
                "memory": mem,
            }
            good = {k: norm[k] if k in ("science", "info") else 1 - norm[k] for k in CRITERIA}
            score = 100 * sum(weights[k] * good[k] for k in CRITERIA)
            if best is None or score > best["single"]:
                best = {"single": score, "norm": norm, "good": good, "route": route, "info": info}

        if best is None or back is None:
            zero = {k: 0.0 for k in CRITERIA}
            return base | {
                "score": 0.0, "single": 0.0, "rejected": "Güvenli rota yok", "verdict": "Ulaşılamaz",
                "criteria": {k: {"norm": 0.0, "points": 0.0, "max": round(100 * weights[k], 1), "text": "—"} for k in CRITERIA},
                "need": None, "_route": None, "_back": None, "_norm": zero,
            }

        route, norm = best["route"], best["norm"]
        need_wh = route.energy_wh + SAMPLE_ENERGY_WH + back.energy_wh * (1 + ctx.reserve)
        need_s = route.time_s + SAMPLE_TIME_S + back.time_s * (1 + ctx.reserve)
        reject = verdict = None
        if route.risk > ctx.risk_max:
            verdict, reject = "Riskli", f"Rota riski %{route.risk * 100:.0f}, sınır %{ctx.risk_max * 100:.0f}"
        elif back.risk > 1.5 * ctx.risk_max:
            verdict, reject = "Dönüşü riskli", f"Üsse dönüş riski %{back.risk * 100:.0f}, sınır %{ctx.risk_max * 150:.0f}"
        elif need_wh > ctx.energy_wh:
            verdict, reject = "Enerji yetersiz", f"Gidiş ve dönüş {need_wh:.2f} Wh ister, {ctx.energy_wh:.2f} Wh kaldı"
        elif need_s > ctx.time_s:
            verdict, reject = "Süre yetersiz", f"Gidiş ve dönüş {need_s / 60:.1f} dk ister, {max(ctx.time_s, 0) / 60:.1f} dk kaldı"
        elif t.failures >= 2:
            verdict, reject = "Tekrarlı başarısızlık", "İki kez denendi, başarısız oldu"

        text = {
            "science": f"{mean:.2f} ± {sigma:.2f}" + (f" × yenilik {novelty:.2f}" if novelty < 1 else ""),
            "info": f"{best['info']:.0f} m² yeni alan",
            "risk": f"%{route.risk * 100:.1f} olay olasılığı",
            "energy": f"{route.energy_wh + SAMPLE_ENERGY_WH:.2f} Wh",
            "time": f"{(route.time_s + SAMPLE_TIME_S) / 60:.1f} dk",
            "memory": "Yeni alan" if mem < 0.12 else f"Benzerlik {mem:.2f}",
        }
        return base | {
            "score": round(best["single"], 2),
            "single": best["single"],
            "rejected": tr(reject) if reject else None,
            "verdict": verdict or self._verdict(norm, mean),
            "criteria": {
                k: {"norm": round(norm[k], 3), "points": round(100 * weights[k] * best["good"][k], 2), "max": round(100 * weights[k], 1), "text": tr(text[k])}
                for k in CRITERIA
            },
            "need": {"energy_wh": round(need_wh, 3), "time_s": round(need_s, 1)},
            "_route": route, "_back": back, "_norm": best["good"],
        }

    # ------------------------------------------------------------------ görev ufku

    def _add_horizon(self, ctx: Context, cmap: CostMap, rows: list[dict[str, Any]], usable_e: float, usable_t: float) -> None:
        """Işın aramasıyla her aday için en iyi hedef sırasını bulur (kısıtlı oryantiring problemi)."""
        if not rows:
            return
        n = len(rows)
        style = STYLE_BY_ID["dengeli"]
        go_e = np.array([r["_route"].energy_wh for r in rows])
        go_t = np.array([r["_route"].time_s for r in rows])
        go_r = np.array([r["_route"].risk for r in rows])
        back_e = np.array([r["_back"].energy_wh for r in rows])
        back_t = np.array([r["_back"].time_s for r in rows])
        e = np.full((n, n), np.inf)
        s = np.full((n, n), np.inf)
        k = np.ones((n, n))
        if n > 1 and ctx.horizon_weight > 0:
            for a, ra in enumerate(rows):
                tree = cmap.tree(ra["x"], ra["y"], style)
                for b, rb in enumerate(rows):
                    if a != b and (route := tree.route(rb["x"], rb["y"], smooth=False)):
                        # Izgara yolu gerçek yoldan yaklaşık %5 uzundur
                        e[a, b], s[a, b], k[a, b] = route.energy_wh * 0.95, route.time_s * 0.95, route.risk
        value = np.array([r["criteria"]["science"]["norm"] for r in rows])
        kinds = [r["kind"] for r in rows]

        beam = [(value[a] * (1 - go_r[a]), (a,), go_e[a] + SAMPLE_ENERGY_WH, go_t[a] + SAMPLE_TIME_S, 1 - go_r[a]) for a in range(n)]
        best: dict[int, tuple[float, tuple[int, ...]]] = {b[1][0]: (b[0], b[1]) for b in beam}
        for _ in range(n - 1):
            grown = []
            for v, seq, ue, ut, alive in beam:
                a = seq[-1]
                for b in range(n):
                    if b in seq or not np.isfinite(e[a, b]):
                        continue
                    ne, nt = ue + e[a, b] + SAMPLE_ENERGY_WH, ut + s[a, b] + SAMPLE_TIME_S
                    if ne + back_e[b] * (1 + ctx.reserve) > usable_e or nt + back_t[b] * (1 + ctx.reserve) > usable_t:
                        continue
                    na = alive * (1 - k[a, b])
                    repeat = 0.74 ** sum(kinds[q] == kinds[b] for q in seq)
                    grown.append((v + value[b] * repeat * na, seq + (b,), ne, nt, na))
            if not grown:
                break
            grown.sort(key=lambda g: -g[0])
            per_first: dict[int, int] = {}
            beam = []
            for g in grown:
                c = per_first.get(g[1][0], 0)
                if c < 6:
                    per_first[g[1][0]] = c + 1
                    beam.append(g)
                    if g[0] > best[g[1][0]][0]:
                        best[g[1][0]] = (g[0], g[1])
        top = max(v for v, _ in best.values()) or 1.0
        for a, r in enumerate(rows):
            v, seq = best[a]
            r["horizon"] = round(v / top, 3)
            r["horizon_value"] = round(v, 3)
            r["plan"] = [rows[b]["id"] for b in seq]
            r["score"] = round((1 - ctx.horizon_weight) * r["single"] + ctx.horizon_weight * 100 * v / top, 2)

    def _add_confidence(self, rows: list[dict[str, Any]], weights: dict[str, float], hw: float, draws: int = 600) -> None:
        """Belirsizlik altında her adayın en iyi çıkma oranı."""
        if not rows:
            return
        good = np.array([[r["_norm"][c] for c in CRITERIA] for r in rows])
        sig = np.array([r["belief"]["sigma"] for r in rows])
        hor = np.array([r["horizon"] for r in rows])
        w = np.array([weights[c] for c in CRITERIA])
        rng = self._rng
        g = np.repeat(good[None], draws, axis=0)
        g[:, :, 0] += rng.normal(0, 1, (draws, len(rows))) * sig
        g[:, :, 2] = 1 - (1 - g[:, :, 2]) * np.exp(rng.normal(0, 0.3, (draws, len(rows))))
        g = np.clip(g, 0, 1)
        ww = w * np.exp(rng.normal(0, 0.18, (draws, len(w))))
        ww /= ww.sum(axis=1, keepdims=True)
        score = (1 - hw) * np.einsum("dcw,dw->dc", g, ww) + hw * hor
        wins = np.bincount(score.argmax(axis=1), minlength=len(rows)) / draws
        for r, p in zip(rows, wins):
            r["p_best"] = round(float(p), 3)

    # ------------------------------------------------------------------ rotalar ve açıklama

    def _alternatives(self, ctx: Context, cmap: CostMap, trees: dict[str, RouteTree], sel: dict[str, Any]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        kept: list[np.ndarray] = []

        def add(route: Route | None, name: str, chosen: bool) -> None:
            if route is None:
                return
            for other in kept:
                d = np.hypot(route.points[:, None, 0] - other[None, ::2, 0], route.points[:, None, 1] - other[None, ::2, 1]).min(axis=1)
                if d.max() < 1.2:  # neredeyse aynı yol: alternatif sayılmaz
                    return
            kept.append(route.points)
            out.append(route.summary() | {"name": name, "chosen": chosen, "points": route.polyline(2)})

        add(sel["_route"], STYLE_BY_ID[sel["_route"].style].name, True)
        for sid, tree in trees.items():
            if sid != sel["_route"].style:
                add(tree.route(sel["x"], sel["y"]), STYLE_BY_ID[sid].name, False)
        # Seçilen koridoru pahalılaştırıp gerçekten farklı bir geçit arar
        pts = sel["_route"].points
        saved = cmap.risk, cmap._weights
        cmap.risk, cmap._weights = cmap.risk.copy(), {}
        w = cmap.world
        for x, y in pts[8:-8:4]:
            j, i = w.to_cell(x, y)
            cmap.risk[max(j - 4, 0) : j + 5, max(i - 4, 0) : i + 5] += 0.004
        detour = cmap.tree(ctx.x, ctx.y, STYLE_BY_ID["dengeli"]).route(sel["x"], sel["y"])
        cmap.risk, cmap._weights = saved
        if detour is not None:
            add(cmap.evaluate(detour.points, "dengeli"), "Yedek geçit", False)
        return out

    def _explain(self, ctx: Context, rows: list[dict[str, Any]], sel: dict[str, Any] | None,
                 kept: dict[str, Any] | None, back: Route | None) -> list[str]:
        if not sel:
            n = len(rows)
            head = f"{n} hedefin tamamı elendi." if n else "Açık hedef kalmadı."
            lines = [f"{head} Üsse dönüş seçildi."]
            lines += [f"Hedef {r['id']}: {r['rejected']}." for r in rows if r["rejected"]]
            if back:
                lines.append(f"Dönüş rotası {back.length:.0f} m, {back.energy_wh:.2f} Wh, risk %{back.risk * 100:.1f}.")
            return lines
        rivals = [r for r in rows if not r["rejected"] and r["id"] != sel["id"]]
        crit = sel["criteria"]
        # Güçlü yan, hedefi rakiplerinden ayıran ölçüttür; rakip yoksa kendi tavanına en yakın olandır
        if rivals:
            lead = {k: crit[k]["points"] - sum(r["criteria"][k]["points"] for r in rivals) / len(rivals) for k in CRITERIA}
        else:
            lead = {k: crit[k]["points"] / max(crit[k]["max"], 1e-9) for k in CRITERIA}
        strong = [k for k in sorted(CRITERIA, key=lambda k: -lead[k])[:2] if lead[k] > 0.2] or [max(lead, key=lambda k: lead[k])]
        lines = [
            f"Hedef {sel['id']} ({sel['name']}) {sel['score']:.1f} puanla seçildi: "
            + ", ".join(f"{STRENGTHS[k]} ({crit[k]['text']})" for k in strong) + "."
        ]
        if kept:
            lines.append(
                f"Hedef {kept['id']} şu an {kept['score'] - sel['score']:.1f} puan önde, ama fark {self.SWITCH_MARGIN:.0f} puanlık değişim eşiğinin altında. Süren hedef korunuyor."
            )
        if rivals and not kept:
            r = rivals[0]
            gaps = {k: crit[k]["points"] - r["criteria"][k]["points"] for k in CRITERIA}
            key = max(gaps, key=lambda k: gaps[k])
            line = f"En yakın rakip {r['id']}, {sel['score'] - r['score']:.1f} puan geride."
            if gaps[key] > 0.5:
                line += f" Farkı en çok {CRITERION_NAMES[key].lower()} açtı: {crit[key]['text']} karşısında {r['criteria'][key]['text']}."
            lines.append(line)
        if len(sel["plan"]) > 1:
            lines.append(f"Ufuk planı: {' → '.join(sel['plan'])} → üs. Bu sıra kalan enerji ve süreye sığıyor.")
        for r in rows:
            if r["rejected"]:
                lines.append(f"Hedef {r['id']} elendi: {r['rejected']}.")
        if sel["p_best"] < 0.45 and rivals:
            lines.append(f"Karar güveni %{sel['p_best'] * 100:.0f}. Adaylar birbirine yakın, yeni gözlem seçimi değiştirebilir.")
        return lines

    @staticmethod
    def _counterfactual(rows: list[dict[str, Any]], sel: dict[str, Any] | None, weights: dict[str, float], hw: float) -> list[dict[str, Any]]:
        """Hangi ağırlık ne kadar değişseydi karar değişirdi?"""
        if not sel:
            return []
        out = []
        for k in CRITERIA:
            best = None
            for r in rows:
                if r["id"] == sel["id"]:
                    continue
                # Ağırlık k, w olurken diğerleri orantılı küçülür: S(w) = w*g_k + (1-w)*rest
                def split(row: dict[str, Any]) -> tuple[float, float]:
                    g = row["_norm"]
                    rest = sum(weights[c] * g[c] for c in CRITERIA if c != k) / max(1 - weights[k], 1e-9)
                    return g[k], rest

                gs, rs = split(sel)
                gr, rr = split(r)
                h = hw * (sel["horizon"] - r["horizon"]) / max(1 - hw, 1e-9)
                slope = (gs - rs) - (gr - rr)
                if abs(slope) < 1e-9:
                    continue
                w = -(rs - rr + h) / slope
                if 0 <= w <= 0.95 and 0.005 < abs(w - weights[k]) <= 0.3 and (best is None or abs(w - weights[k]) < abs(best[0] - weights[k])):
                    best = (w, r["id"])
            if best:
                out.append({"criterion": k, "name": CRITERION_NAMES[k], "from": round(weights[k], 3), "to": round(float(best[0]), 3), "target": best[1]})
        return sorted(out, key=lambda c: abs(c["to"] - c["from"]))[:3]


def targets_from_world(world: Any) -> list[Target]:
    """Görev başlangıcında yörünge verisinden gelen hedef listesi."""
    return [Target(s.id, s.kind, s.x, s.y, s.prior_mean, s.prior_sigma) for s in world.samples]


def reachable_summary(rows: Iterable[dict[str, Any]]) -> str:
    return ", ".join(f"{r['id']}: {r['verdict']}" for r in rows)
