"""Gövde panelleri. Yan panel üç parça, ön ve arka panel ikişer yarımdır. Hepsi dış yüzü ya da ucu tablada basılır."""

from __future__ import annotations

import math

from manifold3d import CrossSection, Manifold

from .measure import Dims
from .piece import STAY, Piece, flip, having, move, spin
from .rover import CY, DECK, HIGH, LOW, PIVOT, PLATE, PROFILE
from .shape import EPS, HEAD, SKIN, bore, box, circle, cut, cyl, flat_union, join, limb, mirror_y, nut, poly, prism, rect, round_in, round_out, slot, teardrop
from .suspension import engrave

P2 = tuple[float, float]
#: Yan panelin dış yüzü ve kabuk kalınlığı
OUT, T = 180.0, 2.0
IN = OUT - T
FACE = CY + PROFILE / 2
#: Panelin üst kenarı güvertenin hemen altında biter
TOP = DECK - PLATE - 0.3
SIDE: list[P2] = [(-262, 271), (262, 271), (279.5, 292), (279.5, 392), (253.5, 421), (253.5, TOP), (-253.5, TOP), (-253.5, 421), (-279.5, 404), (-279.5, 292)]
#: Üç parçanın birleştiği yerler. Tabla 220 mm
JOINTS = (-93.0, 70.0)
HATCH = (-141.0, 338.0, 176.0, 84.0)
VENT = (142.0, 338.0, 112.0, 70.0)
#: M5 x 8 cıvatalar: iki alt, iki üst boy profiline
BOLTS: list[P2] = [(-232, LOW), (-112, HIGH), (112, HIGH), (220, LOW)]
#: Uç panel kulaklarına giren M3 vidalar (ön için, arkada x işaret değiştirir ve pah farklıdır)
FRONT_TABS: list[P2] = [(270, 300), (270, 382), (246, 429)]
REAR_TABS: list[P2] = [(-270, 300), (-270, 392), (-246, 429)]
#: Rocker kablolarının geçişi, pivotun ön üstünde
CABLE = ((28.0, 388.0), (44.0, 388.0))
#: Arka parçaya oyulan yazı: harf boyu, çizgi kalınlığı ve ortası
NAME, NAME_SIZE, NAME_STROKE, NAME_AT = "İĞDIR-EXPLORER X", 10.0, 1.5, (-178.0, 411.0)
#: Uç panel yan panellerin arasında durur
END_Y = IN - 0.4
TAB = 4.0


def _hatch(grow: float = 0) -> CrossSection:
    x, z, w, h = HATCH
    return rect(w + 2 * grow, h + 2 * grow, x, z, 10 + grow)


def _hatch_screws() -> list[P2]:
    x, z, w, h = HATCH
    return [(x + a * (w / 2 - 22), z + b * (h / 2 - 6.5)) for a in (-1, 1) for b in (-1, 1)]


def _frame_screws() -> list[P2]:
    """Kapak çerçevesini kabuğa bağlayan vidalar. Çerçeve -93'teki ek yerini de köprüler."""
    x, z, w, h = HATCH
    up, side = z + h / 2 + 7, w / 2 + 7
    return [(-215, up), (-150, up), (-105, up), (-81, up), (x - side, 338), (x + side, 338)]


def _strip(z0: float, z1: float, n: int) -> list[P2]:
    x = JOINTS[1]
    return [(x + s * 7.5, z0 + (z1 - z0) * i / (n - 1)) for i in range(n) for s in (-1, 1)]


STRIP_Z = (283.0, 425.0)
#: Servis kapağının üstündeki ve altındaki kısa ekler
TOP_STRIP: list[P2] = [(JOINTS[0] + s * 7.5, 412) for s in (-1, 1)]
LOW_STRIP: list[P2] = [(JOINTS[0] + s * 7.5, 284) for s in (-1, 1)]


