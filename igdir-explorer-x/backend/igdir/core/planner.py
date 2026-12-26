"""Risk ağırlıklı küresel rota planlayıcı ve yol takipçisi.

Maliyet haritası yalnızca rover'ın bildiklerinden (Knowledge) üretilir. Keşfedilmemiş hücrelerde
düşük çözünürlüklü yörünge verisi ve belirsizlik payı kullanılır.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import dijkstra

from .energy import hotel_load
from .sensors import Knowledge
from .spec import LIMITS, MASS, SPEC
from .world import ROLLING, SAND, smoothstep

LETHAL = 1e6
CRUISE = 0.4  # planlamada kullanılan seyir hızı (m/s)
_ETA = SPEC["drive"]["efficiency"]


@dataclass(frozen=True)
class Style:
    id: str
    name: str
    risk: float
    energy: float
    time: float


STYLES = (
    Style("guvenli", "Güvenli", risk=6.0, energy=0.5, time=0.2),
    Style("dengeli", "Dengeli", risk=1.6, energy=1.0, time=0.5),
    Style("hizli", "Hızlı", risk=0.25, energy=0.3, time=1.0),
)
STYLE_BY_ID = {s.id: s for s in STYLES}


@dataclass
class Route:
    points: np.ndarray  # (N, 2) dünya koordinatı
    length: float
    energy_wh: float
    time_s: float
    risk: float  # rota boyunca olay olasılığı, 0..1
    unknown: float  # keşfedilmemiş hücre oranı
    max_slope: float
    style: str = "dengeli"

    def summary(self) -> dict:
        return {
            "length": round(self.length, 2),
            "energy_wh": round(self.energy_wh, 3),
            "time_s": round(self.time_s, 1),
            "risk": round(self.risk, 4),
            "unknown": round(self.unknown, 3),
            "max_slope": round(self.max_slope, 1),
            "style": self.style,
        }

    def polyline(self, step: int = 2) -> list[list[float]]:
        pts = self.points[::step]
        if len(self.points) and (len(pts) == 0 or not np.array_equal(pts[-1], self.points[-1])):
            pts = np.vstack([pts, self.points[-1]])
        return [[round(float(a), 2), round(float(b), 2)] for a, b in pts]


class Grid8:
    """8 komşulu ızgara grafının sabit yapısı. Boyut başına bir kez kurulur."""

    _cache: dict[tuple[int, float], "Grid8"] = {}

    def __init__(self, m: int, cell: float):
        idx = np.arange(m * m).reshape(m, m)
        src, dst, dist = [], [], []
        for dj, di in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a = idx[: m - dj, max(0, -di) : m - max(0, di)]
            b = idx[dj:, max(0, di) : m - max(0, -di)]
            length = cell * math.hypot(dj, di)
            for s, d in ((a, b), (b, a)):
                src.append(s.ravel())
                dst.append(d.ravel())
                dist.append(np.full(s.size, length))
        s, d, ln = np.concatenate(src), np.concatenate(dst), np.concatenate(dist)
        order = coo_matrix((np.arange(1, len(s) + 1, dtype=np.float64), (s, d)), shape=(m * m, m * m)).tocsr()
        perm = order.data.astype(np.int64) - 1
        self.m = m
        self.src, self.dst, self.len = s[perm], d[perm], ln[perm]
        self.indptr, self.indices = order.indptr, order.indices

    @classmethod
    def get(cls, m: int, cell: float) -> "Grid8":
        if (m, cell) not in cls._cache:
            cls._cache[m, cell] = cls(m, cell)
        return cls._cache[m, cell]


class CostMap:
    """Bilinen haritadan risk, hız ve geçilmezlik katmanları. rescue: yol kalmadığında dönüş için eğim sınırını gevşetir."""

    def __init__(self, know: Knowledge, night: bool = False, rescue: bool = False):
        self.know = know
        w = self.world = know.world
        ex = know.explored
        self.height = np.where(ex, w.cell_height, w.cell_height_orbital)
        self.slope = np.where(ex, w.cell_slope, w.cell_slope_orbital * 1.15)
        self.type = w.cell_type
        m = w.m
        ax = w.cell_axis

        lethal = self.slope > LIMITS["max_slope_deg"] + (5 if rescue else 2 - know.slope_margin)
        lethal |= know.closed if rescue else know.closed | know.learned
        edge = 3
        lethal[:edge] = lethal[-edge:] = True
        lethal[:, :edge] = lethal[:, -edge:] = True

        risk = 0.0002 + 0.02 * smoothstep(9, 24, self.slope)
        risk = risk + np.where(self.type == SAND, 0.0006, 0.0)
        risk = risk + np.where(ex, 0.0, 0.0011) + (0.05 * know.learned if rescue else 0.0)

        rocks = w.rocks[know.rocks]
        rocks = rocks[rocks["h"] > LIMITS["max_step"] * 0.85]
        clear = 0.42
        for x, y, r in zip(rocks["x"], rocks["y"], rocks["r"]):
            reach = r + clear + 0.9
            i0, i1 = np.searchsorted(ax, (x - reach, x + reach))
            j0, j1 = np.searchsorted(ax, (y - reach, y + reach))
            if i0 == i1 or j0 == j1:
                continue
            d = np.hypot(ax[i0:i1][None, :] - x, ax[j0:j1][:, None] - y) - r
            lethal[j0:j1, i0:i1] |= d < clear
            risk[j0:j1, i0:i1] += 0.012 * np.clip(1 - (d - clear) / 0.9, 0, 1) ** 2

        gx, gy = np.meshgrid(ax, ax)
        for z in w.hazards:
            if z.id in know.hazards:
                d = np.hypot(gx - z.x, gy - z.y)
                risk = risk + z.severity * 0.055 * (1 - smoothstep(z.r, z.r + 1.2, d))
        self.lethal = lethal
        self.risk = risk
        self.speed = CRUISE * (1 - 0.45 * smoothstep(5, 20, self.slope)) * np.where(self.type == SAND, 0.8, 1.0)
        self.crr = ROLLING[self.type]
        self.hotel = hotel_load(moving=True, computing=True, lights=night)
        self._grid = Grid8.get(m, w.cell)
        self._weights: dict[str, np.ndarray] = {}

    def _edge_weights(self, style: Style) -> np.ndarray:
        if style.id in self._weights:
            return self._weights[style.id]
        g = self._grid
        ra, sp, crr, h = self.risk.ravel(), self.speed.ravel(), self.crr.ravel(), self.height.ravel()
        le = self.lethal.ravel()
        s, d, ln = g.src, g.dst, g.len
        risk = 0.5 * (ra[s] + ra[d]) * ln
        time = ln / (0.5 * (sp[s] + sp[d]))
        force = MASS * self.world.g * np.maximum(0.5 * (crr[s] + crr[d]) * ln + (h[d] - h[s]), 0.0)
        energy = force / _ETA / 3600 + self.hotel * time / 3600
        # Birimler tipik bir metrelik hareketle ölçeklenir: 0.03 Wh, 2.5 s, 0.002 olay olasılığı
        w = 0.35 * ln + style.energy * energy / 0.03 + style.time * time / 2.5 + style.risk * risk / 0.002
        w = np.where(le[s] | le[d], LETHAL, w)
        self._weights[style.id] = w
        return w

    def _index(self, x: float, y: float) -> int:
        j, i = self.world.to_cell(x, y)
        return j * self.world.m + i

    def _free_near(self, x: float, y: float) -> int:
        """Konum engel payının içindeyse en yakın güvenli hücreyi kullanır."""
        k = self._index(x, y)
        if not self.lethal.ravel()[k]:
            return k
        ax = self.world.cell_axis
        d = np.hypot(ax[None, :] - x, ax[:, None] - y)
        d = np.where(self.lethal, 1e9, d)
        return int(np.argmin(d))

    def tree(self, x: float, y: float, style: Style, reverse: bool = False) -> "RouteTree":
        g = self._grid
        n = g.m * g.m
        graph = csr_matrix((self._edge_weights(style), g.indices, g.indptr), shape=(n, n))
        if reverse:
            graph = graph.T.tocsr()
        src = self._free_near(x, y)
        dist, pred = dijkstra(graph, directed=True, indices=src, return_predecessors=True)
        return RouteTree(self, style, src, (x, y), dist, pred, reverse)

    def lookup(self, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        w = self.world
        i = np.clip(((pts[:, 0] + w.half) / w.cell).astype(np.int64), 0, w.m - 1)
        j = np.clip(((pts[:, 1] + w.half) / w.cell).astype(np.int64), 0, w.m - 1)
        return j, i

    def evaluate(self, pts: np.ndarray, style: str = "dengeli") -> Route:
        """Bir yolun uzunluk, enerji, süre ve risk integralini hesaplar."""
        if len(pts) < 2:
            return Route(pts, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, style)
        seg = np.hypot(*(pts[1:] - pts[:-1]).T)
        j, i = self.lookup(pts)
        risk, sp, crr = self.risk[j, i], self.speed[j, i], self.crr[j, i]
        h = self.height[j, i]
        mid = lambda a: 0.5 * (a[1:] + a[:-1])  # noqa: E731
        time = seg / mid(sp)
        rise = np.maximum(mid(crr) * seg + (h[1:] - h[:-1]), 0.0)
        energy = (MASS * self.world.g * rise / _ETA + self.hotel * time) / 3600
        lethal = self.lethal[j, i]
        exposure = float((mid(risk) * seg).sum()) + 0.05 * float(lethal[1:-1].sum())
        return Route(
            pts,
            float(seg.sum()),
            float(energy.sum()),
            float(time.sum()),
            1 - math.exp(-exposure),
            float((~self.know.explored[j, i]).mean()),
            float(self.slope[j, i].max()),
            style,
        )

    def blocked(self, pts: np.ndarray) -> bool:
        """Yol, yeni öğrenilen bir engelin içinden geçiyor mu?"""
        if len(pts) < 3:
            return False
        j, i = self.lookup(pts)
        return bool(self.lethal[j, i][1:].any())

    def _inside(self, a: np.ndarray, b: np.ndarray, n: int = 24) -> np.ndarray:
        """a[i]-b[i] çizgilerinin engel payının içinde kalan uzunluğu (n örnekle)"""
        t = ((np.arange(n) + 0.5) / n)[:, None, None]
        hit = self.lethal[self.lookup((a + (b - a) * t).reshape(-1, 2))].reshape(n, -1)
        return hit.mean(0) * np.hypot(*(b - a).T)

    def smooth(self, pts: np.ndarray, style: Style) -> np.ndarray:
        """Zikzağı düzeltir, köşeleri yuvarlar. Yuvarlanınca engel payına girecek köşe olduğu gibi kalır."""
        out = self._shortcut(pts, style)
        for _ in range(2):
            if len(out) < 3:
                break
            a, b, c = out[:-2], out[1:-1], out[2:]
            p, q = 0.2 * a + 0.8 * b, 0.8 * b + 0.2 * c
            sharp = self._inside(p, q) > self._inside(p, b) + self._inside(b, q) + 1e-9
            out = np.vstack([out[:1], *([b[i]] if s else [p[i], q[i]] for i, s in enumerate(sharp)), out[-1:]])
        return resample(out, 0.25)

    def _shortcut(self, pts: np.ndarray, style: Style) -> np.ndarray:
        """Izgara zikzaklarını, genelleştirilmiş maliyeti artırmadan düzeltir."""
        cost_cell = 0.35 + style.risk * self.risk / 0.002 + style.energy * (self.crr * MASS * self.world.g / _ETA / 3600) / 0.03
        cost_cell = cost_cell + np.where(self.lethal, 1e4, 0)

        def cost(p: np.ndarray) -> float:
            j, i = self.lookup(p)
            seg = np.hypot(*(p[1:] - p[:-1]).T)
            c = cost_cell[j, i]
            return float((0.5 * (c[1:] + c[:-1]) * seg).sum())

        out = [pts[0]]
        k = 0
        while k < len(pts) - 1:
            best = k + 1
            for step in (24, 16, 10, 6, 3):
                e = min(k + step, len(pts) - 1)
                if e <= best:
                    continue
                n = max(int(math.hypot(*(pts[e] - pts[k])) / 0.2), 2)
                line = pts[k] + (pts[e] - pts[k]) * np.linspace(0, 1, n)[:, None]
                old = pts[k : e + 1]
                if cost(line) <= cost(old) * 1.02 and self._inside(pts[k : k + 1], pts[e : e + 1], 96)[0] <= self._inside(old[:-1], old[1:], 12).sum() + 1e-9:
                    best = e
                    break
            out.append(pts[best])
            k = best
        return np.array(out)


@dataclass
class RouteTree:
    """Tek kaynaktan (veya tek hedefe) bütün hücrelere en iyi yollar."""

    cmap: CostMap
    style: Style
    source: int
    origin: tuple[float, float]
    dist: np.ndarray
    pred: np.ndarray
    reverse: bool

    def route(self, x: float, y: float, smooth: bool = True) -> Route | None:
        cm = self.cmap
        w = cm.world
        end = cm._free_near(x, y)
        if not np.isfinite(self.dist[end]) or self.dist[end] >= LETHAL:
            return None
        cells = [end]
        while cells[-1] != self.source:
            p = int(self.pred[cells[-1]])
            if p < 0:
                return None
            cells.append(p)
        if not self.reverse:
            cells.reverse()
        arr = np.array(cells)
        pts = np.stack([w.cell_axis[arr % w.m], w.cell_axis[arr // w.m]], axis=1)
        a, b = (self.origin, (x, y)) if not self.reverse else ((x, y), self.origin)
        pts[0] = a
        if len(pts) == 1:
            pts = np.vstack([pts, b])
        else:
            pts[-1] = b
        if smooth and len(pts) > 3:
            pts = cm.smooth(pts, self.style)
        return cm.evaluate(pts, self.style.id)


def resample(pts: np.ndarray, step: float) -> np.ndarray:
    seg = np.hypot(*(pts[1:] - pts[:-1]).T)
    s = np.concatenate([[0], np.cumsum(seg)])
    if s[-1] < 1e-6:
        return pts[:1]
    q = np.linspace(0, s[-1], max(int(s[-1] / step) + 1, 2))
    return np.stack([np.interp(q, s, pts[:, 0]), np.interp(q, s, pts[:, 1])], axis=1)


@dataclass
class Follower:
    """Düzenlenmiş pure pursuit yol takipçisi (Nav2 RPP denetleyicisiyle aynı mantık)."""

    path: np.ndarray
    tolerance: float = 0.22
    index: int = 0
    _s: np.ndarray = field(init=False)

    def __post_init__(self) -> None:
        seg = np.hypot(*(self.path[1:] - self.path[:-1]).T) if len(self.path) > 1 else np.zeros(0)
        self._s = np.concatenate([[0.0], np.cumsum(seg)])

    def remaining(self, x: float, y: float) -> float:
        return float(self._s[-1] - self._s[self.index] + math.hypot(*(self.path[self.index] - (x, y))))

    def command(self, x: float, y: float, yaw: float, vmax: float) -> tuple[float, float, bool]:
        p = self.path
        goal = p[-1]
        to_goal = math.hypot(goal[0] - x, goal[1] - y)
        if to_goal < self.tolerance:
            return 0.0, 0.0, True
        lo, hi = self.index, min(self.index + 30, len(p))
        self.index = lo + int(np.argmin(np.hypot(p[lo:hi, 0] - x, p[lo:hi, 1] - y)))
        look = 0.55 + 0.6 * vmax
        k = min(int(np.searchsorted(self._s, self._s[self.index] + look)), len(p) - 1)
        tx, ty = p[k]
        err = math.atan2(ty - y, tx - x) - yaw
        err = math.atan2(math.sin(err), math.cos(err))
        wmax = LIMITS["max_yaw_rate"]
        if abs(err) > 0.75:
            return 0.0, math.copysign(wmax * 0.8, err), False
        dist = max(math.hypot(tx - x, ty - y), 0.3)
        curv = 2 * math.sin(err) / dist
        v = vmax * max(0.25, 1 - 1.1 * abs(err)) * min(1.0, 0.3 + to_goal)
        w = max(-wmax, min(wmax, v * curv + 0.35 * err))
        return v, w, False
