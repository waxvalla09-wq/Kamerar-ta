"""Robotik kol: taban yatağı, döner tabla, üst kol, dirsek çatalı, bilek ve takım plakası.

Parçalar kendi ekleminin ekseninde tanımlanır: x kol boyunca ileri, y sola, z yukarı. Yerleşimler bütün eklemler
sıfırdayken verilir, yani kol öne doğru yatay uzanır.
"""

from __future__ import annotations

import math

from manifold3d import CrossSection, Manifold

from ..core.spec import SPEC
from .measure import Dims
from .mech import EAR, camera_box, camera_screws, camera_size, clamp, micro_center
from .piece import Piece, Place, having, move, spin
from .rover import DECK, G, mm
from .shape import EPS, HOLE, NUT, P2, SKIN, bore, box, circle, cut, cyl, flat_union, head, hexagon, join, limb, nut, poly, prism, rect, ring, round_in, round_out, slot, spots, step_hole, teardrop, turned

BASE = (mm(G["arm_base"]["x"]), mm(G["arm_base"]["y"]), DECK)
_L = SPEC["arm"]["links"]
SH, UPPER, FORE = mm(_L["shoulder_height"]), mm(_L["upper"]), mm(_L["fore"])


def radial(r0: float, r1: float, w: float, n: int = 4, turn: float = 0, at: P2 = (0, 0)) -> list[CrossSection]:
    """Çevreye dizilmiş n yarık. Delik çemberi ölçülmemiş servo kolları için"""
    out = []
    for k in range(n):
        a = math.radians(turn + 360 * k / n)
        c, s = math.cos(a), math.sin(a)
        out.append(slot(w, (at[0] + r0 * c, at[1] + r0 * s), (at[0] + r1 * c, at[1] + r1 * s)))
    return out


# ------------------------------------------------------------------ taban

#: Rulmanların oturma yüzleri arası, üst yüz ve M8 pulu
SPREAD, TOP, WASHER8 = 20.0, 34.0, 1.6
SEAT_LO = 7.0
TABLE_LO = TOP + WASHER8
TABLE_HI = 46.2
#: Flanşın delikleri: dört M4 güverteyi geçip servo askısına, iki M5 x 20 ön profildeki T-somuna girer
M4_AT: list[P2] = [(-34, 31), (-34, -31), (3, 31), (3, -31)]
M5_AT: list[P2] = [(25, 27), (25, -37)]
#: Bu noktada güverteyi profile bağlayan M5 x 8 cıvata vardır, flanş başını açıkta bırakır
DECK_BOLT = (25.0, -20.0)


def housing(d: Dims) -> Manifold:
    """Taban yatağı: iki 608ZZ alttan ve üstten girer"""
    seat = d.r608_dis / 2 + d.bosluk_rulman
    B = d.r608_en
    lo2 = B + SPREAD
    body = join(
        prism(rect(86, 86, 0, 0, 14), 0, 6),
        cyl(26, 0, lo2 + B, r2=20),
        [cyl(8.2, 0, 12, p) for p in M5_AT],
        [turned(prism(poly([(18, 5), (r, 5), (r, 8), (18, 28)]), -2.2, 2.2, "y"), "z", a) for a, r in ((180, 41), (110, 41), (-110, 41), (0, 41))],
    )
    return cut(
        body,
        cyl(seat, -1, B),
        step_hole(seat, 7, B, lo2 + 1),
        cyl(seat, lo2, lo2 + B + 1),
        [bore(4, 0, 6, p) for p in M4_AT],
        [cyl(4.4, 6, 40, p) for p in M4_AT],
        [bore(5, 0, 12, p) for p in M5_AT],
        cyl(5.8, -1, 20, DECK_BOLT),
    )


#: Kontra somun, kaplin ve servo diskinin yerleri (güverte üstünden, aşağı doğru)
JAM = (-13.0, -6.5)
COUPLER = (-23.0, -7.0)


def coupler(d: Dims) -> Manifold:
    """Servo diskine dört M3 ile bağlanır, M8 kontra somunu altıgen yuvasında döndürür"""
    lo, hi = COUPLER
    keys = flat_union([circle(3.2, *p) for p in spots(7.5, 4)])
    return cut(
        cyl(13.2, lo, hi),
        cyl(4.6, lo - 1, lo + 4),
        [prism(s, lo - 1, lo + 4) for s in radial(6, 8.8, HOLE[3])],
        cyl(11, lo + 3, lo + 6),
        cyl(11, lo + 6 - EPS, lo + 9.4, r2=7.6),
        prism(hexagon(13.25), lo + 6, hi + 1),
        prism(keys, lo + 6, hi + 1),
    )