def side_skin(d: Dims) -> Manifold:
    """Sol yan panelin bütünü: kabuk, alt ve üst kenar duvarı, profil ayakları, panjur"""
    skin = round_out(poly(SIDE), 1.5)
    x, z, w, h = VENT
    body = [prism(skin, IN, OUT, "y")]
    # Alt duvar taban plakasının, üst duvar güvertenin kenarına kadar gelir ve aralığı kapatır
    body += [box(-236, 236, FACE + 0.3, IN + 0.1, 271, 273.2), box(-236, 236, FACE + 0.3, IN + 0.1, TOP - 2.2, TOP)]
    body += [cyl(7.2, FACE + 0.05, IN + 0.1, p, "y") for p in BOLTS]
    body += [cyl(5, FACE + 0.05, IN + 0.1, p, "y") for p in ((-20, HIGH), (32, LOW), (-60, LOW))]
    # Panjur: 45 derece eğik kanatlar yağmuru ve taşı keser, desteksiz basılır
    body.append(prism(rect(w + 6, h + 6, x, z, 8), IN - 4, IN + 0.1, "y"))
    out = join(body)
    pitch, gap = 10.0, 5.2
    blades = []
    for i in range(7):
        zc = z - 3 * pitch + i * pitch
        k = (OUT + 1 - (IN - 5)) / 2  # 45 derece: dışa doğru iner
        shape = poly([(OUT + 1, zc - k - gap / 2), (OUT + 1, zc - k + gap / 2), (IN - 5, zc + k + gap / 2), (IN - 5, zc + k - gap / 2)])
        for a, b in ((x - w / 2, x - 3.5), (x + 3.5, x + w / 2)):
            blades.append(prism(shape, a, b, "x"))
    window = prism(rect(w, h, x, z, 6), IN - 6, OUT + 2, "y")
    out = cut(out, [b ^ window for b in blades])
    cx, cz, cw, ch = HATCH
    tools = [
        # Kapak ağzı dışa doğru 45 derece genişler, kapak içeri düşmez
        Manifold.batch_hull([prism(_hatch(), IN - 1, IN + EPS, "y"), prism(_hatch(T), OUT - EPS, OUT + EPS, "y")]),
        prism(_hatch(), IN - 2, IN + 0.1, "y"),
        cyl(13.5, IN - 1, OUT + 1, PIVOT, "y"),
        prism(slot(14, *CABLE), IN - 1, OUT + 1, "y"),
        [bore(5, FACE, OUT, p, "y") for p in BOLTS],
        # Baş 9 mm gömülür: rocker rulmanı panelin 2 mm önünden geçer
        [cyl(HEAD[5][0] / 2 + 0.4, FACE + 3.05, OUT + 1, p, "y") for p in BOLTS],
        [bore(3, IN, OUT, p, "y") for p in [*FRONT_TABS, *REAR_TABS, *_frame_screws(), *TOP_STRIP, *LOW_STRIP, *_strip(*STRIP_Z, 4)]],
    ]
    out = cut(out, tools)
    # Gömme başın tavanındaki zar
    return join(out, [cyl(3.6, FACE + 3.05 - SKIN, FACE + 3.05, p, "y") for p in BOLTS])


def _spans() -> list[tuple[str, str, float, float]]:
    a, b = JOINTS
    return [("arka", "arka parça", -400, a), ("orta", "orta parça", a, b), ("on", "ön parça", b, 400)]


def hatch_cover(d: Dims) -> Manifold:
    """Servis kapağı: kenarı 45 derece, dış yüzü panelle aynı düzlemde"""
    c = 0.35
    x, z, w, h = HATCH
    body = Manifold.batch_hull([prism(_hatch(-c), IN, IN + EPS, "y"), prism(_hatch(T - c), OUT - EPS, OUT, "y")])
    ribs = [box(x - 62, x + 62, IN - 4, IN + 0.1, z + k - 1, z + k + 1) for k in (-22, 0, 22)]
    return cut(join(body, ribs), [bore(3, IN, OUT, p, "y") for p in _hatch_screws()])


