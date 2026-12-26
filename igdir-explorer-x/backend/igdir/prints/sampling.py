"""Numune sistemi: karusel, tüp ve kapağı, matkap kaplini.

Karusel kendi ekseninde tanımlanır, z güverte üstünden ölçülür.
"""

from __future__ import annotations

from manifold3d import Manifold

from .arm import DRILL, TOOL_HI, tool_frame
from .measure import Dims
from .mech import gear, horn_slots, micro_center
from .piece import Piece, having, move, spin
from .rover import DECK, G, mm
from .shape import EPS, HOLE, NUT, bore, box, circle, cut, cyl, flat_union, hexagon, join, lathe, poly, prism, rect, round_in, slot, spots, text

_C = G["carousel"]
AT = (mm(_C["x"]), mm(_C["y"]))
TUBE_AT = mm(_C["tube_radius"])
TUBE_D, TUBE_BORE, TUBE_H = (mm(_C["tube"][k]) for k in ("outer", "inner", "height"))

PINION, WHEEL, MODULE = 24, 48, 1.0
CENTER = (PINION + WHEEL) * MODULE / 2 + 0.15
#: Kaide tabanı ve servonun oturduğu ince yer
BASE_T, FLOOR = 4.0, 2.0
THRUST = 5.0
POST_R = 8.0
#: Haznenin altı, tüplerin oturduğu yüz ve yuvaların üst kenarı
LOW, SEAT, CUP = 20.4, 23.0, 44.8
GEAR_HI = LOW - 0.8
#: Pinyonun haznenin içinden geçen altıgen boynu ve üst ucu
HEX, NECK = 22.0, 45.0
POST_TOP = NECK + 0.3
#: Servo mili kaidenin arkasındadır (-x)
SERVO = (-CENTER, 0.0)
CUP_WALL = 2.0


def base(d: Dims) -> Manifold:
    """Kaide, sabit mil ve servo yuvası. Güvertede servo gövdesi için 38 x 16 mm açıklık gerekir."""
    c = micro_center(d)
    x = SERVO[0]
    # Servo gövdesi dışa doğru uzar (mil içte)
    pad = rect(d.mikro_boy + 22, d.mikro_en + 14, x - c, 0, 5)
    flange = round_in(circle(41) + pad, 8)
    body = join(prism(flange, 0, BASE_T), cyl(13, 0, THRUST), cyl(POST_R, 0, POST_TOP))
    nest = rect(d.mikro_boy + 11.5, d.mikro_en + 1.2, x - c, 0, 1)
    return cut(
        body,
        prism(rect(d.mikro_boy + 0.6, d.mikro_en + 0.6, x - c, 0), -1, BASE_T + 1),
        prism(nest, FLOOR, BASE_T + 1),
        [prism(slot(HOLE[2], (x - c + s * (d.mikro_delik / 2 - 0.8), 0), (x - c + s * (d.mikro_delik / 2 + 0.8), 0)), -1, BASE_T) for s in (-1, 1)],
        [bore(4, 0, BASE_T, p) for p in base_bolts()],
        # Tutma pulunun M4 cıvatası milin tepesinden girer, somunu yandan oturur
        cyl(HOLE[4] / 2, POST_TOP - 14, POST_TOP + 1),
        box(-NUT[4][0] / 2, POST_R + 1, -NUT[4][0] / 2, NUT[4][0] / 2, POST_TOP - 12, POST_TOP - 8.3),
    )


def base_bolts() -> list[tuple[float, float]]:
    """Kaidenin altı M4 cıvatası, servonun iki yanını boş bırakır"""
    return spots(35.5, 6, 30)


def pinion(d: Dims) -> Manifold:
    """Haznenin altındaki dişli ve altıgen boyun. Sabit milin çevresinde döner, dişler tablada basılır."""
    lo = THRUST + 0.3
    body = join(prism(gear(PINION, MODULE), lo, LOW), prism(hexagon(HEX), LOW - EPS, NECK))
    return cut(body, cyl(POST_R + d.bosluk_mil, lo - 1, NECK + 1))


def servo_gear(d: Dims) -> Manifold:
    """Servo koluna alttan geçen dişli. Kol alttaki cebe girer, M2 vidalar yarıklardan geçer."""
    horn = FLOOR + d.mikro_kol
    lo = max(horn - 4, THRUST + 0.8)
    body = prism(gear(WHEEL, MODULE).rotate(180 / WHEEL), lo, GEAR_HI)
    return cut(body, cyl(17.5, lo - 1, min(horn, GEAR_HI - 3)), prism(horn_slots(6, 15), lo, GEAR_HI + 1)).translate((*SERVO, 0))


def magazine(d: Dims) -> Manifold:
    """Altı tüplü hazne. Tabanı tablada basılır, tüpler 22 mm derinliğinde yuvalara girer."""
    at = spots(TUBE_AT, 6)
    r = TUBE_D / 2 + 0.4
    marks = spots(26, 6, 30)
    # Yuvalar, göbek ve rakamların yazıldığı ara dolgular tek gövdedir
    plan = round_in(flat_union([circle(r + CUP_WALL, *p) for p in at] + [circle(6, *p) for p in marks] + [circle(18.5)]), 3.4)
    digits = [prism(text(str(i + 1), 5, 0, 0, 0.9).rotate(60 * i - 60).translate(p), CUP - 0.6, CUP + 1) for i, p in enumerate(marks)]
    return cut(
        prism(plan, LOW, CUP),
        [cyl(r, SEAT, CUP + 1, p) for p in at],
        [cyl(r, CUP - 1, CUP + EPS, p, r2=r + 1) for p in at],
        prism(hexagon(HEX + 0.35), LOW - 1, CUP + 1),
        digits,
    )