def hanger(d: Dims) -> Manifold:
    """Güvertenin altında taban servosunu taşıyan askı"""
    under = -3.0
    face = COUPLER[0] - d.std_kol  # servonun çıkış yüzü
    top = face - (d.std_kulak - d.std_kulak_et)  # kulağın üst yüzü bu düzleme dayanır
    c = -(d.std_boy / 2 - d.std_mil)
    body = join(prism(rect(66, 74, -11, 0, 6), top, top + 5), [box(x - 6, x + 6, y - 6, y + 6, top, under) for x, y in M4_AT])
    tools = [prism(rect(d.std_boy + 0.7, d.std_en + 0.7, c, 0), top - 1, top + 6)]
    tools += [prism(slot(HOLE[4], (c + s * (d.std_delik_boy / 2 - 1), t * d.std_delik_en / 2), (c + s * (d.std_delik_boy / 2 + 1), t * d.std_delik_en / 2)), top - 1, top + 6) for s in (-1, 1) for t in (-1, 1)]
    for x, y in M4_AT:
        out = 1 if y > 0 else -1
        # Somun yuvasının tavanı ince zarla kapalıdır, cıvata delip geçer
        tools += [cyl(HOLE[4] / 2, under - 16, under - 6.9, (x, y)), cyl(HOLE[4] / 2, under - 6.9 + SKIN, under + 1, (x, y)), box(x - 3.75, x + 3.75, *sorted((y - out * 3.75, y + out * 7)), under - 10.4, under - 6.9)]
    return cut(body, tools)


def table(d: Dims) -> Manifold:
    """Döner tabla. M8 cıvatanın altıgen başı üstteki yuvaya oturur ve tablayla birlikte döner."""
    side = lambda s: poly([(-58, s * 30), (-64, s * 59), (-49, s * 88.8), (34, s * 88.8), (34, s * 40), (20, s * 36), (20, s * 20), (-40, 0)])  # noqa: E731
    shape = round_in(flat_union([side(1), side(-1), circle(26), rect(70, 60, -18, 0) ^ rect(76, 200, -18, 0)]), 6)
    ribs = flat_union([rect(5, 144, -38, 0), rect(5, 170, 12, 0), rect(70, 5, -18, 40), rect(70, 5, -18, -40), rect(60, 5, -20, 0)]) ^ shape.offset(-1)
    body = join(prism(shape, TABLE_HI - 4.2, TABLE_HI), prism(ribs, TABLE_LO + 1, TABLE_HI - 4), cyl(26, TABLE_LO, TABLE_HI))
    seat = TABLE_HI - 5.8
    # Ters basılır: yuvanın tavanı iki yönlü köprüyle kapanır
    hole = [b.mirror((0, 0, 1)) for b in step_hole(7.7, HOLE[8] / 2, -seat, -TABLE_LO + 1)]
    return cut(
        body,
        prism(hexagon(13.3), seat, TABLE_HI + 1),
        hole,
        [bore(4, TABLE_LO, TABLE_HI, (x, s * y)) for x, y in FEET for s in (-1, 1)],
        [cyl(5, TABLE_LO, TABLE_HI - 4.2, (x, s * y)) for x, y in FEET for s in (-1, 1)],
        # Kablo tabladan aşağı iner
        prism(slot(12, (-46, -8), (-46, 8)), TABLE_LO, TABLE_HI + 1),
    )


#: Omuz servo tutucusunu tablaya bağlayan M4 cıvatalar (x, |y|)
FEET: list[P2] = [(-54, 65), (26, 65), (26, 82), (-40, 82)]
#: Üst kol plakasının iç ve dış yüzü
P_IN, P_OUT = 25.75, 30.75


