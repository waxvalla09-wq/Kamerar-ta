"""Güverte donanımı: direk flanşı, iki eksenli kamera başlığı, ön kamera, LiDAR ayağı ve GNSS kaidesi."""

from __future__ import annotations

import math

from manifold3d import CrossSection, Manifold

from .measure import Dims
from .mech import WALL, camera_box, camera_screws, camera_size, clamp, gear, horn_slots, micro_center, micro_window
from .piece import Piece, having, move, spin
from .rover import DECK, PLATE, G, mm
from .shape import EPS, HEAD, HOLE, NUT, P2, bore, box, circle, cut, cyl, flat_union, head, hexagon, join, nut, poly, prism, rect, ring, slot, spots, text, turned

MAST = (mm(G["mast"]["x"]), mm(G["mast"]["y"]))
PAN, TILT = mm(G["mast"]["pan_z"]), mm(G["mast"]["head_z"])

# ------------------------------------------------------------------ direk

#: Borunun alt ucu güverteden bu kadar yukarıda durur, kablo altından çıkar
FOOT = 14.0
SOCKET = 34.0
#: Flanşın altı M4 cıvatası
FLANGE_R, FLANGE_TURN = 30.5, 30.0


def flange(d: Dims) -> Manifold:
    ri = d.boru_dis / 2 + d.bosluk_boru
    ro, top = ri + 6, FOOT + SOCKET
    ears, slit = clamp(ro, 23, top, (33.5, 42.5))
    rib = poly([(ro - 2, 5), (34.5, 5), (34.5, 8), (ro + 0.5, 40), (ro - 2, 40)])
    ribs = [turned(prism(rib, -1.8, 1.8, "y"), "z", a) for a in (0, 60, -60, 120, -120)]
    body = join(cyl(37, 0, 6), cyl(ro, 0, top), ears, ribs)
    return cut(
        body,
        cyl(ri - 1.8, -1, top + 1),
        cyl(ri, FOOT, top + 1),
        cyl(ri + 0.8, top - 0.8, top + 0.01, r2=ri),
        # Kablo tüneli güvertenin üstünden arkaya çıkar, USB-A fişi geçer
        prism(poly([(-8.8, -1), (8.8, -1), (8.8, 8.5), (4.5, 12.8), (-4.5, 12.8), (-8.8, 8.5)]), -50, 0, "x"),
        slit,
        [bore(4, 0, 6, p) for p in spots(FLANGE_R, 6, FLANGE_TURN)],
    )


# ------------------------------------------------------------------ dönüş ekseni

PLATE_LO, PLATE_HI = PAN - 18, PAN - 14
#: Boru üst ucunun yeri ve bilezik
TUBE_TOP = PLATE_LO - 33
COLLAR = 24.0
PINION, WHEEL, MODULE = 24, 48, 1.0
#: Servo mili ile dönüş ekseni arası, baskı payıyla
CENTER = (PINION + WHEEL) * MODULE / 2 + 0.15
POST_R = 8.0
THRUST = PLATE_HI + 4.2
HUB_SEAT = PAN + 2.4
#: Çatalın tabanı ve göbek flanşının altı. Servo dişlisi flanşın altında döner
YOKE_LO, YOKE_HI = PAN + 11, PAN + 18
RIM_LO = YOKE_LO - 5.8


def pan_base(d: Dims) -> Manifold:
    """Borunun tepesindeki gövde: bilezik, kablo penceresi ve servoyu taşıyan tabla. Ters basılır."""
    ri = d.boru_dis / 2 + d.bosluk_boru
    ro = ri + 5.4
    low = TUBE_TOP - COLLAR
    ears, slit = clamp(ro, low, TUBE_TOP + 1, (low + 5.5, low + 14.5), 180, "hi", (low - 1, TUBE_TOP + 6))
    c = micro_center(d)
    pad = rect(d.mikro_boy + 18, d.mikro_en + 9, -c, -CENTER, 4)
    deck = CrossSection.batch_hull([circle(ro + 3), pad.offset(-0.1)]) + pad
    body = join(prism(deck, PLATE_LO, PLATE_HI), cyl(ro, low, PLATE_HI), ears)
    k = PLATE_LO - 1.5
    window = poly([(-11, k), (11, k), (11, k - 19), (0, k - 30), (-11, k - 19)])
    return cut(
        body,
        cyl(ri - 1.8, low - 1, PLATE_LO),
        cyl(ri, low - 1, TUBE_TOP),
        cyl(ri, low - 0.01, low + 0.8, r2=ri),
        # Kablo buradan boruya girer
        prism(window, -40, 0, "x"),
        slit,
        bore(4, PLATE_LO, PLATE_HI, (0, 0)),
        [bore(3, PLATE_LO, PLATE_HI, p) for p in spots(12.5, 3, 90)],
        [m.translate((0, -CENTER, 0)) for m in micro_window(d, PLATE_LO, PLATE_HI)],
    )