def washer(d: Dims) -> Manifold:
    """Hazneyi ve pinyonu yerinde tutan pul"""
    lo = POST_TOP
    return cut(cyl(16.5, lo, lo + 3), bore(4, lo, lo + 3, (0, 0)))


def carousel(d: Dims) -> list[Piece]:
    at = move(AT[0], AT[1], DECK)
    return [
        Piece("kaide", "Karusel kaidesi", base(d), (0, 0, 0), (at,), "Servo üstten girer, kulakları kaideye oturur."),
        Piece("pinyon", "Karusel pinyonu", pinion(d), (0, 0, 0), (at,), "Milin çevresinde serbest dönmeli. Gres sürün.", "karusel"),
        Piece("hazne", "Altı tüplü hazne", magazine(d), (0, 0, 0), (at,), "Pinyonun altıgen boynuna geçer.", "karusel"),
        Piece("servo_disli", "Karusel servosu dişlisi", servo_gear(d), (180, 0, 0), (at,), "Servonun kendi plastik kolu alttaki cebe vidalanır.", "karusel_disli"),
        Piece("pul", "Tutma pulu", washer(d), (0, 0, 0), (at,), "Milin tepesine M4 x 16 ile bağlanır."),
    ]


# ------------------------------------------------------------------ tüp ve kapak

#: Conta: kesit çapı 2 mm, iç çapı 26 mm olan O-ring oluğu
RING_CS, RING_ID = 2.0, 26.0


def tube(d: Dims) -> Manifold:
    ro, ri = TUBE_D / 2, TUBE_BORE / 2
    return lathe([(0, 0), (ro - 0.6, 0), (ro, 0.6), (ro, TUBE_H), (ri + 0.5, TUBE_H), (ri, TUBE_H - 0.8), (ri, 2.6), (ri - 0.6, 2), (0, 2)])


def cap(d: Dims) -> Manifold:
    """Bastırmalı kapak, üst yüzü tablada basılır. Oluğa conta takılır."""
    ro, ri = TUBE_D / 2 + 1.4, TUBE_BORE / 2
    top = TUBE_H
    g = ri - 0.25
    # Oluğun dibi: conta tüpün içinde 0,3 mm ezilir
    deep = ri + 0.3 - RING_CS
    body = lathe(
        [(0, top + 2.4), (ro, top + 2.4), (ro, top), (g, top), (g, top - 2.2), (deep, top - 2.2 - (g - deep) * 0.2), (deep, top - 4.4), (g, top - 4.4 - (g - deep)), (g, top - 7.2), (g - 1, top - 8.2), (g - 2.6, top - 8.2), (g - 2.6, top - 0.2), (0, top - 0.2)]
    )  # fmt: skip
    # Kenardaki dişler kapağı elle ve tutucuyla çekmeyi kolaylaştırır
    return cut(body, [cyl(1.6, top - 1, top + 3, p) for p in spots(ro + 0.7, 18)])


def vial(d: Dims) -> list[Piece]:
    places = [move(AT[0] + x, AT[1] + y, DECK + SEAT) for x, y in spots(TUBE_AT, 6)]
    return [
        Piece("tup", "Numune tüpü", tube(d), (0, 0, 0), places, link="karusel"),
        Piece("kapak", "Tüp kapağı", cap(d), (180, 0, 0), places, "Oluğa 26 x 2 mm O-ring girer.", "karusel"),
    ]


# ------------------------------------------------------------------ matkap kaplini


def drill_coupling(d: Dims) -> list[Piece]:
    """Mikro motorun D kesitli miline geçer, ucu iki setuskur sıkar. Dik basılır."""
    r, L = d.matkap_uc / 2 + 5.8, 30.0
    shaft, flat = d.n20_mil / 2 + 0.1, d.n20_duz - d.n20_mil / 2 + 0.05
    dee = circle(shaft) ^ rect(20, 20, flat - 10, 0)
    af, t = NUT[3][0] + 0.15, NUT[3][1] + 0.2
    tools: list = [prism(dee, -1, 9.2), cyl(d.matkap_uc / 2 + 0.1, 11, L + 1), cyl(shaft, -0.01, 0.6, r2=shaft)]
    for z in (4.6, 16, 24):
        # Setuskur düz yüze basar, somunu yandan girer. Yuvanın tavanı sivridir, desteksiz basılır
        side = 1 if z < 10 else -1
        inner = (flat if side > 0 else d.matkap_uc / 2) + 1.1
        tools.append(cyl(HOLE[3] / 2, *sorted((0, side * (r + 1))), (0, z), "x"))
        a, b = sorted((side * inner, side * (inner + t)))
        tools.append(prism(poly([(a, z - af / 2), (b, z - af / 2), (b, z + af / 2), ((a + b) / 2, z + af / 2 + t / 2), (a, z + af / 2)]), -af / 2, r + 1, "y"))
    body = cut(cyl(r, 0, L), tools)
    # Mikro motorun redüktör yüzü yuvanın ön kenarıyla aynı düzlemdedir
    at = tool_frame() @ move(TOOL_HI + 26.5, *DRILL) @ spin("y", 90)
    return [Piece("kaplin", "Matkap kaplini", body, (0, 0, 0), (at,), "%100 doluluk. Mile ve uca M3 setuskur basar, somunlar yandan girer.", "takim", having("matkap_motoru"))]