def shoulder(d: Dims) -> Manifold:
    """Sol omuz servosunun tutucusu. Servo içten girer, kulakları bu plakaya dayanır."""
    y0 = P_OUT + d.ds_kol + d.ds_kulak
    y1 = y0 + 6
    c = -(d.ds_boy / 2 - d.ds_mil)
    w = d.ds_boy / 2 + 16.5
    top = SH + d.ds_en / 2 + 7
    wall = poly([(c - w, TABLE_HI), (c + w, TABLE_HI), (c + w, top - 9), (c + w - 9, top), (c - w + 9, top), (c - w, top - 9)])
    foot = poly([(c - w, y0), (c + w, y0), (34, 88.8), (-49, 88.8), (-63.5, 60)])
    rib = lambda x0, x1, reach: prism(poly([(y0 + 1, TABLE_HI + 5), (y1 + reach, TABLE_HI + 5), (y1, top - 8), (y0 + 1, top - 8)]), x0, x1, "x")  # noqa: E731
    body = join(prism(wall, y0, y1, "y"), prism(foot, TABLE_HI, TABLE_HI + 6), rib(c + w - 5, c + w, 22), rib(c - w + 1, c - w + 6, 8))
    slots = [slot(HOLE[4], (c + s * (d.ds_delik_boy / 2 - 2), SH + t * d.ds_delik_en / 2), (c + s * (d.ds_delik_boy / 2 + 2), SH + t * d.ds_delik_en / 2)) for s in (-1, 1) for t in (-1, 1)]
    return cut(
        body,
        prism(rect(d.ds_boy + 0.8, d.ds_en + 0.8, c, SH), y0 - 1, y1 + 30, "y"),
        [prism(s, y0 - 1, y1 + 1, "y") for s in slots],
        [bore(4, TABLE_HI, TABLE_HI + 6, p) for p in FEET],
        [prism(hexagon(NUT[4][0], *p, 90), TABLE_HI + 2.6, TABLE_HI + 40) for p in FEET],
    )


def base(d: Dims) -> list[Piece]:
    at = move(*BASE)
    left = shoulder(d)
    return [
        Piece("yatak", "Taban yatağı", housing(d), (0, 0, 0), (at,), "İki 608ZZ rulman alttan ve üstten girer."),
        Piece("aski", "Taban servosu askısı", hanger(d), (0, 0, 0), (at,), "Güvertenin altında durur, yatakla aynı dört M4 cıvataya bağlanır."),
        Piece("kaplin", "Servo kaplini", coupler(d), (0, 0, 0), (at,), "%100 doluluk. Servo diskine dört M3 ile bağlanır.", "taban"),
        Piece("ara_burc", "Rulman ara burcu", ring(6, 4.2, d.r608_en, d.r608_en + SPREAD), (0, 0, 0), (at,), "%100 doluluk. İki rulmanın iç bileziği arasında durur.", "taban"),
        Piece("tabla", "Döner tabla", table(d), (180, 0, 0), (at,), "Üst yüzü tablada, ters basılır.", "taban"),
        Piece("servo_sol", "Omuz servosu tutucusu, sol", left, (90, 0, 0), (at,), link="taban"),
        Piece("servo_sag", "Omuz servosu tutucusu, sağ", left.mirror((0, 1, 0)), (-90, 0, 0), (at,), link="taban"),
    ]


# ------------------------------------------------------------------ üst kol

#: İki yarımın bindiği aralık ve plakaların cıvataları
LAP = (118.0, 172.0)
LAP_BOLTS: list[P2] = [(128, 10), (128, -10), (162, 10), (162, -10)]
NEAR_BOLTS: list[P2] = [(55, 10), (55, -10)]
CAGE_BOLTS: list[P2] = [(218, 11), (218, -11), (234, 11), (234, -11)]
MID_Y = (P_IN + P_OUT) / 2


def plate_rear(d: Dims) -> Manifold:
    """Omuz tarafındaki yarım (sol). z = 0 düzlemine göre bakışımlıdır, sağda x ekseni çevresinde çevrilip kullanılır."""
    shape = limb([((0, 0), 23), ((90, 0), 19.5), ((LAP[1] + 20, 0), 18.5)]) ^ rect(LAP[1] + 40, 60, (LAP[1] - 40) / 2, 0)
    shape = round_out(shape, 3)
    windows = [rect(34, 19, 92.5, 0, 7)]
    body = prism(shape, P_IN, P_OUT, "y")
    return cut(
        body,
        box(LAP[0] - 0.3, LAP[1] + 1, P_IN - 1, MID_Y + 0.05, -30, 30),
        [prism(s, P_IN - 1, P_OUT + 1, "y") for s in [*radial(8, 12.8, HOLE[3], 4, 45), circle(6), *windows]],
        [bore(4, P_IN, P_OUT, p, "y") for p in [*NEAR_BOLTS, *LAP_BOLTS]],
    )


