"""3 mm alüminyum levhadan kesilen plakalar: taban, güverte, iki mil plakası ve GNSS diski.

Delikler basılan parçaların flanşlarından okunur, böylece kesim dosyası (DXF) ile baskı dosyaları birbirini tutar.
Çizimde birim milimetredir. Taban ve güvertede x ileri, y soldur (üstten bakış). Mil plakasında x ileri, y yukarıdır.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from manifold3d import CrossSection, Manifold

from . import arm as A
from . import fittings as F
from . import mast as M
from . import sampling as K
from .measure import Dims
from .mech import micro_center
from .piece import When, having
from .rover import BASE_TOP, CX, CY, DECK, DIFF_X, HIGH, LOW, PIVOT, PLATE, PROFILE, C, G, mm
from .shape import HOLE, P2, circle, flat_union, prism, rect, spots

#: Acil durdurma düğmesi (Ø22), PG21 rakor ve SMA anten geçişi. Üst çerçevenin profillerine denk gelmezler
ESTOP = (mm(G["estop"]["x"]), mm(G["estop"]["y"]))
GLAND = (mm(G["gland"]["x"]), mm(G["gland"]["y"]))
WHIP = (mm(G["whip"]["x"]), mm(G["whip"]["y"]))
#: Taban plakasını alt boy profillerine bağlayan sekiz M5
BASE_BOLTS: list[P2] = [(x, s * CY) for x in (-225, -75, 75, 225) for s in (1, -1)]
#: Güverteyi üst çerçeveye bağlayan on dört M5
DECK_BOLTS: list[P2] = [*((x, s * CY) for x in (-238, -90, 50, 140, 238) for s in (1, -1)), *((a * CX, b * 90) for a in (1, -1) for b in (1, -1))]


@dataclass(frozen=True)
class Cut:
    """Kapalı bir kesim yolu: köşeleri r yarıçaplı dikdörtgen. w = h = 2r ise daire, bir kenarı 2r ise yarıktır."""

    name: str
    at: P2
    w: float
    h: float
    r: float

    @property
    def round(self) -> bool:
        return self.w == self.h and self.r * 2 >= self.w

    def shape(self) -> CrossSection:
        return circle(self.r, *self.at) if self.round else rect(self.w, self.h, *self.at, self.r)


@dataclass(frozen=True)
class Plate:
    id: str
    name: str
    qty: int
    outline: Cut
    holes: tuple[Cut, ...]
    note: str = ""
    when: When | None = None

    def flat(self) -> CrossSection:
        return self.outline.shape() - flat_union([h.shape() for h in self.holes])

    def area(self) -> float:
        return self.flat().area()


def _drill(name: str, d: float, points: Sequence[P2]) -> list[Cut]:
    return [Cut(name, (round(x, 3), round(y, 3)), d, d, d / 2) for x, y in points]


def _at(c: P2, pts: Sequence[P2]) -> list[P2]:
    return [(c[0] + x, c[1] + y) for x, y in pts]


def base_plate(d: Dims) -> Plate:
    ears, slots = F.tray_ears(d), F.strap_slots(d)
    c = (F.BATTERY_X, 0.0)
    return Plate(
        "taban", "Taban plakası", 1, Cut("Dış kenar", (0, 0), mm(C["rail"]), 2 * CY + PROFILE, 4),
        (
            *_drill("Alt çerçeve, M5", HOLE[5], BASE_BOLTS),
            *_drill("Batarya yatağı, M4", HOLE[4], _at(c, ears)),
            *(Cut("Batarya kayışı", p, 22, 4.4, 1) for p in _at(c, slots)),
        ),
        "Kartların delikleri dosyada yoktur: kartı yerine koyup işaretleyin.",
    )  # fmt: skip


def deck_plate(d: Dims) -> Plate:
    b = A.BASE[:2]
    servo = (K.AT[0] + K.SERVO[0] - micro_center(d), K.AT[1])
    return Plate(
        "guverte", "Güverte", 1, Cut("Dış kenar", (0, 0), mm(C["rail"]), 356, 12),
        (
            *_drill("Üst çerçeve, M5", HOLE[5], DECK_BOLTS),
            *_drill("Diferansiyel, M8", HOLE[8], [(DIFF_X, 0)]),
            *_drill("Direk flanşı, M4", HOLE[4], _at(M.MAST, spots(M.FLANGE_R, 6, M.FLANGE_TURN))),
            *_drill("Kol tabanı, M4", HOLE[4], _at(b, A.M4_AT)),
            *_drill("Kol tabanı, M5 (profile)", HOLE[5], _at(b, A.M5_AT)),
            *_drill("Kol mili ve kaplini", 30, [b]),
            *_drill("Karusel, M4", HOLE[4], _at(K.AT, K.base_bolts())),
            Cut("Karusel servosu", (round(servo[0], 3), servo[1]), d.mikro_delik + 10, d.mikro_en + 3.6, 3),
            *_drill("LiDAR kulesi, M4", HOLE[4], _at(M.LIDAR[:2], [(i * M.LIDAR_BOLTS[0], j * M.LIDAR_BOLTS[1]) for i in (-1, 1) for j in (-1, 1)])),
            *_drill("GNSS kaidesi, M3", HOLE[3], _at(M.GNSS, M.GNSS_FEET)),
            *_drill("Kablo rakoru, PG21", 28.5, [GLAND]),
            *_drill("Acil durdurma düğmesi", 22.3, [ESTOP]),
            *_drill("433 MHz anten, SMA", 6.5, [WHIP]),
        ),
    )  # fmt: skip


def shaft_plate(d: Dims) -> Plate:
    """Rocker milini taşıyan iki iç plaka. Çizimde sıfır, plakanın alt kenarıdır."""
    z = PIVOT[1] - BASE_TOP
    return Plate(
        "mil", "Mil plakası", 2, Cut("Dış kenar", (0, (HIGH - LOW + PROFILE) / 2), 62, HIGH - LOW + PROFILE, 4),
        (
            *_drill("Boy profilleri, M5", HOLE[5], [(s * 20, h) for s in (-1, 1) for h in (PROFILE / 2, HIGH - LOW + PROFILE / 2)]),
            *_drill("Rocker mili", d.mil_cap + 1.2, [(0, z)]),
            *_drill("Mil tutucu, M5", HOLE[5], [(s * d.tutucu_delik / 2, z) for s in (-1, 1)]),
        ),
        "İki plaka aynıdır.",
    )  # fmt: skip


def disc_plate(d: Dims) -> Plate:
    r = M.DISC_R
    return Plate(
        "gnss", "GNSS diski", 1, Cut("Dış kenar", (0, 0), 2 * r, 2 * r, r),
        (*_drill("Kapak vidaları, M3", HOLE[3], M.GNSS_CAP), *_drill("Anten kablosu", 9, [(0, 20)])),
        "Seramik antenin altındaki toprak düzlemidir.", having("gnss"),
    )  # fmt: skip


def plates(d: Dims) -> list[Plate]:
    return [base_plate(d), deck_plate(d), shaft_plate(d), disc_plate(d)]


def solid(d: Dims, which: str, side: int = 1) -> Manifold:
    """Plakanın rover'daki yeri. side: mil plakasının yanı"""
    if which == "taban":
        return prism(base_plate(d).flat(), BASE_TOP - PLATE, BASE_TOP)
    if which == "guverte":
        return prism(deck_plate(d).flat(), DECK - PLATE, DECK)
    if which == "gnss":
        z = DECK + M.DISC_LO
        return prism(disc_plate(d).flat().translate(M.GNSS), z, z + M.DISC_T)
    face = CY - PROFILE / 2
    return prism(shaft_plate(d).flat().translate((0, BASE_TOP)), *sorted((side * (face - PLATE), side * face)), "y")


