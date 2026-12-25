"""Görüntü işlemenin denendiği yapay sahneler. Yerleri bilindiği için ölçüm hatası hesaplanabilir."""

from __future__ import annotations

import math

import cv2
import numpy as np

from ..core.spec import SPEC

SIZE = (1280, 720)
FOCAL = 640.0
HEIGHT, TILT = 0.95, 20.0  # direk kamerasının yüksekliği (m) ve aşağı eğimi (derece)


def outline(x: float = 0.0, y: float = 0.0) -> list[tuple[float, float, float, float]]:
    """Rover'ın kuş bakışı dış çizgisi: gövde ve altı teker (sol alt köşe, genişlik, yükseklik)."""
    g, w = SPEC["geometry"], SPEC["wheel"]
    bx, by = g["body"]["length"], g["body"]["width"]
    wheels = [(x + wx - w["radius"], y + side * g["track"] / 2 - w["width"] / 2, 2 * w["radius"], w["width"]) for wx in g["wheel_x"].values() for side in (-1, 1)]
    return [(x - bx / 2, y - by / 2, bx, by), *wheels]


def _rays(size: tuple[int, int], f: float, tilt: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Her pikselin baktığı yön: sağ, ileri, aşağı."""
    w, h = size
    u, v = np.meshgrid(np.arange(w), np.arange(h))
    t = math.radians(tilt)
    dx, dy = (u - w / 2) / f, (v - h / 2) / f
    return dx, math.cos(t) - dy * math.sin(t), math.sin(t) + dy * math.cos(t)


def _noise(seed: int) -> np.ndarray:
    n = cv2.GaussianBlur(np.random.default_rng(seed).uniform(0, 255, (512, 512)), (0, 0), 1.2)
    return np.clip(n * 2.2 - 150, 0, 255)


def eye_view(x_eye: float, box: float) -> np.ndarray:
    """Stereo çiftin bir gözü: desenli zemin, `box` metre ötede 60 cm genişliğinde 40 cm yüksekliğinde kutu ve 6 m ötede duvar."""
    dx, fwd, down = _rays(SIZE, FOCAL, TILT)
    best = np.full(dx.shape, np.inf)
    tex = np.zeros(dx.shape)
    noise = _noise(1)

    def paint(k: np.ndarray, a: np.ndarray, b: np.ndarray) -> None:
        nonlocal best, tex
        ok = (k > 0) & (k < best)
        val = noise[(a * 90).astype(int) % 512, (b * 90).astype(int) % 512]
        best, tex = np.where(ok, k, best), np.where(ok, val, tex)

    with np.errstate(divide="ignore", invalid="ignore"):
        k = HEIGHT / down
        paint(np.where(down > 0, k, np.inf), np.nan_to_num(k * fwd), np.nan_to_num(x_eye + k * dx))
        k = 6.0 / fwd
        paint(k, k * down, x_eye + k * dx)
        k = box / fwd
        side, drop = x_eye + k * dx, k * down
        k = np.where((np.abs(side) < 0.3) & (drop > HEIGHT - 0.4) & (drop < HEIGHT), k, np.inf)
        paint(k, np.nan_to_num(drop), np.nan_to_num(side))
    return tex.astype(np.uint8)


def optical_to_body(tilt: float = TILT, height: float = HEIGHT, forward: float = 0.0) -> np.ndarray:
    """Optik eksenden (x sağ, y aşağı, z ileri) gövdeye 4x4 dönüşüm."""
    t = math.radians(tilt)
    m = np.eye(4)
    m[:3, :3] = [[0, -math.sin(t), math.cos(t)], [-1, 0, 0], [0, -math.cos(t), -math.sin(t)]]
    m[:3, 3] = forward, 0.0, height
    return m


def ground_view(stones: list[tuple[float, float, str]], tilt: float = 35.0, size: tuple[int, int] = (960, 540), f: float = 480.0, seed: int = 4) -> np.ndarray:
    """Kırmızımsı zeminde renkli numune taşları. Taşların yeri kameranın altındaki noktaya göredir (m, ileri ve sol)."""
    dx, fwd, down = _rays(size, f, tilt)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(down > 1e-3, HEIGHT / down, np.inf)
        x, y = k * fwd, -k * dx
    grain = (_noise(seed)[(np.nan_to_num(np.clip(x, -50, 50)) * 160).astype(int) % 512, (np.nan_to_num(np.clip(y, -50, 50)) * 160).astype(int) % 512] - 128) / 128
    img = np.stack([70 + 12 * grain, 98 + 15 * grain, 150 + 20 * grain], axis=-1)
    img[~np.isfinite(k)] = (196, 178, 160)
    for sx, sy, color in stones:
        b, g, r = (int(color[i : i + 2], 16) for i in (5, 3, 1))
        img[np.hypot(x - sx, y - sy) < 0.0135] = (b, g, r)
        shade = np.hypot(x - sx - 0.012, y - sy - 0.012) < 0.012
        img[shade & (np.hypot(x - sx, y - sy) >= 0.0135)] *= 0.6
    out = cv2.GaussianBlur(np.clip(img, 0, 255).astype(np.uint8), (3, 3), 0)
    return out
