"""Tohumlu gradyan gürültüsü. Her koordinatta değerlendirilebilir, böylece iç ve dış arazi dikişsiz birleşir."""

from __future__ import annotations

import numpy as np

_GRADS = np.array(
    [[np.cos(a), np.sin(a)] for a in np.linspace(0, 2 * np.pi, 16, endpoint=False)], dtype=np.float64
)


class Noise:
    def __init__(self, seed: int):
        rng = np.random.default_rng(seed)
        p = rng.permutation(256)
        self._p = np.concatenate([p, p, p]).astype(np.int64)

    def perlin(self, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        x = np.asarray(x, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64)
        xi = np.floor(x).astype(np.int64)
        yi = np.floor(y).astype(np.int64)
        xf = x - xi
        yf = y - yi
        u = xf * xf * xf * (xf * (xf * 6 - 15) + 10)
        v = yf * yf * yf * (yf * (yf * 6 - 15) + 10)

        def corner(ix: np.ndarray, iy: np.ndarray, fx: np.ndarray, fy: np.ndarray) -> np.ndarray:
            g = _GRADS[self._p[self._p[ix & 255] + (iy & 255)] & 15]
            return g[..., 0] * fx + g[..., 1] * fy

        n00 = corner(xi, yi, xf, yf)
        n10 = corner(xi + 1, yi, xf - 1, yf)
        n01 = corner(xi, yi + 1, xf, yf - 1)
        n11 = corner(xi + 1, yi + 1, xf - 1, yf - 1)
        a = n00 + u * (n10 - n00)
        b = n01 + u * (n11 - n01)
        return (a + v * (b - a)) * 1.4142

    def fbm(self, x, y, octaves: int = 5, lacunarity: float = 2.03, gain: float = 0.5) -> np.ndarray:
        total = np.zeros(np.broadcast(x, y).shape)
        amp, freq, norm = 1.0, 1.0, 0.0
        for i in range(octaves):
            total += amp * self.perlin(np.asarray(x) * freq + 17.3 * i, np.asarray(y) * freq - 9.1 * i)
            norm += amp
            amp *= gain
            freq *= lacunarity
        return total / norm

    def ridged(self, x, y, octaves: int = 4) -> np.ndarray:
        total = np.zeros(np.broadcast(x, y).shape)
        amp, freq, norm = 1.0, 1.0, 0.0
        for i in range(octaves):
            n = 1.0 - np.abs(self.perlin(np.asarray(x) * freq - 5.7 * i, np.asarray(y) * freq + 31.9 * i))
            total += amp * n * n
            norm += amp
            amp *= 0.5
            freq *= 2.1
        return total / norm
