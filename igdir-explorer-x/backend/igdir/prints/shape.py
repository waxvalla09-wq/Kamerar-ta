"""Baskı parçalarının katı model yardımcıları. Bütün ölçüler milimetredir.

Parçalar rover eksenlerinde tanımlanır (x ileri, y sol, z yukarı, sıfır zemin düzlemi).
Tablaya yatırma en son yapılır, böylece aynı katı hem dosyaya yazılır hem montaj denetiminde kullanılır.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

from manifold3d import CrossSection, Manifold, OpType

P2 = tuple[float, float]
P3 = tuple[float, float, float]
#: Kesen gövdenin yüzeyden taşma payı, sıfır kalınlıkta zar kalmasın
EPS = 0.01
#: Tabladaki kör deliğin üstünü kapatan, basıldıktan sonra delinen zar
SKIN = 0.3
#: Cıvata geçiş çapları, somunun anahtar ağzı ve yuva derinliği
HOLE = {2: 2.4, 2.5: 2.9, 3: 3.4, 4: 4.5, 5: 5.5, 6: 6.5, 8: 8.5}
NUT = {2: (4.3, 1.9), 2.5: (5.3, 2.3), 3: (5.7, 2.7), 4: (7.3, 3.5), 5: (8.3, 5.0), 6: (10.3, 5.6), 8: (13.3, 7.0)}
#: Silindir başlı cıvatanın başı için çap ve derinlik
HEAD = {2: (4.2, 2.2), 2.5: (5.0, 2.7), 3: (6.2, 3.2), 4: (7.8, 4.2), 5: (9.6, 5.2), 6: (11.2, 6.2), 8: (14.4, 8.4)}


def fine(r: float) -> int:
    """r yarıçaplı çemberin kenar sayısı: düz kenarın gerçek çemberden sapması 0,02 mm'yi geçmez"""
    return max(16, 4 * math.ceil(math.pi / math.acos(1 - min(0.02 / max(r, 0.03), 1)) / 4))


# ------------------------------------------------------------------ düzlem şekilleri


def circle(r: float, x: float = 0, y: float = 0) -> CrossSection:
    return CrossSection.circle(r, fine(r)).translate((x, y))


def rect(w: float, h: float, x: float = 0, y: float = 0, r: float = 0) -> CrossSection:
    """Ortası (x, y) olan dikdörtgen. r: köşe yarıçapı"""
    if r <= 0:
        return CrossSection.square((w, h), True).translate((x, y))
    c = circle(r)
    dx, dy = w / 2 - r, h / 2 - r
    return CrossSection.batch_hull([c.translate((x + a * dx, y + b * dy)) for a in (-1, 1) for b in (-1, 1)])


def poly(points: Sequence[P2]) -> CrossSection:
    return CrossSection.non_zero([list(points)]) if area2(points) > 0 else CrossSection.non_zero([list(reversed(points))])


def area2(points: Sequence[P2]) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, [*points[1:], points[0]], strict=True))


def hexagon(af: float, x: float = 0, y: float = 0, turn: float = 0) -> CrossSection:
    """Anahtar ağzı af olan altıgen. turn = 0 iken köşesi +x yönündedir."""
    r = af / math.sqrt(3)
    return poly([(x + r * math.cos(math.radians(turn + 60 * i)), y + r * math.sin(math.radians(turn + 60 * i))) for i in range(6)])


def slot(d: float, a: P2, b: P2) -> CrossSection:
    """İki ucu yuvarlak yarık"""
    return CrossSection.batch_hull([circle(d / 2, *a), circle(d / 2, *b)])


def limb(points: Sequence[tuple[P2, float]]) -> CrossSection:
    """Yarıçapları değişen dairelerin art arda gelen zarfı: kol gövdesi"""
    c = [circle(w, *p) for p, w in points]
    return flat_union([CrossSection.batch_hull([a, b]) for a, b in zip(c, c[1:], strict=False)])


def teardrop(r: float, x: float = 0, y: float = 0, roof: float = 90, tip: float = 1.25) -> CrossSection:
    """Yatay delik: üstü 45 derece çatı, desteksiz basılır. roof: çatının yönü (derece), tip: düz tavanın yüksekliği (yarıçap katı)"""
    a = math.radians(roof)
    ux, uy = math.cos(a), math.sin(a)
    k, flat = r / math.sqrt(2), r * (math.sqrt(2) - tip)
    top = [(x + ux * r * tip - s * uy * flat, y + uy * r * tip + s * ux * flat) for s in (-1, 1)]
    side = [(x + ux * k - s * uy * k, y + uy * k + s * ux * k) for s in (-1, 1)]
    return circle(r, x, y) + CrossSection.hull_points([*top, *side, (x, y)])


def flat_union(shapes: Iterable[CrossSection]) -> CrossSection:
    return CrossSection.batch_boolean(list(shapes), OpType.Add)


def spots(r: float, n: int, start: float = 0, center: P2 = (0, 0)) -> list[P2]:
    """Çember üstünde n nokta. start: ilk noktanın açısı (derece)"""
    return [(center[0] + r * math.cos(math.radians(start + 360 * i / n)), center[1] + r * math.sin(math.radians(start + 360 * i / n))) for i in range(n)]


