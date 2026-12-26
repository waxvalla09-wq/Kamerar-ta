"""Tekerlek: jant çemberi, göbek diski ve tırnaklı lastik. Eksen z, içe bakan kenar tablada (z = 0)."""

from __future__ import annotations

import math

import numpy as np
from manifold3d import CrossSection, Manifold

from .measure import Dims
from .piece import Piece, Place, move, spin
from .rover import FRONT, MIDDLE, REAR, WHEEL_R, WHEEL_W, WHEEL_Y
from .shape import HOLE, SKIN, bore, circle, cut, cyl, flat_union, hexagon, join, lathe, limb, nut, poly, prism, ring, round_in, slot, spots
from .suspension import FACE_OUT

LUGS = 26
WAVE = 0.055
#: Tırnağın dibinde ve tepesinde yarı açısı (radyan)
LUG = (0.022, 0.013)
#: Lastik bandının dış yarıçapı. Bant iki çizgi kalınlığındadır, altı lastik bir makaraya sığar
BAND_R = WHEEL_R - 7.5
SHELL_R = BAND_R - 0.9
#: Üç çizgi kalınlığında kabuk. Rijitliği içteki çemberler verir
SHELL_T = 1.35
HOOPS = (26.0, 45.0)
LIP = 2.0
#: Göbek diskinin dışa bakan yüzü, tekerin orta düzleminden
DISC_OUT = 23.5
DISC_T = 5.0
MID = WHEEL_W / 2
#: Diski janta bağlayan altı M3 x 12 cıvatanın çemberi
SCREW_R = 81.0


def _sway(body: Manifold, crown: float = 0) -> Manifold:
    """Tırnak dalgası: her kesit kendi yüksekliğine göre döner. Kenarlara doğru hafif daralır."""

    def f(p: np.ndarray) -> np.ndarray:
        u = p[:, 2] / MID - 1
        a = WAVE * np.sin(u * np.pi * 0.92)
        k = 1 - crown * u * u / WHEEL_R
        c, s = np.cos(a) * k, np.sin(a) * k
        return np.stack([p[:, 0] * c - p[:, 1] * s, p[:, 0] * s + p[:, 1] * c, p[:, 2]], axis=1)

    return body.warp_batch(f)


def _teeth(n: int, r0: float, r1: float, a0: float, a1: float, start: float = 0) -> CrossSection:
    """Çevrede n yamuk: dipte yarı açı a0, tepede a1 (radyan)"""
    out = []
    for i in range(n):
        c = start + 2 * math.pi * i / n
        out.append(poly([(r * math.cos(c + a), r * math.sin(c + a)) for r, a in ((r0, -a0), (r1, -a1), (r1, a1), (r0, a0))]))
    return flat_union(out)