def pan_post(d: Dims) -> Manifold:
    """Sabit mil. Üç M3 tablaya, ortadaki M4 x 30 tutma puluna bağlar."""
    body = join(cyl(17, PLATE_HI, THRUST), cyl(POST_R, PLATE_HI, HUB_SEAT + 0.3))
    pts = spots(12.5, 3, 90)
    return cut(body, bore(4, PLATE_HI, HUB_SEAT + 1, (0, 0)), [bore(3, PLATE_HI, THRUST, p) for p in pts], [nut(3, THRUST - 2.6, THRUST + 1, p) for p in pts])


def pan_hub(d: Dims) -> Manifold:
    """Çatalın altındaki dişli göbek. Sabit milin çevresinde döner."""
    lo, hi = THRUST + 0.3, YOKE_LO
    pts = spots(17.4, 4, 45)
    r = POST_R + d.bosluk_mil
    return cut(
        join(prism(gear(PINION, MODULE), lo, hi - 1), cyl(22, RIM_LO, hi)),
        cyl(r, lo - 1, hi + 1),
        # Konik oturma yüzü: ters basılırken desteksizdir, göbeği de ortalar
        cyl(r, HUB_SEAT, HUB_SEAT + 3.6, r2=r + 3.6),
        cyl(r + 3.6, HUB_SEAT + 3.6 - EPS, hi + 1),
        [bore(3, RIM_LO, hi, p) for p in pts],
        [nut(3, RIM_LO + 2.6, RIM_LO - 1, p) for p in pts],
    )


def pan_washer(d: Dims) -> Manifold:
    lo, hi = HUB_SEAT + 0.3, HUB_SEAT + 3
    r = POST_R + d.bosluk_mil - 0.4
    return cut(cyl(r + 0.3, lo, hi, r2=r + 0.3 + hi - lo), bore(4, HUB_SEAT, YOKE_LO, (0, 0)))


def servo_gear(d: Dims) -> Manifold:
    """Servo koluna alttan geçen dişli. Altındaki cep servonun kendi plastik kolunu alır."""
    horn = PLATE_HI + d.mikro_kol  # servo kolunun dış yüzü
    hi = RIM_LO - 0.7
    lo = max(horn - 4, THRUST + 0.6)
    body = prism(gear(WHEEL, MODULE).rotate(180 / WHEEL), lo, hi)
    return cut(body, cyl(17.5, lo - 1, min(horn, hi - 3)), prism(horn_slots(6, 15), lo, hi + 1)).translate((0, -CENTER, 0))


#: Çatal kulağının iç ve dış yüzü
EAR_IN, EAR_OUT = 63.5, 69.5
HALF = 15.0


