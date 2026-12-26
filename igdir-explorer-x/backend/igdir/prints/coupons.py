"""Deneme parçaları: geçme paylarını büyük parçaları basmadan önce sınar.

Her deneme gerçek parçayla aynı yönde ve aynı ölçüyle basılır. Sıkı ya da bol gelen pay ölçü tablosunda düzeltilir.
"""

from __future__ import annotations

from manifold3d import Manifold

from .measure import Dims
from .piece import Piece, having
from .shape import EPS, box, circle, cut, cyl, hexagon, join, poly, prism, rect, ring, text
from .suspension import plug


def _tag(line: str, w: float, x: float, z: float) -> Manifold:
    """Halkanın yanındaki küçük etiket: üstünde yazı"""
    return cut(prism(rect(w, 9, x, 0, 1.5), 0, z), prism(text(line, 5, x + 0.5, 0), z - 0.5, z + 1))


def _tagged(outer: float, body: Manifold, line: str, hole: Manifold) -> Manifold:
    w = 5.2 * len(line) + 3
    return cut(join(body, _tag(line, w + 4, outer + w / 2 - 1, 2.4)), hole)


def coupons(d: Dims) -> list[Piece]:
    half = plug(d) / 2
    c = 0.8
    sq = poly([(-half, -half + c), (-half + c, -half), (half - c, -half), (half, -half + c), (half, half - c), (half - c, half), (-half + c, half), (-half, half - c)])
    # Düğümler yan yatarak basılır, geçmenin tabladaki yönü bu denemede de aynıdır
    tongue = join(prism(sq, 0, 22, "x"), box(-14, 0.1, -14, 14, -half, half))
    tongue = cut(tongue, prism(text("PROFIL", 4, 0, -7, 0.8).rotate(90), half - 0.5, half + 1))

    def seat(inner: float, wall: float, high: float, line: str) -> Manifold:
        r = inner + wall
        return _tagged(r, cyl(r, 0, high), line, cyl(inner, -1, high + 1))

    hexa = _tagged(13, cyl(13, 0, 12), "KAPLIN", prism(hexagon(d.kaplin_af + 2 * d.bosluk_kaplin), -1, 13))
    pin = join(cyl(13, 0, 3), cyl(8, 3 - EPS, 14))
    hub = ring(13, 8 + d.bosluk_mil, 0, 8)
    mouth = cut(prism(circle(d.sonar_cap / 2 + 3), 0, 3), cyl(d.sonar_cap / 2 + 0.2, -1, 4))
    return [
        Piece("profil", "Profil geçmesi denemesi", tongue, (0, 0, 0), note="Kutu profilin içine elle, hafif sıkı girmeli.", loose=True),
        Piece("rulman", "608 rulman yuvası denemesi", seat(d.r608_dis / 2 + d.bosluk_rulman, 4, d.r608_en, "608"), note="Rulman başparmakla bastırınca oturmalı.", loose=True),
        Piece("motor", "Motor yuvası denemesi", seat(d.motor_cap / 2 + d.bosluk_motor, 3, 8, "MOTOR"), note="Redüktör elle itilerek girmeli.", loose=True),
        Piece("kaplin", "Teker kaplini denemesi", hexa, note="Altıgen kaplin boşluksuz girmeli.", loose=True, when=("gobek", "-", ("pololu-hub-6",))),
        Piece("boru", "Karbon boru denemesi", seat(d.boru_dis / 2 + d.bosluk_boru, 3.5, 8, "BORU"), note="Boru elle girmeli, sallanmamalı.", loose=True),
        Piece("mil", "Döner mil denemesi", pin, note="Halkayla birlikte denenir.", loose=True),
        Piece("halka", "Döner göbek denemesi", hub, note="Milin çevresinde sallanmadan, sürtmeden dönmeli.", loose=True),
        Piece("sensor", "Ultrasonik ağız denemesi", mouth, note="Sensörün dişli boğazı geçmeli.", loose=True, when=having("ultrasonik")),
    ]
