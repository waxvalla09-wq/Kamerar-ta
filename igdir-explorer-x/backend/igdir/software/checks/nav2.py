"""Navigasyon: Nav2'nin ayar dosyası deneme alanında sürülür ve rover'ın ölçüleriyle karşılaştırılır, platformun kendi
planlayıcısı bilinmeyen arazide denenir."""

from __future__ import annotations

import json
import math
import time
from typing import Any

import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from ...core.field import BOXES, FIELD, grid
from ...core.planner import Grid8
from ...core.simulation import Simulation
from ...core.spec import LIMITS, SPEC
from ...core.text import num
from ...core.world import WorldParams
from ...docs import blocks as b
from ..report import Report
from ..workspace import nested, params

DT = 0.1
G = SPEC["geometry"]
#: Rover'ın dış ölçüsünün yarısı: tekerlerin en uç noktaları (m)
HALF = max(G["wheel_x"].values()) + SPEC["wheel"]["radius"], (G["track"] + SPEC["wheel"]["width"]) / 2
#: Komutun tekerlere varana kadar gecikmesi: LiDAR turu, düğümler ve seri hat (s)
REACTION = 0.35


def _gap(x: float, y: float, yaw: float) -> float:
    """Rover'ın dış çizgisinden deneme alanındaki en yakın engele uzaklık. Çarpışmada sıfırın altına iner."""
    s = np.linspace(-1, 1, 9)
    edge = np.vstack([np.column_stack([s * HALF[0], np.full(9, k * HALF[1])]) for k in (-1, 1)] + [np.column_stack([np.full(9, k * HALF[0]), s * HALF[1]]) for k in (-1, 1)])
    c, q = math.cos(yaw), math.sin(yaw)
    px, py = x + edge[:, 0] * c - edge[:, 1] * q, y + edge[:, 0] * q + edge[:, 1] * c
    x0, x1, y0, y1 = FIELD
    best = float(np.min([px - x0, x1 - px, py - y0, y1 - py]))
    for bx, by, sx, sy, _ in BOXES:
        dx, dy = np.abs(px - bx) - sx / 2, np.abs(py - by) - sy / 2
        out = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0)
        best = min(best, float(out.min()))
    return best


class Planner:
    """NavFn'in kuralı: engele robot_radius'tan yakın hücre kapalıdır, ötesinde yakın geçmenin bedeli üstel azalır."""

    def __init__(self, occupied: np.ndarray, res: float, origin: tuple[float, float], costmap: dict[str, Any]) -> None:
        self.res, self.origin, self.m = res, origin, len(occupied)
        away = distance_transform_edt(~occupied) * res
        radius, layer = costmap["robot_radius"], costmap["inflation_layer"]
        cost = np.where(away < layer["inflation_radius"], 252 * np.exp(-layer["cost_scaling_factor"] * (away - radius)), 0.0)
        cell = np.where(away > radius, 50 + 0.8 * cost, 1e9).ravel()  # NavFn'in boş hücre bedeli 50, çarpanı 0,8
        g = Grid8.get(self.m, res)
        self.graph = csr_matrix((0.5 * (cell[g.src] + cell[g.dst]) * g.len, g.indices, g.indptr), shape=(self.m**2,) * 2)

    def path(self, start: tuple[float, float], goal: tuple[float, float]) -> np.ndarray | None:
        a, b_ = (int((y - self.origin[1]) / self.res) * self.m + int((x - self.origin[0]) / self.res) for x, y in (start, goal))
        dist, before = dijkstra(self.graph, indices=a, return_predecessors=True)
        if not dist[b_] < 1e7:
            return None
        k = [b_]
        while k[-1] != a:
            k.append(int(before[k[-1]]))
        j, i = np.divmod(np.array(k[::-1]), self.m)
        p = np.column_stack([self.origin[0] + (i + 0.5) * self.res, self.origin[1] + (j + 0.5) * self.res])
        for _ in range(12):  # NavFn'in yolu hücre köşelerini izlemez, düzdür
            p[1:-1] = 0.5 * p[1:-1] + 0.25 * (p[:-2] + p[2:])
        p[0], p[-1] = start, goal
        return p


