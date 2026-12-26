"""Mars benzeri sanal arazi. Aynı parametreler her zaman aynı araziyi üretir."""

from __future__ import annotations

import base64
import math
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from typing import Any

import numpy as np
from scipy.ndimage import gaussian_filter, maximum_filter

from .noise import Noise

RES = 0.25  # yükseklik haritası düğüm aralığı (m)
CELL = 0.5  # planlama ızgarası hücresi (m)

REGOLITH, SAND, BEDROCK, CRATER_FLOOR = 0, 1, 2, 3
TERRAIN_NAMES = ("Regolit", "Kum", "Ana kaya", "Krater tabanı")
# Yuvarlanma direnci katsayıları: gevşek zeminde artar. Tasarım kabulüdür, saha testiyle güncellenmelidir.
ROLLING = np.array([0.11, 0.21, 0.07, 0.15])
SLIP_GAIN = np.array([0.35, 0.95, 0.22, 0.55])

GRAVITY = {"earth": 9.81, "mars": 3.71}

SAMPLE_KINDS: dict[str, dict[str, Any]] = {
    "kil": {"name": "Kil minerali", "base": 0.74, "note": "Suyla etkileşim izi taşır, organik korunum olasılığı yüksektir."},
    "sulfat": {"name": "Sülfat damarı", "base": 0.62, "note": "Buharlaşan su kütlelerinin kaydıdır."},
    "karbonat": {"name": "Karbonat", "base": 0.68, "note": "Eski atmosfer ve su kimyasını yansıtır."},
    "hematit": {"name": "Hematit küreciği", "base": 0.52, "note": "Sulu ortamda oksitlenmeye işaret eder."},
    "bazalt": {"name": "Bazalt", "base": 0.34, "note": "Volkanik köken ve yaş için referans örnektir."},
    "olivin": {"name": "Olivin", "base": 0.46, "note": "Manto kökenli malzemeye işaret eder."},
}

HAZARD_KINDS = {
    "kum_tuzagi": "Kum tuzağı",
    "gevsek_yamac": "Gevşek yamaç",
    "yarik": "Yarıklı zemin",
}


@dataclass(frozen=True)
class WorldParams:
    seed: int = 2026
    size: int = 96
    relief: float = 0.5
    craters: int = 6
    rock_density: float = 0.45
    sand: float = 0.4
    samples: int = 7
    hazards: int = 4
    gravity: str = "earth"

    def clamped(self) -> "WorldParams":
        def lim(v: float, a: float, b: float) -> float:
            return max(a, min(b, v))

        return WorldParams(
            seed=int(self.seed) % 1_000_000,
            size=min((64, 96, 128), key=lambda s: abs(s - self.size)),
            relief=lim(float(self.relief), 0.0, 1.0),
            craters=int(lim(self.craters, 0, 14)),
            rock_density=lim(float(self.rock_density), 0.0, 1.0),
            sand=lim(float(self.sand), 0.0, 1.0),
            samples=int(lim(self.samples, 1, 12)),
            hazards=int(lim(self.hazards, 0, 10)),
            gravity=self.gravity if self.gravity in GRAVITY else "earth",
        )


@dataclass
class Crater:
    x: float
    y: float
    r: float
    depth: float
    rim: float


@dataclass
class Hazard:
    id: str
    kind: str
    x: float
    y: float
    r: float
    severity: float
    known_from_orbit: bool


@dataclass
class SampleSite:
    id: str
    kind: str
    x: float
    y: float
    prior_mean: float
    prior_sigma: float
    true_value: float  # yalnızca simülasyonun bildiği gerçek değer; arayüze gönderilmez
    context: str


