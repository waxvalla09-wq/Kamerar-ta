"""Süspansiyon düğümleri, motor yuvaları, diferansiyel göbeği ve delme mastarı."""

from __future__ import annotations

import math

from manifold3d import CrossSection, Manifold

from .measure import Dims
from .piece import STAY, Piece, Place, flip, move, spin
from .rover import BOGIE, BOGIE_Y, DECK, DIFF_ARM, DIFF_BAR, DIFF_X, FRONT, HORN, KNEE, MIDDLE, PIVOT, PLATE, REAR, ROCKER_Y, TRIM, WHEEL_Y, along, angle, unit
from .shape import EPS, HOLE, NUT, SKIN, bore, box, circle, cut, cyl, flat_union, head, join, limb, loft, nut, poly, prism, rect, ring, round_in, spots, step_hole, text, turned

#: Düğüm profilin içine bu kadar girer, M4 delikleri profil ucundan bu uzaklıklardadır
DEPTH = 40.0
BOLTS = (9.0, 23.0)
#: Profili alttan ve üstten saran yanakların kalınlığı
CHEEK = 5.0


def plug(d: Dims) -> float:
    """Kutu profilin içine giren geçmenin kenarı. Düğümün kalınlığı da budur, böylece düz yatar."""
    return d.kutu_dis - 2 * d.kutu_et - d.bosluk_profil


def arm(d: Dims, c: tuple[float, float], u: tuple[float, float], trim: float) -> tuple[CrossSection, CrossSection, Manifold, list[Manifold]]:
    """Bir kolun yuvası: (eklenen şekil, profilin yeri, geçme, M4 delikleri). Geçme y = 0 düzleminde ortalıdır."""
    half, gap = plug(d) / 2, d.kutu_dis / 2 + 0.15
    out = gap + CHEEK
    end = trim + DEPTH
    slab = poly([(trim - 6, -out), (end - 5, -out), (end, -out + 2.5), (end, out - 2.5), (end - 5, out), (trim - 6, out)])
    room = rect(DEPTH + 2, 2 * gap, trim + DEPTH / 2 + 1)
    sq = poly([(-half, -half + 0.8), (-half + 0.8, -half), (half - 0.8, -half), (half, -half + 0.8), (half, half - 0.8), (half - 0.8, half), (-half + 0.8, half), (-half, half - 0.8)])
    tongue = join(prism(sq, trim - 2, end - 2, "x"), loft(sq, sq.scale((1 - 0.8 / half, 1 - 1.4 / half)), end - 2.02, end, "x"))
    holes = [bore(4, -half, half, (trim + t, 0), "y") for t in BOLTS]
    a = angle(u)
    place = lambda s: s.rotate(a).translate(c)  # noqa: E731
    put = lambda b: turned(b, "y", -a).translate((c[0], 0, c[1]))  # noqa: E731
    return place(slab), place(room), put(tongue), [put(h) for h in holes]


def node(d: Dims, y: float, core: CrossSection, arms: list[tuple[tuple[float, float], tuple[float, float], float]], fillet: float = 5) -> Manifold:
    """Düz yatan düğüm: gövde şekli, kol yuvaları ve geçmeler"""
    parts = [arm(d, *a) for a in arms]
    half = plug(d) / 2
    shape = round_in(flat_union([core, *(p[0] for p in parts)]), fillet) - flat_union([p[1] for p in parts])
    body = join(prism(shape, -half, half, "y"), [p[2] for p in parts])
    return cut(body, [h for p in parts for h in p[3]]).translate((0, y, 0))


def engrave(line: str, size: float, x: float, z: float, y: float, turn: float = 0, depth: float = 0.6, out: int = 1, stroke: float = 0) -> Manifold:
    """y düzlemindeki yüze oyulan yazı. out: yüzün baktığı yön"""
    t = text(line, size, stroke=stroke)
    if out > 0:  # dışarıdan bakınca x ekseni sağdan sola uzanır
        t = t.mirror((1, 0))
    return prism(t.rotate(turn).translate((x, z)), *sorted((y - out * depth, y + out * EPS)), "y")


