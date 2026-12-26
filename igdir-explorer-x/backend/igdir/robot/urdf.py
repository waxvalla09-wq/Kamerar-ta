"""Rover'ın URDF modeli. Ölçüler `rover_spec.json`dan, kalibrasyon değerleri `rover.yaml`dan gelir.

Eksenler REP-103'e uyar: x ileri, y sol, z yukarı. `base_footprint` tekerlerin bastığı düzlemde, `base_link` rocker
mili yüksekliğindedir. `sim=True`, aynı modele Gazebo sensörlerini ve eklem sürücülerini ekler.

    python3 -m igdir.robot.urdf > rover.urdf
"""

from __future__ import annotations

import math
from typing import Any
from xml.sax.saxutils import quoteattr

from ..core.spec import MASS, SPEC, TRACK, WHEEL_NAMES
from .config import Config, load

G = SPEC["geometry"]
PIVOT = G["rocker_pivot"]["z"]
BOGIE = G["bogie_pivot"]
WHEEL_X = [G["wheel_x"][k] for k in ("front", "middle", "rear")] * 2
ROCKER_Y, BOGIE_Y = 0.2065, 0.2415
MESH = "package://igdir_description/meshes"
ROCKER_SPRING = 90.0  # Nm/rad
ROCKER_LOAD = 1.95  # gövdenin ağırlık merkezi rocker ekseninin önündedir, yaylar bu momenti karşılayacak kadar kurulur (Nm)
OPTICAL = (-math.pi / 2, 0.0, -math.pi / 2)
JOINTS = {j["joint"]: j for j in SPEC["servos"]["joints"]}
#: Halka kütleleri (kg). Gövde, toplam kütleden kalanı alır.
LINK_MASS = {"rocker": 1.10, "bogie": 0.85, "teker": 0.38, "direk_donus": 0.10, "direk_egim": 0.15, "karusel": 0.20, "kol_1": 0.50, "kol_2": 0.47, "kol_3": 0.24, "kol_4": 0.05, "kol_5": 0.28, "parmak": 0.01}


def fmt(v: float) -> str:
    return f"{v:.5g}" if abs(v) > 1e-9 else "0"


def vec(v: Any) -> str:
    return " ".join(fmt(x) for x in v)


def el(tag: str, *children: str, **attrs: Any) -> str:
    """XML öğesi. Alt öğeler iki boşluk içeri kayar."""
    a = "".join(f" {k}={quoteattr(vec(v) if isinstance(v, (tuple, list)) else fmt(v) if isinstance(v, float) else str(v))}" for k, v in attrs.items())
    body = [c for c in children if c]
    if not body:
        return f"<{tag}{a}/>"
    if len(body) == 1 and not body[0].startswith("<"):
        return f"<{tag}{a}>{body[0]}</{tag}>"
    inner = "\n".join("  " + line for c in body for line in c.split("\n"))
    return f"<{tag}{a}>\n{inner}\n</{tag}>"


def tags(**kw: Any) -> str:
    """SDF tarzı yalın öğeler: ad=değer."""
    return "\n".join(el(k, v if isinstance(v, str) else vec(v) if isinstance(v, (tuple, list)) else fmt(float(v))) for k, v in kw.items())


def origin(xyz: Any = (0, 0, 0), rpy: Any = (0, 0, 0)) -> str:
    return el("origin", xyz=tuple(xyz), rpy=tuple(rpy))


def inertial(mass: float, size: tuple[float, float, float], at: Any = (0, 0, 0)) -> str:
    """Dolu kutu yaklaşımı. Silindir teker için kutu, eş atalet verecek boyda seçilir."""
    x, y, z = size
    k = mass / 12
    return el("inertial", origin(at), el("mass", value=float(mass)), el("inertia", ixx=k * (y * y + z * z), ixy=0.0, ixz=0.0, iyy=k * (x * x + z * z), iyz=0.0, izz=k * (x * x + y * y)))


def link(name: str, mesh: str | None = None, mass: float = 0.0, size: Any = None, com: Any = (0, 0, 0), shift: Any = (0, 0, 0), solid: str = "") -> str:
    return el(
        "link",
        inertial(mass, size, com) if mass else "",
        el("visual", origin(shift), el("geometry", el("mesh", filename=f"{MESH}/{mesh}.glb"))) if mesh else "",
        solid,
        name=name,
    )