def yoke(d: Dims) -> Manifold:
    """U biçimli çatal. Yan yatırılıp basılır, katmanlar kulakları boydan boya geçer."""
    top = TILT + 15.5
    outer = rect(2 * EAR_OUT, top - YOKE_LO, 0, (top + YOKE_LO) / 2)
    inner = rect(2 * EAR_IN, top, 0, YOKE_HI + top / 2)
    web = flat_union([poly([(s * (EAR_IN + 1), YOKE_HI + 9), (s * (EAR_IN - 9), YOKE_HI - 1), (s * (EAR_IN + 1), YOKE_HI - 1)]) for s in (-1, 1)])
    body = prism((outer - inner) + web, -HALF, HALF, "x")
    # Kulağın ucu: tablaya gelen yan düzdür, üst köşe pahlı
    keep = poly([(-HALF, YOKE_LO - 1), (HALF, YOKE_LO - 1), (HALF, TILT + 6), (HALF - 9.5, top), (-HALF + 4, top), (-HALF, top - 4)])
    body = body ^ prism(keep, -90, 90, "y")
    # Servo önden kayarak girer, mili içe bakar ve gövdesi aşağı uzar
    c = micro_center(d)
    h, w = d.mikro_boy + 0.6, d.mikro_en + 0.6
    z0, z1 = TILT - c - h / 2, TILT - c + h / 2
    window = poly([(-w / 2, z0), (HALF + 1, z0), (HALF + 1, z1), (-w / 2, z1)])
    pts = spots(17.4, 4, 45)
    return cut(
        body,
        prism(window, EAR_IN - 1, EAR_OUT + 1, "y"),
        [prism(slot(HOLE[2], (0, TILT - c + s * (d.mikro_delik / 2 - 0.8)), (0, TILT - c + s * (d.mikro_delik / 2 + 0.8))), EAR_IN - 1, EAR_OUT + 1, "y") for s in (-1, 1)],
        cyl(HOLE[4] / 2, -EAR_OUT - 1, -EAR_IN + 1, (0, TILT), "y"),
        cyl(5.5, YOKE_LO - 1, YOKE_HI + 1),
        [bore(3, YOKE_LO, YOKE_HI, p) for p in pts],
        # M3 x 10 cıvatanın ucu göbeğin altından taşmaz
        [head(3, YOKE_HI - 2.4, YOKE_HI + 1, p) for p in pts],
    )


# ------------------------------------------------------------------ kamera başlığı

BOX = (-27.0, 19.0, 56.0, 25.0)
FACE_T = 3.0


def tilt_gap(d: Dims) -> float:
    """Kutunun sol yüzü ile servo kolunun dış yüzü arasında kalan boşluk. Servonun kulakları çatalın dış yüzündedir."""
    return max(EAR_OUT + d.mikro_kulak - d.mikro_kol - BOX[2], 0)


def head_box(d: Dims) -> Manifold:
    """Kamera kutusu, önü açıktır. Arka yüzü tablada basılır."""
    x0, x1, y, z = BOX
    body = prism(rect(2 * y, 2 * z, 0, 0, 6), x0, x1, "x")
    room = prism(rect(2 * y - 2 * WALL, 2 * z - 2 * WALL, 0, 0, 3.6), x0 + WALL, x1 + 1, "x")
    posts = [prism(rect(9, 9, a * (y - 5.4), b * (z - 5.4), 2), x0 + 1, x1, "x") for a in (-1, 1) for b in (-1, 1)]
    # Servo kolunun bağlandığı sol yüz ve M4 somununun durduğu sağ yüz kalındır
    pads = [prism(rect(16 - x0 - 1, 32, (16 + x0 + 1) / 2, 0), *sorted((s * (y - 1), s * (y - 5))), "y") for s in (-1, 1)]
    # Boşluğu dolduran çıkıntı 45 derece eğimlidir, desteksiz basılır
    gap = tilt_gap(d)
    if gap > 0.2:
        pads.append(cyl(17 + gap, y - 0.5, y + gap, (0, 0), "y", r2=17) ^ box(x0, x1, 0, 100, -z, z))
    body = join(cut(body, room), posts, pads)
    return cut(
        body,
        [cyl(1.4, x1 - 14, x1 + 1, (a * (y - 5), b * (z - 5)), "x") for a in (-1, 1) for b in (-1, 1)],
        prism(horn_slots(6, 13.5, turn=45), y - 6, y + 10, "y"),
        cyl(HOLE[4] / 2, -y - 1, -y + 8, (0, 0), "y"),
        prism(hexagon(NUT[4][0], 0, 0, 90), -y + 2.2, -y + 8, "y"),
        # Kablo ağzı ve hava yarıkları
        prism(rect(18, 10, -34, -z + 11, 3), x0 - 1, x0 + WALL + 1, "x"),
        [prism(slot(2.6, (k * 9, -7), (k * 9, 11)), x0 - 1, x0 + WALL + 1, "x") for k in range(-1, 5)],
    ).translate((0, 0, TILT))