def rocker_nodes(d: Dims) -> dict[str, list[Piece]]:
    y, half = ROCKER_Y, plug(d) / 2
    lo, hi = y - half, y + half
    u1, u2, u3 = unit(PIVOT, KNEE), unit(KNEE, FRONT), unit(PIVOT, BOGIE)
    e = d.rulman_delik / 2

    horn = limb([((PIVOT[0], PIVOT[1] + 10), 18), ((PIVOT[0], PIVOT[1] + 60), 12.5), ((PIVOT[0], PIVOT[1] + HORN), 10)])
    core = flat_union([limb([(PIVOT, 34.5), (along(PIVOT, u1, 40), 16)]), limb([(PIVOT, 34.5), (along(PIVOT, u3, 40), 16)]), horn])
    root = node(d, y, core, [(PIVOT, u1, TRIM["pivot"]), (PIVOT, u3, TRIM["pivot"])], 7)
    root = cut(
        root,
        cyl(d.mil_cap / 2 + 1, lo - 1, hi + 1, PIVOT, "y"),
        [bore(6, lo, hi, along(PIVOT, u1, s * e), "y") for s in (-1, 1)],
        bore(6, lo, hi, (PIVOT[0], PIVOT[1] + HORN), "y"),
        engrave("ÖN", 8, *along(PIVOT, u1, 40), hi, angle(u1)),
        engrave("5", 9, PIVOT[0], PIVOT[1] + 62, hi),
    )

    knee = node(d, y, limb([(along(KNEE, u1, -22), 15), (KNEE, 17), (along(KNEE, u2, 22), 15)]), [(KNEE, (-u1[0], -u1[1]), TRIM["knee"]), (KNEE, u2, TRIM["knee"])], 9)
    knee = cut(knee, engrave("6", 9, *KNEE, hi))

    back = (-u3[0], -u3[1])
    rear = node(d, y, circle(34.5, *BOGIE), [(BOGIE, back, TRIM["rear"])], 7)
    rear = cut(rear, cyl(d.mil_cap / 2 + 1, lo - 1, hi + 1, BOGIE, "y"), [bore(6, lo, hi, along(BOGIE, back, 0, s * e), "y") for s in (-1, 1)], engrave("7", 9, *along(BOGIE, back, -20), hi))

    both = (STAY, flip("y"))
    lay = (90, 0, 0)
    return {
        "rocker_kok": [Piece("kok", "Rocker kök düğümü", root, lay, both, link="rocker")],
        "rocker_dirsek": [Piece("dirsek", "Rocker dirsek düğümü", knee, lay, both, link="rocker")],
        "rocker_arka": [Piece("arka", "Rocker arka düğümü", rear, lay, both, link="rocker")],
    }


def bogie_node(d: Dims) -> list[Piece]:
    y, half = BOGIE_Y, plug(d) / 2
    lo, hi = y - half, y + half
    uf, ur = unit(BOGIE, MIDDLE), unit(BOGIE, REAR)
    body = node(d, y, limb([(BOGIE, 29), (along(BOGIE, uf, 30), 15)]) + limb([(BOGIE, 29), (along(BOGIE, ur, 30), 15)]), [(BOGIE, uf, TRIM["bogie"]), (BOGIE, ur, TRIM["bogie"])], 7)
    s = d.tutucu_delik / 2
    # M5 x 20: 7 mm tutucu flanşı, kalanı düğümün içi. Somun cıvatanın ucuna gelir
    floor = hi - (20 - d.tutucu_flans - NUT_M5)
    body = cut(
        body,
        cyl(d.mil_cap / 2 + 0.2, lo - 1, hi + 1, BOGIE, "y"),
        [bore(5, lo, hi, (BOGIE[0] + k * s, BOGIE[1]), "y") for k in (-1, 1)],
        [nut(5, floor, lo - 1, (BOGIE[0] + k * s, BOGIE[1]), "y", 90) for k in (-1, 1)],
        # Rocker'daki rulmanın cıvata uçları bu yüzün önünden geçer
        ring(33, d.mil_cap / 2 + 3.5, lo - 1, lo + 1.5, BOGIE, "y"),
        engrave("8", 9, BOGIE[0], BOGIE[1] + 20, hi),
    )
    return [Piece("dugum", "Bogie düğümü", body, (-90, 0, 0), (STAY, spin("z", 180, (BOGIE[0], 0, 0))), "Somun yuvaları üste bakar.", "bogie")]