def smoothstep(a: float, b: float, x: np.ndarray | float) -> np.ndarray:
    t = np.clip((np.asarray(x, dtype=np.float64) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


@dataclass
class World:
    cell = CELL
    params: WorldParams
    craters: list[Crater] = field(default_factory=list)
    hazards: list[Hazard] = field(default_factory=list)
    samples: list[SampleSite] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.params = self.params.clamped()
        p = self.params
        self.half = p.size / 2
        self.g = GRAVITY[p.gravity]
        self.n = int(p.size / RES) + 1
        self.m = int(p.size / CELL)
        self.base = (-p.size * 0.34, -p.size * 0.30)
        self.base_yaw = 0.62
        self._rng = np.random.default_rng(p.seed)
        self._n1 = Noise(p.seed)
        self._n2 = Noise(p.seed + 101)
        self._n3 = Noise(p.seed + 202)
        self._n4 = Noise(p.seed + 303)
        self._place_craters()
        self._base_h = 0.0
        self._base_h = float(self._raw_height(np.array(self.base[0]), np.array(self.base[1])))

        axis = np.linspace(-self.half, self.half, self.n)
        gx, gy = np.meshgrid(axis, axis)
        self.height_map = self._shape_height(gx, gy).astype(np.float32)
        self.type_map = self._terrain_types(gx, gy)
        self._build_planning_layers()
        self._place_samples()
        self._place_hazards()
        self._place_rocks()
        self._rock_cache: dict[tuple[int, int, int], np.ndarray] = {}

    def __reduce__(self) -> tuple[Any, ...]:
        """Başka sürece yalnız parametreler gider, arazi orada aynı biçimde yeniden üretilir."""
        return get_world, (self.params,)

    # ------------------------------------------------------------------ yükseklik

    def _place_craters(self) -> None:
        p, rng = self.params, self._rng
        tries = 0
        while len(self.craters) < p.craters and tries < 400:
            tries += 1
            r = float(np.clip(2.2 * (1 - rng.random()) ** (-1 / 2.4), 2.2, 11.0)) * (p.size / 96) ** 0.5
            x, y = rng.uniform(-self.half * 0.92, self.half * 0.92, 2)
            if math.hypot(x - self.base[0], y - self.base[1]) < r + 6:
                continue
            if any(math.hypot(x - c.x, y - c.y) < 0.9 * (r + c.r) for c in self.craters):
                continue
            depth = r * rng.uniform(0.09, 0.22)
            self.craters.append(Crater(float(x), float(y), r, float(depth), float(depth * rng.uniform(0.18, 0.3))))

    def _raw_height(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """İç bölge, dış bölge ve ufuk için tek ve sürekli yükseklik fonksiyonu."""
        k = 0.15 + 0.85 * self.params.relief
        warp = 5.0 * self._n2.fbm(x / 60, y / 60, 3)
        h = k * 3.4 * self._n1.fbm((x + warp) / 42, (y - warp) / 42, 5)
        h = h + k * 0.45 * self._n3.fbm(x / 8.5, y / 8.5, 4)
        h = h + 0.05 * self._n4.fbm(x / 1.7, y / 1.7, 3)
        h = h + k * 1.6 * smoothstep(0.62, 0.9, self._n2.ridged(x / 70, y / 70, 3))
        r = np.hypot(x, y)
        ramp = smoothstep(self.half * 1.25, self.half * 5.5, r)
        h = h + ramp * (8 + 46 * smoothstep(0.35, 0.85, self._n3.ridged(x / 230, y / 230, 4)))
        for c in self.craters:
            ang = np.arctan2(y - c.y, x - c.x)
            wob = 1 + 0.07 * np.sin(3 * ang + c.x) + 0.04 * np.sin(5 * ang + c.y)
            d = np.hypot(x - c.x, y - c.y) / (c.r * wob)
            inside = d < 1
            bowl = np.where(inside, c.depth * (np.minimum(d, 1) ** 2.3 - 1), 0.0)
            rim = c.rim * np.exp(-(((d - 1) / 0.17) ** 2))
            ejecta = 0.35 * c.rim * np.where(inside, d * d, np.exp(-2.4 * np.maximum(d - 1, 0)))
            h = h + bowl + rim + ejecta
        return h

    def _shape_height(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        h = self._raw_height(x, y)
        dunes = self._sand_mask(x, y) * 0.07 * np.sin((x * 0.86 + y * 0.5) * 2.3 + 3 * self._n2.perlin(x / 6, y / 6))
        flat = 1 - smoothstep(2.0, 6.0, np.hypot(x - self.base[0], y - self.base[1]))
        return (h + dunes) * (1 - flat) + self._base_h * flat

    def _sand_mask(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        level = 0.42 - 0.75 * self.params.sand
        return smoothstep(level, level + 0.22, self._n4.fbm(x / 21 + 40, y / 21 - 12, 3))

    def _terrain_types(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        t = np.zeros(x.shape, dtype=np.uint8)
        rock = self._n3.fbm(x / 15 - 7, y / 15 + 22, 4) > 0.26
        t[rock] = BEDROCK
        t[self._sand_mask(x, y) > 0.5] = SAND
        for c in self.craters:
            t[np.hypot(x - c.x, y - c.y) < c.r * 0.62] = CRATER_FLOOR
        return t

    def outer_terrain(self, nodes: int = 129, extent: float = 620.0) -> dict[str, Any]:
        """Ufka kadar uzanan düşük çözünürlüklü arazi. Kenarda sık, uzakta seyrek örneklenir."""
        t = np.linspace(-1, 1, nodes)
        axis = np.sign(t) * (self.half * 0.9 * np.abs(t) + (extent - self.half * 0.9) * np.abs(t) ** 3.2)
        gx, gy = np.meshgrid(axis, axis)
        h = self._raw_height(gx, gy)
        inside = np.maximum(np.abs(gx), np.abs(gy)) < self.half
        h = np.where(inside, h - 1.5 * smoothstep(0, 4, self.half - np.maximum(np.abs(gx), np.abs(gy))), h)
        return {"nodes": nodes, "axis": [round(float(a), 3) for a in axis], "height": _quant(h.astype(np.float32))}

    # ------------------------------------------------------------------ planlama katmanları

    def _build_planning_layers(self) -> None:
        h = self.height_map.astype(np.float64)
        near = gaussian_filter(h, 1.6)
        gy, gx = np.gradient(near, RES)
        self.slope_map = np.degrees(np.arctan(np.hypot(gx, gy))).astype(np.float32)
        far = gaussian_filter(h, 7)
        gyo, gxo = np.gradient(far, RES)
        orbital = np.degrees(np.arctan(np.hypot(gxo, gyo)))

        self.cell_axis = -self.half + (np.arange(self.m) + 0.5) * CELL
        idx = np.arange(self.m) * 2 + 1  # hücre merkezine denk gelen düğüm
        sel = np.ix_(idx, idx)
        self.cell_height = near[sel]
        self.cell_height_orbital = far[sel]
        # Rover'ın ayak izi içindeki en dik nokta esas alınır: ortalama eğim krater duvarını gizler
        self.cell_slope = maximum_filter(self.slope_map[sel].astype(np.float64), size=3)
        self.cell_slope_orbital = orbital[sel]
        self.cell_type = self.type_map[sel]

    # ------------------------------------------------------------------ nesneler

    def _free(self, x: float, y: float, margin: float) -> bool:
        return max(abs(x), abs(y)) < self.half - margin

    def _place_samples(self) -> None:
        p, rng = self.params, self._rng
        kind_shift = {k: float(rng.normal(0, 0.11)) for k in SAMPLE_KINDS}
        min_gap = 9.0 * (p.size / 96)
        for i in range(p.samples):
            for attempt in range(600):
                gap = min_gap * (1 - attempt / 700)
                if self.craters and rng.random() < 0.45:
                    c = self.craters[int(rng.integers(len(self.craters)))]
                    ang, rad = rng.uniform(0, 2 * np.pi), c.r * rng.choice([0.25, 1.3])
                    x, y = c.x + rad * math.cos(ang), c.y + rad * math.sin(ang)
                    context = "Krater tabanı" if rad < c.r else "Krater kenarı"
                else:
                    x, y = rng.uniform(-self.half + 5, self.half - 5, 2)
                    context = TERRAIN_NAMES[self.terrain_type(x, y)]
                if not self._free(x, y, 4.5):
                    continue
                if math.hypot(x - self.base[0], y - self.base[1]) < 9:
                    continue
                if any(math.hypot(x - s.x, y - s.y) < gap for s in self.samples):
                    continue
                if self.slope_at(x, y) > 13:
                    continue
                break
            else:
                continue
            if "Krater tabanı" in context:
                kind = str(rng.choice(["kil", "sulfat", "karbonat"], p=[0.5, 0.35, 0.15]))
            elif "kenar" in context:
                kind = str(rng.choice(["hematit", "olivin", "bazalt", "kil"], p=[0.35, 0.3, 0.2, 0.15]))
            else:
                kind = str(rng.choice(list(SAMPLE_KINDS), p=[0.12, 0.2, 0.15, 0.2, 0.2, 0.13]))
            mean = SAMPLE_KINDS[kind]["base"]
            truth = float(np.clip(mean + kind_shift[kind] + rng.normal(0, 0.1), 0.05, 0.99))
            prior = float(np.clip(mean + rng.normal(0, 0.09), 0.08, 0.95))
            self.samples.append(
                SampleSite(chr(65 + i), kind, float(x), float(y), round(prior, 3), 0.17, round(truth, 3), context)
            )

    def _place_hazards(self) -> None:
        p, rng = self.params, self._rng
        for i in range(p.hazards):
            for _ in range(200):
                if self.samples and rng.random() < 0.55:
                    s = self.samples[int(rng.integers(len(self.samples)))]
                    t = rng.uniform(0.45, 0.85)
                    x = self.base[0] + (s.x - self.base[0]) * t + rng.normal(0, 3)
                    y = self.base[1] + (s.y - self.base[1]) * t + rng.normal(0, 3)
                else:
                    x, y = rng.uniform(-self.half * 0.85, self.half * 0.85, 2)
                r = float(rng.uniform(2.2, 5.0))
                if math.hypot(x - self.base[0], y - self.base[1]) < r + 6:
                    continue
                if any(math.hypot(x - s.x, y - s.y) < r + 1.5 for s in self.samples):
                    continue
                if any(math.hypot(x - o.x, y - o.y) < r + o.r + 1 for o in self.hazards):
                    continue
                kind = "kum_tuzagi" if self.terrain_type(x, y) == SAND else str(rng.choice(list(HAZARD_KINDS)))
                self.hazards.append(
                    Hazard(f"T{i + 1}", kind, float(x), float(y), r, float(rng.uniform(0.45, 1.0)), bool(rng.random() < 0.6))
                )
                break

    def _place_rocks(self) -> None:
        p, rng = self.params, self._rng
        target = int((70 + 950 * p.rock_density) * (p.size / 96) ** 2)
        n = target * 4
        xy = rng.uniform(-self.half + 0.6, self.half - 0.6, (n, 2))
        x, y = xy[:, 0], xy[:, 1]
        density = 0.18 + 0.82 * smoothstep(-0.15, 0.4, self._n2.fbm(x / 13 + 9, y / 13 - 3, 3))
        for c in self.craters:
            d = np.hypot(x - c.x, y - c.y) / c.r
            density = np.maximum(density, 0.95 * np.exp(-(((d - 1.15) / 0.3) ** 2)))
            density = np.where(d < 0.6, density * 0.35, density)
        keep = rng.random(n) < density
        r = np.clip(0.075 * (1 - rng.random(n)) ** (-1 / 1.75), 0.075, 1.25)
        keep &= np.hypot(x - self.base[0], y - self.base[1]) > 4.0 + r
        for s in self.samples:
            keep &= np.hypot(x - s.x, y - s.y) > 1.25 + r
        idx = np.flatnonzero(keep)[:target]
        x, y, r = x[idx], y[idx], r[idx]
        order = np.argsort(-r)
        x, y, r = x[order], y[order], r[order]
        self.rocks = np.zeros(len(x), dtype=[
            ("x", "f4"), ("y", "f4"), ("r", "f4"), ("h", "f4"), ("yaw", "f4"), ("variant", "u1"), ("tint", "f4"),
        ])
        self.rocks["x"], self.rocks["y"], self.rocks["r"] = x, y, r
        self.rocks["h"] = r * rng.uniform(0.65, 1.25, len(r))
        self.rocks["yaw"] = rng.uniform(0, 2 * np.pi, len(r))
        self.rocks["variant"] = rng.integers(0, 6, len(r))
        self.rocks["tint"] = rng.uniform(0, 1, len(r))

    # ------------------------------------------------------------------ sorgular

    def height(self, x: Any, y: Any) -> Any:
        """Çift doğrusal arazi yüksekliği (kaya hariç). Skaler veya dizi kabul eder."""
        fx = np.clip((np.asarray(x, dtype=np.float64) + self.half) / RES, 0, self.n - 1.001)
        fy = np.clip((np.asarray(y, dtype=np.float64) + self.half) / RES, 0, self.n - 1.001)
        i, j = fx.astype(np.int64), fy.astype(np.int64)
        u, v = fx - i, fy - j
        h = self.height_map
        return (h[j, i] * (1 - u) + h[j, i + 1] * u) * (1 - v) + (h[j + 1, i] * (1 - u) + h[j + 1, i + 1] * u) * v

    def slope_at(self, x: float, y: float) -> float:
        i = int(np.clip(round((x + self.half) / RES), 0, self.n - 1))
        j = int(np.clip(round((y + self.half) / RES), 0, self.n - 1))
        return float(self.slope_map[j, i])

    def terrain_type(self, x: float, y: float) -> int:
        i = int(np.clip(round((x + self.half) / RES), 0, self.n - 1))
        j = int(np.clip(round((y + self.half) / RES), 0, self.n - 1))
        return int(self.type_map[j, i])

    def rocks_near(self, x: float, y: float, radius: float) -> np.ndarray:
        """(x, y) çevresindeki kayaların indisleri. Aynı 2 m'lik bölgede sonuç önbelleklenir."""
        key = (int(x // 2), int(y // 2), int(radius * 10))
        hit = self._rock_cache.get(key)
        if hit is None:
            cx, cy = (key[0] + 0.5) * 2, (key[1] + 0.5) * 2
            d = np.hypot(self.rocks["x"] - cx, self.rocks["y"] - cy) - self.rocks["r"]
            hit = np.flatnonzero(d < radius + 1.5)
            if len(self._rock_cache) > 4000:
                self._rock_cache.clear()
            self._rock_cache[key] = hit
        return hit

    def drive_height(self, x: np.ndarray, y: np.ndarray, near: np.ndarray) -> np.ndarray:
        """Tekerleğin bastığı yükseklik: arazi + aşılabilir kayaların profili."""
        h = self.height(x, y)
        if len(near):
            rk = self.rocks[near]
            d2 = (x[:, None] - rk["x"]) ** 2 + (y[:, None] - rk["y"]) ** 2
            prof = 1 - d2 / (rk["r"] ** 2)
            bump = np.where(prof > 0, rk["h"] * np.sqrt(np.maximum(prof, 0)), 0.0)
            h = h + np.minimum(bump.max(axis=1), 0.2)
        return h

    def hazard_at(self, x: float, y: float) -> Hazard | None:
        for z in self.hazards:
            if (x - z.x) ** 2 + (y - z.y) ** 2 < z.r * z.r:
                return z
        return None

    def to_cell(self, x: float, y: float) -> tuple[int, int]:
        i = int(np.clip((x + self.half) / CELL, 0, self.m - 1))
        j = int(np.clip((y + self.half) / CELL, 0, self.m - 1))
        return j, i

    # ------------------------------------------------------------------ dışa aktarım

    def payload(self) -> dict[str, Any]:
        rk = self.rocks
        return {
            "params": asdict(self.params),
            "size": self.params.size,
            "nodes": self.n,
            "res": RES,
            "cell": CELL,
            "cells": self.m,
            "gravity": self.g,
            "base": {"x": self.base[0], "y": self.base[1], "yaw": self.base_yaw},
            "height": _quant(self.height_map),
            "types": base64.b64encode(self.type_map.tobytes()).decode(),
            "outer": self.outer_terrain(),
            "rocks": [
                [round(float(a), 3) for a in (r["x"], r["y"], r["r"], r["h"], r["yaw"], r["variant"], r["tint"])]
                for r in rk
            ],
            "craters": [{k: round(v, 3) for k, v in asdict(c).items()} for c in self.craters],
            "hazards": [asdict(z) | {"name": HAZARD_KINDS[z.kind]} for z in self.hazards],
            "samples": [
                {"id": s.id, "kind": s.kind, "name": SAMPLE_KINDS[s.kind]["name"], "x": round(s.x, 3), "y": round(s.y, 3), "context": s.context}
                for s in self.samples
            ],
        }


@lru_cache(maxsize=6)
def get_world(params: WorldParams) -> World:
    """Arazi üretildikten sonra değişmez, bu yüzden aynı parametreler için paylaşılır."""
    return World(params)


def _quant(a: np.ndarray) -> dict[str, Any]:
    """float32 diziyi uint16'ya sıkıştırır; hata aralığın 1/65535'i kadardır."""
    lo, hi = float(a.min()), float(a.max())
    scale = (hi - lo) / 65535 or 1e-9
    q = np.round((a - lo) / scale).astype("<u2")
    return {"min": lo, "scale": scale, "data": base64.b64encode(q.tobytes()).decode()}