def plate_front(d: Dims, left: bool) -> Manifold:
    """Dirsek tarafındaki yarım. Solda servo diskinin geçtiği delik, sağda mafsal cıvatası vardır."""
    shape = limb([((LAP[0] - 20, 0), 18.5), ((210, 0), 18.5), ((UPPER, 0), 23)]) ^ rect(400, 60, LAP[0] + 200, 0)
    shape = round_out(shape, 3)
    body = prism(shape, P_IN, P_OUT, "y")
    tools = [
        box(LAP[0] - 1, LAP[1] + 0.3, MID_Y - 0.05, P_OUT + 1, -30, 30),
        prism(rect(22, 19, 192.5, 0, 7), P_IN - 1, P_OUT + 1, "y"),
        [bore(4, P_IN, P_OUT, p, "y") for p in [*LAP_BOLTS, *CAGE_BOLTS]],
    ]
    if left:
        return cut(body, tools, cyl(16.8, P_IN - 1, P_OUT + 1, (UPPER, 0), "y"))
    # Somun yuvası plakanın iç yüzündedir
    seat = P_IN + 3.6
    body = cut(body, tools, nut(4, seat, P_IN - 1, (UPPER, 0), "y"), cyl(HOLE[4] / 2, seat + 0.3, P_OUT + 1, (UPPER, 0), "y"))
    return body.mirror((0, 1, 0))


def spacer_block(x0: float, x1: float, bolts: list[P2]) -> Manifold:
    """İki plakanın arasındaki kutu. Kablo ortasından geçer, somunlar içeriden oturur."""
    y = P_IN - 0.1
    shape = rect(2 * y, 31, 0, 0, 2) - rect(24, 21.5, 0, 0, 4)
    body = prism(shape, x0, x1, "x")
    tools: list[Manifold] = []
    for p in bolts:
        for s in (-1, 1):
            tools += [cyl(HOLE[4] / 2, *sorted((s * 10, s * (y + 1))), p, "y"), nut(4, s * (y - 7), s * 6, p, "y", 0)]
    return cut(body, tools)


def elbow_face(d: Dims) -> float:
    """Dirsek servosunun çıkış yüzü: arkası sağ plakaya 0,5 mm kala biter"""
    return d.ds_yuk - P_IN + 0.5


def cage(d: Dims) -> Manifold:
    """Dirsek servosunun kafesi. Servo soldan girer, kulakları içerideki basamağa oturur."""
    y = P_IN - 0.1
    face = elbow_face(d)
    ledge = face - d.ds_kulak
    c = UPPER - (d.ds_boy / 2 - d.ds_mil)
    x1 = c + d.ds_boy / 2 + 14.2
    z = d.ds_en / 2 + 0.4 + 4.1
    body = prism(rect(x1 - 211, 2 * z, (x1 + 211) / 2, 0, 3), -y, y, "y")
    tools = [
        prism(rect(d.ds_boy + 0.8, d.ds_en + 0.8, c, 0), -y - 1, y + 1, "y"),
        prism(rect(d.ds_boy + 24.4, d.ds_en + 0.8, c, 0), ledge, y + 1, "y"),
        # Kablo yolu üstte, tavanı 45 derece
        prism(poly([(-9, z + 1), (-9, z - 7), (5, z - 7), (13, z + 1)]), 205, 243, "x"),
    ]
    for s in (-1, 1):
        for t in (-1, 1):
            p = (c + s * d.ds_delik_boy / 2, t * d.ds_delik_en / 2)
            tools += [cyl(HOLE[4] / 2, ledge - 14, ledge + 1, p, "y"), nut(4, ledge - 8, -y - 1, p, "y", 90)]
    body = cut(body, tools)
    slots: list[Manifold] = []
    skins: list[Manifold] = []
    for x, h in CAGE_BOLTS:
        for s in (-1, 1):
            t = 1 if h > 0 else -1
            # Basarken üstte kalan yüzde ince zar bırakılır (yukarı yön +y)
            lo, hi = sorted((s * (y - 7), s * (y - 10.6)))
            slots += [cyl(HOLE[4] / 2, *sorted((s * 11, s * (y + 1))), (x, h), "y"), box(x - 3.75, x + 3.75, lo, hi, *sorted((h - t * 3.75, t * (z + 1))))]
            skins.append(cyl(HOLE[4] / 2 + 0.2, hi, hi + SKIN, (x, h), "y"))
    return join(cut(body, slots), skins)


