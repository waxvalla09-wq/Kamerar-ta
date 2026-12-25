"""Zeminden rengiyle ayrılan numune taşlarını bulur.

Yapay ağ simülasyon karelerinde eğitildiği için gerçek zeminde yanılabilir. Rengi zeminden farklı küçük taşlarda klasik
ayrım daha güvenilirdir ve sonucu açıklanabilir: rengin zemine uzaklığı, boyu ve yeri. Zemin düz kabul edilir.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

SIZE = (0.018, 0.16)  # taş sayılan genişlik aralığı (m)
AHEAD, SIDE = (0.3, 2.6), 1.4  # aranan alan (m)
WIDTH = 480


@dataclass(frozen=True)
class Stone:
    x: float  # gövde ekseninde (base_footprint) yer, m
    y: float
    size: float
    color: str
    contrast: float


def find_stones(image: np.ndarray, f: float, c: tuple[float, float], eye: np.ndarray) -> list[Stone]:
    """`f` ve `c` düzeltilmiş görüntünün odak ve merkezi (piksel), `eye` optik eksenden gövdeye 4x4 dönüşümdür."""
    k = WIDTH / image.shape[1]
    small = cv2.resize(image, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else image
    k = min(k, 1.0)
    f, cx, cy = f * k, c[0] * k, c[1] * k
    h, w = small.shape[:2]
    u, v = np.meshgrid(np.arange(w) + 0.5, np.arange(h) + 0.5)
    ray = np.stack([(u - cx) / f, (v - cy) / f, np.ones_like(u)], axis=-1) @ eye[:3, :3].T

    def ground(row: int | np.ndarray, col: int | np.ndarray, height: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        r = ray[row, col]
        t = np.divide(height - eye[2, 3], r[..., 2], out=np.full(r.shape[:-1], np.inf), where=r[..., 2] < -1e-3)
        return eye[0, 3] + t * r[..., 0], eye[1, 3] + t * r[..., 1], t

    x, y, _ = ground(slice(None), slice(None))
    look = (x > AHEAD[0]) & (x < AHEAD[1]) & (np.abs(y) < SIDE)
    if look.sum() < 200:
        return []
    lab = cv2.cvtColor(cv2.GaussianBlur(small, (3, 3), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    # Gölge parlaklığı değiştirir, rengi değiştirmez; bu yüzden parlaklığın payı küçüktür
    gap = np.linalg.norm((lab - np.median(lab[look], axis=0)) * (0.25, 1.0, 1.0), axis=-1)
    usual = float(np.median(gap[look]))
    spread = float(np.median(np.abs(gap[look] - usual)))
    mask = ((gap > max(16.0, usual + 7 * spread)) & look).astype(np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, labels, stats, centers = cv2.connectedComponentsWithStats(mask, connectivity=8)
    out = []
    for i in range(1, n):
        left, top, bw, bh, area = stats[i]
        if area < 6 or left == 0 or top == 0 or left + bw >= w or top + bh >= h or area < 0.35 * bw * bh:
            continue
        row, col = int(centers[i][1]), int(centers[i][0])
        size = float(bw * ground(row, col)[2] / f)
        if not SIZE[0] < size < SIZE[1]:
            continue
        px, py, _ = ground(row, col, min(size / 2, 0.04))
        b, g, r = (int(q) for q in np.median(small[labels == i], axis=0))
        out.append(Stone(float(px), float(py), size, f"#{r:02x}{g:02x}{b:02x}", float(gap[labels == i].mean())))
    return sorted(out, key=lambda s: -s.contrast)
