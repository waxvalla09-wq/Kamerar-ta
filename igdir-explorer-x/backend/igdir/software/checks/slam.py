"""SLAM: rover deneme alanını tanımadan gezer, haritayı ve yerini yalnız odometri ile LiDAR'dan çıkarır."""

from __future__ import annotations

import math
import time

import numpy as np

from ...core.field import BOXES, FIELD, LIDAR, grid, scan
from ...core.gridworld import GridWorld
from ...core.planner import STYLE_BY_ID, CostMap, Follower
from ...core.sensors import LIDAR_RANGE
from ...core.slam import Pose, Slam, compose
from ...core.spec import LIMITS
from ...core.text import num
from ...docs import blocks as b
from ..report import Report
from ..workspace import params

DT = 0.1
SPEED = 0.3
#: Tur: alanın çevresinden ve kutuların arasından geçip başlangıca döner
STOPS = ((2.2, -2.6), (6.6, -2.2), (7.2, 1.8), (5.9, 3.9), (1.6, 3.2), (-0.3, 1.6), (0.0, 0.0))
#: Tekerlerin ölçtüğü yolun ve dönüşün gerçeğe oranı. Kayarak dönen rover'da dönüş tekerden iyi ölçülemez
LONG, TURN = 1.02, 1.04


def tour(seed: int = 3, limit_s: float = 260.0) -> dict[str, list]:
    """Rover SLAM'in bulduğu yere göre sürülür: tahmin kayarsa rover da yoldan çıkar."""
    rng = np.random.default_rng(seed)
    know = GridWorld(*_map()).knowledge()
    true: Pose = (0.0, 0.0, 0.0)
    odom: Pose = (0.0, 0.0, 0.0)
    slam = Slam(true, 24.0, 0.05)
    out: dict[str, list] = {"true": [true], "odom": [odom], "slam": [true], "ms": [], "gap": []}
    v = w = t = 0.0
    k = 0
    for stop in STOPS:
        at = slam.pose
        route = CostMap(know).tree(at[0], at[1], STYLE_BY_ID["dengeli"]).route(*stop)
        if route is None:
            break
        follower = Follower(route.points, 0.2)
        while t < limit_s:
            v_cmd, w_cmd, done = follower.command(*slam.pose, SPEED)
            if done:
                break
            v += float(np.clip(v_cmd - v, -LIMITS["max_accel"] * DT, LIMITS["max_accel"] * DT))
            w += float(np.clip(w_cmd - w, -1.6 * DT, 1.6 * DT))
            true = compose(true, (v * DT, 0.0, w * DT))
            step = (v * DT * LONG * (1 + rng.normal(0, 0.02)), 0.0, w * DT * TURN * (1 + rng.normal(0, 0.03)))
            odom = compose(odom, step)
            t += DT
            k += 1
            # Odometri her adımda, tarama saniyede üç kez işlenir
            if k % 3:
                slam.predict(odom)
            else:
                pts = scan(*true, rng)
                t0 = time.perf_counter()
                slam.update(odom, pts)
                out["ms"].append((time.perf_counter() - t0) * 1000)
                out["gap"].append(slam.residual)
            for name, pose in (("true", true), ("odom", odom), ("slam", slam.pose)):
                out[name].append(pose)
    out["map"] = slam.points()  # type: ignore[assignment]
    return out


def _map() -> tuple[np.ndarray, float, tuple[float, float]]:
    g, origin = grid()
    return g, 0.05, origin


def _error(a: Pose, c: Pose) -> float:
    return math.dist(a[:2], c[:2])


