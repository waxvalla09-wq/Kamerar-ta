"""Küçük parçalar: batarya yatağı, kablo kelepçesi, parmak pedi."""

from __future__ import annotations

from manifold3d import Manifold

from .measure import Dims
from .piece import Piece, Place, flip, move, spin
from .rover import BASE_TOP, BOGIE, BOGIE_Y, FRONT, KNEE, MIDDLE, PIVOT, REAR, ROCKER_Y, along, angle, unit
from .shape import P2, bore, box, circle, cut, flat_union, join, poly, prism, rect, round_in, slot

# ------------------------------------------------------------------ batarya yatağı

#: Bataryanın ortası. Arka ara profilin önünde, servis kapağının tam karşısındadır
BATTERY_X = -140.0
FLOOR, WALL = 3.0, 2.5


def strap_x(d: Dims) -> tuple[float, float]:
    """Kayışların bataryanın ortasından uzaklığı"""
    return -round(0.37 * d.batarya_boy), round(0.4 * d.batarya_boy)


def _inside(d: Dims) -> tuple[float, float]:
    """Yatağın iç ölçüleri: iki yanda kayışların geçtiği 5,5 mm pay vardır"""
    return d.batarya_boy + 1.6, d.batarya_en + 11


def tray_ears(d: Dims) -> list[P2]:
    """Yatağı taban plakasına bağlayan dört M4 (bataryanın ortasına göre)"""
    return [(a * 38, b * (_inside(d)[1] / 2 + WALL + 4)) for a in (-1, 1) for b in (-1, 1)]


def strap_slots(d: Dims) -> list[P2]:
    """Kayış yarıklarının ortası. Taban plakasındaki yarıklar da buradan okunur"""
    return [(x, s * (_inside(d)[1] / 2 - 2.4)) for x in strap_x(d) for s in (-1, 1)]


def tray(d: Dims) -> Manifold:
    """Batarya yatağı. Taban plakasına dört M4 ile bağlanır, kayışlar iki yandaki yarıklardan geçer."""
    L, w = _inside(d)
    ears = tray_ears(d)
    plan = round_in(rect(L + 2 * WALL, w + 2 * WALL, 0, 0, 3) + flat_union([circle(6, *p) for p in ears] + [rect(12, 8, x, y - (4 if y > 0 else -4)) for x, y in ears]), 3)
    walls = rect(L + 2 * WALL, w + 2 * WALL, 0, 0, 3) - rect(L, w)
    # Kısa kenarlar alçaktır: fiş ve denge kablosu üstünden geçer
    ends = rect(200, w - 24)
    body = join(prism(plan, 0, FLOOR), prism(walls, FLOOR - 0.1, FLOOR + 15) - prism(ends, FLOOR + 8, FLOOR + 20))
    # Bataryayı ortalayan alçak kaburgalar kayış yarığının yanında biter
    guide = (rect(L, w) - rect(L + 1, d.batarya_en + 1.2)) - flat_union([rect(24, w + 1, x, 0) for x in strap_x(d)])
    windows = [rect(26, 40, k * 36, 0, 5) for k in (-1, 0, 1)]
    return cut(
        join(body, prism(guide, FLOOR - 0.1, FLOOR + 6)),
        [prism(rect(22, 4.4, *p, 1), -1, FLOOR + 1) for p in strap_slots(d)],
        [prism(q, -1, FLOOR + 1) for q in windows],
        [bore(4, 0, FLOOR, p) for p in ears],
    )


def battery_tray(d: Dims) -> list[Piece]:
    return [Piece("yatak", "Batarya yatağı", tray(d), (0, 0, 0), (move(BATTERY_X, 0, BASE_TOP),), "Bataryanın ölçülerine göre üretilir.")]


# ------------------------------------------------------------------ kablo kelepçesi

CLIP = 10.0


def clip(d: Dims) -> Manifold:
    """20 mm profile çıt diye geçen kelepçe. Kablo yandaki halkaya aralıktan bastırılır. Yan yatarak basılır."""
    h, t = d.kutu_dis / 2 + 0.1, 2.0
    out = h + t
    frame = rect(2 * out, 2 * out, 0, 0, 2.2) - rect(2 * h, 2 * h, 0, 0, 0.4)
    # Alt yan açıktır, uçlarındaki dişler profilin köşesini tutar
    frame = frame - rect(2 * h - 2.6, 10, 0, -h - 4)
    lips = [poly([(s * (h + t), -h - t), (s * (h + t + 1.2), -h - t - 3), (s * (h + 1.4), -h - t - 3), (s * (h - 1.3), -h - 0.4), (s * (h + 0.2), -h - 0.2)]) for s in (-1, 1)]
    r = d.kablo_demet / 2 + 0.3
    c = (0.0, h + t + r - 0.2)
    loop = circle(r + 1.8, *c) - circle(r, *c)
    loop = loop - slot(2.6, (c[0], c[1]), (c[0] + (r + 5) * 0.62, c[1] + (r + 5) * 0.78))
    body = round_in(frame + loop + flat_union(lips), 0.8) - circle(r, *c)
    return prism(body, -CLIP / 2, CLIP / 2)


def clip_places(d: Dims) -> list[Place]:
    """Rocker'ın ve bogie'nin kollarında önerilen yerler, her yanda altı tane"""
    out: list[Place] = []
    for a, b, y, spots_ in ((PIVOT, KNEE, ROCKER_Y, (105, 185)), (KNEE, FRONT, ROCKER_Y, (90,)), (PIVOT, BOGIE, ROCKER_Y, (100,)), (BOGIE, MIDDLE, BOGIE_Y, (95,)), (BOGIE, REAR, BOGIE_Y, (95,))):
        u = unit(a, b)
        for t in spots_:
            x, z = along(a, u, t)
            # Yerel z ekseni kol boyunca, kablo halkası (yerel y) gövdeye bakar
            p = move(x, y, z) @ spin("y", -angle(u)) @ spin("y", 90) @ spin("z", 180)
            out += [p, flip("y") @ p]
    return out


def cable_clip(d: Dims) -> list[Piece]:
    return [Piece("kelepce", "Kablo kelepçesi", clip(d), (0, 0, 0), clip_places(d), "Profile dıştan bastırınca oturur, halkası gövdeye bakar.", "kelepce")]


# ------------------------------------------------------------------ parmak pedi


def pad(d: Dims) -> Manifold:
    """Tutucunun parmağına yapıştırılan tırtıklı ped"""
    n = max(int(d.ped_boy // 5.3), 2)
    pitch = d.ped_boy / n
    base = box(-d.ped_boy / 2, d.ped_boy / 2, -d.ped_en / 2, d.ped_en / 2, 0, 1.8)
    ribs = [prism(poly([(x - 1.7, 1.7), (x - 1.0, 3.2), (x + 1.0, 3.2), (x + 1.7, 1.7)]), -d.ped_en / 2, d.ped_en / 2, "y") for x in ((k + 0.5) * pitch - d.ped_boy / 2 for k in range(n))]
    return join(base, ribs)


def finger_pad(d: Dims) -> list[Piece]:
    return [Piece("ped", "Parmak pedi", pad(d), (0, 0, 0), (move(), move()), "Düz yüzü parmağa yapıştırılır.", loose=True)]