def lens_holes(d: Dims) -> CrossSection:
    """Mercek ağızları: stereo kartta iki, tek mercekli kartta bir"""
    r, k, at = d.direk_mercek_cap / 2 + 0.4, d.direk_mercek_aralik / 2, (d.direk_kayik_en, d.direk_kayik_boy)
    return (circle(r) if k < 0.5 else circle(r, -k, 0) + circle(r, k, 0)).translate(at)


def face(d: Dims) -> Manifold:
    """Ön yüz: arkasında kartın girdiği çerçeve ve bastırma çubuklarının vidaları"""
    _, x1, y, z = BOX
    x2 = x1 + FACE_T
    w, h = d.direk_kart_en + 0.6, d.direk_kart_boy + 0.6
    plate = prism(rect(2 * y, 2 * z, 0, 0, 6), x1, x2, "x")
    frame = prism(rect(w + 4, h + 4, 0, 0, 1.6) - rect(w, h, 0, 0, 0.6), x1 - 5, x1 + 0.1, "x")
    frame = frame ^ box(-50, 50, -y + WALL + 0.4, y - WALL - 0.4, -z + WALL + 0.4, z - WALL - 0.4)
    pins = _pins(d)
    post = [prism(circle(4, *p), x1 - 5, x1 + 0.1, "x") for p in pins]
    return cut(
        join(plate, frame, post),
        prism(lens_holes(d), x1 - 1, x2 + 1, "x"),
        [cyl(1.4, x1 - 6, x2 - 1.2, p, "x") for p in pins],
        [bore(3, x1, x2, (a * (y - 5), b * (z - 5)), "x") for a in (-1, 1) for b in (-1, 1)],
    ).translate((0, 0, TILT))


def visor(d: Dims) -> Manifold:
    """Güneşlik, ön yüzün üst iki vidasıyla bağlanır"""
    _, x1, y, z = BOX
    x2 = x1 + FACE_T
    strip = prism(rect(2 * y, 2 * z, 0, 0, 6) ^ rect(200, 12, 0, z - 6), x2, x2 + 2.4, "x")
    cheek = poly([(x2, z - 1), (x2 + 20, z - 1), (x2 + 20, z - 4), (x2 + 11, z - 12), (x2, z - 12)])
    body = join(strip, box(x2, x2 + 20, -y + 10, y - 10, z - 2, z), [prism(cheek, *sorted((s * (y - 10), s * (y - 12))), "y") for s in (-1, 1)])
    return cut(body, [bore(3, x2, x2 + 3, (s * (y - 5), z - 5), "x") for s in (-1, 1)]).translate((0, 0, TILT))


def _upright(d: Dims) -> bool:
    """Alçak kartta çubuklar dik durur. Yüksek kartın üstünde vidaya yer kalmaz, çubuklar yatay konur."""
    return d.direk_kart_boy <= 27


def _bar(d: Dims) -> tuple[float, float]:
    """(iki çubuğun ortadan uzaklığı, çubuğun iki vidasının ortadan uzaklığı)"""
    if _upright(d):
        return max(min(d.direk_kart_en / 2 - 6, 34), 8), d.direk_kart_boy / 2 + 4.6
    return max(d.direk_kart_boy / 2 - 6, 5), min(d.direk_kart_en / 2 + 4.6, BOX[2] - WALL - 5)


def _pins(d: Dims) -> list[P2]:
    a, b = _bar(d)
    return [(s * a, t * b) if _upright(d) else (t * b, s * a) for s in (-1, 1) for t in (-1, 1)]


def bar(d: Dims) -> Manifold:
    """Kartı arkadan bastıran çubuk, altına ince sünger konur"""
    k = _bar(d)[1]
    body = prism(slot(8, (0, -k), (0, k)), 0, 3)
    return cut(body, [bore(3, 0, 3, (0, s * k)) for s in (-1, 1)])


