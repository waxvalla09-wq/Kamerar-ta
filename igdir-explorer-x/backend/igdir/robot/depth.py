"""Derinlikten engel taraması. Stereo kamera ile Gazebo'nun derinlik kamerası aynı yoldan geçer.

LiDAR yerden 60 cm yüksekte döner, daha alçak engeli göremez. O engelleri bu tarama yakalar.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import yaml

from ..core.spec import LIMITS
from .config import user_path

BINS = 360
LOW, HIGH = LIMITS["nav_step"], 1.2  # engel sayılan yükseklik aralığı (m). Alt sınır, aşıldığı denenmiş basamaktır
REACH = 4.0  # stereo hatası uzaklığın karesiyle büyür, ötesi kullanılmaz
#: Kamera aşağı bakınca rover'ın kendi gövdesini, tekerlerini ve öne uzanan kolunu da görür. Arka, ön ve yan sınır (m)
BODY = (-0.48, 0.66, 0.38)


@dataclass(frozen=True)
class Calibration:
    """Bir kameranın CameraInfo değerleri."""

    width: int
    height: int
    k: np.ndarray  # 3x3
    d: np.ndarray
    r: np.ndarray  # 3x3
    p: np.ndarray  # 3x4


def calibration_path() -> Path:
    return user_path().with_name("stereo.yaml")


def save_calibration(pair: dict[str, Calibration], path: Path | None = None) -> Path:
    path = path or calibration_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {eye: {"width": c.width, "height": c.height} | {k: np.round(getattr(c, k), 9).ravel().tolist() for k in "kdrp"} for eye, c in pair.items()}
    path.write_text("# Stereo kamera kalibrasyonu. cameracalibrator'ın COMMIT düğmesi yazar.\n" + yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def load_calibration(path: Path | None = None) -> dict[str, Calibration] | None:
    path = path or calibration_path()
    if not path.exists():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    shape = {"k": (3, 3), "d": (-1,), "r": (3, 3), "p": (3, 4)}
    return {eye: Calibration(c["width"], c["height"], *(np.array(c[k], dtype=float).reshape(shape[k]) for k in "kdrp")) for eye, c in data.items()}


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
        rect = [self.rectify(cv2.cvtColor(i, cv2.COLOR_BGR2GRAY) if i.ndim == 3 else i, k) for k, i in enumerate((left, right))]
        disp = self.matcher.compute(*rect).astype(np.float32) / 16
        return np.where(disp > 1.0, self.f * self.baseline / np.maximum(disp, 1e-3), np.nan)

    def rectify(self, image: np.ndarray, eye: int = 0) -> np.ndarray:
        """Mercek bozulması giderilmiş, küçültülmüş görüntü."""
        small = image if image.shape[1] == self.size[0] else cv2.resize(image, self.size, interpolation=cv2.INTER_AREA)
        return cv2.remap(small, *self.maps[eye], cv2.INTER_LINEAR)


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
    x, y = points[:, 0], points[:, 1]
    points = points[~((x > BODY[0]) & (x < BODY[1]) & (np.abs(y) < BODY[2]))]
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
