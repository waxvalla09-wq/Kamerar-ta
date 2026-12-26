"""Satın alınan ürünlerin ve kesilen metalin kaba gövdeleri (milimetre, rover eksenleri).

Baskı parçalarının montajda bunlara çarpıp çarpmadığı bununla denetlenir. Ayrıntı içermezler: gövde ölçüleri
print_dims.json'daki değerlerdir, orada "ölçün" yazan bir ölçü burada da doğrulanmamıştır.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from manifold3d import Manifold

from . import arm as A
from . import fittings as F
from . import mast as M
from . import plates as L
from . import sampling as K
from . import suspension as U
from .measure import Dims
from .piece import Place, move, spin
from .rover import BOGIE, BOGIE_Y, CX, CY, DECK, DIFF_ARM, DIFF_BAR, DIFF_X, FRONT, HIGH, HORN, KNEE, LOW, MIDDLE, PIVOT, PLATE, PROFILE, REAR, ROCKER_Y, TRIM, angle, unit
from .shape import box, circle, cut, cyl, hexagon, join, limb, prism, rect


@dataclass(frozen=True)
class Bought:
    name: str
    body: Manifold
    link: str = "govde"


def _put(body: Manifold, place: Place) -> Manifold:
    return body.transform(place[:3])


def _tube20(d: Dims, a: tuple[float, float], b: tuple[float, float], ta: float, tb: float, y: float) -> Manifold:
    """İki düğüm arasındaki kutu profil"""
    u, k = unit(a, b), math.dist(a, b)
    t = d.kutu_dis
    shape = rect(t, t) - rect(t - 2 * d.kutu_et, t - 2 * d.kutu_et)
    return _put(prism(shape, ta, k - tb, "x"), move(a[0], y, a[1]) @ spin("y", -angle(u)))


def _kfl(d: Dims) -> Manifold:
    """KFL001: oturma yüzü z = 0, gövde +z yönünde, kulaklar x ekseninde"""
    e = d.rulman_delik / 2
    plate = limb([((-e, 0), 7.5), ((0, 0), 18.5), ((e, 0), 7.5)]) - circle(d.mil_cap / 2)
    bolts = [cyl(5.6, 5.5, 12, (s * e, 0)) for s in (-1, 1)]
    return join(prism(plate, 0, 5.5), prism(circle(16.5) - circle(d.mil_cap / 2), 5.4, 12), prism(circle(11) - circle(d.mil_cap / 2), 11.9, 15.5), bolts)


def _shf(d: Dims) -> Manifold:
    """SHF12 mil tutucu: oturma yüzü z = 0"""
    e = d.tutucu_delik / 2
    plate = limb([((-e, 0), 6), ((0, 0), 14), ((e, 0), 6)]) - circle(d.mil_cap / 2)
    return join(prism(plate, 0, d.tutucu_flans), prism(circle(14) - circle(d.mil_cap / 2), d.tutucu_flans - 0.1, 13), [cyl(4.4, d.tutucu_flans, d.tutucu_flans + 5, (s * e, 0)) for s in (-1, 1)])


#: z ekseni +y'ye bakacak biçimde yatırma
def _out(s: int) -> Place:
    return spin("x", -90 * s)


def big_servo(d: Dims, disc: bool = True) -> Manifold:
    """DS5160: mil z ekseninde, çıkış yüzü z = 0, gövde −x yönünde uzar"""
    c = -(d.ds_boy / 2 - d.ds_mil)
    ear = d.ds_delik_boy + 11
    parts = [prism(rect(d.ds_boy, d.ds_en, c, 0), -d.ds_yuk, 0), prism(rect(ear, d.ds_en, c, 0), -d.ds_kulak, -d.ds_kulak + 3), cyl(5, -0.1, d.ds_kol - 3)]
    if disc:
        parts.append(cyl(15, d.ds_kol - 3.2, d.ds_kol))
    return join(parts)


def mid_servo(d: Dims, disc: bool = True) -> Manifold:
    c = -(d.std_boy / 2 - d.std_mil)
    parts = [prism(rect(d.std_boy, d.std_en, c, 0), -d.std_yuk, 0), prism(rect(d.std_delik_boy + 5.5, d.std_en - 1, c, 0, 1), -d.std_kulak, -d.std_kulak + d.std_kulak_et), cyl(3, -0.1, d.std_kol - 2)]
    if disc:
        parts.append(cyl(10, d.std_kol - 2.5, d.std_kol))
    return join(parts)


def small_servo(d: Dims) -> Manifold:
    """MG90S: kulağın alt yüzü z = 0"""
    c = -(d.mikro_boy / 2 - d.mikro_mil)
    k = d.mikro_kol
    return join(
        prism(rect(d.mikro_boy, d.mikro_en, c, 0), -d.mikro_alt, 4),
        prism(rect(d.mikro_delik + 4.4, d.mikro_en - 0.2, c, 0), 0, d.mikro_kulak),
        cyl(5.8, 3.9, k - 5),
        cyl(3.5, k - 5.1, k - 0.1),
        prism(rect(28, 4.4) + rect(4.4, 28), k - 1.8, k - 0.1),
    )


def chassis(d: Dims) -> list[Bought]:
    h = PROFILE / 2
    bars = []
    for z in (LOW, HIGH):
        bars += [box(-250, 250, *sorted((s * (CY - h), s * (CY + h))), z - h, z + h) for s in (-1, 1)]
        bars += [box(*sorted((s * (CX - h), s * (CX + h))), -(CY - h), CY - h, z - h, z + h) for s in (-1, 1)]
    bars += [box(*sorted((a * (CX - h), a * (CX + h))), *sorted((b * (CY - h), b * (CY + h))), LOW + h, HIGH - h) for a in (-1, 1) for b in (-1, 1)]
    out = [Bought("2020 profil çatısı", join(bars)), Bought("Taban plakası", L.solid(d, "taban")), Bought("Güverte", L.solid(d, "guverte"))]
    for s in (-1, 1):
        out.append(Bought("Mil plakası", L.solid(d, "mil", s)))
        out.append(Bought("Mil tutucu", _put(_shf(d), move(PIVOT[0], s * (CY - h - PLATE), PIVOT[1]) @ _out(-s))))
    out.append(Bought("Rocker mili", cyl(d.mil_cap / 2, -240, 240, PIVOT, "y")))
    return out


#: 90 mm bogie milinin iki ucu. İç uç rulmanla aynı hizada biter: kol yukarı kalkınca panelin önünden geçer
BOGIE_SHAFT = (182.0, 272.0)


def suspension(d: Dims, options: Mapping[str, str | None]) -> list[Bought]:
    half = U.plug(d) / 2
    r = max(TRIM["hub"], d.motor_mil_kacik + sum(U._pod_radius(d)[1:]) + 3)
    u1, u3 = unit(PIVOT, KNEE), unit(PIVOT, BOGIE)
    out: list[Bought] = []
    for s in (-1, 1):
        y, yb = s * ROCKER_Y, s * BOGIE_Y
        out += [
            Bought("Rocker profili, ön", _tube20(d, PIVOT, KNEE, TRIM["pivot"], TRIM["knee"], y), "rocker"),
            Bought("Rocker profili, uç", _tube20(d, KNEE, FRONT, TRIM["knee"], r, y), "rocker"),
            Bought("Rocker profili, arka", _tube20(d, PIVOT, BOGIE, TRIM["pivot"], TRIM["rear"], y), "rocker"),
            Bought("Bogie profili, ön", _tube20(d, BOGIE, MIDDLE, TRIM["bogie"], r, yb), "bogie"),
            Bought("Bogie profili, arka", _tube20(d, BOGIE, REAR, TRIM["bogie"], r, yb), "bogie"),
            Bought("Bogie mili", cyl(d.mil_cap / 2, *sorted((s * BOGIE_SHAFT[0], s * BOGIE_SHAFT[1])), BOGIE, "y"), "bogie"),
            Bought("Mil tutucu", _put(_shf(d), move(BOGIE[0], yb + s * half, BOGIE[1]) @ _out(s)), "bogie"),
        ]
        for c, turn in ((PIVOT, -angle(u1)), (BOGIE, 90 - angle(u3))):
            for k in (-1, 1):
                out.append(Bought("KFL001 rulman", _put(_kfl(d), move(c[0], y + s * k * half, c[1]) @ spin("y", turn) @ _out(s * k)), "rocker"))
    for hub, toward, link in ((FRONT, KNEE, "rocker"), (MIDDLE, BOGIE, "bogie"), (REAR, BOGIE, "bogie")):
        for p in U._pod_places([(hub, toward)]):
            out.append(Bought("Redüktörlü motor", _put(motor(d), p), link))
        # Göbek tekerle döner: altıgeni göbek diskininkiyle aynı duruştadır
        for s in (-1, 1):
            if options.get("gobek") == "pololu-hub-6":
                seat = U.FACE_OUT + 3 + d.motor_mil_boy
                parts = [cyl(r, *sorted((s * (seat - a), s * (seat - b))), hub, "y") for r, a, b in ((d.pololu_cap / 2, 5, 0), (6.4, 11, 4.9))]
                out.append(Bought("Pololu göbek", join(parts), "teker"))
            else:
                out.append(Bought("Altıgen kaplin", prism(hexagon(d.kaplin_af, *hub), *sorted((s * (U.FACE_OUT + 3.8), s * (U.FACE_OUT + 3.8 + d.kaplin_boy))), "y"), "teker"))
    return out


def motor(d: Dims) -> Manifold:
    """Motor yuvasının ekseninde: mil y ekseninde ve başlangıçta, redüktör mile göre kaçık"""
    e, face = d.motor_mil_kacik, U.FACE_OUT - U.FACE_T
    return join(cyl(d.motor_cap / 2, face - 57, face, (e, 0), "y"), cyl(d.motor_cap / 2 - 0.9, face - 70, face - 56.9, (e, 0), "y"), cyl(d.motor_burc_cap / 2, face - 0.1, face + 2.6, axis="y"), cyl(3, face, face + d.motor_mil_boy, axis="y"))


def differential(d: Dims) -> list[Bought]:
    z = DECK + U.BAR_Z
    t = d.kutu_dis
    B = d.r608_en
    low, top = DECK + U.WASHER, z + U.BAR_Z - U.WASHER
    bearing = circle(d.r608_dis / 2) - circle(4)
    bar = prism(rect(t, t, 0, z) - rect(t - 2 * d.kutu_et, t - 2 * d.kutu_et, 0, z), -DIFF_BAR / 2, DIFF_BAR / 2, "y").translate((DIFF_X, 0, 0))
    bar = cut(bar, cyl(6.3, z - 20, z + 20, (DIFF_X, 0)))
    bolt = join(cyl(4, DECK - PLATE - U.UNDER - 1.6, top + 9.5, (DIFF_X, 0)), prism(hexagon(13), DECK - PLATE - U.UNDER - 7.2, DECK - PLATE - U.UNDER - 1.6).translate((DIFF_X, 0, 0)), cyl(8, DECK - PLATE - U.UNDER - 1.6, DECK - PLATE - U.UNDER, (DIFF_X, 0)), cyl(8, DECK, low, (DIFF_X, 0)), cyl(8, top, top + 1.6, (DIFF_X, 0)), cyl(7.5, top + 1.6, top + 8.2, (DIFF_X, 0)))
    out = [
        Bought("Diferansiyel çubuğu", bar, "diferansiyel"),
        Bought("608ZZ rulman", join([prism(bearing, a, a + B).translate((DIFF_X, 0, 0)) for a in (low, top - B)]), "diferansiyel"),
        Bought("M8 mil cıvatası", bolt),
    ]
    half = U.plug(d) / 2
    for s in (-1, 1):
        # Bağlantı çubuğu: çubuğun gözünden rocker dikmesine
        a = (DIFF_X, s * DIFF_ARM, z - half - 4.6)
        b = (PIVOT[0], s * (ROCKER_Y - half - 4.6), PIVOT[1] + HORN)
        rod = Manifold.batch_hull([Manifold.sphere(3.2, 24).translate(a), Manifold.sphere(3.2, 24).translate(b)])
        out.append(Bought("Küresel mafsal", join(rod, cyl(9.5, a[2] - 3.4, a[2] + 3.4, a[:2]), cyl(9.5, b[1] - 3.4, b[1] + 3.4, (b[0], b[2]), "y")), "mafsal"))
    return out


def deck_gear(d: Dims) -> list[Bought]:
    x, y = M.MAST
    seat = M.PLATE_HI
    pan = move(x, y - M.CENTER, seat)
    # Eğim servosunun mili içe (-y), gövdesi aşağı bakar. Kulakları çatalın dış yüzündedir
    tilt = move(x, y, M.TILT) @ move(0, M.EAR_OUT + d.mikro_kulak, 0) @ spin("x", 90) @ spin("z", 90)
    lx, ly, lz = M.LIDAR
    top = lz - d.lidar_tarama
    return [
        Bought("Direk borusu", prism(circle(d.boru_dis / 2, x, y) - circle(d.boru_dis / 2 - 1, x, y), DECK + M.FOOT, M.TUBE_TOP)),
        Bought("Kamera dönüş servosu", _put(small_servo(d), pan)),
        Bought("Kamera eğim servosu", _put(small_servo(d), tilt), "direk"),
        Bought("LiDAR", join(box(lx - 27.8, lx + 27.8, ly - 27.8, ly + 27.8, top, top + 21), cyl(26.4, top + 20.9, top + 41.3, (lx, ly)))),
        Bought("GNSS diski", L.solid(d, "gnss")),
        # Mantar başlı düğme: başı üstte, kontak bloğu güvertenin altında
        Bought("Acil durdurma düğmesi", join(cyl(20, DECK + 12, DECK + 36, L.ESTOP), cyl(14.5, DECK, DECK + 12.1, L.ESTOP), cyl(11, DECK - 12, DECK + 0.1, L.ESTOP), box(L.ESTOP[0] - 15, L.ESTOP[0] + 15, L.ESTOP[1] - 20, L.ESTOP[1] + 20, DECK - 58, DECK - 11.9))),
        Bought("Kablo rakoru", join(prism(hexagon(33, *L.GLAND), DECK, DECK + 8), cyl(15, DECK + 7.9, DECK + 26, L.GLAND), cyl(14, DECK - 14, DECK + 0.1, L.GLAND), prism(hexagon(33, *L.GLAND), DECK - PLATE - 6, DECK - PLATE))),
        Bought("433 MHz anten", join(cyl(5, DECK, DECK + 56, L.WHIP), prism(hexagon(8, *L.WHIP), DECK - PLATE - 5, DECK - PLATE), cyl(3.1, DECK - 12, DECK + 0.1, L.WHIP))),
    ]


def inside(d: Dims) -> list[Bought]:
    """Gövdenin içi: batarya ve kartların bilinen yerleri"""
    b = F.BATTERY_X
    z = LOW - PROFILE / 2
    boards = [("Bilgisayar", (160, 85), (87, 58), (300, 330)), ("Sol sürücü", (0, -93), (62, 85), (300, 325)), ("Orta sürücü", (68, -93), (62, 85), (300, 325)), ("Sağ sürücü", (136, -93), (62, 85), (300, 325)), ("Denetleyici", (35, 115), (58, 29), (298, 318)), ("Denetleyici", (35, 72), (58, 29), (298, 318)), ("Dağıtım kartı", (-155, 104), (115, 64), (297, 322)), ("Dönüştürücü", (-195, -108), (58, 52), (297, 326)), ("Dönüştürücü", (-128, -108), (58, 52), (297, 326))]
    out = [Bought("Batarya", box(b - d.batarya_boy / 2, b + d.batarya_boy / 2, -d.batarya_en / 2, d.batarya_en / 2, z + F.FLOOR, z + F.FLOOR + 54))]
    return out + [Bought(n, box(p[0] - s[0] / 2, p[0] + s[0] / 2, p[1] - s[1] / 2, p[1] + s[1] / 2, h[0], h[1])) for n, p, s, h in boards]


def robot_arm(d: Dims) -> list[Bought]:
    b = move(*A.BASE)
    sh = b @ move(0, 0, A.SH)
    el = sh @ move(A.UPPER)
    wr = el @ move(A.FORE)
    B = d.r608_en
    bearing = prism(circle(d.r608_dis / 2) - circle(4), 0, B)
    out = [
        Bought("608ZZ rulman", _put(join(bearing, bearing.translate((0, 0, B + A.SPREAD))), b), "taban"),
        Bought("M8 taban mili", _put(join(cyl(4, A.JAM[0], A.TABLE_HI - 5.8), prism(hexagon(13), A.TABLE_HI - 5.8, A.TABLE_HI - 0.3), prism(hexagon(13), *A.JAM), cyl(8, A.JAM[1], 0), cyl(8, A.TOP, A.TABLE_LO)), b), "taban"),
        Bought("Taban servosu", _put(mid_servo(d), b @ move(0, 0, A.COUPLER[0] - d.std_kol))),
    ]
    for s in (-1, 1):
        # Çıkış yüzü içe bakar
        out.append(Bought("Omuz servosu", _put(big_servo(d), sh @ move(0, s * (A.P_OUT + d.ds_kol), 0) @ spin("x", 90 * s)), "taban"))
    out += [
        Bought("Dirsek servosu", _put(big_servo(d), el @ move(0, A.elbow_face(d), 0) @ spin("x", -90)), "ust_kol"),
        Bought("Ön kol borusu", _put(prism(circle(d.boru_dis / 2) - circle(d.boru_dis / 2 - 1), A.TUBE_LO, A.TUBE_HI, "x"), el), "on_kol"),
        Bought("Bilek servosu", _put(mid_servo(d), wr @ move(0, 18.5, 0) @ spin("x", -90)), "on_kol"),
        # Mil +x, gövde -y yönündedir
        Bought("Bilek dönüş servosu", _put(small_servo(d), wr @ move(A.U_LO - d.mikro_kulak) @ spin("z", 90) @ spin("x", 90)), "bilek"),
        Bought("Tutucu", _put(join(box(A.TOOL_HI, A.TOOL_HI + 2, -18, 18, -11, 11), box(A.TOOL_HI + 2, A.TOOL_HI + 30, -38, 18, -9, 9), box(A.TOOL_HI + 8, A.TOOL_HI + 62, -34, 14, -6, 6)), wr), "takim"),
        # Mil sağ dişlinin ekseninde ve yukarı bakar, gövde matkabın öteki yanında aşağı sarkar
        Bought("Tutucu servosu", _put(mid_servo(d, False), wr @ move(75, -18.8, -11.8) @ spin("z", -90)), "takim"),
    ]
    dy, dz = A.DRILL
    drill = join(prism(rect(d.n20_en, d.n20_boy, dy, dz), A.TOOL_HI + 1, A.TOOL_HI + 26, "x"), prism(circle(d.n20_mil / 2, dy, dz) ^ rect(9, 9, dy, dz - d.n20_duz + d.n20_mil / 2 + 4.5), A.TOOL_HI + 25.9, A.TOOL_HI + 35, "x"))
    out.append(Bought("Matkap motoru", _put(drill, wr), "takim"))
    return out


def sampling(d: Dims) -> list[Bought]:
    at = move(K.AT[0] + K.SERVO[0], K.AT[1], DECK + K.FLOOR)
    return [Bought("Karusel servosu", _put(small_servo(d), at))]


#: Listeden çıkarılınca montajda da görünmeyen ürünler: gövde adı -> katalog kalemi
MAY_LACK = {"LiDAR": "lidar", "GNSS diski": "gnss", "Matkap motoru": "matkap_motoru"}


def everything(d: Dims, options: Mapping[str, str | None] | None = None) -> list[Bought]:
    """options: katalog kalemi -> seçilen ürün. Verilmezse altıgen kaplin vardır ve hiçbir ürün eksik değildir"""
    o = options or {}
    every = [*chassis(d), *suspension(d, o), *differential(d), *deck_gear(d), *inside(d), *robot_arm(d), *sampling(d)]
    return [b for b in every if b.name not in MAY_LACK or o.get(MAY_LACK[b.name], "") is not None]
