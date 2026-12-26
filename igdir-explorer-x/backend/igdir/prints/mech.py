"""Birden çok parçada kullanılan makine öğeleri: dişli, sıkma bileziği, servo yuvası."""

from __future__ import annotations

import math
from collections.abc import Sequence

from manifold3d import CrossSection, Manifold

from .measure import Dims
from .shape import HOLE, NUT, P2, bore, box, circle, cut, flat_union, hexagon, join, poly, prism, rect, slot, turned


def gear(teeth: int, module: float, back: float = 0.1, pressure: float = 20) -> CrossSection:
    """Evolvent düz dişli. back: her diş yüzünden alınan pay (mm), baskıda dişler sıkışmasın"""
    r = teeth * module / 2
    a = math.radians(pressure)
    rb, tip, root = r * math.cos(a), r + module, r - 1.25 * module
    inv = math.tan(a) - a
    half = math.pi / (2 * teeth) - back / r

    def flank(rad: float) -> float:
        """Verilen yarıçapta dişin yarı açısı"""
        if rad <= rb:
            return half + inv
        t = math.acos(rb / rad)
        return half + inv - (math.tan(t) - t)

    radii = [max(root, rb) + (tip - max(root, rb)) * i / 7 for i in range(8)]
    pts: list[P2] = []
    for k in range(teeth):
        c = 2 * math.pi * k / teeth
        side = [(rad, flank(rad)) for rad in radii]
        if root < rb:
            side = [(root, half + inv), *side]
        pts += [(rad * math.cos(c - f), rad * math.sin(c - f)) for rad, f in side]
        pts += [(rad * math.cos(c + f), rad * math.sin(c + f)) for rad, f in reversed(side)]
    return poly(pts) + circle(root)


#: Kulağın bilezikten çıkıntısı, bir yanağın kalınlığı ve yarık
REACH, CHEEK, GAP = 9.5, 5.6, 2.4


def clamp(ro: float, z0: float, z1: float, bolts: Sequence[float], turn: float = 180, soft: str = "lo", slit: tuple[float, float] | None = None) -> tuple[Manifold, list[Manifold]]:
    """Yarıklı sıkma bileziği: (kulaklar, kesikler). Eksen z, yarık turn açısındadır.

    soft: baskıda altta kalan uç, orası 45 derece pahlıdır. slit: yarığın z aralığı, verilmezse kulakla aynı
    """
    lo, hi = (z0, z1) if soft == "lo" else (z1, z0)
    s = 1 if soft == "lo" else -1
    y = GAP / 2 + CHEEK
    ear = prism(poly([(ro - 3, lo), (ro, lo), (ro + REACH, lo + s * REACH), (ro + REACH, hi), (ro - 3, hi)]), -y, y, "y")
    a, b = slit or (z0 - 0.01, z1 + 0.01)
    x = ro + 4.6
    cuts = [box(ro - 12, ro + REACH + 1, -GAP / 2, GAP / 2, a, b)]
    cuts += [bore(3, -y, y, (x, z), "y") for z in bolts]
    cuts += [prism(hexagon(NUT[3][0], x, z, 90), -y - 1, -y + 2.6, "y") for z in bolts]
    return turned(ear, "z", turn), [turned(c, "z", turn) for c in cuts]


# ------------------------------------------------------------------ mikro servo (MG90S)


def micro_center(d: Dims) -> float:
    """Gövde ortasının mil eksenine uzaklığı"""
    return d.mikro_boy / 2 - d.mikro_mil


def micro_window(d: Dims, lo: float, hi: float, gap: float = 0.3) -> list[Manifold]:
    """Servonun geçtiği pencere ve vida yarıkları. Mil z ekseninde, gövde −x yönünde uzar."""
    c = -micro_center(d)
    window = prism(rect(d.mikro_boy + 2 * gap, d.mikro_en + 2 * gap, c, 0), lo - 1, hi + 1)
    holes = [prism(slot(HOLE[2], (c + s * (d.mikro_delik / 2 - 0.8), 0), (c + s * (d.mikro_delik / 2 + 0.8), 0)), lo - 1, hi + 1) for s in (-1, 1)]
    return [window, *holes]


def horn_slots(r0: float = 5, r1: float = 15, center: float = 4, turn: float = 0) -> CrossSection:
    """Servo koluna bağlanan yüzün delikleri: ortada kol vidası, çevresinde her kola uyan dört yarık"""
    out = [circle(center)]
    for k in range(4):
        a = math.radians(turn + 90 * k)
        u = (math.cos(a), math.sin(a))
        out.append(slot(HOLE[2], (r0 * u[0], r0 * u[1]), (r1 * u[0], r1 * u[1])))
    return flat_union(out)


# ------------------------------------------------------------------ kamera kutusu

WALL = 2.4
EAR = 8.5


def camera_size(en: float, boy: float, derin: float) -> tuple[float, float, float]:
    """Kutunun dış ölçüleri: genişlik (kulaksız), yükseklik, derinlik"""
    return en + 0.6 + 2 * WALL, boy + 0.6 + 2 * WALL, derin + WALL


def camera_box(en: float, boy: float, derin: float, cap: float, lens: P2 = (0, 0)) -> Manifold:
    """Kameranın girdiği kutu. Mercek +x yönüne bakar, ön yüz x = 0. Arkası açıktır, ayak parçası kapatır. lens: merceğin kart ortasından kayması"""
    w, h, dep = camera_size(en, boy, derin)
    body = join(prism(rect(w, h, 0, 0, 3), -dep, 0, "x"), prism(rect(w + 2 * EAR, 11, 0, 0, 3), -dep, 0, "x"))
    tools = [
        prism(rect(en + 0.6, boy + 0.6, 0, 0, 0.8), -dep - 1, -WALL, "x"),
        # Mercek ağzı öne doğru genişler, geniş açı kesilmesin
        Manifold.batch_hull([prism(circle(cap / 2 + 0.4, *lens), -WALL - 0.5, -WALL + 0.8, "x"), prism(circle(cap / 2 + 2, *lens), -0.01, 0.5, "x")]),
        # Kablo alttan çıkar
        box(-dep - 1, -dep + 7, -7, 7, -h / 2 - 1, -h / 2 + WALL + 0.5),
    ]
    y = w / 2 + EAR / 2 - 0.4
    for s in (-1, 1):
        tools += [bore(3, -dep, 0, (s * y, 0), "x"), prism(circle(3.2, s * y, 0), -dep + 5, 1, "x")]
    return join(cut(body, tools), [prism(circle(2.4, s * y, 0), -dep + 5 - 0.3, -dep + 5, "x") for s in (-1, 1)])


def camera_screws(en: float) -> float:
    """Kutuyu ayağa bağlayan vidaların y uzaklığı"""
    return (en + 0.6 + 2 * WALL) / 2 + EAR / 2 - 0.4

