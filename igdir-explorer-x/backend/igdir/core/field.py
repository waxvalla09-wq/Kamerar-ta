"""10 x 10 m deneme alanı: kılavuzun 15. ve 16. adımında kurulan duvarlar, kutular ve numune taşları.

Gazebo dünyası (`igdir_gazebo`) ile Yazılım Merkezi'nin denemeleri aynı ölçüleri buradan alır.
"""

from __future__ import annotations

import math

import numpy as np

from .sensors import LIDAR_RANGE
from .spec import SPEC

#: Duvarların iç yüzü: x en az, x en çok, y en az, y en çok (m). Rover (0, 0) noktasında, +x yönüne dönük başlar.
FIELD = (-1.5, 8.5, -5.0, 5.0)
#: Kutular: x, y, genişlik x, genişlik y, yükseklik (m). İkincisi LiDAR düzleminin altında kalır.
BOXES = ((3.4, 0.5, 0.6, 0.6, 0.9), (4.9, -0.9, 0.5, 0.7, 0.35), (4.6, 3.2, 1.0, 0.4, 0.8))
#: Numune taşları: ad, tür, x, y (m), renk
STONES = (("A", "hematit", 2.4, 2.4, "#b0261c"), ("B", "kil", 6.2, 1.8, "#2f6fd0"), ("C", "sulfat", 3.0, -2.8, "#e8c21a"), ("D", "karbonat", 6.6, -2.6, "#f2f2ee"))
LIDAR = SPEC["geometry"]["lidar"]


def grid(resolution: float = 0.05, low: bool = True) -> tuple[np.ndarray, tuple[float, float]]:
    """Doluluk ızgarası (0 boş, 100 dolu) ve sol alt köşesi. `low`: LiDAR'ın göremediği alçak kutu da işlenir."""
    x0, x1, y0, y1 = FIELD
    edge = 2
    g = np.zeros((round((y1 - y0) / resolution) + 2 * edge, round((x1 - x0) / resolution) + 2 * edge), dtype=np.int8)
    g[:edge] = g[-edge:] = 100
    g[:, :edge] = g[:, -edge:] = 100
    ox, oy = x0 - edge * resolution, y0 - edge * resolution
    for bx, by, sx, sy, h in BOXES:
        if low or h > LIDAR["z"]:
            i0, i1 = (round((bx + k * sx / 2 - ox) / resolution) for k in (-1, 1))
            j0, j1 = (round((by + k * sy / 2 - oy) / resolution) for k in (-1, 1))
            g[j0:j1, i0:i1] = 100
    return g, (ox, oy)


def ranges(x: float, y: float, angles: np.ndarray, height: float = LIDAR["z"]) -> np.ndarray:
    """(x, y) noktasından verilen yönlere (rad, harita ekseninde) bakan ışınların gerçek uzaklığı."""
    c, s = np.cos(angles), np.sin(angles)
    x0, x1, y0, y1 = FIELD
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.minimum(np.where(c > 0, (x1 - x) / c, (x0 - x) / c), np.where(s > 0, (y1 - y) / s, (y0 - y) / s))
        for bx, by, sx, sy, h in BOXES:
            if h <= height:
                continue
            a, b = (bx - sx / 2 - x) / c, (bx + sx / 2 - x) / c
            p, q = (by - sy / 2 - y) / s, (by + sy / 2 - y) / s
            near = np.maximum(np.minimum(a, b), np.minimum(p, q))
            far = np.minimum(np.maximum(a, b), np.maximum(p, q))
            out = np.where((near <= far) & (near > 0), np.minimum(out, near), out)
    return out


def scan(x: float, y: float, yaw: float, rng: np.random.Generator | None = None, rays: int = 360, sigma: float = 0.015) -> np.ndarray:
    """Rover'ın LiDAR'ının gördüğü noktalar, rover ekseninde (n, 2). `sigma`: uzaklık ölçümünün gürültüsü (m)."""
    a = np.arange(rays) * math.tau / rays - math.pi
    lx, ly = x + LIDAR["x"] * math.cos(yaw), y + LIDAR["x"] * math.sin(yaw)
    r = ranges(lx, ly, a + yaw)
    if rng is not None:
        r = r + rng.normal(0, sigma, rays)
    ok = (r > 0.15) & (r < LIDAR_RANGE)
    return np.column_stack([r * np.cos(a) + LIDAR["x"], r * np.sin(a)])[ok]