def hatch_frame(d: Dims) -> Manifold:
    """Kapağın arkasındaki çerçeve: dört kulağında kapağın somunları vardır, arka ve orta parçayı birbirine bağlar"""
    x, z, w, h = HATCH
    lo, hi = IN - 4.4, IN
    outer = rect(w + 28, h + 28, x, z, 8) ^ rect(400, 200, x, 292 + 100)
    # Kapak vidalarının kulakları 12 mm'yi geçmez: arada 60 mm kalır, batarya buradan çıkar
    lugs = [poly([(px - 15, z + b * (h / 2 + 2)), (px + 15, z + b * (h / 2 + 2)), (px + 6, z + b * (h / 2 - 12)), (px - 6, z + b * (h / 2 - 12))]) for px in (x - w / 2 + 22, x + w / 2 - 22) for b in (-1, 1)]
    shape = (outer - _hatch(-0.5)) + flat_union(lugs)
    # Çerçeve sağ yanda 180 derece döner: delikleri ve boşlukları ortasına göre bakışımlıdır
    both = lambda pts: sorted({*pts, *((2 * x - a, b) for a, b in pts)})  # noqa: E731
    # M5 ayağının çevresi boş kalır
    shape = shape - flat_union([circle(8.4, *p) for p in both(BOLTS)])
    body = prism(shape, lo, hi, "y")
    screws = both([*_hatch_screws(), *_frame_screws()])
    return cut(body, [bore(3, lo, hi, p, "y") for p in screws], [nut(3, lo + 2.4, lo - 1, p, "y") for p in screws])


def _splice(points: list[P2], side: float = 5.2, pad: float = 6.5) -> Manifold:
    lo, hi = IN - 4.4, IN
    xs, zs = [p[0] for p in points], [p[1] for p in points]
    shape = rect(max(xs) - min(xs) + 2 * side, max(zs) - min(zs) + 2 * pad, (max(xs) + min(xs)) / 2, (max(zs) + min(zs)) / 2, 3)
    return cut(prism(shape, lo, hi, "y"), [bore(3, lo, hi, p, "y") for p in points], [nut(3, lo + 2.4, lo - 1, p, "y") for p in points])


def side_panel(d: Dims) -> list[Piece]:
    left = side_skin(d)
    both = (STAY, flip("y"))
    out: list[Piece] = []
    for s, tag, word in ((1, "sol", "Sol"), (-1, "sag", "Sağ")):
        whole = left if s > 0 else mirror_y(left)
        whole = cut(whole, engrave(NAME, NAME_SIZE, *NAME_AT, s * OUT, depth=0.2, out=s, stroke=NAME_STROKE))
        for key, name, a, b in _spans():
            part = whole ^ box(a, b, -300, 300, 200, 500)
            out.append(Piece(f"{tag}_{key}", f"{word} panel, {name}", part, (-90 * s, 0, 0)))
    strip = _splice(_strip(*STRIP_Z, 4))
    out += [
        Piece("kapak", "Servis kapağı", hatch_cover(d), (-90, 0, 0), both, "Sol ve sağda aynıdır."),
        Piece("cerceve", "Kapak çerçevesi", hatch_frame(d), (-90, 0, 0), both, "Somun yuvaları içe bakar. Arka ve orta parçayı birleştirir. İki yanda da kullanılsın diye fazladan delik vardır."),
        Piece("ek_uzun", "Uzun ek laması", strip, (-90, 0, 0), both, "Orta ve ön parçayı birleştirir."),
        Piece("ek_kisa", "Kısa ek laması", _splice(TOP_STRIP), (-90, 0, 0), [m @ move(0, 0, dz) for m in both for dz in (0, LOW_STRIP[0][1] - TOP_STRIP[0][1])], "Servis kapağının üstündeki ve altındaki eki birleştirir."),
    ]
    return out


# ------------------------------------------------------------------ ön ve arka panel

