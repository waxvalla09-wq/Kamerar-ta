"""Simüle sensörler: LiDAR, IMU, GNSS, tekerlek odometrisi ve keşif belleği."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .spec import LIMITS, SPEC
from .world import CELL, World

_LD = SPEC["sensors"]["lidar"]
LIDAR_RAYS: int = _LD["rays"]
LIDAR_RANGE: float = _LD["range"]
LIDAR_Z: float = SPEC["geometry"]["lidar"]["z"]
_ANGLES = np.linspace(-math.pi, math.pi, LIDAR_RAYS, endpoint=False)
_STEPS = np.linspace(0.6, LIDAR_RANGE, 40)


def lidar_scan(world: World, x: float, y: float, yaw: float, rng: np.random.Generator | None, pitch: float = 0.0, roll: float = 0.0) -> np.ndarray:
    """360 derecelik engel taraması (m). Açılar rover eksenine göredir; menzil dışı değer LIDAR_RANGE olur.

    LiDAR tarama düzlemi gövdeyle birlikte eğilir ve 60 cm yüksekte kalır. Alçak kayaları gerçek araçta
    stereo derinlik görüntüsü yakalar; burada ikisi tek taramada birleştirilir. Zeminden, rover'ın
    aşabileceğinden yüksek her kaya engel sayılır.
    """
    ang = _ANGLES + yaw
    ca, sa = np.cos(ang), np.sin(ang)
    out = np.full(LIDAR_RAYS, LIDAR_RANGE)
    z0 = float(world.height(x, y)) + LIDAR_Z
    rise = math.sin(pitch) * np.cos(_ANGLES) + math.sin(roll) * np.sin(_ANGLES)

    # Arazi: ışın boyunca yükseklik örneklemesi (krater duvarı, tepe)
    px = x + ca[:, None] * _STEPS
    py = y + sa[:, None] * _STEPS
    hit = world.height(px, py) > z0 + rise[:, None] * _STEPS
    any_hit = hit.any(axis=1)
    out[any_hit] = _STEPS[hit.argmax(axis=1)[any_hit]]

    # Kayalar: ışın-daire kesişimi
    near = world.rocks_near(x, y, LIDAR_RANGE)
    if len(near):
        rk = world.rocks[near]
        rk = rk[rk["h"] > LIMITS["max_step"]]
        if len(rk):
            dx, dy = rk["x"] - x, rk["y"] - y
            along = ca[:, None] * dx + sa[:, None] * dy
            perp2 = dx * dx + dy * dy - along * along
            r2 = rk["r"] ** 2
            d = np.where((perp2 < r2) & (along > 0), along - np.sqrt(np.maximum(r2 - perp2, 0)), LIDAR_RANGE)
            out = np.minimum(out, np.maximum(d.min(axis=1), 0.05))
    if rng is not None:
        valid = out < LIDAR_RANGE - 1e-6
        out = np.where(valid, np.clip(out + rng.normal(0, _LD["noise"], LIDAR_RAYS), 0.05, LIDAR_RANGE), out)
    return out


def corridor_clearance(scan: np.ndarray, half_width: float = 0.42, back: bool = False) -> tuple[float, float]:
    """Öndeki (back: arkadaki) sürüş koridorunda en yakın engel: (uzaklık, açı). Engel yoksa (LIDAR_RANGE, 0)."""
    fx, fy = scan * np.cos(_ANGLES) * (-1 if back else 1), scan * np.sin(_ANGLES)
    ok = (fx > 0.05) & (np.abs(fy) < half_width) & (scan < LIDAR_RANGE - 1e-6)
    if not ok.any():
        return LIDAR_RANGE, 0.0
    i = int(np.argmin(np.where(ok, fx, 1e9)))
    return float(fx[i]), float(_ANGLES[i])


_SONAR = {name: (x, y, 1 if x > 0 else -1) for name, (x, y, _) in SPEC["geometry"]["ultrasonic"].items()}
SONAR_RANGE: float = SPEC["sensors"]["ultrasonic"]["range"]
SONAR_CONE = math.tan(math.radians(15))


def ultrasonic(scan: np.ndarray) -> dict[str, float]:
    """Ultrasonik sensörlerin ölçümü (m): 30° koninin içindeki en yakın engel, yankı yoksa en uzun menzil."""
    px, py = scan * np.cos(_ANGLES), scan * np.sin(_ANGLES)
    out = {}
    for name, (sx, sy, way) in _SONAR.items():
        ahead, side = (px - sx) * way, py - sy
        d = np.hypot(ahead, side)[(ahead > 0) & (np.abs(side) < ahead * SONAR_CONE + 0.02) & (scan < LIDAR_RANGE - 1e-6)]
        out[name] = round(min(float(d.min()), SONAR_RANGE), 2) if len(d) else SONAR_RANGE
    return out


@dataclass
class Knowledge:
    """Rover'ın arazi hakkında bildikleri. Planlayıcı ve MERAK-5 yalnızca bunu görür, gerçek araziyi görmez."""

    world: World
    explored: np.ndarray = field(init=False)
    rocks: np.ndarray = field(init=False)
    hazards: set[str] = field(init=False)
    learned: np.ndarray = field(init=False)  # fazla dik çıktığı deneyimle öğrenilen hücreler; kurtarma kipinde geçilebilir
    closed: np.ndarray = field(init=False)  # hiçbir kipte geçilemeyen hücreler
    slope_margin: float = 0.0  # deneyimle artan eğim payı (derece): planlayıcı bu kadar daha düz yol arar
    revision: int = 0

    def __post_init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        w = self.world
        self.explored = np.zeros((w.m, w.m), dtype=bool)
        self.rocks = w.rocks["r"] > 0.7  # yörünge görüntüsünde yalnızca büyük kayalar seçilir
        self.hazards = {z.id for z in w.hazards if z.known_from_orbit}
        self.learned = np.zeros((w.m, w.m), dtype=bool)
        self.closed = np.zeros((w.m, w.m), dtype=bool)
        self.slope_margin = 0.0
        self.revision += 1

    def observe(self, x: float, y: float, yaw: float, scan: np.ndarray) -> list[tuple[str, str]]:
        """Taramayı haritaya işler. Yeni öğrenilenleri (tür, kimlik) olarak döndürür."""
        w = self.world
        news: list[tuple[str, str]] = []
        ang = _ANGLES + yaw
        t = np.arange(0.0, LIDAR_RANGE, CELL * 0.9)
        reach = np.minimum(scan + 0.3, LIDAR_RANGE)[:, None]
        mask = t < reach
        px = (x + np.cos(ang)[:, None] * t)[mask]
        py = (y + np.sin(ang)[:, None] * t)[mask]
        i = np.clip(((px + w.half) / CELL).astype(np.int64), 0, w.m - 1)
        j = np.clip(((py + w.half) / CELL).astype(np.int64), 0, w.m - 1)
        self.explored[j, i] = True

        near = w.rocks_near(x, y, 9.0)
        if len(near):
            unseen = near[~self.rocks[near]]
            if len(unseen):
                rk = w.rocks[unseen]
                dx, dy = rk["x"] - x, rk["y"] - y
                dist = np.hypot(dx, dy)
                ray = np.round((np.arctan2(dy, dx) - yaw + math.pi) / (2 * math.pi) * LIDAR_RAYS).astype(int) % LIDAR_RAYS
                seen = (dist < 9.0) & (dist < scan[ray] + rk["r"] + 0.35)
                found = unseen[seen]
                if len(found):
                    self.rocks[found] = True
                    big = int((w.rocks["h"][found] > 0.12).sum())
                    if big:
                        news.append(("rocks", str(big)))
        for z in w.hazards:
            if z.id not in self.hazards and math.hypot(z.x - x, z.y - y) < z.r + 4.5:
                self.hazards.add(z.id)
                news.append(("hazard", z.id))
        if news:
            self.revision += 1
        return news

    def mark_steep(self, x: float, y: float, radius: float = 0.7) -> None:
        """Eğim sınırı burada aşıldı. Planlayıcı bundan sonra genel olarak da biraz daha düz yol arar."""
        ax = self.world.cell_axis
        self.learned |= np.hypot(ax[None, :] - x, ax[:, None] - y) < radius
        self.slope_margin = min(self.slope_margin + 2.0, 6.0)
        self.revision += 1

    def mark_closed(self, x: float, y: float, radius: float) -> None:
        """Rover burayı denedi ve geçemedi."""
        ax = self.world.cell_axis
        self.closed |= np.hypot(ax[None, :] - x, ax[:, None] - y) < radius
        self.revision += 1

    def snapshot(self) -> "Knowledge":
        """Karar motoru ayrı iş parçacığında çalışırken kullanılacak kopya."""
        copy = object.__new__(Knowledge)
        copy.world = self.world
        copy.explored = self.explored.copy()
        copy.rocks = self.rocks.copy()
        copy.hazards = set(self.hazards)
        copy.learned = self.learned.copy()
        copy.closed = self.closed.copy()
        copy.slope_margin = self.slope_margin
        copy.revision = self.revision
        return copy

    @property
    def explored_ratio(self) -> float:
        return float(self.explored.mean())

    def packed(self) -> str:
        import base64

        return base64.b64encode(np.packbits(self.explored, axis=None).tobytes()).decode()


@dataclass
class Odometry:
    """Kayma ve ölçek hatası taşıyan tekerlek odometrisi."""

    x: float
    y: float
    yaw: float

    def step(self, wheel_v: float, wheel_w: float, dt: float, rng: np.random.Generator) -> None:
        v = wheel_v * (1 + rng.normal(0, 0.01))
        w = wheel_w * (1 + rng.normal(0, 0.02))
        self.x += v * math.cos(self.yaw) * dt
        self.y += v * math.sin(self.yaw) * dt
        self.yaw += w * dt


def to_geodetic(x: float, y: float, z: float) -> tuple[float, float, float]:
    """Yerel ENU koordinatını enlem/boylama çevirir (küçük alan yaklaşımı)."""
    site = SPEC["site"]
    lat = site["lat"] + y / 111_132.0
    lon = site["lon"] + x / (111_320.0 * math.cos(math.radians(site["lat"])))
    return lat, lon, site["alt"] + z
