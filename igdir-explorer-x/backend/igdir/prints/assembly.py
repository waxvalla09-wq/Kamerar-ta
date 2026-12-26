"""Montaj denetimi: basılan parçalar birbirine ve satın alınan ürünlerin kaba gövdelerine çarpıyor mu?

Parçalar eklemlerine göre döndürülür, kesişen her çiftin ortak hacmi ölçülür. Ürün gövdeleri yaklaşıktır, kablo ve
cıvata uçları yoktur: sonuç temizse çizimler birbirini tutuyor demektir, gerçek montajın yerine geçmez.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from manifold3d import Manifold

from ..core.arm import HI, LO
from ..core.arm import POSES as ARM_POSES
from ..core.spec import SPEC
from . import arm as A
from . import mast as M
from . import sampling as K
from .bought import everything
from .measure import Dims
from .piece import STAY, Piece, Place, spin
from .rover import BOGIE, DECK, DIFF_ARM, DIFF_X, FRONT, HORN, MIDDLE, PIVOT, REAR

#: Bundan küçük kesişme (mm³) sayılmaz
SLACK = 0.5
#: Bilerek sıkı yapılan geçmeler: çember lastiği gerer, kelepçenin dişi profili tutar
TIGHT = {frozenset(("cember", "lastik")), frozenset(("kelepce", "Rocker profili")), frozenset(("kelepce", "Bogie profili"))}


@dataclass(frozen=True)
class Pose:
    """Eklem açıları (derece). rocker: solun burnu yukarı artı, sağ onun tersidir"""

    name: str = "Sıfır"
    arm: Sequence[float] = (0, 0, 0, 0, 0)
    pan: float = 0
    tilt: float = 0
    rocker: float = 0
    bogie: tuple[float, float] = (0, 0)
    wheel: float = 0
    carousel: float = 0


@dataclass(frozen=True)
class Solid:
    group: str
    name: str
    body: Manifold
    frame: str
    printed: bool


@dataclass(frozen=True)
class Hit:
    pose: str
    a: str
    b: str
    volume: float
    at: tuple[float, float, float] = field(default=(0, 0, 0))


def frame_of(link: str, body: Manifold, i: int) -> str:
    """Parçanın bağlı olduğu eklem. Süspansiyonda yan ve teker, gövdenin yerinden bulunur"""
    x0, y0, z0, x1, y1, z1 = body.bounding_box()
    x, y = (x0 + x1) / 2, (y0 + y1) / 2
    side = "+" if y > 0 else "-"
    if link in ("rocker", "bogie"):
        return link + side
    if link == "kelepce":
        return ("rocker" if abs(y) < 224 else "bogie") + side
    if link == "teker":
        return "teker" + side + min((("on", FRONT), ("orta", MIDDLE), ("arka", REAR)), key=lambda h: abs(h[1][0] - x))[0]
    if link == "burc":
        return ("ust_kol", "on_kol")[i]
    return link


def _spin_at(axis: str, deg: float, p: Iterable[float]) -> Place:
    return spin(axis, deg, tuple(p)) if deg else STAY


def frames(p: Pose) -> dict[str, Place]:
    """Her eklemin sıfır duruşuna göre dönüşümü"""
    q1, q2, q3, q4, q5 = p.arm
    bx, by, _ = A.BASE
    z = DECK + A.SH
    taban = _spin_at("z", q1, (bx, by, 0))
    ust = taban @ _spin_at("y", -q2, (bx, by, z))
    on = ust @ _spin_at("y", -q3, (bx + A.UPPER, by, z))
    bilek = on @ _spin_at("y", -q4, (bx + A.UPPER + A.FORE, by, z))
    mx, my = M.MAST
    direk = _spin_at("z", p.pan, (mx, my, 0))
    out = {
        "taban": taban,
        "ust_kol": ust,
        "on_kol": on,
        "bilek": bilek,
        "takim": bilek @ _spin_at("x", q5, (0, by, z)),
        "direk": direk,
        "bas": direk @ _spin_at("y", -p.tilt, (mx, my, M.TILT)),
        "karusel": _spin_at("z", p.carousel, (*K.AT, 0)),
        # Servo dişlisi iki kat büyüktür: ters yöne yarı açıyla döner
        "direk_disli": _spin_at("z", -p.pan / 2, (mx, my - M.CENTER, 0)),
        "karusel_disli": _spin_at("z", -p.carousel / 2, (K.AT[0] + K.SERVO[0], K.AT[1], 0)),
        "diferansiyel": _spin_at("z", math.degrees(math.atan2(HORN * math.sin(math.radians(p.rocker)), DIFF_ARM)), (DIFF_X, 0, 0)),
    }
    for side, s in (("+", 1), ("-", -1)):
        r = _spin_at("y", -s * p.rocker, (PIVOT[0], 0, PIVOT[1]))
        b = r @ _spin_at("y", -p.bogie[0 if s > 0 else 1], (BOGIE[0], 0, BOGIE[1]))
        out["rocker" + side], out["bogie" + side] = r, b
        for name, hub, base in (("on", FRONT, r), ("orta", MIDDLE, b), ("arka", REAR, b)):
            out["teker" + side + name] = base @ _spin_at("y", p.wheel, (hub[0], 0, hub[1]))
    return {k: STAY if np.allclose(m, STAY) else m for k, m in out.items()}


def solids(groups: Mapping[str, Sequence[Piece]], d: Dims, options: Mapping[str, str | None] | None = None) -> list[Solid]:
    out = [Solid(g, p.name, b, frame_of(p.link, b, i), True) for g, ps in groups.items() for p in ps if not p.loose for i, b in enumerate(p.placed())]
    return out + [Solid("", b.name, b.body, frame_of(b.link, b.body, 0), False) for b in everything(d, options)]


def _meant(a: Solid, b: Solid, ids: dict[str, str]) -> bool:
    ka, kb = (ids.get(s.name, s.name.split(",")[0]) for s in (a, b))
    return frozenset((ka, kb)) in TIGHT


def standard_poses() -> list[Pose]:
    """Denetlenen duruşlar: hepsi sıfırda, kolun kayıtlı duruşları, kamera başlığının, süspansiyonun ve karuselin uçları"""
    out = [Pose()] + [Pose(f"Kol: {p['name']}", arm=tuple(float(v) for v in p["q"])) for p in ARM_POSES.values()]
    out += [Pose(f"Kol tabanı {q:+.0f}°", arm=(q, 90, 0, 0, 0)) for q in (LO[0], HI[0])]
    pan, tilt = SPEC["mast"]["pan"], SPEC["mast"]["tilt"]
    out += [Pose(f"Kamera başlığı {a:+.0f}°, {b:+.0f}°", pan=a, tilt=b) for a in (pan["min"], pan["max"]) for b in (tilt["min"], tilt["max"])]
    out += [Pose(f"Rocker {a:+.0f}°, bogie {b:+.0f}°", rocker=a, bogie=(b, -b)) for a in (-15, 15) for b in (-25, 25)]
    return [*out, Pose("Karusel ve tekerler yarım adım", wheel=17, carousel=30)]


def check(groups: Mapping[str, Sequence[Piece]], d: Dims, poses: Sequence[Pose] = (Pose(),), options: Mapping[str, str | None] | None = None) -> list[Hit]:
    """Her duruşta çakışan çiftler. Sıfır dışındaki duruşlarda yalnız birbirine göre oynayan çiftlere bakılır."""
    items = solids(groups, d, options)
    ids = {p.name: p.id for ps in groups.values() for p in ps}
    hits: list[Hit] = []
    for pose in poses:
        f = frames(pose)
        moving = any(m is not STAY for m in f.values())
        bodies = [s.body if (m := f.get(s.frame)) is None or m is STAY else s.body.transform(m[:3]) for s in items]
        bb = np.array([b.bounding_box() for b in bodies])
        n = len(items)
        near = (bb[:, None, :3] < bb[None, :, 3:] - 0.01).all(2)
        near &= near.T
        for i in range(n):
            for j in range(i + 1, n):
                a, b = items[i], items[j]
                if not near[i, j] or not (a.printed or b.printed) or (moving and a.frame == b.frame):
                    continue
                # Bağlantı çubuğunun iki ucu ayrı eklemdedir, yalnız sıfır duruşunda denetlenir
                if moving and "mafsal" in (a.frame, b.frame):
                    continue
                v = bodies[i] ^ bodies[j]
                if v.volume() > SLACK and not _meant(a, b, ids):
                    q = v.bounding_box()
                    hits.append(Hit(pose.name, a.name, b.name, round(v.volume(), 1), tuple(round((q[c] + q[c + 3]) / 2, 1) for c in range(3))))
    return hits