LAMP = (105.0, 374.0)
FRONT_SONAR = (80.0, 326.0)
REAR_SONAR = (28.0, 312.0)
REAR_VENT = (100.0, 350.0)
#: Kamera ayağının iki M3 deliği ve kablo geçişi
CAMERA_FOOT = (19.0, 377.0)
#: Ön kameranın USB fişi buradan geçer (genişlik, yükseklik)
CABLE_GAP = (12.0, 17.0)
SONAR_R = 13.0


def _band(front: bool) -> CrossSection:
    """Uç panelin (x, z) kesiti: üst dudak, eğik pah, düz yüz, alt pah ve profile dayanan alt dudak"""
    s = 1 if front else -1
    solid = poly(SIDE)
    band = (solid - solid.offset(-T, quality=16)) ^ rect(100, 400, s * 300, 350)
    lip = rect(3.4, TOP - 419, s * 251.8, (TOP + 419) / 2)
    foot = poly([(s * 250.4, 275.4), (s * 268, 275.4), (s * 268, 277.8), (s * 250.4, 277.8)])
    full = flat_union([band, lip, foot]) ^ solid
    # Kabuk üst kenarda profile taşmasın
    return round_in(full ^ rect(60, 400, s * (250.1 + 30), 350), 1)


def end_half(d: Dims, front: bool) -> Manifold:
    """Sol yarım (y > 0). Dış ucu yan panele, üst dudağı ara profile bağlanır."""
    s = 1 if front else -1
    band = _band(front)
    tabs = FRONT_TABS if front else REAR_TABS
    solid = poly(SIDE)
    # Yan panele bakan kulak: kesit çizgisini içten 14 mm izler
    ear = (solid.offset(-0.4, quality=16) - solid.offset(-14, quality=16)) ^ rect(60, 400, s * (241 + 30), 350)
    ear = ear ^ rect(200, TOP - 2.6 - 276, s * 260, (TOP - 2.6 + 276) / 2)
    body = join(prism(band, 0.15, END_Y, "y"), prism(ear, END_Y - TAB, END_Y, "y"))
    x_out = s * 279.5
    tools: list = [
        [bore(3, END_Y - TAB, END_Y, p, "y") for p in tabs],
        [nut(3, END_Y - TAB + 2.4, END_Y - TAB - 1, p, "y") for p in tabs],
        bore(5, *sorted((s * 249, s * 256)), (100, HIGH), "x"),
        [bore(3, *sorted((x_out, x_out - s * 6)), p, "x") for p in _end_strip_screws(front)],
    ]
    lo, hi = sorted((x_out + s, x_out - s * (T + 1)))
    if front:
        tools += [
            prism(teardrop(SONAR_R, *FRONT_SONAR, 180, 1.12), lo, hi, "x"),
            [prism(circle(1.7, FRONT_SONAR[0] + k * 17.5, FRONT_SONAR[1]), lo, hi, "x") for k in (-1, 1)],
            # Far: kablo deliği ve yerini gösteren çizgi. Vida delikleri modülden işaretlenir
            prism(circle(3.5, *LAMP), lo, hi, "x"),
            prism(rect(d.far_en + 1, d.far_boy + 1, *LAMP, 2) - rect(d.far_en, d.far_boy, *LAMP, 2), *sorted((x_out - s * 0.4, x_out + s)), "x"),
            prism(rect(CABLE_GAP[0], CABLE_GAP[1], 0, CAMERA_FOOT[1] - 14, 3), lo, hi, "x"),
        ]
    else:
        tools += [
            prism(teardrop(SONAR_R, *REAR_SONAR, 180, 1.12), lo, hi, "x"),
            [prism(circle(1.7, REAR_SONAR[0], REAR_SONAR[1] + k * 17.5), lo, hi, "x") for k in (-1, 1)],
        ]
        y0, z0 = REAR_VENT
        # Hava çıkışı: 60 mm fan deliklerine de uyar, yarıklar basarken dik durur
        slots = [slot(5, (y0 - _chord(26, k * 8.5), z0 + k * 8.5), (y0 + _chord(26, k * 8.5), z0 + k * 8.5)) for k in range(-3, 4)]
        tools.append(prism(flat_union(slots), lo, hi, "x"))
        tools.append([prism(circle(2.2, y0 + a * 25, z0 + b * 25), lo, hi, "x") for a in (-1, 1) for b in (-1, 1)])
    return cut(body, tools)