def d435(d: Dims) -> Manifold:
    """Derinlik kamerası kendi gövdesiyle takılır: kutunun yerine geçen U taşıyıcı"""
    y, h, t = 56.0, 24.0, 4.0
    x = 17.0
    shape = rect(x + 14, 2 * y, (x - 14) / 2, 0, 0) - rect(x + 20, 2 * y - 2 * t, x - t - (x + 20) / 2, 0, 3)
    shape = shape + flat_union([poly([(x - t + 0.5, s * (y - t - 6)), (x - t - 6, s * (y - t + 0.5)), (x - t + 0.5, s * (y - t + 0.5))]) for s in (-1, 1)])
    gap = tilt_gap(d)
    if gap > 0.2:
        shape = shape + poly([(-14, y - 0.5), (13, y - 0.5), (13, y + gap), (-14, y + gap)])
    body = prism(shape, -h / 2, h / 2)
    k = d.derinlik_delik / 2
    return cut(
        body,
        [prism(slot(HOLE[3], (s * (k - 1.5), 0), (s * (k + 1.5), 0)), x - t - 1, x + 1, "x") for s in (-1, 1)],
        prism(horn_slots(6, 10.5, turn=45), y - t - 1, y + 10, "y"),
        cyl(HOLE[4] / 2, -y - 1, -y + t + 1, (0, 0), "y"),
    ).translate((0, 0, TILT))


#: Kendi gövdesi olan derinlik kameraları
DEPTH = ("d435if", "oak-d-lite", "oak-d")


def pan_tilt(d: Dims) -> list[Piece]:
    at = move(*MAST)
    x1 = BOX[1]
    a, _ = _bar(d)
    # Çubuğun ekseni yerelde y'dir: dik duruşta z'ye, yatay duruşta y'ye gelir
    bars = [at @ (move(x1 - 7, s * a, TILT) @ spin("x", 90) if _upright(d) else move(x1 - 7, 0, TILT + s * a)) @ spin("y", -90) for s in (-1, 1)]
    sp = ring(6.5, 2.3, 0, EAR_IN - BOX[2] - 0.6)
    # Derinlik kameraları kendi gövdesiyle gelir, kart kameraları kutuya girer
    closed, bare = ("kamera_stereo", "-", DEPTH), ("kamera_stereo", "+", DEPTH)
    return [
        Piece("govde", "Direk başı gövdesi", pan_base(d), (180, 0, 0), (at,), "Boruya geçer, iki M3 ile sıkılır. Kablo arkadaki pencereden boruya girer."),
        Piece("mil", "Dönüş mili", pan_post(d), (0, 0, 0), (at,), "%100 doluluk."),
        Piece("gobek", "Çatal göbeği", pan_hub(d), (180, 0, 0), (at,), "Miline sürtmeden dönmeli. Gres sürün.", "direk"),
        Piece("pul", "Tutma pulu", pan_washer(d), (180, 0, 0), (at,), "Konik yüzü göbeğe bakar."),
        Piece("servo_disli", "Dönüş servosu dişlisi", servo_gear(d), (180, 0, 0), (at,), "Servonun kendi plastik kolu alttaki cebe vidalanır.", "direk_disli"),
        Piece("catal", "Kamera çatalı", yoke(d), (0, -90, 0), (at,), link="direk"),
        Piece("kutu", "Kamera kutusu", head_box(d), (0, -90, 0), (at,), "Stereo ve tek mercekli kart kameralar içindir.", "bas", closed),
        Piece("on_yuz", "Kamera ön yüzü", face(d), (0, 90, 0), (at,), "Kamera kartının ölçülerine göre üretilir.", "bas", closed),
        Piece("guneslik", "Güneşlik", visor(d), (0, -90, 0), (at,), "", "bas", closed),
        Piece("kart_cubugu", "Kart bastırma çubuğu", bar(d), (0, 0, 0), bars, "", "bas", closed),
        Piece("ara_burc", "Eğim ekseni ara burcu", sp, (0, 0, 0), (at @ move(0, -BOX[2] - 0.3, TILT) @ spin("x", 90),), link="bas"),
        Piece("derinlik", "Derinlik kamerası taşıyıcısı", d435(d), (0, 0, 0), (at,), "Kutunun yerine geçer.", "bas", bare),
    ]


# ------------------------------------------------------------------ ön kamera

FRONT_X = 279.5
#: Kamera ayağının panele giren iki M3 vidası
FOOT_Y, FOOT_Z = 19.0, 377.0
SEAT = (FRONT_X + 5, 384.5)