def rim(d: Dims) -> Manifold:
    """Jant çemberi. Göbek diski dış kenardan girer, altı kulağa oturur."""
    ri, H = SHELL_R - SHELL_T, WHEEL_W
    lip = BAND_R
    shell = lathe(
        [
            (ri - 3, 0), (lip, 0), (lip, LIP), (SHELL_R, LIP + 0.9), (SHELL_R, H - LIP - 0.9), (lip, H - LIP), (lip, H),
            (ri, H), (ri, 6), (ri - 3, 3),
        ]
    )  # fmt: skip
    hoops = [lathe([(ri + 0.3, z), (ri - 5, z), (ri - 5, z - 1.2), (ri + 0.3, z - 6.5)]) for z in HOOPS]
    seat = MID + DISC_OUT - DISC_T
    ears = []
    for i in range(6):
        a = 60 * i
        web = poly([(ri + 0.6, seat), (SCREW_R - 6.5, seat), (SCREW_R - 6.5, seat - 5), (ri + 0.6, seat - 5 - (ri + 7.1 - SCREW_R))])
        ears.append(prism(web, -7.5, 7.5, "y").rotate((0, 0, a)))
    ribs = _sway(prism(_teeth(LUGS // 2, SHELL_R - 0.4, SHELL_R + 1.0, 0.013, 0.011), LIP + 0.4, H - LIP - 0.4).refine_to_length(6))
    body = join(shell, hoops, ears, ribs)
    # Kulakların kabuğun dışına taşmaması için kabukla kesilir
    body = body ^ cyl(lip + 0.01, 0, H)
    screws = spots(SCREW_R, 6)
    floor = seat - 4.2
    return cut(
        body,
        [bore(3, floor + SKIN, seat, p) for p in screws],
        [nut(3, floor, seat - 22, p, turn=60 * i + 30) for i, p in enumerate(screws)],
    )


def _spoke(i: int) -> list[tuple[tuple[float, float], float]]:
    out = []
    a0 = math.radians(60 * i) - 0.62
    for j in range(9):
        t = j / 8
        r = 13 + t * (SCREW_R - 13)
        a = a0 + 0.62 * math.sin(t * math.pi / 2) - 0.2 * math.sin(t * math.pi)
        out.append(((r * math.cos(a), r * math.sin(a)), 1.7 + 0.9 * (1 - t) ** 2))
    return out


def disc(d: Dims, hub: str) -> Manifold:
    """Göbek diski. hub: "kaplin" (12 mm altıgen kaplin) ya da "pololu" (Ø25,4 mm vidalı göbek). Dış yüz tablaya bakar."""
    top = MID + DISC_OUT  # dış yüz
    r = SHELL_R - SHELL_T - 0.3
    screws = spots(SCREW_R, 6)
    # Dış halka: vida yerlerinde kulak yapar
    flat = round_in((circle(r) - circle(r - 5)) + flat_union([circle(6.2, *p) for p in screws]), 4) ^ circle(r)
    holes = [bore(3, top - DISC_T, top, p) for p in screws]
    spokes = flat_union([limb(_spoke(i)) for i in range(6)])
    skirt = circle(SCREW_R - 7.6)
    body = [prism(flat + (spokes ^ circle(r)), top - DISC_T, top), prism(spokes ^ skirt, top - 13, top)]
    if hub == "kaplin":
        boss_end = MID + (FACE_OUT - WHEEL_Y) + 12.2
        stop = MID + (FACE_OUT - WHEEL_Y) + 3.8 + d.kaplin_boy  # kaplinin dışa bakan ucu
        body += [cyl(14, boss_end, top), cyl(20, top - 4, top), cyl(14, top - 10, top - 4, r2=20)]
        solid = cut(
            join(body),
            prism(hexagon(d.kaplin_af + 2 * d.bosluk_kaplin), boss_end - 1, stop),
            bore(4, stop, top, (0, 0)),
            cyl(HOLE[4] / 2 + 2.6, stop + 5, top + 1),
            holes,
        )
        # Vida başı yuvası tablaya bakar: tavanındaki zar basıldıktan sonra delinir
        return join(solid, cyl(HOLE[4] / 2 + 1, stop + 5 - SKIN, stop + 5))
    face = MID + (FACE_OUT - WHEEL_Y) + 2.8 + d.motor_mil_boy + 0.2
    body += [cyl(18, face, top - 6), cyl(21, top - 6, top)]
    seat = d.pololu_cap / 2 + 0.2
    lo, hi = d.pololu_delik / 2 - 1.2, d.pololu_delik / 2 + 1.2
    slots = [slot(HOLE[3], (lo * math.cos(a), lo * math.sin(a)), (hi * math.cos(a), hi * math.sin(a))) for a in (math.radians(60 * i + 30) for i in range(6))]
    return cut(
        join(body, ring(seat + 2.4, seat, face - 3, face + 1)),
        # Vida başları dış yüzden girer. Komşu yuvaların tavanı farklı katmandadır, köprüler birleşip uzamaz
        [prism(s, face - 1, face + 4.5 - SKIN) for s in slots],
        [prism(s.offset(1.6), face + (4.5, 5.1)[i % 2], top + 1) for i, s in enumerate(slots)],
        [prism(s, face, face + 4.8) for s in slots[1::2]],
        cyl(4.2, face - 1, face + 3),  # mil ucunun payı
        holes,
    )


def tyre(d: Dims) -> Manifold:
    """Tırnaklı lastik: bant jantın iki dudağı arasına oturur, içindeki kanallar jantın çıkıntılarına geçer"""
    inner, z0, z1 = SHELL_R - 0.15, LIP + 0.25, WHEEL_W - LIP - 0.25
    band = lathe([(inner, z0 + 0.9), (inner + 0.8, z0), (BAND_R, z0), (BAND_R, z1), (inner + 0.8, z1), (inner, z1 - 0.9)])
    lugs = prism(_teeth(LUGS, BAND_R - 0.4, WHEEL_R, *LUG), z0, z1)
    grooves = _sway(prism(_teeth(LUGS // 2, inner - 1, SHELL_R + 1.25, 0.016, 0.0135), 0, WHEEL_W).refine_to_length(6))
    body = join(band, _sway(lugs.refine_to_length(7), 0.8))
    # Tırnağın iki ucu kaya kenarına takılmasın diye pahlıdır
    guard = lathe([(0, z0), (WHEEL_R - 3, z0), (WHEEL_R + 0.5, z0 + 3.5), (WHEEL_R + 0.5, z1 - 3.5), (WHEEL_R - 3, z1), (0, z1)])
    return cut(body ^ guard, grooves)


def _places() -> list[Place]:
    """Teker ekseni z iken: dışa bakan yüz +z. Solda +y'ye, sağda -y'ye döner."""
    out = []
    for hub in (FRONT, MIDDLE, REAR):
        for s in (1, -1):
            out.append(move(hub[0], s * WHEEL_Y, hub[1]) @ spin("x", -90 * s) @ move(0, 0, -MID))
    return out


def wheels(d: Dims) -> dict[str, list[Piece]]:
    at = _places()
    return {
        "jant": [
            Piece("cember", "Jant çemberi", rim(d), (0, 0, 0), at, "Kulaklardaki somun yuvalarının tavanında ince zar vardır, cıvata delip geçer.", "teker"),
            Piece("gobek", "Göbek diski, altıgen kaplin için", disc(d, "kaplin"), (180, 0, 0), at, link="teker", when=("gobek", "-", ("pololu-hub-6",))),
            Piece("gobek_pololu", "Göbek diski, Pololu göbek için", disc(d, "pololu"), (180, 0, 0), at, link="teker", when=("gobek", "+", ("pololu-hub-6",))),
        ],
        "lastik": [Piece("lastik", "Tırnaklı lastik", tyre(d), (0, 0, 0), at, link="teker")],
    }
