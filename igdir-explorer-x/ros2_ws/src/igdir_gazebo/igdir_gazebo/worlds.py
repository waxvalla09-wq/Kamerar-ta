"""Gazebo dünyaları.

  saha  kılavuzun 15. ve 16. adımındaki deneme alanı: 10 x 10 m, duvarlar, kutular ve dört renkli numune taşı
  mars  platformun simülasyonundaki arazinin aynısı (`igdir.core.world`), üçgen ağ olarak

    python3 -m igdir_gazebo.worlds saha > saha.sdf
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

from igdir.core.spec import SPEC
from igdir.core.world import GRAVITY, World, WorldParams

#: Numune taşları: ad, tür, x, y (m), renk. Görev denemesinde hedef olarak bu yerler girilir.
STONES = [("A", "hematit", 2.4, 2.4, "#b0261c"), ("B", "kil", 6.2, 1.8, "#2f6fd0"), ("C", "sulfat", 3.0, -2.8, "#e8c21a"), ("D", "karbonat", 6.6, -2.6, "#f2f2ee")]
#: Kutular: x, y, genişlik x, genişlik y, yükseklik (m). İkincisi LiDAR düzleminin altında kalır.
BOXES = [(3.4, 0.5, 0.6, 0.6, 0.9), (4.9, -0.9, 0.5, 0.7, 0.35), (4.6, 3.2, 1.0, 0.4, 0.8)]
FIELD = (-1.5, 8.5, -5.0, 5.0)
STONE = (0.025, 0.022, 0.024)  # numune taşı (m), Ø31 mm'lik tüpe sığar
GROUND, WALL, CRATE = "#a2674a", "#8d8f93", "#6f5a3c"


def rgb(color: str) -> str:
    return " ".join(f"{int(color[i : i + 2], 16) / 255:.3f}" for i in (1, 3, 5)) + " 1"


def material(color: str) -> str:
    return f"<material><ambient>{rgb(color)}</ambient><diffuse>{rgb(color)}</diffuse><specular>0.1 0.1 0.1 1</specular></material>"


def body(name: str, pose: str, shape: str, color: str, static: bool = True, mass: float = 0.0, friction: float = 1.0) -> str:
    inertia = f"<inertial><mass>{mass}</mass><inertia><ixx>{mass * 4e-4:.3g}</ixx><iyy>{mass * 4e-4:.3g}</iyy><izz>{mass * 4e-4:.3g}</izz></inertia></inertial>" if mass else ""
    return f"""
    <model name="{name}">
      <static>{str(static).lower()}</static>
      <pose>{pose}</pose>
      <link name="govde">{inertia}
        <collision name="temas"><geometry>{shape}</geometry><surface><friction><ode><mu>{friction}</mu><mu2>{friction}</mu2></ode></friction></surface></collision>
        <visual name="gorunum"><geometry>{shape}</geometry>{material(color)}</visual>
      </link>
    </model>"""


def box(x: float, y: float, z: float) -> str:
    return f"<box><size>{x:.3f} {y:.3f} {z:.3f}</size></box>"


def stone(name: str, x: float, y: float, z: float, color: str) -> str:
    """Taş durağandır: yerinden yalnız tutucu alır, onu da `stones.py` taşır."""
    return body(f"numune_{name}", f"{x:.3f} {y:.3f} {z + STONE[2] / 2:.3f} 0 0 0.4", box(*STONE), color)


def world(name: str, models: str, gravity: float, sky: str) -> str:
    """Ortak kısım: fizik, sensörler, ışık. Zemin düzlem değil kutudur, tekerlerin tek yanlı basamakta teması böyle doğru çıkar."""
    s = SPEC["site"]
    return f"""<?xml version="1.0"?>
<sdf version="1.9">
  <world name="{name}">
    <physics name="adim" type="dart">
      <max_step_size>0.004</max_step_size>
      <real_time_factor>1</real_time_factor>
      <dart><collision_detector>bullet</collision_detector></dart>
    </physics>
    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics"/>
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands"/>
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster"/>
    <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors"><render_engine>ogre2</render_engine></plugin>
    <plugin filename="gz-sim-imu-system" name="gz::sim::systems::Imu"/>
    <plugin filename="gz-sim-navsat-system" name="gz::sim::systems::NavSat"/>
    <gravity>0 0 -{gravity}</gravity>
    <spherical_coordinates>
      <surface_model>EARTH_WGS84</surface_model>
      <world_frame_orientation>ENU</world_frame_orientation>
      <latitude_deg>{s["lat"]}</latitude_deg>
      <longitude_deg>{s["lon"]}</longitude_deg>
      <elevation>{s["alt"]}</elevation>
      <heading_deg>0</heading_deg>
    </spherical_coordinates>
    <scene><ambient>0.5 0.5 0.5 1</ambient><background>{rgb(sky)}</background><shadows>false</shadows><grid>false</grid></scene>
    <light type="directional" name="gunes">
      <cast_shadows>false</cast_shadows>
      <pose>0 0 10 0 0 0</pose>
      <diffuse>0.9 0.9 0.9 1</diffuse>
      <specular>0.1 0.1 0.1 1</specular>
      <direction>-0.4 0.25 -0.9</direction>
    </light>{models}
  </world>