class Pursuit:
    """RegulatedPurePursuitController'ın hesabı, nav2.yaml'daki değerlerle."""

    def __init__(self, path: np.ndarray, c: dict[str, Any]) -> None:
        self.path, self.c, self.at = path, c, 0
        self.s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])

    def command(self, x: float, y: float, yaw: float, v: float) -> tuple[float, float]:
        c, p = self.c, self.path
        near = np.hypot(p[self.at : self.at + 40, 0] - x, p[self.at : self.at + 40, 1] - y)
        self.at += int(np.argmin(near))
        look = float(np.clip(v * c["lookahead_time"], c["min_lookahead_dist"], c["max_lookahead_dist"]))
        tx, ty = p[min(int(np.searchsorted(self.s, self.s[self.at] + look)), len(p) - 1)]
        err = math.remainder(math.atan2(ty - y, tx - x) - yaw, math.tau)
        if abs(err) > c["rotate_to_heading_min_angle"]:
            return 0.0, math.copysign(c["rotate_to_heading_angular_vel"], err)
        curve = 2 * math.sin(err) / max(math.hypot(tx - x, ty - y), 0.05)
        speed, tight = c["desired_linear_vel"], c["regulated_linear_scaling_min_radius"]
        if abs(curve) * tight > 1:
            speed = max(speed / (abs(curve) * tight), c["regulated_linear_scaling_min_speed"])
        left = self.s[-1] - self.s[self.at]
        if left < c["approach_velocity_scaling_dist"]:
            speed = min(speed, max(c["desired_linear_vel"] * left / c["approach_velocity_scaling_dist"], c["min_approach_linear_velocity"]))
        return speed, speed * curve


def _field_drive(r: Report, control: dict[str, Any], costmap: dict[str, Any], smooth: dict[str, Any]) -> None:
    """Haritası bilinen alanda beş hedef. Ölçülen: varış hatası, engele en yakın geçiş, plan süresi."""
    g, origin = grid()
    planner = Planner(g >= 65, 0.05, origin, costmap)
    c, near_goal = control["FollowPath"], control["goal_checker"]["xy_goal_tolerance"]
    (up, _, turn), (down, _, unturn) = smooth["max_accel"], smooth["max_decel"]
    x = y = yaw = v = w = t = 0.0
    goals = [(4.2, -2.4), (7.2, 0.6), (3.0, 2.2), (6.6, 4.0), (0.0, 0.0)]
    track, wanted, near, miss, plan = [(x, y)], [], math.inf, 0.0, []
    for goal in goals:
        t0 = time.perf_counter()
        path = planner.path((x, y), goal)
        plan.append((time.perf_counter() - t0) * 1000)
        if path is None:
            miss = math.inf
            break
        wanted += path[::4].tolist()
        f = Pursuit(path, c)
        for _ in range(1500):
            if math.dist((x, y), goal) < near_goal:
                break
            vc, wc = f.command(x, y, yaw, v)
            v += float(np.clip(vc - v, (down if v > 0 else -up) * DT, up * DT))
            w += float(np.clip(wc - w, (unturn if w > 0 else -turn) * DT, (turn if w >= 0 else -unturn) * DT))
            x, y, yaw, t = x + v * math.cos(yaw) * DT, y + v * math.sin(yaw) * DT, yaw + w * DT, t + DT
            near = min(near, _gap(x, y, yaw))
            track.append((x, y))
        miss = max(miss, math.dist((x, y), goal))
    r.check("Deneme alanında beş hedefe en büyük varış hatası", miss * 100, "cm", most=25, digits=0, note=f"Kutuların arasından geçen {num(t, 0)} saniyelik tur.")
    r.check("Engele en yakın geçiş", near * 100, "cm", least=10, digits=0, note="Tekerlerin en dış noktasından ölçüldü.")
    r.check("Yol planlama süresi", float(np.median(plan)), "ms", most=500, digits=0, note="Bu bilgisayarda, 5 cm'lik haritada.")
    x0, x1, y0, y1 = FIELD
    r.add(
        b.plan(
            "Deneme alanında planlanan ve gidilen yol", [b.series("Planlanan", wanted, color=0, dash=True), b.series("Gidilen", track[::3], color=1)],
            rects=[(bx - sx / 2, by - sy / 2, sx, sy) for bx, by, sx, sy, _ in BOXES] + [(x0 - 0.1, y0 - 0.1, x1 - x0 + 0.2, 0.1), (x0 - 0.1, y1, x1 - x0 + 0.2, 0.1), (x0 - 0.1, y0, 0.1, y1 - y0), (x1, y0, 0.1, y1 - y0)],
            marks=[(gx, gy, str(i + 1)) for i, (gx, gy) in enumerate(goals[:-1])], extent=(x0 - 0.4, x1 + 0.4, y0 - 0.4, y1 + 0.4),
            caption="Yolu ve hızı, rover'daki Nav2'nin ayar dosyasını okuyan küçük bir kopya hesapladı.",
        ),
    )


