"""Numune taşı bulucu ve MJPEG kareleri. Görüntüler çizilir, kamera gerekmez."""

from __future__ import annotations

import math

import cv2
import numpy as np
import pytest

from igdir.robot import depth
from igdir.robot.mjpeg import complete
from igdir.robot.stones import find_stones

W, H, F = 640, 360, 420.0
GROUND = (74, 103, 162)  # BGR, kızıl zemin


def eye(height: float = 0.95, tilt: float = -30.0) -> np.ndarray:
    """Öne ve aşağı bakan kameranın optik ekseninden gövdeye dönüşüm."""
    a = math.radians(-tilt)
    m = np.eye(4)
    m[:3, 0] = 0, -1, 0  # görüntüde sağ
    m[:3, 1] = -math.sin(a), 0, -math.cos(a)  # görüntüde aşağı
    m[:3, 2] = math.cos(a), 0, -math.sin(a)  # bakış
    m[:3, 3] = 0.2, -0.1, height
    return m


def scene(stones: list[tuple[float, float, float, tuple[int, int, int]]], light: float = 1.0, noise: float = 4.0) -> np.ndarray:
    """Zemindeki küreler kameradan göründüğü gibi çizilir."""
    rng = np.random.default_rng(3)
    img = np.full((H, W, 3), GROUND, np.float32)
    back = np.linalg.inv(eye())
    for x, y, size, color in stones:
        p = back @ (x, y, size / 2, 1.0)
        u, v, r = F * p[0] / p[2] + W / 2, F * p[1] / p[2] + H / 2, F * size / 2 / p[2]
        cv2.circle(img, (round(u), round(v)), max(round(r), 1), color, -1, cv2.LINE_AA)
    shade = np.linspace(1.0, 0.65, W)[None, :, None]  # yandan gelen ışık
    return np.clip(img * shade * light + rng.normal(0, noise, img.shape), 0, 255).astype(np.uint8)


BLUE, YELLOW, WHITE = (208, 111, 47), (26, 194, 232), (238, 242, 242)


def test_stones_are_found_where_they_lie():
    want = [(1.1, 0.2, 0.06, BLUE), (1.6, -0.4, 0.06, YELLOW), (1.25, -0.25, 0.05, WHITE)]
    got = find_stones(scene(want), F, (W / 2, H / 2), eye())
    assert len(got) == 3
    for x, y, size, _ in want:
        s = min(got, key=lambda s: math.hypot(s.x - x, s.y - y))
        assert math.hypot(s.x - x, s.y - y) < 0.03
        assert s.size == pytest.approx(size, abs=0.02)


@pytest.mark.parametrize("light", [0.5, 1.4])
def test_brightness_does_not_matter(light):
    got = find_stones(scene([(1.2, 0.0, 0.06, BLUE)], light), F, (W / 2, H / 2), eye())
    assert len(got) == 1 and abs(got[0].x - 1.2) < 0.03


def test_bare_ground_and_big_things_are_not_stones():
    assert find_stones(scene([]), F, (W / 2, H / 2), eye()) == []
    assert find_stones(scene([(1.5, 0.0, 0.5, BLUE)]), F, (W / 2, H / 2), eye()) == []


def test_view_without_ground():
    up = eye(tilt=40)
    assert find_stones(scene([]), F, (W / 2, H / 2), up) == []


def test_missing_huffman_tables_are_added():
    """Bazı UVC kameralar tabloları göndermez. Tarayıcı ve OpenCV böyle kareyi açamaz."""
    image = scene([(1.2, 0.0, 0.1, BLUE)])
    jpg = cv2.imencode(".jpg", image)[1].tobytes()
    assert complete(jpg) == jpg
    bare, i = jpg[:2], 2
    while jpg[i + 1] != 0xDA:
        n = 2 + int.from_bytes(jpg[i + 2 : i + 4], "big")
        if jpg[i + 1] != 0xC4:
            bare += jpg[i : i + n]
        i += n
    bare += jpg[i:]
    fixed = cv2.imdecode(np.frombuffer(complete(bare), np.uint8), cv2.IMREAD_COLOR)
    assert fixed is not None and np.abs(fixed.astype(int) - image).mean() < 6


def test_calibration_survives_the_file(tmp_path):
    k = np.array([[700.0, 0, 640], [0, 701, 360], [0, 0, 1]])
    p = np.hstack([k, [[-42.0], [0], [0]]])
    pair = {"left": depth.Calibration(1280, 720, k, np.array([-0.3, 0.1, 0, 0, 0]), np.eye(3), np.hstack([k, np.zeros((3, 1))])), "right": depth.Calibration(1280, 720, k, np.zeros(5), np.eye(3), p)}
    path = tmp_path / "ayar" / "stereo.yaml"
    assert depth.load_calibration(path) is None
    depth.save_calibration(pair, path)
    back = depth.load_calibration(path)
    assert back is not None
    for eye_, c in pair.items():
        assert (back[eye_].width, back[eye_].height) == (1280, 720)
        for name in "kdrp":
            assert np.allclose(getattr(back[eye_], name), getattr(c, name))
    assert depth.Stereo(back["left"], back["right"]).baseline == pytest.approx(0.06, abs=1e-3)
