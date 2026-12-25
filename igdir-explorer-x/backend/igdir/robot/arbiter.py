"""Motora hangi hız komutunun gideceğini seçer.

Öncelik sırası: acil durdurma, operatör, otonom sürüş. Operatör araya girince, durdurma basılınca, rover fazla eğilince ya
da platformla bağlantı kopunca otonom sürüş kesilir ve kendiliğinden yeniden başlamaz.
"""

from __future__ import annotations

import math

from ..core.spec import LIMITS

COMMAND_S = 0.5  # yenilenmeyen komutun ömrü
LINK_S = 5.0  # platform bu kadar susarsa bağlantı kopmuş sayılır
TILT_MAX = LIMITS["max_slope_deg"] + 5


class Arbiter:
    def __init__(self) -> None:
        self.source = "boşta"  # boşta | operatör | otonom | durdu
        self._manual = (0.0, 0.0, -math.inf)
        self._auto = (0.0, 0.0, -math.inf)
        self._auto_moved = -math.inf
        self._closed = False  # otonom sürüş kesildi; navigasyon susana dek komutları yok sayılır
        self._link_at: float | None = None
        self._link_ok = True
        self._reasons: list[str] = []

    # ---- gelen komutlar

    def manual(self, v: float, w: float, now: float) -> None:
        driving = now - self._manual[2] < 1.0 and any(self._manual[:2])
        self._manual = (v, w, now)
        if (v or w) and self._auto_running(now):
            self._interrupt("Elle sürüşe geçildi.")
        elif not (v or w) and not driving and self._auto_running(now):
            self._interrupt("Operatör rover'ı durdurdu.")

    def auto(self, v: float, w: float, now: float) -> None:
        if v or w:
            self._auto_moved = now
        self._auto = (v, w, now)

    def link(self, alive: bool, now: float) -> None:
        """Platformun saniyede bir gönderdiği yaşam işareti. Hiç gelmediyse bağlantı denetlenmez (RViz ile çalışma)."""
        if alive:
            self._link_at, self._link_ok = now, True
        elif self._link_at is not None and self._link_ok:
            self._drop("Platform bağlantıyı kapattı.", now)

    # ---- çıkış

    def output(self, now: float, stopped: bool = False, tilt: float = 0.0) -> tuple[float, float]:
        """Şu an sürülecek hız. `tilt`, gövdenin en büyük eğimi (derece)."""
        if self._link_ok and self._link_at is not None and now - self._link_at > LINK_S:
            self._drop("Platform bağlantısı koptu.", now)
        if stopped:
            if self._auto_running(now):
                self._interrupt("Acil durdurma etkin.")
            self.source = "durdu"
            return 0.0, 0.0
        if tilt > TILT_MAX and self._auto_running(now):
            self._interrupt(f"Eğim {tilt:.0f}°, sınır {TILT_MAX:.0f}°.")
        if self._closed and now - self._auto_moved > COMMAND_S:
            self._closed = False
        for name, (v, w, at) in (("operatör", self._manual), ("otonom", self._auto)):
            if now - at < COMMAND_S and (v or w) and not (name == "otonom" and (self._closed or not self._link_ok)):
                self.source = name
                return v, w
        self.source = "boşta"
        return 0.0, 0.0

    def interrupted(self) -> str | None:
        """Otonom sürüş kesildiyse nedenini bir kez verir. Çağıran, navigasyon hedefini iptal eder."""
        return self._reasons.pop(0) if self._reasons else None

    # ---- iç işler

    def _auto_running(self, now: float) -> bool:
        return not self._closed and now - self._auto_moved < COMMAND_S

    def _interrupt(self, reason: str) -> None:
        self._closed = True
        self._reasons.append(reason)

    def _drop(self, reason: str, now: float) -> None:
        self._link_ok = False
        # Rover o an duruyor olsa da süren bir hedef olabilir, bu yüzden her durumda bildirilir
        self._interrupt(reason)
        self._manual = (0.0, 0.0, now)