def front_camera(d: Dims) -> list[Piece]:
    tilt = -float(G["front_camera"]["tilt_deg"])
    en, boy, derin = d.on_kart_en, d.on_kart_boy, d.on_derin
    w, h, dep = camera_size(en, boy, derin)
    t = math.tan(math.radians(tilt))
    y = camera_screws(en)
    put = lambda b: turned(b.translate((dep, 0, h / 2)), "y", tilt).translate((SEAT[0], 0, SEAT[1]))  # noqa: E731
    shell = put(camera_box(en, boy, derin, d.on_mercek_cap, (d.on_kayik_en, d.on_kayik_boy)))
    # Ayak: arkası panele, öne eğik yüzü kutuya oturur
    top = SEAT[1] + h * math.cos(math.radians(tilt))
    wedge = prism(poly([(FRONT_X, 367), (SEAT[0], 367), SEAT, (SEAT[0] + (top - SEAT[1]) * t, top), (FRONT_X, top)]), -w / 2 - 8.5, w / 2 + 8.5, "y")
    wide = prism(rect(2 * FOOT_Y + 16, SEAT[1] + 4 - 367, 0, (SEAT[1] + 4 + 367) / 2, 4) + rect(w + 17, top - SEAT[1], 0, (top + SEAT[1]) / 2, 3), FRONT_X - 1, FRONT_X + 40, "x")
    foot = cut(
        wedge ^ wide,
        box(FRONT_X - 1, FRONT_X + 20, -7.5, 7.5, 360, SEAT[1] + 0.5),
        [bore(3, FRONT_X, FRONT_X + 12, (s * FOOT_Y, FOOT_Z), "x") for s in (-1, 1)],
        [put(bore(3, -dep - 20, 0, (s * y, 0), "x")) for s in (-1, 1)],
        [put(prism(hexagon(NUT[3][0], s * y, 0, 90), -dep - 25, -dep - 3.2, "x")) for s in (-1, 1)],
    )
    return [
        Piece("kutu", "Ön kamera kutusu", shell, (0, 90 - tilt, 0), note="Kamera kartının ölçülerine göre üretilir.", when=having("kamera_on")),
        Piece("ayak", "Ön kamera ayağı", foot, (0, -90, 0), note="Kamera 8 derece aşağı bakar.", when=having("kamera_on")),
    ]


# ------------------------------------------------------------------ LiDAR ayağı

LIDAR = (mm(G["lidar"]["x"]), mm(G["lidar"]["y"]), mm(G["lidar"]["z"]))
#: Ayağın güverteye giren dört M4 cıvatası
LIDAR_BOLTS = (22.0, 38.0)


def lidar_tower(d: Dims) -> Manifold:
    """Kare kule: üst yüzü tablada, ters basılır. Üst yüzün yüksekliğini LiDAR'ın tarama düzlemi belirler."""
    top = LIDAR[2] - d.lidar_tarama
    side, t = 60.0, 3.2
    lo, hi = DECK, top - 4
    body = join(prism(rect(74, 74, 0, 0, 10), hi, top), prism(rect(side, side, 0, 0, 5) - rect(side - 2 * t, side - 2 * t, 0, 0, 3), lo, hi + 0.1))
    tab = poly([(side / 2 - 1, lo), (side / 2 + 14, lo), (side / 2 + 14, lo + 5), (side / 2 - 1, lo + 20)])
    body = join(body, [prism(tab.mirror((1, 0)) if s < 0 else tab, -30, 30, "x") for s in (-1, 1)])
    # Pencereler: ters basılırken üstü 45 derece sivri
    tall = hi - lo
    n = (tall - 6 - 20) / 2
    arch = lambda a, b, w: poly([(-w, a), (w, a), (w, b + w), (0, b), (-w, b + w)])  # noqa: E731
    top1, top2 = hi - 6, hi - 6 - n
    wins = [arch(top1, top1 - n + 7, 19), arch(top2, top2 - n + 7, 19)]
    tools = [prism(w, -40, 40, axis) for w in wins for axis in ("x", "y")]
    kx, ky = d.lidar_delik / 2, d.lidar_delik_en / 2
    # Her delik köşegen yönünde kısa bir yarıktır: delik aralığındaki küçük fark sorun olmaz
    ends = [((a * (kx - 1.2), b * (ky - 1.2)), (a * (kx + 1.2), b * (ky + 1.2))) for a in (-1, 1) for b in (-1, 1)]
    bx, by = LIDAR_BOLTS
    return cut(
        body,
        tools,
        [prism(slot(HOLE[2.5], *e), hi - 1, top + 1) for e in ends],
        # Vida başı gömülür, LiDAR'a en çok 4 mm girebilir
        [prism(slot(5.8, *e), hi - 1, top - 2.4) for e in ends],
        cyl(8, hi - 1, top + 1),
        prism(rect(16, 14, -36, 0, 3), hi - 1, top + 1),
        [bore(4, lo, lo + 30, (a * bx, b * by)) for a in (-1, 1) for b in (-1, 1)],
        [cyl(4.3, lo + 5, lo + 30, (a * bx, b * by)) for a in (-1, 1) for b in (-1, 1)],
    )


