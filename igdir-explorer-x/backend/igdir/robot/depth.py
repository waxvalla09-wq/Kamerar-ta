"""Derinlikten engel taraması. Stereo kamera ile Gazebo'nun derinlik kamerası aynı yoldan geçer.

LiDAR yerden 60 cm yüksekte döner, daha alçak engeli göremez. O engelleri bu tarama yakalar.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from ..core.spec import LIMITS

BINS = 360
LOW, HIGH = LIMITS["max_step"], 1.2  # engel sayılan yükseklik aralığı (m)
REACH = 4.0  # stereo hatası uzaklığın karesiyle büyür, ötesi kullanılmaz


@dataclass(frozen=True)
class Calibration:
    """Bir kameranın CameraInfo değerleri."""

    width: int
    height: int
    k: np.ndarray  # 3x3
    d: np.ndarray
    r: np.ndarray  # 3x3
    p: np.ndarray  # 3x4


class Stereo:
    """Yan yana iki görüntüden derinlik. Hesap yarı çözünürlükte yapılır."""

    def __init__(self, left: Calibration, right: Calibration, width: int = 640) -> None:
        k = width / left.width
        self.size = (width, round(left.height * k))
        self.maps = []
        for c in (left, right):
            scale = np.diag([k, k, 1.0])
            self.maps.append(cv2.initUndistortRectifyMap(scale @ c.k, c.d, c.r, (scale @ c.p)[:, :3], self.size, cv2.CV_16SC2))
        self.f = left.p[0, 0] * k
        self.c = (left.p[0, 2] * k, left.p[1, 2] * k)
        self.baseline = -right.p[0, 3] / right.p[0, 0]
        if not 0.01 < self.baseline < 1.0:
            raise ValueError(f"Stereo kalibrasyonu geçersiz: iki göz arası {self.baseline:.3f} m çıkıyor")
        self.matcher = cv2.StereoSGBM.create(minDisparity=0, numDisparities=64, blockSize=5, P1=8 * 25, P2=32 * 25, disp12MaxDiff=1, uniquenessRatio=8, speckleWindowSize=80, speckleRange=2, mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY)

    def depth(self, left: np.ndarray, right: np.ndarray) -> np.ndarray:
        """Sol gözün düzeltilmiş görüntüsünde metre cinsinden derinlik, eşleşmeyen yer NaN."""
        gray = [cv2.cvtColor(i, cv2.COLOR_BGR2GRAY) if i.ndim == 3 else i for i in (left, right)]
        rect = [cv2.remap(cv2.resize(g, self.size, interpolation=cv2.INTER_AREA) if g.shape[1] != self.size[0] else g, *m, cv2.INTER_LINEAR) for g, m in zip(gray, self.maps)]
        disp = self.matcher.compute(*rect).astype(np.float32) / 16
        return np.where(disp > 1.0, self.f * self.baseline / np.maximum(disp, 1e-3), np.nan)


def cloud(depth: np.ndarray, f: float, c: tuple[float, float], stride: int = 2) -> np.ndarray:
    """Derinlik görüntüsünden optik eksende noktalar (x sağ, y aşağı, z ileri)."""
    v, u = np.mgrid[0 : depth.shape[0] : stride, 0 : depth.shape[1] : stride]
    z = depth[::stride, ::stride]
    ok = np.isfinite(z) & (z > 0.2) & (z < REACH * 1.2)
    z = z[ok]
    return np.column_stack([(u[ok] - c[0]) / f * z, (v[ok] - c[1]) / f * z, z]).astype(np.float32)


def scan(points: np.ndarray) -> np.ndarray:
    """Gövde eksenindeki (z yukarı, 0 yerde) noktalardan 1° aralıklı tarama.

    Engel varsa uzaklığı, engel yok ama zemin görünüyorsa sonsuz, o yöne bakılmıyorsa NaN. Açılar -180°'den başlar.
    """
    out = np.full(BINS, np.nan, dtype=np.float32)
    if not len(points):
        return out
    dist = np.hypot(points[:, 0], points[:, 1])
    points, dist = points[dist < REACH], dist[dist < REACH]
    bins = np.floor((np.degrees(np.arctan2(points[:, 1], points[:, 0])) + 180) * BINS / 360).astype(int) % BINS
    z = points[:, 2]
    # Uzakta gürültü yükseklik gibi görünür, eşik uzaklıkla biraz büyür
    floor = np.abs(z) < 0.10
    tall = (z > LOW + 0.012 * dist**2) & (z < HIGH)
    out[np.bincount(bins[floor], minlength=BINS) >= 4] = np.inf
    order = np.lexsort((dist[tall], bins[tall]))
    b, d = bins[tall][order], dist[tall][order]
    start = np.searchsorted(b, np.arange(BINS))
    count = np.bincount(b, minlength=BINS)
    # Tek tük hatalı eşleşme engel sayılmaz: en yakın dördüncü nokta esas alınır
    hit = np.flatnonzero(count >= 6)
    out[hit] = d[start[hit] + 3]
    return out