NUT_M5 = 5.2


# ------------------------------------------------------------------ motor yuvası

#: Yüz diskinin kalınlığı: M3 x 6 vida dişliye en çok 3 mm girer
FACE_T = 3.2
FACE_OUT = WHEEL_Y - 26.2
#: Yüz diskini tutan dört M3 vidanın çember yarıçapı farkı
RIM = 3.4


def _pod_places(hubs: list[tuple[tuple[float, float], tuple[float, float]]]) -> list[Place]:
    """Yuva kendi ekseninde (mil başlangıçta, kol +x, dış yön +y) tanımlıdır. Sol ve sağ aynı dosyadır."""
    out = []
    for hub, toward in hubs:
        turn = move(hub[0], 0, hub[1]) @ spin("y", -angle(unit(hub, toward)))
        out += [turn, turn @ spin("x", 180)]
    return out


def _pod_radius(d: Dims) -> tuple[float, float]:
    r = d.motor_cap / 2 + d.bosluk_motor
    return r, r + 3


def pod(d: Dims, plane: float) -> Manifold:
    """Kol ucundaki motor yuvası. Boru içten açıktır, dış ucuna yüz diski vidalanır."""
    half = plug(d) / 2
    lo, hi = plane - half, plane + half
    face = FACE_OUT - FACE_T
    e = d.motor_mil_kacik
    r, ro = _pod_radius(d)
    trim = max(TRIM["hub"], e + ro + 3)
    slab, room, tongue, holes = arm(d, (0, 0), (1, 0), trim)
    foot = round_in(limb([((e, 0), ro), ((trim, 0), 14)]) + slab, 6) - room
    ears = spots(ro + RIM, 4, 45, (e, 0))
    lugs = [Manifold.batch_hull([prism(_ear(p, ro, e), face - 10, face, "y"), cyl(1, face - 24, face - 23.9, along((e, 0), unit((e, 0), p), ro - 1), "y")]) for p in ears]
    top = min(hi + 26, face - 4)
    ribs = [Manifold.batch_hull([box(e + ro - 3, trim - 1, hi - 1, hi, k * 9 - 2.5, k * 9 + 2.5), box(e + ro - 3, e + ro - 1, hi - 1, top, k * 9 - 2.5, k * 9 + 2.5)]) for k in (-1, 1)]
    body = join(prism(foot, lo, hi, "y"), tongue.translate((0, plane, 0)), cyl(ro, lo, face, (e, 0), "y"), ribs, lugs)
    cuts = [h.translate((0, plane, 0)) for h in holes] + [cyl(r, lo - 1, face + 1, (e, 0), "y")]
    af, t = NUT[3][0] + 0.2, NUT[3][1] + 0.3
    for p in ears:
        u = unit((e, 0), p)
        cuts.append(bore(3, face - 9, face, p, "y"))
        # Somun yandan girer: yuvanın tavanı yüz diskinden 3,6 mm aşağıdadır
        cuts.append(turned(box(-3.4, 12, face - 3.6 - t, face - 3.6, -af / 2, af / 2), "y", -angle(u)).translate((p[0], 0, p[1])))
    # Motorun ısısı için eşkenar dörtgen pencereler
    z0, z1 = hi + 6, face - 26
    if z1 - z0 > 16:
        k = (z1 - z0) / 2
        cuts += [_window(poly([(-8, 0), (0, -k), (8, 0), (0, k)]), (z0 + z1) / 2, a, r, ro, e) for a in (90, 180, 270)]
    return cut(body, cuts)


def _ear(p: tuple[float, float], ro: float, e: float) -> CrossSection:
    """Yüz diskini tutan vidanın kulağı, boru duvarına geniş tabanla bağlanır"""
    u = unit((e, 0), p)
    return CrossSection.batch_hull([circle(4.3, *p), *(circle(1, *along((e, 0), u, ro - 2.6, k * 7)) for k in (-1, 1))])