def upper(d: Dims) -> list[Piece]:
    at = move(BASE[0], BASE[1], DECK + SH)
    return [
        Piece("arka", "Üst kol plakası, omuz yarımı", plate_rear(d), (-90, 0, 0), (at, at @ spin("x", 180)), "Sol ve sağda aynıdır.", "ust_kol"),
        Piece("on_sol", "Üst kol plakası, dirsek yarımı, sol", plate_front(d, True), (90, 0, 0), (at,), link="ust_kol"),
        Piece("on_sag", "Üst kol plakası, dirsek yarımı, sağ", plate_front(d, False), (-90, 0, 0), (at,), link="ust_kol"),
        Piece("ara_uzun", "Ara kutu, bindirme yeri", spacer_block(*LAP, LAP_BOLTS), (0, 90, 0), (at,), "Kablo içinden geçer.", "ust_kol"),
        Piece("ara_kisa", "Ara kutu, omuz tarafı", spacer_block(43, 67, NEAR_BOLTS), (0, 90, 0), (at,), "Kablo içinden geçer.", "ust_kol"),
        Piece("kafes", "Dirsek servosu kafesi", cage(d), (90, 0, 0), (at,), "Servo soldan girer.", "ust_kol"),
    ]


# ------------------------------------------------------------------ ön kol

#: Karbon borunun iki ucunun yeri (dirsek ekseninden)
TUBE_LO, TUBE_HI = 98.5, 236.0
R_CHEEK = (31.5, 36.5)


def _tube(d: Dims) -> float:
    return d.boru_dis / 2 + d.bosluk_boru


def _along_x(body: Manifold) -> Manifold:
    """z ekseninde kurulan parçayı x eksenine yatırır: z -> x, y aynı kalır"""
    return body.rotate((0, 90, 0))


def fork(d: Dims) -> Manifold:
    """Dirsek çatalı: sol yanak servo diskine, sağ yanak mafsal burcuna bağlanır. Boru ucu tablada basılır."""
    ri = _tube(d)
    ro, end = ri + 5.4, 122.0
    l0 = elbow_face(d) + d.ds_kol
    l1 = l0 + 5
    r0, r1 = R_CHEEK
    ears, slit = clamp(ro, 94, end, (107.5, 117), 90, "lo", (103, end + 1))
    cheek = limb([((0, 0), 18), ((46, 0), 13), ((84, 0), 13)]) ^ rect(100, 60, 20, 0)
    web = poly([(60, l1), (104 - (l1 - ro), l1), (104, ro), (104, -ro), (104 - (r1 - ro), -r1), (60, -r1), (60, -r0), (100 - (r0 - 17) - 5, -r0), (95, -17), (95, 17), (100 - (l0 - 17) - 5, l0), (60, l0)])
    body = join(
        prism(cheek, l0, l1, "y"),
        prism(cheek, -r1, -r0, "y"),
        prism(web, -13, 13),
        _along_x(join(cyl(ro, 95, end), ears)),
    )
    return cut(
        body,
        _along_x(join(cyl(ri, TUBE_LO, end + 1), cyl(11, TUBE_LO - 4.2, TUBE_LO + EPS, r2=ri), cyl(11, 80, TUBE_LO), cyl(ri, end - 0.8, end + 0.01, r2=ri + 0.8))),
        [_along_x(c) for c in slit],
        [prism(s, l0 - 1, l1 + 1, "y") for s in [*radial(8, 12.8, HOLE[3], 4, 45), teardrop(6, 0, 0, 180)]],
        prism(teardrop(6 + d.bosluk_mil, 0, 0, 180), -r1 - 1, -r0 + 1, "y"),
    )


def bush(d: Dims) -> Manifold:
    """Mafsal burcu: M4 x 16 ile sabittir, sağ yanak bunun çevresinde döner"""
    return cut(join(cyl(9, 0, 5), cyl(6, 0, 11.05)), bore(4, 0, 12, (0, 0)))