def round_in(shape: CrossSection, r: float) -> CrossSection:
    """İç köşeleri r yarıçapıyla doldurur, gerilme yığılmasını azaltır"""
    return shape.offset(r, quality=fine(r)).offset(-r, quality=fine(r))


def round_out(shape: CrossSection, r: float) -> CrossSection:
    """Dış köşeleri yuvarlatır"""
    return shape.offset(-r, quality=fine(r)).offset(r, quality=fine(r))


# ------------------------------------------------------------------ katılar


def prism(shape: CrossSection, lo: float, hi: float, axis: str = "z") -> Manifold:
    """Şekli eksen boyunca lo ile hi arasında uzatır.

    Şeklin iki ekseni: z için (x, y), y için (x, z), x için (y, z).
    """
    body = shape.extrude(hi - lo)
    if axis == "z":
        return body.translate((0, 0, lo))
    if axis == "y":
        return body.transform([[1, 0, 0, 0], [0, 0, -1, hi], [0, 1, 0, 0]])
    return body.transform([[0, 0, 1, lo], [1, 0, 0, 0], [0, 1, 0, 0]])


def loft(low: CrossSection, high: CrossSection, lo: float, hi: float, axis: str = "z", skin: float = 0.02) -> Manifold:
    """İki dışbükey kesit arasındaki geçiş gövdesi"""
    return Manifold.batch_hull([prism(low, lo, lo + skin, axis), prism(high, hi - skin, hi, axis)])


def box(x0: float, x1: float, y0: float, y1: float, z0: float, z1: float) -> Manifold:
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def cyl(r: float, lo: float, hi: float, at: P2 = (0, 0), axis: str = "z", r2: float | None = None) -> Manifold:
    """Eksen boyunca lo..hi arasında silindir ya da kesik koni. at: öteki iki eksendeki yeri (prism sırasıyla)"""
    if r2 is None or r2 == r:
        return prism(circle(r, *at), lo, hi, axis)
    body = Manifold.cylinder(hi - lo, r, r2, fine(max(r, r2))).translate((at[0], at[1], 0))
    if axis == "z":
        return body.translate((0, 0, lo))
    if axis == "y":
        return body.transform([[1, 0, 0, 0], [0, 0, 1, lo], [0, 1, 0, 0]])
    return body.transform([[0, 0, 1, lo], [1, 0, 0, 0], [0, 1, 0, 0]])


def ring(r: float, bore: float, lo: float, hi: float, at: P2 = (0, 0), axis: str = "z") -> Manifold:
    return prism(circle(r, *at) - circle(bore, *at), lo, hi, axis)


def lathe(profile: Sequence[P2], turn: float = 360) -> Manifold:
    """(yarıçap, z) kesitini z ekseni çevresinde döndürür"""
    return poly(profile).revolve(fine(max(p[0] for p in profile)), turn)


def join(*bodies: Manifold | Iterable[Manifold]) -> Manifold:
    flat = _flat(bodies)
    return flat[0] if len(flat) == 1 else Manifold.batch_boolean(flat, OpType.Add)


def cut(body: Manifold, *tools: Manifold | Iterable[Manifold]) -> Manifold:
    flat = _flat(tools)
    return Manifold.batch_boolean([body, *flat], OpType.Subtract) if flat else body


def _flat(bodies: Iterable) -> list[Manifold]:
    out: list[Manifold] = []
    for b in bodies:
        if isinstance(b, Manifold):
            out.append(b)
        else:
            out.extend(_flat(b))
    return out


def turned(body: Manifold, axis: str, deg: float, about: P3 = (0, 0, 0)) -> Manifold:
    x, y, z = about
    r = {"x": (deg, 0, 0), "y": (0, deg, 0), "z": (0, 0, deg)}[axis]
    return body.translate((-x, -y, -z)).rotate(r).translate((x, y, z))


def mirror_y(body: Manifold) -> Manifold:
    return body.mirror((0, 1, 0))


def bore(m: float, lo: float, hi: float, at: P2, axis: str = "z") -> Manifold:
    """M ölçülü cıvatanın geçiş deliği, iki uçtan taşar"""
    return cyl(HOLE[m] / 2, lo - 1, hi + 1, at, axis)


def nut(m: float, floor: float, out: float, at: P2, axis: str = "z", turn: float = 0) -> Manifold:
    """Somun yuvası: tabanı floor düzleminde, ağzı out düzleminde"""
    af, _ = NUT[m]
    lo, hi = sorted((floor, out))
    return prism(hexagon(af, *at, turn), lo, hi, axis)


def head(m: float, floor: float, out: float, at: P2, axis: str = "z") -> Manifold:
    """Cıvata başı yuvası: oturma yüzü floor düzleminde, ağzı out düzleminde"""
    lo, hi = sorted((floor, out))
    return cyl(HEAD[m][0] / 2, lo, hi, at, axis)