def _chord(r: float, z: float) -> float:
    return math.sqrt(max(r * r - z * z, 1))


def _end_strip_screws(front: bool) -> list[P2]:
    if front:
        return [(s * 9 if z < 350 else s * CAMERA_FOOT[0], z) for z in (300, 340, CAMERA_FOOT[1]) for s in (-1, 1)]
    return [(s * 8, z) for z in (300, 335, 365, 395) for s in (-1, 1)]


def end_splice(d: Dims, front: bool) -> Manifold:
    """İki yarımı içeriden birleştiren lama. Önde kamera ayağının somunlarını da taşır."""
    s = 1 if front else -1
    pts = _end_strip_screws(front)
    face = s * (279.5 - T)
    back = face - s * 4.4
    zs = [p[1] for p in pts]
    if front:
        shape = round_in(rect(30, 67, 0, 327.5, 3) + rect(52, 30, 0, CAMERA_FOOT[1] - 3, 3), 3)
        shape = shape - rect(CABLE_GAP[0] + 0.4, CABLE_GAP[1] + 0.4, 0, CAMERA_FOOT[1] - 14, 3)
    else:
        shape = rect(29, max(zs) - min(zs) + 13, 0, (max(zs) + min(zs)) / 2, 3)
    lo, hi = sorted((face, back))
    body = prism(shape, lo, hi, "x")
    return cut(body, [bore(3, lo, hi, p, "x") for p in pts], [nut(3, back + s * 2.4, back - s, p, "x") for p in pts])


def sonar_ring(d: Dims) -> Manifold:
    """Ultrasonik başın geçtiği halka. Baş ölçüsü tutmazsa yalnız bu küçük parça yeniden basılır."""
    y, z = FRONT_SONAR
    x = 279.5
    flange = round_in(circle(SONAR_R + 3, y, z) + limb([((y - 17.5, z), 4.4), ((y + 17.5, z), 4.4)]), 4)
    return cut(join(prism(flange, x, x + 2.4, "x"), prism(circle(SONAR_R - 0.25, y, z), x - T - 1.6, x + 0.1, "x")), prism(circle(d.sonar_cap / 2 + 0.2, y, z), x - 10, x + 10, "x"), [bore(3, x, x + 3, (y + k * 17.5, z), "x") for k in (-1, 1)])


def end_panels(d: Dims) -> list[Piece]:
    out: list[Piece] = []
    for front, tag, word in ((True, "on", "Ön"), (False, "arka", "Arka")):
        half = end_half(d, front)
        out.append(Piece(f"{tag}_sol", f"{word} panel, sol yarım", half, (-90, 0, 0), note="Kulağın olduğu uç tablaya gelir."))
        out.append(Piece(f"{tag}_sag", f"{word} panel, sağ yarım", mirror_y(half), (90, 0, 0), note="Kulağın olduğu uç tablaya gelir."))
        out.append(Piece(f"{tag}_lama", f"{word} panel orta laması", end_splice(d, front), (0, 90 if front else -90, 0), note="Somun yuvaları içe bakar."))
    y, z = FRONT_SONAR
    ry, rz = REAR_SONAR
    rear = [move(0, s * ry, rz) @ spin("z", 180) @ spin("x", 90) @ move(0, -y, -z) for s in (1, -1)]
    out.append(Piece("sensor_halka", "Ultrasonik sensör halkası", sonar_ring(d), (0, 90, 0), (STAY, flip("y"), *rear), "Önce bir tane basıp sensörü deneyin.", when=having("ultrasonik")))
    return out