#: Bilek gövdesinin ucu: arkasındaki U braket ve dönüş servosu bu yarıçapın dışında döner
NOSE = 21.0


def wrist_floor(d: Dims) -> float:
    return 18.5 - d.std_yuk - 0.3


def wrist(d: Dims) -> Manifold:
    """Bilek gövdesi: arkasında boru bileziği, önünde bilek servosunun kafesi. Sağ yanı tablada basılır."""
    ri = _tube(d)
    face = 18.5
    ledge = face - d.std_kulak
    floor = wrist_floor(d)
    low = floor - 5
    c = FORE - (d.std_boy / 2 - d.std_mil)
    z = d.std_en / 2 + 0.35 + 4
    r = ri + 5.4
    x0 = 212.0
    nose = circle(NOSE, FORE, 0) + rect(FORE - 238, 2 * z, (FORE + 238) / 2, 0)
    cagebody = prism((nose ^ rect(200, 2 * z, 280, 0)), low, face, "y")
    collar = prism(poly([(low, -r), (13, -r), (r, -13), (r, 13), (13, r), (low, r)]), x0, 240, "x")
    ears, slit = clamp(r, x0, TUBE_HI, (x0 + 7, x0 + 17), 90, "lo", (x0 - 1, TUBE_HI + 0.5))
    # Kulak düz tabanlıdır, basarken yukarı bakar
    ears = box(x0, TUBE_HI, 13, r + 9.5, -6.8, 6.8)
    body = join(cagebody, collar, ears)
    tools = [
        prism(teardrop(ri, 0, 0, 0, 1.335), x0 - 1, TUBE_HI, "x"),
        prism(teardrop(ri - 1.8, 0, 0, 0, 1.335), x0 - 1, TUBE_HI + 1.5, "x"),
        [_along_x(s) for s in slit],
        # Kablo borudan üste çıkar
        prism(poly([(TUBE_HI - 3, -8), (TUBE_HI + 6.2, -8), (TUBE_HI + 6.2, 4), (TUBE_HI + 1.6, 8.6), (TUBE_HI - 3, 4)]), 0, r + 1),
        prism(rect(d.std_boy + 0.7, d.std_en + 0.7, c, 0), floor, face + 1, "y"),
        prism(rect(d.std_delik_boy + 6.4, d.std_en + 0.7, c, 0, 1.5), ledge, face + 1, "y"),
        nut(4, floor - 3.6, floor + 1, (FORE, 0), "y"),
        cyl(HOLE[4] / 2, low - 1, floor, (FORE, 0), "y"),
    ]
    for s in (-1, 1):
        for t in (-1, 1):
            p = (c + s * d.std_delik_boy / 2, t * d.std_delik_en / 2)
            tools += [cyl(HOLE[3] / 2, ledge - 14, ledge + 1, p, "y"), nut(3, ledge - 7, low - 1, p, "y", 90)]
    return cut(body, tools)


# ------------------------------------------------------------------ bilek braketi ve takım plakası

U_LO, U_HI = 43.0, 47.5
RING_AT = 17.5
TOOL_LO, TOOL_HI = 55.5, 61.5
#: Kol kamerasının ve matkabın takım plakasındaki yeri
CAM_Z = 34.0
DRILL = (mm(G["drill"]["y"]), mm(G["drill"]["z"]))