def solid(shape: str, at: Any = (0, 0, 0), rpy: Any = (0, 0, 0)) -> str:
    return el("collision", origin(at, rpy), el("geometry", shape))


def joint(name: str, kind: str, parent: str, child: str, at: Any = (0, 0, 0), rpy: Any = (0, 0, 0), axis: Any = None, *extra: str) -> str:
    return el("joint", origin(at, rpy), el("parent", link=parent), el("child", link=child), el("axis", xyz=axis) if axis else "", *extra, name=name, type=kind)


def servo(name: str, parent: str, child: str, at: Any, axis: Any, lo: float, hi: float, effort: float) -> str:
    limit = el("limit", lower=math.radians(lo), upper=math.radians(hi), effort=effort, velocity=math.radians(JOINTS[name]["speed"]))
    return joint(name, "revolute", parent, child, at, (0, 0, 0), axis, limit, el("dynamics", damping=0.2, friction=0.05))


def frame(name: str, parent: str, at: Any, rpy: Any = (0, 0, 0)) -> list[str]:
    return [el("link", name=name), joint(f"{name}_baglantisi", "fixed", parent, name, at, rpy)]


def body() -> list[str]:
    moving = LINK_MASS
    rest = MASS - 2 * (moving["rocker"] + moving["bogie"] + moving["parmak"]) - 6 * moving["teker"] - sum(moving[k] for k in ("direk_donus", "direk_egim", "karusel", "kol_1", "kol_2", "kol_3", "kol_4", "kol_5"))
    b, m = G["body"], G["mast"]
    shell = solid(el("box", size=(b["length"], b["width"], b["height"])), (0, 0, b["bottom"] + b["height"] / 2 - PIVOT))
    top = b["bottom"] + b["height"]
    mast = solid(el("cylinder", radius=0.03, length=m["pan_z"] - top), (m["x"], m["y"], (m["pan_z"] + top) / 2 - PIVOT))
    return [
        el("link", name="base_footprint"),
        joint("base_joint", "fixed", "base_footprint", "base_link", (0, 0, PIVOT)),
        # Ağırlık merkezi: batarya arkada ve altta, direk ile kol önde ve üstte
        link("base_link", "govde", rest, (0.5, 0.33, 0.2), (0.0, 0.0, 0.0), solid=f"{shell}\n{mast}"),
    ]


def suspension(sim: bool) -> list[str]:
    out: list[str] = []
    r, w = SPEC["wheel"]["radius"], SPEC["wheel"]["width"]
    # Eksen boyunca atalet m·r²/2, kutu yaklaşımında 2r·√(3/4) kenarla tutar
    side = 2 * r * math.sqrt(0.75)
    for i, name in enumerate(("sol", "sag")):
        s = 1 if i == 0 else -1
        free = el("limit", lower=-0.6, upper=0.6, effort=1000.0, velocity=10.0)
        ry, by = s * ROCKER_Y, s * BOGIE_Y
        # Diferansiyel iki rocker'ı zıt yönde bağlar: gövde, iki yanın ortalama eğiminde kalır
        mimic = el("mimic", joint="rocker_sol", multiplier=-1.0, offset=0.0) if i and not sim else ""
        out += [
            joint(f"rocker_{name}", "revolute", "base_link", f"rocker_{name}_link", (0, ry, 0), (0, 0, 0), (0, 1, 0), free, el("dynamics", damping=0.5, friction=0.1), mimic),
            link(f"rocker_{name}_link", f"rocker_{name}", LINK_MASS["rocker"], (0.45, 0.06, 0.2), (0.14, s * 0.05, -0.08), (0, -ry, 0)),
            joint(f"bogie_{name}", "revolute", f"rocker_{name}_link", f"bogie_{name}_link", (BOGIE["x"], by - ry, BOGIE["z"] - PIVOT), (0, 0, 0), (0, 1, 0), free, el("dynamics", damping=0.2, friction=0.05)),
            link(f"bogie_{name}_link", f"bogie_{name}", LINK_MASS["bogie"], (0.38, 0.06, 0.12), (0, s * 0.03, -0.08), (0, -by, 0)),
        ]
        for k in range(3):
            j = i * 3 + k
            parent, px, py, pz = (f"rocker_{name}_link", 0.0, ry, PIVOT) if k == 0 else (f"bogie_{name}_link", BOGIE["x"], by, BOGIE["z"])
            tire = solid(el("cylinder", radius=r, length=w), rpy=(math.pi / 2, 0, 0))
            out += [
                joint(f"teker_{WHEEL_NAMES[j]}", "continuous", parent, f"teker_{WHEEL_NAMES[j]}_link", (WHEEL_X[j] - px, s * TRACK / 2 - py, r - pz), (0, 0, 0), (0, 1, 0), el("limit", effort=3.3, velocity=12.0), el("dynamics", damping=0.02, friction=0.0)),
                link(f"teker_{WHEEL_NAMES[j]}_link", f"teker_{name}", LINK_MASS["teker"], (side, w, side), solid=tire),
            ]
    return out