# ------------------------------------------------------------------ DXF


def _path(c: Cut) -> str:
    x, y = c.at
    if c.round:
        return f"0\nCIRCLE\n8\nKESIM\n10\n{x:.3f}\n20\n{y:.3f}\n30\n0.0\n40\n{c.r:.3f}\n"
    a, b, r = c.w / 2, c.h / 2, c.r
    k = math.tan(math.pi / 8)
    # Saat yönünün tersine sekiz nokta, köşeler yay (bulge) ile
    pts = [(a - r, -b, k), (a, -b + r, 0), (a, b - r, k), (a - r, b, 0), (-a + r, b, k), (-a, b - r, 0), (-a, -b + r, k), (-a + r, -b, 0)]
    out = "0\nPOLYLINE\n8\nKESIM\n66\n1\n70\n1\n10\n0.0\n20\n0.0\n30\n0.0\n"
    for px, py, bulge in pts:
        out += f"0\nVERTEX\n8\nKESIM\n10\n{x + px:.3f}\n20\n{y + py:.3f}\n30\n0.0\n42\n{bulge:.6f}\n"
    return out + "0\nSEQEND\n8\nKESIM\n"


def dxf(p: Plate) -> bytes:
    """AutoCAD R12 DXF, birim milimetre. Dış kenar ve bütün delikler KESIM katmanındadır."""
    x, y = p.outline.at
    w, h = p.outline.w / 2, p.outline.h / 2
    head = f"0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n9\n$INSUNITS\n70\n4\n9\n$MEASUREMENT\n70\n1\n9\n$EXTMIN\n10\n{x - w:.3f}\n20\n{y - h:.3f}\n30\n0.0\n9\n$EXTMAX\n10\n{x + w:.3f}\n20\n{y + h:.3f}\n30\n0.0\n0\nENDSEC\n"
    tables = "0\nSECTION\n2\nTABLES\n0\nTABLE\n2\nLAYER\n70\n1\n0\nLAYER\n2\nKESIM\n70\n0\n62\n7\n6\nCONTINUOUS\n0\nENDTAB\n0\nENDSEC\n"
    body = "".join(_path(c) for c in (p.outline, *p.holes))
    return f"{head}{tables}0\nSECTION\n2\nENTITIES\n{body}0\nENDSEC\n0\nEOF\n".encode("ascii")