def _mars_drive(r: Report) -> str:
    """Rover'ın önceden bilmediği arazide, platformun kendi planlayıcısıyla. Engeller LiDAR'la görüldükçe yol yeniden planlanır."""
    rng = np.random.default_rng(12)
    reached = tried = 0
    ratio, near = [], math.inf
    for seed in (11, 23):
        sim = Simulation(WorldParams(seed=seed), seed=seed, lidar_period=0.2)
        while tried < (3 if seed == 11 else 6):
            a, d = rng.uniform(0, math.tau), rng.uniform(9, 16)
            goal = float(np.clip(sim.x + d * math.cos(a), -28, 28)), float(np.clip(sim.y + d * math.sin(a), -28, 28))
            try:
                route = sim.go_to(*goal)
            except ValueError:
                continue  # hedef kayanın ya da tehlikeli bölgenin içine düştü
            tried += 1
            used, t0 = sim.battery.used_wh, sim.t
            while sim.mode == "goal" and sim.t - t0 < 200:
                sim.step(DT)
                big = sim.world.rocks_near(sim.x, sim.y, 1.2)
                if len(big):
                    k = sim.world.rocks[big]
                    k = k[k["h"] > LIMITS["max_step"]]
                    if len(k):
                        near = min(near, float((np.hypot(k["x"] - sim.x, k["y"] - sim.y) - k["r"]).min()))
            if math.dist((sim.x, sim.y), goal) < 0.35:
                reached += 1
                ratio.append((sim.battery.used_wh - used) / route.energy_wh)
    r.check("Mars arazisinde ulaşılan hedef", 100 * reached / tried, "%", least=80, digits=0, note=f"İki arazide {tried} hedef, her biri 9 - 16 m uzakta.")
    if ratio:
        r.check("Harcanan enerjinin planlanana oranı", float(np.mean(ratio)), "", least=0.7, most=1.4, note="1,0 tam isabet demektir.")
    if math.isfinite(near):
        r.info("Aşılamayacak kayaya en yakın geçiş, rover'ın ortasından", near * 100, "cm", digits=0)
    return f"{tried} hedefin {reached} tanesine ulaştı"


def _settings(r: Report, control: dict[str, Any], costmap: dict[str, Any], smooth: dict[str, Any]) -> None:
    file = "nav2.yaml"
    local, guard = nested(file, "local_costmap", "local_costmap"), params(file, "collision_monitor")
    assert local and guard
    foot = np.abs(np.array(json.loads(local["footprint"])))
    r.verify("Nav2'nin bildiği dış ölçü rover'dan küçük değil", bool(foot[:, 0].min() >= HALF[0] - 1e-6 and foot[:, 1].min() >= HALF[1] - 1e-6), f"{num(foot[0, 0] * 200, 0)} x {num(foot[0, 1] * 200, 0)} cm", f"Rover {num(HALF[0] * 200, 0)} x {num(HALF[1] * 200, 1)} cm.")
    r.verify("Dönüş yarıçapı haritada ayrılıyor", costmap["robot_radius"] >= math.hypot(*HALF) - 0.005, f"{num(costmap['robot_radius'] * 100, 0)} cm", "Rover yolun her noktasında yerinde dönebilir.")
    vmax, wmax = smooth["max_velocity"][0], smooth["max_velocity"][2]
    fits = vmax <= LIMITS["max_speed"] and wmax <= LIMITS["max_yaw_rate"] and control["FollowPath"]["desired_linear_vel"] <= vmax and smooth["max_accel"][0] <= LIMITS["max_accel"]
    r.verify("Hız ve ivme sınırları rover'ınkileri aşmıyor", fits, f"{num(vmax, 2)} m/s, {num(smooth['max_accel'][0], 1)} m/s²")
    ahead = max(p[0] for p in json.loads(guard["Durdur"]["ileri"]["points"]))
    need = HALF[0] + vmax**2 / (2 * abs(smooth["max_decel"][0])) + vmax * REACTION
    r.check("Durma bölgesinin ön kenarı", ahead * 100, "cm", least=need * 100, digits=0, note=f"En yüksek hızda fren yolu ve {num(REACTION, 2)} s gecikme buna sığmalı.")


def run(r: Report) -> None:
    file = "nav2.yaml"
    control, costmap, smooth = params(file, "controller_server"), nested(file, "global_costmap", "global_costmap"), params(file, "velocity_smoother")
    parts = []
    if control and costmap and smooth:
        r.step("Deneme alanında beş hedef sürülüyor")
        _field_drive(r, control, costmap, smooth)
        parts.append(f"Rover deneme alanındaki beş hedefe {r.rows[0]['value']} cm içinde vardı")
        r.step("Nav2 ayarları rover'ın ölçüleriyle karşılaştırılıyor")
        _settings(r, control, costmap, smooth)
    else:
        r.skip("Nav2 ayarlarıyla sürüş", "ros2_ws klasörü bu kurulumda yok.")
    r.step("Bilinmeyen Mars arazisinde altı hedef sürülüyor")
    parts.append(f"bilinmeyen Mars arazisinde {_mars_drive(r)}")
    text = ", ".join(parts)
    r.summary = text[0].upper() + text[1:] + "."