def lidar(d: Dims) -> list[Piece]:
    return [Piece("ayak", "LiDAR kulesi", lidar_tower(d), (180, 0, 0), (move(LIDAR[0], LIDAR[1]),), "Üst yüzü tablada, ters basılır. Üst yüz su terazisinde olmalı.", when=having("lidar"))]


# ------------------------------------------------------------------ GNSS kaidesi

GNSS = (mm(G["gnss"]["x"]), mm(G["gnss"]["y"]))
#: Metal disk antenin toprak düzlemidir, güverteyle aynı 3 mm levhadan kesilir
DISC_LO, DISC_T, DISC_R = 13.0, PLATE, 36.0
#: Kapağın dört vidası. Diskin delikleri de buradan okunur
GNSS_CAP = spots(31, 4, 45)
#: Kaideyi güverteye bağlayan dört M3. Somunları altta profillere değmez
GNSS_FEET = spots(22, 4)


def gnss(d: Dims) -> list[Piece]:
    """Altta alıcı kartı, ortada metal disk, üstte seramik anten. Kapak konik basılır, desteksizdir."""
    pts, feet = GNSS_CAP, GNSS_FEET
    cup = join(cyl(37, 0, 3), ring(37, 34.6, 0, DISC_LO), [cyl(4.6, 0, DISC_LO, p) for p in pts])
    cup = cut(cup, [cyl(1.4, 2, DISC_LO + 1, p) for p in pts], [bore(3, 0, 3, p) for p in feet], box(20, 40, -5, 5, 3, 9.5))
    lo, hi = DISC_LO + DISC_T, DISC_LO + DISC_T + 17
    outer = cyl(37, lo, lo + 2.4)
    cone = cyl(36.9, lo + 2.3, hi, r2=36.9 - (hi - lo - 2.3))
    room = join(cyl(24.5, lo - 1, lo + 4), cyl(24.5, lo + 3.9, hi - 2, r2=24.5 - (hi - 2 - lo - 3.9)))
    a = d.gnss_anten / 2 + 0.4
    nest = prism(rect(2 * a + 3.2, 2 * a + 3.2, 0, 0, 1) - rect(2 * a, 2 * a) - rect(60, 14) - rect(14, 60), lo + 4, hi - 1)
    cap = join(cut(join(outer, cone), room), nest ^ cyl(40, lo, hi, r2=40 - (hi - lo)))
    cap = cut(cap, [bore(3, lo, hi, p) for p in pts], [cyl(HEAD[3][0] / 2 + 0.2, lo + 2.4, hi + 5, p) for p in pts], box(18, 40, -2.5, 2.5, lo - 1, lo + 2.2), prism(text("GNSS", 6, 0, 0, 1.4), hi - 0.2, hi + 1))
    at = move(GNSS[0], GNSS[1], DECK)
    return [
        Piece("kaide", "GNSS kaidesi", cup, (0, 0, 0), (at,), "Alıcı kartı kaidenin içine, 72 mm metal disk üstüne gelir. Diskin çizimi plaka dosyalarındadır.", when=having("gnss")),
        Piece("kapak", "GNSS kapağı", cap, (180, 0, 0), (at,), "Seramik anten metal diskin ortasına, bu kapağın altına oturur.", when=having("gnss")),
    ]


def mast_flange(d: Dims) -> list[Piece]:
    return [Piece("flans", "Direk flanşı", flange(d), (0, 0, 0), (move(MAST[0], MAST[1], DECK),), "Boru 14 mm yukarıda durur, kablo altındaki tünelden arkaya çıkar.")]
