"""Gerçek rover'ın haritasını planlayıcının ve MERAK-5'in beklediği dünya biçimine çevirir.

Harita Nav2'nin doluluk ızgarasıdır (`nav_msgs/OccupancyGrid`: -1 bilinmiyor, 0 boş, 100 dolu). Yükseklik ve eğim bu
haritada yoktur, bu yüzden zemin düz sayılır; eğim sınırını gerçek rover'da Nav2 değil IMU denetler.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.ndimage import binary_dilation

from .sensors import Knowledge
from .world import GRAVITY, REGOLITH

CELL = 0.25  # m
OCCUPIED = 65
#: Engelin çevresinde kapalı sayılan pay (m). 25 cm'lik hücrelere yuvarlanınca Nav2'nin robot_radius değerine (0,59 m) denk
#: gelir: MERAK-5, Nav2'nin geçmeyeceği aralığı açık sanıp ulaşılamayan hedefi seçmez
CLEARANCE = 0.5
_ROCK = np.dtype([("x", "f4"), ("y", "f4"), ("r", "f4"), ("h", "f4")])


class GridWorld:
    """Doluluk ızgarasından kare planlama alanı. Merkezi harita ekseninin başlangıcıdır."""

    cell = CELL

    def __init__(self, data: np.ndarray, resolution: float, origin: tuple[float, float]) -> None:
        rows, cols = data.shape
        ox, oy = origin
        reach = max(abs(ox), abs(oy), abs(ox + cols * resolution), abs(oy + rows * resolution))
        self.m = 2 * (math.ceil(reach / CELL) + 4)  # kenarda planlayıcının kapattığı üç hücrelik çerçeve kalır
        self.half = self.m * CELL / 2
        self.g = GRAVITY["earth"]
        self.cell_axis = -self.half + (np.arange(self.m) + 0.5) * CELL
        flat = np.zeros((self.m, self.m))
        self.cell_height = self.cell_height_orbital = self.cell_slope = self.cell_slope_orbital = flat
        self.cell_type = np.full((self.m, self.m), REGOLITH, dtype=np.uint8)
        self.rocks = np.zeros(0, dtype=_ROCK)
        self.hazards: list = []

        # Her harita hücresi, merkezinin düştüğü planlama hücresine yazılır
        i = np.floor((ox + (np.arange(cols) + 0.5) * resolution + self.half) / CELL).astype(int)
        j = np.floor((oy + (np.arange(rows) + 0.5) * resolution + self.half) / CELL).astype(int)
        jj, ii = np.meshgrid(j, i, indexing="ij")
        self.known = np.zeros((self.m, self.m), dtype=bool)
        self.occupied = np.zeros((self.m, self.m), dtype=bool)
        self.known[jj[data >= 0], ii[data >= 0]] = True
        self.occupied[jj[data >= OCCUPIED], ii[data >= OCCUPIED]] = True

    def to_cell(self, x: float, y: float) -> tuple[int, int]:
        i = int(np.clip((x + self.half) / CELL, 0, self.m - 1))
        j = int(np.clip((y + self.half) / CELL, 0, self.m - 1))
        return j, i

    def rocks_near(self, x: float, y: float, radius: float) -> np.ndarray:
        return np.zeros(0, dtype=int)

    def knowledge(self) -> Knowledge:
        """Karar motorunun gördüğü bilgi."""
        know = Knowledge(self)  # type: ignore[arg-type]
        know.explored = self.known.copy()
        r = math.ceil(CLEARANCE / CELL)
        yy, xx = np.mgrid[-r : r + 1, -r : r + 1]
        disk = np.hypot(xx, yy) * CELL <= CLEARANCE
        know.closed = binary_dilation(self.occupied, disk)
        return know