</sdf>
"""


def saha() -> str:
    x0, x1, y0, y1 = FIELD
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    out = [body("zemin", f"{cx} {cy} -0.5 0 0 0", box(w + 4, h + 4, 1), GROUND)]
    for name, x, y, sx, sy in (("on", x1, cy, 0.1, h), ("arka", x0, cy, 0.1, h), ("sol", cx, y1, w, 0.1), ("sag", cx, y0, w, 0.1)):
        out.append(body(f"duvar_{name}", f"{x} {y} 0.5 0 0 0", box(sx, sy, 1.0), WALL))
    for i, (x, y, sx, sy, sz) in enumerate(BOXES, 1):
        out.append(body(f"kutu_{i}", f"{x} {y} {sz / 2} 0 0 0", box(sx, sy, sz), CRATE))
    out += [stone(n, x, y, 0.0, c) for n, _, x, y, c in STONES]
    return world("saha", "".join(out), GRAVITY["earth"], "#9fb4c8")


def places(name: str) -> dict[str, tuple[float, float, float]]:
    """Dünyadaki numune taşları: ad ve zemindeki yer."""
    if name == "saha":
        return {n: (x, y, 0.0) for n, _, x, y, _ in STONES}
    w = World(WorldParams())
    return {s.id: (s.x, s.y, float(w.height(s.x, s.y))) for s in w.samples}


def start_height(name: str) -> float:
    """Rover'ın bırakılacağı noktada zeminin yüksekliği."""
    if name == "saha":
        return 0.0
    r = np.linspace(-0.5, 0.5, 5)
    return float(np.max(World(WorldParams()).height(*np.meshgrid(r, r))))


def mars(out: Path) -> str:
    """Platformdaki varsayılan arazi. Ağ dosyası `out` klasörüne yazılır."""
    w = World(WorldParams())
    half, step = w.half, 0.5
    n = int(2 * half / step) + 1
    axis = np.linspace(-half, half, n)
    gx, gy = np.meshgrid(axis, axis)
    gz = w.height(gx, gy)
    dy, dx = np.gradient(gz, axis, axis)
    mesh = out / "arazi.obj"
    with mesh.open("w") as f:
        for x, y, z in zip(gx.ravel(), gy.ravel(), gz.ravel()):
            f.write(f"v {x:.3f} {y:.3f} {z:.4f}\n")
        # Gazebo'nun fizik motoru yüzey normali olmayan ağda çöker
        for a, b in zip(dx.ravel(), dy.ravel()):
            k = 1 / math.sqrt(a * a + b * b + 1)
            f.write(f"vn {-a * k:.4f} {-b * k:.4f} {k:.4f}\n")
        for j in range(n - 1):
            for i in range(n - 1):
                a = j * n + i + 1
                for tri in ((a, a + 1, a + n + 1), (a, a + n + 1, a + n)):
                    f.write("f " + " ".join(f"{v}//{v}" for v in tri) + "\n")
    shape = f"<mesh><uri>file://{mesh}</uri></mesh>"
    parts = [body("arazi", "0 0 0 0 0 0", shape, GROUND)]
    big = w.rocks[np.argsort(-w.rocks["r"])][:160]
    for i, r in enumerate(big):
        x, y, rr = float(r["x"]), float(r["y"]), float(r["r"])
        parts.append(body(f"kaya_{i}", f"{x:.2f} {y:.2f} {float(w.height(x, y)):.3f} 0 0 0", f"<sphere><radius>{rr:.3f}</radius></sphere>", "#6e4a3a"))
    parts += [stone(s.id, s.x, s.y, float(w.height(s.x, s.y)), "#2f6fd0") for s in w.samples]
    return world("mars", "".join(parts), GRAVITY["mars"], "#c9a184")


if __name__ == "__main__":
    print(saha() if sys.argv[1:] != ["mars"] else mars(Path.cwd()), end="")
