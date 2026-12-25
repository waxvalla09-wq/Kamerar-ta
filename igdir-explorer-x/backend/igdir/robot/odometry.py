"""Teker odometrisi: teker açılarından konum ve hız."""

from __future__ import annotations

import math
from collections.abc import Sequence
from statistics import median

from ..core.spec import LIMITS

MAX_STEP = 1.5  # rad. Daha büyük sıçrama kartın yeniden başlamasıdır, hareket değildir


class Odometry:
    """Her yandaki üç tekerin ortancasını kullanır: patinaj yapan ya da takılan tek teker sonucu bozmaz."""

    def __init__(self, radius: float, track: float) -> None:
        self.radius, self.track = radius, track
        self.x = self.y = self.yaw = 0.0
        self.v = self.w = 0.0
        self._last: list[float | None] = [None] * 6

    def update(self, angles: Sequence[float | None], dt: float, speeds: Sequence[float | None] | None = None) -> bool:
        """Yeni teker açılarını işler. İki yandan birinde ölçüm yoksa False döner ve konum yerinde kalır.

        Anlık hız, kartın ölçtüğü teker hızından (`speeds`, rad/s) alınır; verilmezse açı farkından hesaplanır.
        """
        turn: list[list[float]] = [[], []]
        for i, a in enumerate(angles):
            b, self._last[i] = self._last[i], a
            if a is not None and b is not None and abs(a - b) < MAX_STEP:
                turn[i // 3].append(a - b)
        if not turn[0] or not turn[1] or dt <= 0:
            self.v = self.w = 0.0
            return False
        left, right = (median(t) * self.radius for t in turn)
        ds, da = (left + right) / 2, (right - left) / self.track
        self.x += ds * math.cos(self.yaw + da / 2)
        self.y += ds * math.sin(self.yaw + da / 2)
        self.yaw = math.remainder(self.yaw + da, 2 * math.pi)
        self.v, self.w = ds / dt, da / dt
        if speeds and None not in speeds:
            left, right = (median(speeds[k : k + 3]) * self.radius for k in (0, 3))  # type: ignore[type-var]
            self.v, self.w = (left + right) / 2, (right - left) / self.track
        return True


class Ramp:
    """Hız komutunu ivme sınırıyla yumuşatır. Durma komutu iki kat hızlı uygulanır."""

    def __init__(self, accel: float = LIMITS["max_accel"], turn: float = 2 * LIMITS["max_accel"]) -> None:
        self.accel, self.turn = accel, turn
        self.v = self.w = 0.0

    def step(self, v: float, w: float, dt: float) -> tuple[float, float]:
        def go(now: float, want: float, rate: float) -> float:
            slowing = abs(want) < abs(now) or now * want < 0
            d = rate * dt * (2 if slowing else 1)
            return max(now - d, min(now + d, want))

        self.v, self.w = go(self.v, v, self.accel), go(self.w, w, self.turn)
        return self.v, self.w