def arm(sim: bool) -> list[str]:
    a, base, L = SPEC["arm"], G["arm_base"], SPEC["arm"]["links"]
    lim = [(j["min"], j["max"]) for j in a["joints"]]
    up = (0, -1, 0)  # açı artınca halka yukarı kalkar
    claw = JOINTS["kol_tutucu"]["claw"]
    half = a["gripper"]["max_mm"] / 2000
    out = [
        servo("kol_j1", "base_link", "kol_1_link", (base["x"], base["y"], base["z"] - PIVOT), (0, 0, 1), *lim[0], effort=5.6),
        link("kol_1_link", "kol_1", LINK_MASS["kol_1"], (0.08, 0.08, 0.09), (0, 0, 0.05)),
        servo("kol_j2", "kol_1_link", "kol_2_link", (0, 0, L["shoulder_height"]), up, *lim[1], effort=11.3),
        link("kol_2_link", "kol_2", LINK_MASS["kol_2"], (L["upper"], 0.05, 0.05), (0.2, 0, 0)),
        servo("kol_j3", "kol_2_link", "kol_3_link", (L["upper"], 0, 0), up, *lim[2], effort=5.6),
        link("kol_3_link", "kol_3", LINK_MASS["kol_3"], (L["fore"], 0.04, 0.04), (0.18, 0, 0)),
        servo("kol_j4", "kol_3_link", "kol_4_link", (L["fore"], 0, 0), up, *lim[3], effort=2.4),
        link("kol_4_link", "kol_4", LINK_MASS["kol_4"], (0.05, 0.05, 0.05)),
        servo("kol_j5", "kol_4_link", "kol_5_link", (0, 0, 0), (1, 0, 0), *lim[4], effort=0.2),
        link("kol_5_link", "kol_5", LINK_MASS["kol_5"], (0.1, 0.08, 0.06), (0.06, 0, 0)),
    ]
    # Tutucu açıklığı tek eklemdir, iki parmak yarı yarıya paylaşır. Gazebo'da iki parmak ayrı sürülür.
    if not sim:
        out += [
            joint("kol_tutucu", "prismatic", "kol_5_link", "tutucu_link", (0, 0, 0), (0, 0, 0), (0, 1, 0), el("limit", lower=0.0, upper=2 * half, effort=5.0, velocity=0.06)),
            el("link", name="tutucu_link"),
        ]
    for name, s in (("sol", 1), ("sag", -1)):
        mimic = "" if sim else el("mimic", joint="kol_tutucu", multiplier=0.5, offset=0.0)
        out += [
            joint(f"parmak_{name}", "prismatic", "kol_5_link", f"parmak_{name}_link", (0, 0, 0), (0, 0, 0), (0, s, 0), el("limit", lower=0.0, upper=half, effort=5.0, velocity=0.03), el("dynamics", damping=1.0, friction=0.1), mimic),
            link(f"parmak_{name}_link", f"parmak_{name}", LINK_MASS["parmak"], (claw["len"] / 1000, 0.01, 0.02), (0.1, 0, 0)),
        ]
    c = G["carousel"]
    top = G["body"]["bottom"] + G["body"]["height"]
    out += [
        joint("karusel", "revolute", "base_link", "karusel_link", (c["x"], c["y"], top - PIVOT), (0, 0, 0), (0, 0, 1), el("limit", lower=-math.pi, upper=math.pi, effort=1.0, velocity=math.radians(JOINTS["karusel"]["speed"])), el("dynamics", damping=0.02, friction=0.01)),
        link("karusel_link", "karusel", LINK_MASS["karusel"], (0.12, 0.12, 0.06), (0, 0, 0.04)),
        *frame("uc_link", "kol_4_link", (L["wrist"], 0, 0)),
    ]
    return out