def step_hole(big: float, small: float, z: float, top: float, at: P2 = (0, 0), turn: float = 0, layer: float = 0.2) -> list[Manifold]:
    """Tablaya bakan geniş yuvanın (yarıçap big) tavanından devam eden dar delik (yarıçap small).

    Tavan iki katmanda kapanır: önce iki kiriş, sonra bunlara dik iki kiriş. Böylece her köprünün iki ucu da dayalıdır.
    """
    strip = circle(big) ^ rect(2 * small, 3 * big)
    square = rect(2 * small, 2 * small)
    parts = [prism(strip, z - EPS, z + layer), prism(square, z, z + 2 * layer), cyl(small, z, top)]
    return [p.rotate((0, 0, turn)).translate((*at, 0)) for p in parts]


# ------------------------------------------------------------------ kabartma yazı

#: Tek çizgi yazı. Izgara 4 x 6 birim, her harf bir ya da daha çok kırık çizgi
_GLYPH: dict[str, list[list[P2]]] = {
    "A": [[(0, 0), (0, 4), (2, 6), (4, 4), (4, 0)], [(0, 2.4), (4, 2.4)]],
    "B": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3.2), (0, 3.2)], [(3, 3.2), (4, 2.3), (4, 1), (3, 0), (0, 0)]],
    "D": [[(0, 0), (0, 6), (2.6, 6), (4, 4.6), (4, 1.4), (2.6, 0), (0, 0)]],
    "E": [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3.1), (3, 3.1)]],
    "F": [[(0, 0), (0, 6), (4, 6)], [(0, 3.1), (3, 3.1)]],
    "G": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2.8), (2.3, 2.8)]],
    "I": [[(2, 0), (2, 6)]],
    "K": [[(0, 0), (0, 6)], [(4, 6), (0, 2.6)], [(1.4, 3.8), (4, 0)]],
    "L": [[(0, 6), (0, 0), (4, 0)]],
    "M": [[(0, 0), (0, 6), (2, 3.4), (4, 6), (4, 0)]],
    "N": [[(0, 0), (0, 6), (4, 0), (4, 6)]],
    "O": [[(1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5), (4, 1), (3, 0), (1, 0)]],
    "P": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 3.8), (3, 2.8), (0, 2.8)]],
    "R": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 3.8), (3, 2.8), (0, 2.8)], [(2, 2.8), (4, 0)]],
    "S": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 4), (1, 3.1), (3, 3.1), (4, 2.2), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "T": [[(2, 0), (2, 6)], [(0, 6), (4, 6)]],
    "U": [[(0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)]],
    "X": [[(0, 0), (4, 6)], [(0, 6), (4, 0)]],
    "Y": [[(0, 6), (2, 3), (4, 6)], [(2, 3), (2, 0)]],
    "-": [[(0.6, 3), (3.4, 3)]],
    ">": [[(0.6, 5.2), (3.4, 3), (0.6, 0.8)]],
    "0": [[(1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5), (4, 1), (3, 0), (1, 0)]],
    "1": [[(1, 4.8), (2.4, 6), (2.4, 0)]],
    "2": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 3.9), (0, 0), (4, 0)]],
    "3": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3.1), (1.6, 3.1)], [(3, 3.1), (4, 2.2), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "4": [[(3, 0), (3, 6), (0, 1.9), (4, 1.9)]],
    "5": [[(4, 6), (0, 6), (0, 3.4), (3, 3.4), (4, 2.5), (4, 1), (3, 0), (0, 0)]],
    "6": [[(3.6, 6), (1.4, 6), (0, 4.4), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2.3), (3, 3.3), (0, 3.3)]],
    "7": [[(0, 6), (4, 6), (1.4, 0)]],
    "8": [[(1, 3.1), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3.1), (1, 3.1), (0, 2.2), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2.2), (3, 3.1)]],
    "9": [[(0.4, 0), (2.6, 0), (4, 1.6), (4, 5), (3, 6), (1, 6), (0, 5), (0, 3.7), (1, 2.7), (4, 2.7)]],
}
_GLYPH["Ğ"] = [*_GLYPH["G"], [(1, 7.9), (1.5, 7.2), (2.5, 7.2), (3, 7.9)]]
_GLYPH["İ"] = [[(2, 0), (2, 5)], [(2, 6.6), (2, 6.7)]]
_GLYPH["Ö"] = [*_GLYPH["O"], [(1, 7.4), (1, 7.5)], [(3, 7.4), (3, 7.5)]]


def text(line: str, size: float, x: float = 0, y: float = 0, stroke: float = 0.0) -> CrossSection:
    """Ortası (x, y) olan yazı. size: harf boyu"""
    k = size / 6
    w = (stroke or max(0.9, size * 0.15)) / 2
    parts: list[CrossSection] = []
    pen = 0.0
    for ch in line:
        for path in _GLYPH.get(ch, []):
            pts = [((pen + a) * k, b * k) for a, b in path]
            parts += [CrossSection.batch_hull([circle(w, *p), circle(w, *q)]) for p, q in zip(pts, pts[1:], strict=False)]
        pen += 5.6 if ch != " " else 3.2
    return flat_union(parts).translate((x - (pen - 1.6) * k / 2, y - size / 2))
