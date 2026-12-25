"""URDF, tek ölçü kaynağı olan rover_spec.json ile aynı rover'ı anlatmalı."""

import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest

from igdir.core.arm import forward
from igdir.core.spec import MASS, SPEC, WHEEL_NAMES
from igdir.robot import urdf

ROOT = Path(__file__).resolve().parents[2]


def rot(rpy) -> np.ndarray:
    r, p, y = rpy
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    return np.array([[cy * cp, cy * sp * sr - sy * cr, cy * sp * cr + sy * sr], [sy * cp, sy * sp * sr + cy * cr, sy * sp * cr - cy * sr], [-sp, cp * sr, cp * cr]])


class Model:
    def __init__(self, text: str) -> None:
        self.xml = ET.fromstring(text)
        self.joints = {j.get("name"): j for j in self.xml.findall("joint")}
        self.links = {l.get("name"): l for l in self.xml.findall("link")}
        self.up = {j.find("child").get("link"): j for j in self.joints.values()}

    def pose(self, link: str, q: dict[str, float] | None = None) -> np.ndarray:
        """Bağlantının base_footprint eksenindeki 4x4 dönüşümü."""
        out = np.eye(4)
        while link != "base_footprint":
            j = self.up[link]
            o = j.find("origin")
            t = np.eye(4)
            if o is not None:
                t[:3, 3] = [float(v) for v in (o.get("xyz") or "0 0 0").split()]
                t[:3, :3] = rot([float(v) for v in (o.get("rpy") or "0 0 0").split()])
            a = (q or {}).get(j.get("name"), 0.0)
            if a and j.get("type") in ("revolute", "continuous"):
                ax = np.array([float(v) for v in j.find("axis").get("xyz").split()])
                k = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
                m = np.eye(4)
                m[:3, :3] = np.eye(3) + math.sin(a) * k + (1 - math.cos(a)) * k @ k
                t = t @ m
            out = t @ out
            link = j.find("parent").get("link")
        return out


@pytest.fixture(scope="module", params=[False, True], ids=["rover", "gazebo"])
def model(request) -> Model:
    return Model(urdf.build(sim=request.param))


def test_tree(model):
    roots = [n for n in model.links if n not in model.up]
    assert roots == ["base_footprint"]
    assert len(model.links) == len(model.joints) + 1


def test_mass(model):
    total = sum(float(m.get("value")) for m in model.xml.iter("mass"))
    assert total == pytest.approx(MASS, rel=0.02)
    for l in model.xml.iter("inertia"):
        i = np.array([[float(l.get(a)) for a in r] for r in (("ixx", "ixy", "ixz"), ("ixy", "iyy", "iyz"), ("ixz", "iyz", "izz"))])
        e = np.linalg.eigvalsh(i)
        assert e[0] > 0 and e[0] + e[1] >= e[2] * 0.999


def test_wheels(model):
    for i, n in enumerate(WHEEL_NAMES):
        p = model.pose(f"teker_{n}_link")[:3, 3]
        assert p == pytest.approx([(0.36, 0.0, -0.36)[i % 3], 0.31 if i < 3 else -0.31, 0.10], abs=1e-6)


def test_arm_matches_kinematics(model):
    for q in ([0, 60, -77.5, 0, 0], [30, 90, -120, -45, 20], SPEC["arm"] and [j["home"] for j in SPEC["arm"]["joints"]]):
        rad = {f"kol_j{i + 1}": math.radians(a) for i, a in enumerate(q)}
        assert model.pose("uc_link", rad)[:3, 3] == pytest.approx(forward(q)["tip"], abs=1e-6)


def test_joint_limits(model):
    for i, j in enumerate(SPEC["arm"]["joints"]):
        l = model.joints[f"kol_j{i + 1}"].find("limit")
        assert (float(l.get("lower")), float(l.get("upper"))) == pytest.approx((math.radians(j["min"]), math.radians(j["max"])), abs=1e-3)


def test_sensor_frames(model):
    g = SPEC["geometry"]
    assert model.pose("lidar_link")[:3, 3] == pytest.approx([g["lidar"]["x"], g["lidar"]["y"], g["lidar"]["z"]], abs=1e-6)
    front = model.pose("kamera_on_optik")
    tilt = math.radians(g["front_camera"]["tilt_deg"])
    assert front[:3, 2] == pytest.approx([math.cos(tilt), 0, math.sin(tilt)], abs=1e-4)
    left, right = (model.pose(f"stereo_{s}_optik")[:3, 3] for s in ("sol", "sag"))
    assert left - right == pytest.approx([0, g["stereo"]["baseline"], 0], abs=1e-6)
    up = model.pose("stereo_sol_optik", {"mast_tilt": 0.5})
    assert up[2, 2] == pytest.approx(math.sin(0.5), abs=1e-4)  # pozitif eğim yukarı bakar


def test_rocker_mirrors():
    m = Model(urdf.build())
    mimic = m.joints["rocker_sag"].find("mimic")
    assert mimic.get("joint") == "rocker_sol" and float(mimic.get("multiplier")) == -1
    # Gazebo'nun fizik motoru taklit eklemini desteklemez, diferansiyeli iki eş yay karşılar
    s = Model(urdf.build(sim=True))
    assert s.xml.find(".//mimic") is None
    k = [float(e.find("springStiffness").text) for e in s.xml.findall("gazebo") if e.find("springStiffness") is not None]
    assert len(k) == 2 and k[0] == k[1] > 0


def test_meshes_exist(model):
    names = {m.get("filename") for m in model.xml.iter("mesh")}
    assert names
    for n in names:
        assert n.startswith("package://igdir_description/meshes/")
        assert (ROOT / "ros2_ws/src" / n.removeprefix("package://")).is_file(), n


def test_published_copy_is_current():
    """RViz ve başka araçların doğrudan okuduğu dosya üretilenle aynı olmalı."""
    f = ROOT / "ros2_ws/src/igdir_description/urdf/igdir_explorer.urdf"
    if not f.exists():
        pytest.skip("URDF kopyası yok")
    assert f.read_text() == urdf.build(), "Yenileyin: python -m igdir.robot.urdf > ros2_ws/src/igdir_description/urdf/igdir_explorer.urdf"