def mast() -> list[str]:
    m, lim = G["mast"], SPEC["mast"]
    return [
        servo("mast_pan", "base_link", "direk_donus_link", (m["x"], m["y"], m["pan_z"] - PIVOT), (0, 0, 1), lim["pan"]["min"], lim["pan"]["max"], effort=1.0),
        link("direk_donus_link", "direk_donus", LINK_MASS["direk_donus"], (0.05, 0.13, 0.08), (0, 0, 0.04)),
        servo("mast_tilt", "direk_donus_link", "direk_egim_link", (0, 0, m["head_z"] - m["pan_z"]), (0, -1, 0), lim["tilt"]["min"], lim["tilt"]["max"], effort=1.0),
        link("direk_egim_link", "direk_egim", LINK_MASS["direk_egim"], (0.06, 0.1, 0.06)),
    ]


def sensors(cfg: Config) -> list[str]:
    li, im, gn, f, st, ac = (G[k] for k in ("lidar", "imu", "gnss", "front_camera", "stereo", "arm_camera"))
    out = [
        *frame("lidar_link", "base_link", (li["x"], li["y"], li["z"] - PIVOT), (0, 0, math.radians(cfg.lidar_yaw))),
        *frame("imu_link", "base_link", (im["x"], im["y"], im["z"] - PIVOT)),
        *frame("gnss_link", "base_link", (gn["x"], gn["y"], gn["z"] - PIVOT)),
        *frame("kamera_on_link", "base_link", (f["x"] + 0.016, f["y"], f["z"] - PIVOT), (0, -math.radians(f["tilt_deg"]), 0)),
        *frame("kamera_on_optik", "kamera_on_link", (0, 0, 0), OPTICAL),
        *frame("kamera_kol_link", "kol_5_link", (ac["x"], 0, ac["z"])),
        *frame("kamera_kol_optik", "kamera_kol_link", (0, 0, 0), OPTICAL),
    ]
    for name, s in (("sol", 1), ("sag", -1)):
        out += frame(f"stereo_{name}_link", "direk_egim_link", (st["forward"], s * st["baseline"] / 2, 0))
        out += frame(f"stereo_{name}_optik", f"stereo_{name}_link", (0, 0, 0), OPTICAL)
    for name, p in G["ultrasonic"].items():
        out += frame(f"ultrasonik_{name}_link", "base_link", (p[0], p[1], p[2] - PIVOT), (0, 0, 0 if p[0] > 0 else math.pi))
    return out


# ---------------------------------------------------------------- Gazebo


def _sensor(link_name: str, name: str, kind: str, rate: float, *spec: str) -> str:
    return el("gazebo", el("sensor", tags(topic=f"igdir/{name}", gz_frame_id=link_name, update_rate=rate, always_on="1", visualize="false"), *spec, name=name, type=kind), reference=link_name)


def _rays(n: int, lo: float, hi: float) -> str:
    return tags(samples=n, resolution=1.0, min_angle=lo, max_angle=hi)


def _camera(width: int, height: int, hfov: float, frame_id: str, *extra: str) -> str:
    return el("camera", tags(horizontal_fov=math.radians(hfov), optical_frame_id=frame_id), el("image", tags(width=width, height=height, format="R8G8B8")), el("clip", tags(near=0.05, far=40.0)), *extra)