def _window(win: CrossSection, y: float, a: float, r: float, ro: float, e: float) -> Manifold:
    """Boru duvarında a açısındaki pencere. win: (çevre yönü, y) düzleminde şekil"""
    b = win.extrude(ro - r + 6).transform([[0, 0, 1, r - 3], [0, 1, 0, y], [-1, 0, 0, 0]])
    return turned(b, "y", -a).translate((e, 0, 0))


def pod_face(d: Dims) -> Manifold:
    """Redüktörün yüzüne ve yuvaya vidalanan disk. Delikler redüktörün iki olası duruşuna da uyar."""
    e = d.motor_mil_kacik
    r, ro = _pod_radius(d)
    ears = spots(ro + RIM, 4, 45, (e, 0))
    shape = round_in(flat_union([circle(ro, e, 0), *(_ear(p, ro, e) for p in ears)]), 3)
    boss = d.motor_burc_cap / 2 + 0.6
    holes = [p for p in spots(d.motor_delik_cap / 2, 12, 0, (e, 0)) if math.dist(p, (0, 0)) > boss + HOLE[3] / 2 + 0.6]
    shape = shape - flat_union([circle(boss), *(circle(HOLE[3] / 2, *p) for p in [*holes, *ears])])
    return prism(shape, FACE_OUT - FACE_T, FACE_OUT, "y")


def pods(d: Dims) -> dict[str, list[Piece]]:
    front = _pod_places([(FRONT, KNEE)])
    bogie = _pod_places([(MIDDLE, BOGIE), (REAR, BOGIE)])
    face = pod_face(d)
    lay = (90, 0, 0)
    return {
        "motor_yuvasi_on": [Piece("govde", "Motor yuvası, rocker ucu", pod(d, ROCKER_Y), lay, front, link="rocker"), Piece("disk", "Motor yüz diski", face, lay, front, link="rocker")],
        "motor_yuvasi_bogie": [Piece("govde", "Motor yuvası, bogie ucu", pod(d, BOGIE_Y), lay, bogie, link="bogie"), Piece("disk", "Motor yüz diski", face, lay, bogie, link="bogie")],
    }


# ------------------------------------------------------------------ diferansiyel

#: Çubuk ekseninin güverteden yüksekliği: altta pul, rulman ve göbek tabanı
BAR_Z = 20.0
WASHER = 1.6
#: Güvertenin altındaki yük dağıtma diskinin kalınlığı. M8 x 60 cıvatanın boyunu bu belirler
UNDER = 7.0
BAR_PLUG = 30.0


def hub_half(d: Dims, upper: bool) -> Manifold:
    """Diferansiyel göbeğinin yarısı. Yerel eksen: çubuğun ekseni z = 0, dış yüz (rulman yuvası) altta ve tablada."""
    low = WASHER - BAR_Z
    seat, B = d.r608_dis / 2 + d.bosluk_rulman, d.r608_en
    t = d.kutu_dis / 2
    body = cut(
        prism(rect(46, 46, 0, 0, 8), low, -0.2),
        # Çubuk yatağı: iki yarı çubuğu sıkar, birbirine değmez
        box(-t - 0.15, t + 0.15, -30, 30, -t, 1),
        cyl(seat, low - 1, low + B),
        step_hole(seat, 7, low + B, 1),
    )
    for k in (-1, 1):
        at = (0, k * 17.5)
        pocket = head(4, -12.4, low - 1, at) if upper else nut(4, -12.4, low - 1, at)
        body = cut(body, pocket, step_hole(4.2, HOLE[4] / 2, -12.4, 1, at))
    if upper:
        body = cut(body, prism(text("9", 7, -17, 15, 1.3).mirror((1, 0)).translate((-34, 0)), low - 1, low + 0.4))
    return body


