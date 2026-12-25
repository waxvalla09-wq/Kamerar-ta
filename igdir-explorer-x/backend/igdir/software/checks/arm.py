"""Robot kol: ters kinematik, eklem sınırları, erişim alanı ve numune hareketi."""

from __future__ import annotations

import math

import numpy as np

from ...core.arm import DROP, HI, LO, MAX_SPEED, Arm, Unreachable, forward, inverse
from ...core.spec import SPEC
from ...core.text import num
from ...docs import blocks as b
from ...robot import collect
from ..report import Report
from ..scenes import outline

G = SPEC["geometry"]


def _grid() -> tuple[list[tuple[float, float, float]], int]:
    """Kolun ulaştığı noktalar ve denenen nokta sayısı."""
    ok, n = [], 0
    for x in np.arange(0.15, 1.0, 0.05):
        for y in np.arange(-0.5, 0.71, 0.05):
            for z in np.arange(-0.04, 0.7, 0.06):
                n += 1
                try:
                    inverse(x, y, z)
                except Unreachable:
                    continue
                ok.append((float(x), float(y), float(z)))
    return ok, n


def _duration(steps: list[collect.Step]) -> float:
    """Hareketin süresi: her adımda en yavaş eklem ve bekleme."""
    speed = dict(zip(collect.ARM_IDS, MAX_SPEED)) | {"tutucu": 60.0, "karusel": 90.0}
    now = collect.fold() | {"karusel": 0.0}
    total = 0.0
    for s in steps:
        total += max(abs(v - now.get(k, 0.0)) / speed[k] for k, v in s.joints.items()) + s.wait
        now |= s.joints
    return total


def run(r: Report) -> None:
    r.step("Ters kinematik uzayda taranıyor")
    points, tried = _grid()
    err, beyond = 0.0, 0
    for p in points:
        q = inverse(*p)
        err = max(err, math.dist(forward(q)["tip"], p))
        beyond += bool(((q < LO - 1e-6) | (q > HI + 1e-6)).any())
    r.check("Ters ve ileri kinematik arasındaki en büyük fark", err * 1000, "mm", most=0.01, digits=4, note=f"{tried} noktanın {len(points)} tanesine ulaşılıyor, hepsi denendi.")
    r.check("Eklem sınırını aşan çözüm", beyond, "", most=0, digits=0)

    r.step("Kol yörüngesi izleniyor")
    arm, low, t = Arm(), math.inf, 0.0
    for pose in (inverse(0.55, 0.0, 0.2), inverse(0.55, 0.0, 0.01), inverse(0.55, 0.0, 0.2), inverse(*DROP), collect.POSES["home"]["q"]):
        arm.command(pose)
        while True:
            arm.step(0.02)
            t += 0.02
            low = min(low, arm.tip()[2])
            if not arm.busy or t > 60:
                break
    r.check("Yörünge boyunca tutucunun zemine en yakın yeri", low * 100, "cm", least=0.0, digits=1, note="Kol numune noktasına iner, tüpe gider ve katlanır.")

    r.step("Numune hareketi altı tüp için planlanıyor")
    done, times = 0, {False: 0.0, True: 0.0}
    for drill in (False, True):
        near, far = collect.REACH[drill]
        for tube in range(1, 7):
            for x in (near, (near + far) / 2, far):
                try:
                    steps = collect.plan(x, 0.0, 0.0, tube, drill)
                except Unreachable:
                    continue
                done += 1
                times[drill] = max(times[drill], _duration(steps))
    r.check("Planlanabilen numune hareketi", 100 * done / 36, "%", least=100, digits=0, note="6 tüp, matkaplı ve matkapsız, rover'ın durduğu aralığın iki ucu ve ortası.")
    r.check("Matkapsız numune almanın süresi", times[False], "s", most=45.0, digits=0)
    r.check("Matkaplı numune almanın süresi", times[True], "s", most=90.0, digits=0)
    try:
        collect.plan(1.4, 0.0, 0.0, 1)
        refused = False
    except Unreachable:
        refused = True
    r.verify("Erişilemeyen nokta kol kıpırdamadan reddediliyor", refused)

    ground = []
    for x in np.arange(0.2, 0.95, 0.02):
        for y in np.arange(-0.4, 0.62, 0.02):
            try:
                inverse(x, y, collect.PICK_HEIGHT)
                inverse(x, y, collect.PICK_HEIGHT + 0.19)
            except Unreachable:
                continue
            ground.append((float(x), float(y)))
    near, far = collect.REACH[False]
    r.add(
        b.plan(
            "Zeminde ulaşılabilen yerler", rects=outline(), dots=ground, dots_name="Tutucunun inebildiği nokta",
            marks=[(G["arm_base"]["x"], G["arm_base"]["y"], "Kol"), ((near + far) / 2, 0.0, "Numune yeri"), (DROP[0], DROP[1], "Tüpler")],
            extent=(-0.55, 1.0, -0.5, 0.65), caption=f"Kuş bakışı, rover sağa bakıyor. Görev, numuneyi rover'ın {num(near * 100, 0)} - {num(far * 100, 0)} cm önüne alacak biçimde durur.",
        ),
    )
    r.summary = f"{len(points)} noktada ters kinematik doğru, numune almak en çok {num(times[False], 0)} s sürüyor."