def gazebo() -> list[str]:
    """Simülasyon ekleri: sensörler, altı bağımsız teker motoru ve servolar. Konu adları gz tarafındadır."""
    li = SPEC["sensors"]["lidar"]
    noise = el("noise", tags(type="gaussian", mean=0.0, stddev=li["noise"]))
    out = [
        _sensor("lidar_link", "lidar", "gpu_lidar", li["rate_hz"], el("lidar", el("scan", el("horizontal", _rays(500, -math.pi, math.pi * (1 - 2 / 500)))), el("range", tags(min=0.1, max=li["range"], resolution=0.01)), noise)),
        _sensor("imu_link", "imu", "imu", 100, ""),
        _sensor("gnss_link", "gnss", "navsat", 5, ""),
        _sensor("kamera_on_link", "kamera_on", "camera", 10, _camera(640, 360, 96, "kamera_on_optik")),
        _sensor("kamera_kol_link", "kamera_kol", "camera", 10, _camera(640, 360, 60, "kamera_kol_optik")),
        _sensor("stereo_sol_link", "derinlik", "rgbd_camera", 5, _camera(480, 270, 80, "stereo_sol_optik")),
    ]
    half = math.radians(15)
    for name in G["ultrasonic"]:
        cone = el("lidar", el("scan", el("horizontal", _rays(9, -half, half)), el("vertical", _rays(5, -half, half))), el("range", tags(min=0.05, max=SPEC["sensors"]["ultrasonic"]["range"] + 1.5, resolution=0.01)))
        out.append(_sensor(f"ultrasonik_{name}_link", f"ultrasonik_{name}", "gpu_lidar", 10, cone))
    # DART eklemleri birbirine bağlayamıyor. Eş iki yay aynı işi görür: gövdeye dış moment binmedikçe açılar zıt kalır.
    for name in ("sol", "sag"):
        out.append(el("gazebo", tags(springStiffness=ROCKER_SPRING, springReference=ROCKER_LOAD / ROCKER_SPRING), reference=f"rocker_{name}"))
    for w in WHEEL_NAMES:
        out.append(el("gazebo", tags(mu1=0.7, mu2=1.0, fdir1="0 0 1"), reference=f"teker_{w}_link"))
    plugins = [
        el("plugin", tags(joint_name=f"teker_{w}", topic=f"igdir/teker/{w}", initial_velocity=0.0), filename="gz-sim-joint-controller-system", name="gz::sim::systems::JointController") for w in WHEEL_NAMES
    ]
    home = {f"kol_{j['id']}": math.radians(j["home"]) for j in SPEC["arm"]["joints"]}
    for name in [*home, "mast_pan", "mast_tilt", "karusel", "parmak_sol", "parmak_sag"]:
        plugins.append(
            el("plugin", tags(joint_name=name, topic=f"igdir/servo/{name}", use_velocity_commands="true", cmd_max=2.0, initial_position=home.get(name, 0.0)), filename="gz-sim-joint-position-controller-system", name="gz::sim::systems::JointPositionController")
        )
    slip = [el("wheel", tags(slip_compliance_lateral=0.36, slip_compliance_longitudinal=0.36, wheel_normal_force=MASS * 9.81 / 6, wheel_radius=SPEC["wheel"]["radius"]), link_name=f"teker_{w}_link") for w in WHEEL_NAMES]
    plugins += [
        el("plugin", *slip, filename="gz-sim-wheel-slip-system", name="gz::sim::systems::WheelSlip"),
        el("plugin", tags(topic="igdir/eklemler", update_rate=50), filename="gz-sim-joint-state-publisher-system", name="gz::sim::systems::JointStatePublisher"),
        el("plugin", tags(odom_frame="world", robot_base_frame="base_footprint", odom_publish_frequency=20, odom_topic="igdir/gercek_konum", tf_topic="igdir/gercek_tf", dimensions=3), filename="gz-sim-odometry-publisher-system", name="gz::sim::systems::OdometryPublisher"),
    ]
    out.append(el("gazebo", *plugins))
    return out


def build(cfg: Config | None = None, sim: bool = False) -> str:
    cfg = cfg or load()
    parts = body() + suspension(sim) + arm(sim) + mast() + sensors(cfg) + (gazebo() if sim else [])
    return f'<?xml version="1.0"?>\n<!-- backend/igdir/robot/urdf.py üretir, elle değiştirmeyin -->\n{el("robot", *parts, name="igdir_explorer")}\n'


if __name__ == "__main__":
    import sys

    print(build(sim="--sim" in sys.argv), end="")
