"""Hız önceliği, numune hareketi ve derinlik taraması."""

import math

import cv2
import numpy as np
import pytest

from igdir.core.arm import DROP, Unreachable, forward
from igdir.core.spec import SPEC
from igdir.robot import collect
from igdir.robot.arbiter import Arbiter
from igdir.robot.depth import BINS, Calibration, Stereo, cloud, scan


def test_operator_wins_over_autonomy():
    a = Arbiter()
    a.auto(0.3, 0.1, 0.0)
    assert a.output(0.1) == (0.3, 0.1) and a.source == "otonom"
    a.manual(-0.1, 0.0, 0.2)
    assert a.interrupted() == "Elle sürüşe geçildi." and a.interrupted() is None
    assert a.output(0.25) == (-0.1, 0.0) and a.source == "operatör"
    # Operatör bırakınca navigasyonun eski komutu geri gelmez
    a.manual(0.0, 0.0, 0.5)
    a.auto(0.3, 0.0, 0.6)
    assert a.output(0.65) == (0.0, 0.0)
    # Navigasyon iptali işleyip sustuktan sonra yeni hedef yeniden sürer
    a.auto(0.0, 0.0, 0.9)
    assert a.output(1.3) == (0.0, 0.0)
    a.auto(0.2, 0.0, 1.4)
    assert a.output(1.45) == (0.2, 0.0) and a.interrupted() is None


def test_commands_expire():
    a = Arbiter()
    a.manual(0.3, 0.0, 0.0)
    assert a.output(0.4)[0] == 0.3
    assert a.output(0.55) == (0.0, 0.0) and a.source == "boşta"


def test_single_stop_ends_autonomy():
    a = Arbiter()
    a.auto(0.3, 0.0, 0.0)
    a.manual(0.0, 0.0, 0.1)
    assert "durdurdu" in a.interrupted() and a.output(0.15) == (0.0, 0.0)


def test_estop_and_tilt():
    a = Arbiter()
    a.auto(0.3, 0.0, 0.0)
    assert a.output(0.1, stopped=True) == (0.0, 0.0) and "Acil" in a.interrupted()
    a = Arbiter()
    a.auto(0.3, 0.0, 0.0)
    assert a.output(0.1, tilt=30) == (0.0, 0.0) and "Eğim" in a.interrupted()
    a = Arbiter()
    a.manual(0.3, 0.0, 0.0)  # operatör eğimden çıkabilmeli
    assert a.output(0.1, tilt=30) == (0.3, 0.0)


def test_link_loss():
    a = Arbiter()
    a.auto(0.2, 0.0, 100.0)
    assert a.output(100.1) == (0.2, 0.0)  # platform hiç bağlanmadıysa denetlenmez
    a.link(True, 101.0)
    for t in np.arange(101, 105.9, 0.1):
        a.auto(0.2, 0.0, t)
        assert a.output(t + 0.01) == (0.2, 0.0)
    a.auto(0.2, 0.0, 106.1)
    assert a.output(106.15) == (0.0, 0.0) and "koptu" in a.interrupted()
    a.link(True, 110.0)
    a.auto(0.0, 0.0, 110.0)
    a.output(110.7)
    a.auto(0.2, 0.0, 111.0)
    assert a.output(111.1) == (0.2, 0.0)
    a.link(False, 111.2)
    assert "kapattı" in a.interrupted()


def test_collect_plan():
    steps = collect.plan(0.43, 0.0, 0.0, 3)
    ids = [s.id for s in steps]
    assert ids == ["hover", "spin", "drill", "clear", "touch", "grip", "lift", "carry", "deposit", "home"]
    by = {s.id: s for s in steps}
    q = lambda s: [by[s].joints[i] for i in collect.ARM_IDS]  # noqa: E731
    assert forward(q("touch"))["tip"] == pytest.approx((0.43, 0.0, collect.PICK_HEIGHT), abs=1e-6)
    assert forward(q("carry"))["tip"] == pytest.approx(DROP, abs=1e-6)
    assert by["hover"].joints["karusel"] == 120 and [s.id for s in steps if s.drill] == ["drill", "clear"]
    # Matkabın ucu hedefin üstünde, 3 cm derinde
    j = np.radians(q("drill"))
    tip = np.array(forward(q("drill"))["tip"])
    off = SPEC["geometry"]["drill"]
    bit = tip + [off["z"] * math.cos(j[0]) - off["y"] * math.sin(j[0]), off["z"] * math.sin(j[0]) + off["y"] * math.cos(j[0]), 0]
    assert bit == pytest.approx((0.43, 0.0, -0.03), abs=1e-4)
    assert len(collect.plan(0.56, 0.0, 0.0, 1, drill=False)) == 7
    with pytest.raises(Unreachable):
        collect.plan(1.4, 0.0, 0.0, 1)