def u_bracket(d: Dims) -> Manifold:
    """Bilek eğim eksenindeki U braket. Ön yüzü tablada basılır, ortasından bilek dönüş servosu geçer."""
    l0 = 18.5 + d.std_kol
    l1 = l0 + 5
    r0 = -(wrist_floor(d) - 5) + 0.75
    r1 = r0 + 5
    ear = limb([((0, 0), 15), ((22, 0), 13), ((U_HI - 1, 0), 13)]) ^ rect(100, 60, U_HI - 50, 0)
    web = [poly([(U_LO + 1, l0 + 1), (U_LO + 1, l0 - 7), (U_LO - 7, l0 + 1)]), poly([(U_LO + 1, -r0 - 1), (U_LO + 1, -r0 + 7), (U_LO - 7, -r0 - 1)])]
    c = micro_center(d)
    body = join(
        prism(ear, l0, l1, "y"),
        prism(ear, -r1, -r0, "y"),
        prism(rect(l1 + r1, 44, (l1 - r1) / 2, 0, 4), U_LO, U_HI, "x"),
        [prism(w, -11, 11) for w in web],
    )
    corners = [(a * RING_AT, b * RING_AT) for a in (-1, 1) for b in (-1, 1)]
    return cut(
        body,
        prism(rect(d.mikro_boy + 0.6, d.mikro_en + 0.6, -c, 0), U_LO - 1, U_HI + 1, "x"),
        [prism(slot(HOLE[2], (-c + s * (d.mikro_delik / 2 - 0.8), 0), (-c + s * (d.mikro_delik / 2 + 0.8), 0)), U_LO - 1, U_HI + 1, "x") for s in (-1, 1)],
        [bore(3, U_LO, U_HI, p, "x") for p in corners],
        [nut(3, U_LO + 1.6, U_LO - 1, p, "x") for p in corners],
        [prism(s, l0 - 1, l1 + 1, "y") for s in [*radial(5.6, 9.4, HOLE[3], 4, 45), teardrop(4.6, 0, 0, 180)]],
        prism(teardrop(6 + d.bosluk_mil, 0, 0, 180), -r1 - 1, -r0 + 1, "y"),
    )


def keeper(d: Dims) -> Manifold:
    """Takım plakasının konik dudağını tutan halkanın yarısı"""
    lo, hi = U_HI, U_HI + 6
    body = prism(rect(43, 43, 0, 0, 4), lo, hi, "x") ^ box(0, 100, 0.15, 60, -60, 60)
    g = d.bosluk_mil + 0.1
    pts = [(RING_AT, s * RING_AT) for s in (-1, 1)]
    return cut(
        body,
        cyl(21 + g, lo - 1, lo + 1.4, (0, 0), "x"),
        cyl(21 + g, lo + 1.4 - EPS, lo + 5.4, (0, 0), "x", r2=17 + g),
        cyl(17 + g, lo + 5, hi + 1, (0, 0), "x"),
        [bore(3, lo, hi, p, "x") for p in pts],
        [head(3, hi - 3.2, hi + 1, p, "x") for p in pts],
    )


def tool_plate(d: Dims) -> Manifold:
    """Takım plakası: arkasındaki göbek U braketteki halkada döner, önüne tutucu, kamera ve matkap bağlanır"""
    cam_y = camera_screws(d.kol_kart_en)
    w, h, _ = camera_size(d.kol_kart_en, d.kol_kart_boy, d.kol_derin)
    dy, dz = DRILL
    shape = flat_union([
        rect(46, 34, 0, 0, 5),
        rect(max(w + 2 * EAR, 34), h, 0, CAM_Z, 4),
        rect(34, 40, 0, CAM_Z - 18, 3),
        rect(32, 24, dy, dz, 4),
        limb([((8, -6), 10), ((dy, dz), 11)]),
    ])  # fmt: skip
    lip = U_HI + 0.2
    hub = [cyl(21, lip, lip + 1.2, (0, 0), "x"), cyl(21, lip + 1.2 - EPS, lip + 5.2, (0, 0), "x", r2=17), cyl(17, lip, TOOL_LO + 1, (0, 0), "x")]
    body = join(prism(round_in(shape, 4), TOOL_LO, TOOL_HI, "x"), hub)
    # Servonun kulakları U braketin arkasındadır, kolu göbeğin içindeki tabana vidalanır
    seat = min(max(U_LO - d.mikro_kulak + d.mikro_kol, lip + 1), TOOL_LO + 1.5)
    grip = radial(6, 12, HOLE[3], 4, 45)
    channel = [s.offset(1.35) for s in grip]
    side = [(s * cam_y, CAM_Z) for s in (-1, 1)] + [(dy + s * 11, dz) for s in (-1, 1)]
    return cut(
        body,
        cyl(14.6, lip - 1, seat, (0, 0), "x"),
        [prism(s, lip - 1, TOOL_HI + 1, "x") for s in [*grip, circle(3.6)]],
        [prism(s, lip - 1, TOOL_LO + 2.8, "x") for s in channel],
        # Servonun kendi sac vidaları bu kör yarıklara diş açar
        [prism(s, seat - 1, seat + 5, "x") for s in radial(4.6, 11, 1.7, 4)],
        [bore(3, TOOL_LO, TOOL_HI, p, "x") for p in side],
        [nut(3, TOOL_LO + 2.7, TOOL_LO - 1, p, "x") for p in side],
    )