def run(r: Report) -> None:
    r.step("Rover tanımadığı alanda tur atıyor")
    d = tour()
    true, odom, slam = d["true"], d["odom"], d["slam"]
    length = sum(_error(a, c) for a, c in zip(true, true[1:]))
    drift = max(_error(a, c) for a, c in zip(true, odom))
    err = np.array([_error(a, c) for a, c in zip(true, slam)])
    yaw = max(abs(math.degrees(math.remainder(a[2] - c[2], math.tau))) for a, c in zip(true, slam))
    r.verify("Tur tamamlandı", _error(true[-1], STOPS[-1]) < 0.35, f"{num(length, 1)} m", "Rover, SLAM'in bulduğu yere göre sürüldü.")
    r.info("Yalnız odometriyle en büyük kayma", drift, "m", note="Tekerler yolu %2, dönüşü %4 fazla ölçüyor varsayıldı.")
    r.check("SLAM'in en büyük konum hatası", float(err.max()), "m", most=0.15, digits=3, note="Sınır, Nav2'nin varış payıdır.")
    r.check("SLAM'in en büyük yön hatası", yaw, "°", most=3.0, digits=1)

    r.step("Haritanın ölçüleri denetleniyor")
    pts = np.array(d["map"])
    x0, x1, y0, y1 = FIELD
    wide = _wall(pts, 0, x1, y0, y1) - _wall(pts, 0, x0, y0, y1)
    tall = _wall(pts, 1, y1, x0, x1) - _wall(pts, 1, y0, x0, x1)
    r.check("Haritada karşılıklı duvarların arası, ölçek hatası", max(abs(wide - (x1 - x0)), abs(tall - (y1 - y0))) * 100, "cm", most=5.0, digits=1, note=f"Haritada {num(wide, 2)} x {num(tall, 2)} m, gerçekte 10,00 x 10,00 m.")
    r.check("Bir taramayı işleme süresi", float(np.percentile(d["ms"], 95)), "ms", most=60.0, digits=1, note="Taramaların yüzde 95'i bu sürede bitti.")

    c = params("slam.yaml", "slam_toolbox")
    if c is None:
        r.skip("slam_toolbox ayarları", "ros2_ws klasörü bu kurulumda yok.")
    else:
        r.verify("slam_toolbox ayarı: tarama menzili LiDAR'ınki kadar", c["max_laser_range"] <= LIDAR_RANGE, f"{num(c['max_laser_range'], 0)} m")
        r.verify("slam_toolbox ayarı: harita hücresi", c["resolution"] == 0.05 and c["do_loop_closing"], f"{num(c['resolution'] * 100, 0)} cm", "Döngü kapama açık.")

    step = max(len(true) // 400, 1)
    rects = [(bx - sx / 2, by - sy / 2, sx, sy) for bx, by, sx, sy, _ in BOXES]
    r.add(
        b.plan(
            "Çıkarılan harita ve rover'ın yolu", [
                b.series("Gerçek yol", [q[:2] for q in true[::step]], color=0),
                b.series("Yalnız odometri", [q[:2] for q in odom[::step]], color=2, dash=True),
                b.series("SLAM", [q[:2] for q in slam[::step]], color=1),
            ],
            rects=rects, dots=pts, dots_name="LiDAR haritası", marks=[(0.0, 0.0, "Başlangıç")], extent=(x0 - 0.6, x1 + 0.6, y0 - 0.6, y1 + 0.6),
            caption=f"Gri kutular alandaki gerçek engellerdir. {num(BOXES[1][4] * 100, 0)} cm'lik alçak kutu haritada çıkmaz, çünkü LiDAR yerden {num(LIDAR['z'] * 100, 0)} cm yüksekte döner. O engeli stereo kamera görür.",
        ),
        b.lines(
            "Konum hatası", [
                b.series("Yalnız odometri", [(i * DT, _error(true[i], odom[i])) for i in range(0, len(true), step * 2)], color=2),
                b.series("SLAM", [(i * DT, float(err[i])) for i in range(0, len(true), step * 2)], color=1),
            ],
            "Süre (s)", "Hata (m)", floor=0.0,
        ),
    )
    r.summary = f"{num(length, 0)} m'lik turda odometri {num(drift, 2)} m kaydı, SLAM yeri {num(float(err.max()) * 100, 0)} cm içinde buldu."


def _wall(pts: np.ndarray, axis: int, at: float, lo: float, hi: float) -> float:
    """Haritada duvarın yeri: köşelerden uzak, duvara yakın noktaların ortancası."""
    other = pts[:, 1 - axis]
    near = pts[(np.abs(pts[:, axis] - at) < 0.35) & (other > lo + 0.5) & (other < hi - 0.5)]
    return float(np.median(near[:, axis])) if len(near) else math.nan