def render(x_eye: float, box: float, f: float = 640.0, size=(1280, 720), height: float = 0.95) -> np.ndarray:
    """Desenli zemin, 2 m ötede desenli kutu ve arkada duvar. Kamera ileri bakar, 20° aşağı eğiktir."""
    w, h = size
    u, v = np.meshgrid(np.arange(w), np.arange(h))
    t = math.radians(20)
    dx, dy = (u - w / 2) / f, (v - h / 2) / f
    fwd, down = math.cos(t) - dy * math.sin(t), math.sin(t) + dy * math.cos(t)  # dünya: ileri, aşağı, sağ
    best = np.full((h, w), np.inf)
    tex = np.zeros((h, w))
    rng = np.random.default_rng(1)
    noise = np.clip(cv2.GaussianBlur(rng.uniform(0, 255, (512, 512)), (0, 0), 1.2) * 2.2 - 150, 0, 255)

    def paint(k, a, b):
        nonlocal best, tex
        ok = (k > 0) & (k < best)
        val = noise[(a * 90).astype(int) % 512, (b * 90).astype(int) % 512]
        best, tex = np.where(ok, k, best), np.where(ok, val, tex)

    with np.errstate(divide="ignore", invalid="ignore"):
        k = height / down
        paint(np.where(down > 0, k, np.inf), np.nan_to_num(k * fwd), np.nan_to_num(x_eye + k * dx))
        k = 6.0 / fwd
        paint(k, k * down, x_eye + k * dx)
        k = box / fwd
        side, drop = x_eye + k * dx, k * down
        k = np.where((np.abs(side) < 0.3) & (drop > height - 0.4) & (drop < height), k, np.inf)
        paint(k, np.nan_to_num(drop), np.nan_to_num(side))
    return tex.astype(np.uint8)


def test_stereo_sees_low_box():
    k = np.array([[640.0, 0, 640], [0, 640.0, 360], [0, 0, 1]])
    left = Calibration(1280, 720, k, np.zeros(5), np.eye(3), np.hstack([k, np.zeros((3, 1))]))
    right = Calibration(1280, 720, k, np.zeros(5), np.eye(3), np.hstack([k, np.array([[-640.0 * 0.06], [0], [0]])]))
    s = Stereo(left, right)
    d = s.depth(render(-0.03, 2.0), render(0.03, 2.0))
    p = cloud(d, s.f, s.c)
    t = math.radians(20)
    # Optik eksenden gövde eksenine: kamera x=0,2, z=0,95
    body = np.column_stack([0.2 + p[:, 2] * math.cos(t) - p[:, 1] * math.sin(t), -p[:, 0] + 0.03, 0.95 - p[:, 2] * math.sin(t) - p[:, 1] * math.cos(t)])
    r = scan(body)
    ahead = r[BINS // 2 - 5 : BINS // 2 + 5]
    assert np.all(np.abs(ahead - 2.2) < 0.1)  # kılavuz: 2 m'deki kutu 1,9-2,1 m okunur
    side = r[BINS // 2 + 20 : BINS // 2 + 30]
    assert np.isinf(side).mean() > 0.8  # kutunun yanında zemin görünür
    assert np.isnan(r[:90]).all()  # arkaya bakılmıyor


def test_rover_does_not_see_itself():
    """Numuneye yaklaşırken aşağı bakan kamera kolu da görür; kol engel sayılırsa rover kendini durdurur."""
    rng = np.random.default_rng(1)
    arm = np.column_stack([rng.uniform(0.2, 0.64, 400), rng.uniform(-0.1, 0.15, 400), rng.uniform(0.2, 0.9, 400)])
    ground = np.column_stack([rng.uniform(0.7, 1.4, 3000), rng.uniform(-0.3, 0.3, 3000), np.zeros(3000)])
    ahead = scan(np.vstack([arm, ground]).astype(np.float32))[BINS // 2 - 5 : BINS // 2 + 5]
    assert np.isinf(ahead).all()
    box = np.column_stack([np.full(400, 0.8), rng.uniform(-0.2, 0.2, 400), rng.uniform(0, 0.4, 400)])
    ahead = scan(np.vstack([arm, box]).astype(np.float32))[BINS // 2 - 5 : BINS // 2 + 5]
    assert np.allclose(ahead, 0.8, atol=0.03)


def test_scan_ignores_specks():
    pts = np.array([[1.0, 0.0, 0.5]] * 3 + [[1.5, 0.001 * i, 0.0] for i in range(20)], dtype=np.float32)
    assert np.isinf(scan(pts)[BINS // 2])
    assert np.isnan(scan(np.zeros((0, 3), dtype=np.float32))).all()