def arm_camera(d: Dims) -> Manifold:
    _, _, dep = camera_size(d.kol_kart_en, d.kol_kart_boy, d.kol_derin)
    return camera_box(d.kol_kart_en, d.kol_kart_boy, d.kol_derin, d.kol_mercek_cap, (d.kol_kayik_en, d.kol_kayik_boy)).translate((TOOL_HI + dep, 0, CAM_Z))


def drill_seat(d: Dims) -> Manifold:
    """Matkap motorunun sıkma yuvası. Takım plakasına iki M3 ile bağlanır, motoru yandaki M3 sıkar."""
    dy, dz = DRILL
    high = 26.0
    w, h = d.n20_en + 0.3, d.n20_boy + 0.3
    outer = rect(w + 8, h + 8, 0, 0, 2.5)
    x = w / 2 + 7
    ear = rect(9.5, 13.6, x, 0, 1.5)
    # Kulak 45 derece eğimle başlar, desteksiz basılır
    cone = Manifold.batch_hull([prism(ear, 12, 12.1), prism(rect(1, 13.6, w / 2 + 2.6, 0), 2.6, 2.7)])
    body = cut(
        join(prism(rect(30, 22, 0, 0, 4), 0, 4), prism(outer, 0, high), prism(ear, 12, high), cone),
        prism(rect(w, h, 0, 0, 0.6), -1, high + 1),
        box(0, 40, -1, 1, 5, high + 1),
        cyl(HOLE[3] / 2, -20, 20, (x + 0.4, 19.5), "y"),
        prism(hexagon(NUT[3][0], x + 0.4, 19.5, 90), -8, -4.4, "y"),
        [bore(3, 0, 4, (s * 11, 0)) for s in (-1, 1)],
        [cyl(3.3, 4, high + 1, (s * 11, 0)) for s in (-1, 1)],
    )
    # z ekseninde kurulur, x yönüne yatırılır: yerel x -> y, yerel y -> z
    return body.transform([[0, 0, 1, TOOL_HI], [1, 0, 0, dy], [0, 1, 0, dz]])


def tool_frame() -> Place:
    """Bilek eğim ekseni, bütün eklemler sıfırdayken"""
    return move(BASE[0] + UPPER + FORE, BASE[1], DECK + SH)


def fore(d: Dims) -> list[Piece]:
    e = move(BASE[0] + UPPER, BASE[1], DECK + SH)
    w = tool_frame()
    f1 = move(0, -(R_CHEEK[0] - 0.75), 0) @ spin("x", 90)
    f2 = move(0, wrist_floor(d) - 5, 0) @ spin("x", 90)
    # Burcun flanşı dışta kalır
    turn = move(0, 0, 11.05) @ spin("x", 180)
    half = keeper(d)
    return [
        Piece("catal", "Dirsek çatalı", fork(d), (0, 90, 0), (e,), "Boru ucu tablada basılır.", "on_kol"),
        Piece("burc", "Mafsal burcu", bush(d), (0, 0, 0), (e @ f1 @ turn, w @ f2 @ turn), "%100 doluluk. Dirseğin ve bileğin sağ yanında birer tane.", "burc"),
        Piece("bilek", "Bilek gövdesi", wrist(d), (90, 0, 0), (e,), "Bilek servosu soldan girer.", "on_kol"),
        Piece("u_braket", "Bilek braketi", u_bracket(d), (0, 90, 0), (w,), "Ön yüzü tablada basılır.", "bilek"),
        Piece("halka", "Takım plakası halkası, yarım", half, (0, -90, 0), (w, w @ spin("x", 180)), "İki yarım aynıdır.", "bilek"),
        Piece("takim", "Takım plakası", tool_plate(d), (0, 90, 0), (w,), "Ön yüzü tablada basılır.", "takim"),
        Piece("kamera", "Kol kamerası kutusu", arm_camera(d), (0, 90, 0), (w,), "Kamera kartının ölçülerine göre üretilir.", "takim", having("kamera_kol")),
        Piece("matkap", "Matkap motoru yuvası", drill_seat(d), (0, -90, 0), (w,), link="takim", when=having("matkap_motoru")),
    ]

