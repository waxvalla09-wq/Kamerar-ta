"""Tarama eşleştirme: teker odometrisinin kaymasını LiDAR taramasıyla düzelten küçük haritalama.

Rover'da haritayı slam_toolbox çıkarır. Buradaki küçük eşleştirici aynı düşünceyi ROS olmadan gösterir ve Yazılım
Merkezi'ndeki denemede çalışır: önce odometriyle tahmin, sonra taramayı o ana kadar görülen noktaların üstüne oturtma.
Döngü kapama yoktur. Duvarı ve kutusu olan düz alan içindir: engebeli arazide LiDAR yamaçlara çarpar, yansımaların yeri
rover ilerledikçe değişir ve eşleştirme güvenilir olmaz.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.ndimage import distance_transform_edt

Pose = tuple[float, float, float]


def compose(a: Pose, b: Pose) -> Pose:
    """`a` ekseninde verilen `b` konumunun dış eksendeki karşılığı."""
    c, s = math.cos(a[2]), math.sin(a[2])
    return a[0] + c * b[0] - s * b[1], a[1] + s * b[0] + c * b[1], math.remainder(a[2] + b[2], math.tau)


def between(a: Pose, b: Pose) -> Pose:
    """`b` konumunun `a` ekseninden görünüşü."""
    c, s, dx, dy = math.cos(a[2]), math.sin(a[2]), b[0] - a[0], b[1] - a[1]
    return c * dx + s * dy, -s * dx + c * dy, math.remainder(b[2] - a[2], math.tau)


class Slam:
    #: Yeni taramanın haritaya eklenmesi için gereken yol (m) ve dönüş (rad)
    KEY = (0.3, 0.15)
    WINDOW = 14.0  # eşleştirmede kullanılan çevre (m)

    def __init__(self, start: Pose, size: float, resolution: float = 0.1) -> None:
        self.pose = start
        self.res = resolution
        self.n = int(size / resolution)
        self.half = size / 2
        self.hits = np.zeros((self.n, self.n), np.uint16)
        self._odom: Pose | None = None
        self._since: Pose = (0.0, 0.0, 0.0)  # son taramadan beri odometrinin ölçtüğü hareket
        self._key: Pose | None = None
        self._field: tuple[np.ndarray, int, int] | None = None
        #: Son eşleşmede taramanın haritaya ortalama uzaklığı (m)
        self.residual = 0.0

    def predict(self, odom: Pose) -> Pose:
        """Taramalar arasında yalnız odometriyle ilerletir."""
        move = between(self._odom, odom) if self._odom else (0.0, 0.0, 0.0)
        self._odom = odom
        self._since = compose(self._since, move)
        self.pose = compose(self.pose, move)
        return self.pose

    def update(self, odom: Pose, points: np.ndarray) -> Pose:
        """`odom`: odometrinin şu anki konumu. `points`: rover eksenindeki tarama noktaları (n, 2)."""
        guess = self.predict(odom)
        move, self._since = self._since, (0.0, 0.0, 0.0)
        if self._field is not None and len(points) >= 20:
            guess = self._match(guess, points, move)
        self.pose = guess
        step = between(self._key, guess) if self._key else None
        if step is None or math.hypot(step[0], step[1]) > self.KEY[0] or abs(step[2]) > self.KEY[1]:
            self._key = guess
            self._insert(points)
        return guess

    # ------------------------------------------------------------------ harita

    def _insert(self, points: np.ndarray) -> None:
        c, s = math.cos(self.pose[2]), math.sin(self.pose[2])
        x, y = self.pose[0] + points[:, 0] * c - points[:, 1] * s, self.pose[1] + points[:, 0] * s + points[:, 1] * c
        i, j = (((v + self.half) / self.res).astype(int) for v in (x, y))
        ok = (i >= 0) & (j >= 0) & (i < self.n) & (j < self.n)
        np.add.at(self.hits, (j[ok], i[ok]), 1)
        # Uzaklık alanı: her hücrenin en yakın dolu hücreye uzaklığı. Yalnız rover'ın çevresi hesaplanır
        r = int(self.WINDOW / self.res)
        ci, cj = (int((v + self.half) / self.res) for v in self.pose[:2])
        i0, j0 = max(ci - r, 0), max(cj - r, 0)
        part = self.hits[j0 : cj + r, i0 : ci + r]
        self._field = (distance_transform_edt(part == 0).astype(np.float32) * self.res, i0, j0) if part.any() else None

    def points(self) -> np.ndarray:
        """Haritadaki dolu hücrelerin yerleri (m)."""
        j, i = np.nonzero(self.hits)
        return np.column_stack([i, j]) * self.res + self.res / 2 - self.half

    # ------------------------------------------------------------------ eşleştirme

    def _match(self, guess: Pose, points: np.ndarray, move: Pose) -> Pose:
        """Noktaların haritaya uzaklığını en aza indiren konum (Gauss-Newton). Odometriden uzaklaşmak da cezalıdır."""
        assert self._field is not None
        d, i0, j0 = self._field
        gy, gx = np.gradient(d, self.res)
        far = math.hypot(move[0], move[1])
        prior = np.diag([1 / (0.02 + 0.1 * far) ** 2] * 2 + [1 / (0.01 + 0.15 * abs(move[2])) ** 2])
        p = np.array(guess)
        for reach in (0.6, 0.6, 0.3, 0.3, 0.2, 0.2, 0.2):
            c, s = math.cos(p[2]), math.sin(p[2])
            wx, wy = points[:, 0] * c - points[:, 1] * s, points[:, 0] * s + points[:, 1] * c
            u = (p[0] + wx + self.half) / self.res - i0 - 0.5
            v = (p[1] + wy + self.half) / self.res - j0 - 0.5
            ok = (u > 0) & (v > 0) & (u < d.shape[1] - 1.001) & (v < d.shape[0] - 1.001)
            iu, iv = u[ok].astype(int), v[ok].astype(int)
            fu, fv = u[ok] - iu, v[ok] - iv

            def at(a: np.ndarray) -> np.ndarray:
                return (a[iv, iu] * (1 - fu) + a[iv, iu + 1] * fu) * (1 - fv) + (a[iv + 1, iu] * (1 - fu) + a[iv + 1, iu + 1] * fu) * fv

            e = at(d)
            # Haritada karşılığı olmayan nokta (yeni görülen kaya) sonucu çekmez
            w = (e < reach) / (1 + (e / 0.08) ** 2)
            if w.sum() < 12:
                break
            a, b = at(gx), at(gy)
            jac = np.column_stack([a, b, a * -wy[ok] + b * wx[ok]])
            h = (jac * w[:, None]).T @ jac / 0.03**2 + prior
            g = jac.T @ (w * e) / 0.03**2 + prior @ (p - np.array(guess))
            step = np.linalg.solve(h, g)
            p = p - step
            self.residual = float((w * e).sum() / w.sum())
            if np.abs(step).max() < 1e-4:
                break
        return float(p[0]), float(p[1]), math.remainder(float(p[2]), math.tau)