def differential(d: Dims) -> list[Piece]:
    """M8 cıvata güverteye sabittir, göbek iki 608 rulmanın üstünde döner. Çubuğu göbeğin iki yarısı arasında sıkar."""
    z = DECK + BAR_Z
    B = d.r608_en
    low, top = DECK + WASHER, z + BAR_Z - WASHER
    at0 = move(DIFF_X)

    half = plug(d) / 2
    end = DIFF_BAR / 2
    _, _, tongue, _ = arm(d, (0, 0), (1, 0), 0)
    stub = tongue.trim_by_plane((-1, 0, 0), -BAR_PLUG).trim_by_plane((1, 0, 0), -4)
    stub = join(stub, loft(rect(2 * half, 2 * half), rect(2 * half - 2.6, 2 * half - 1.4), BAR_PLUG - 0.02, BAR_PLUG + 1.4, "x"))
    # Yerel eksen: çubuk ucu x = 0, geçme +x yönünde, göz -x yönünde
    r = DIFF_ARM - end
    eye = prism(round_in(limb([((-r, 0), 10), ((-1.5, 0), 10)]) + rect(6, 20, -3.2), 2) - rect(BAR_PLUG, 40, BAR_PLUG / 2), -half, half)
    eye = cut(join(eye, stub.rotate((90, 0, 0))), bore(6, -half, half, (-r, 0)), bore(4, -half, half, (end - 170, 0)))
    ends = [move(DIFF_X, s * end, z) @ spin("z", -90 * s) for s in (1, -1)]

    spacer = ring(6, 4.2, low + B, top - B)
    under = cut(cyl(28, DECK - PLATE - UNDER, DECK - PLATE), bore(8, DECK - PLATE - UNDER, DECK - PLATE, (0, 0)))
    return [
        Piece("gobek_alt", "Diferansiyel göbeği, alt yarı", hub_half(d, False), (0, 0, 0), (move(DIFF_X, 0, z),), "Dış yüzünde rulman ve somun yuvaları vardır.", "diferansiyel"),
        Piece("gobek_ust", "Diferansiyel göbeği, üst yarı", hub_half(d, True), (0, 0, 0), (move(DIFF_X, 0, z) @ spin("x", 180),), "Dış yüzünde rulman ve cıvata başı yuvaları vardır.", "diferansiyel"),
        Piece("cubuk_ucu", "Çubuk ucu", eye, (0, 0, 0), ends, link="diferansiyel"),
        Piece("ara_burc", "Rulman ara burcu", spacer, (0, 0, 0), (at0,), "İki rulmanın iç bileziği arasında durur. %100 doluluk."),
        Piece("alt_disk", "Güverte altı disk", under, (0, 0, 0), (at0,), "Güvertenin altında durur, cıvatanın yükünü levhaya yayar."),
    ]


def jig(d: Dims) -> list[Piece]:
    """Delme mastarı profilin ucuna geçer ve M4 deliklerinin yerini verir. Geçme profilin içinde kaldığı için delik oradan görünmez."""
    t, w, L = d.kutu_dis / 2 + 0.15, 6.0, 34.0
    body = prism(rect(2 * (t + w), 2 * (t + w), 0, 0, 3), -4, L)
    pilot = lambda x, axis: cyl(2.1, -t - w - 1, t + w + 1, (0, x), axis)  # noqa: E731
    body = cut(
        body,
        box(-t, t, -t, t, 0, L + 1),
        [pilot(b, "y") for b in BOLTS],
        # Diferansiyel çubuğunun ucunda tek delik vardır
        cyl(2.1, -t - w - 1, t + w + 1, (0, DIFF_BAR / 2 - 170), "x"),
        prism(text("KOL", 5, 0, 29).mirror((1, 0)), t + w - 0.6, t + w + 1, "y"),
        prism(text("DIF", 5, 0, 26), t + w - 0.6, t + w + 1, "x"),
    )
    bush = ring(d.r608_dis / 2, 2.1, 0, 6)
    return [
        Piece("mastar", "Delme mastarı", body, note="KOL yazan yüzden kolların, DIF yazan yüzden diferansiyel çubuğunun delikleri açılır.", loose=True),
        Piece("burc", "Merkezleme burcu", bush, note="Diferansiyel göbeğinin rulman yuvasına oturur, çubuğun orta deliğini gösterir.", loose=True),
    ]
