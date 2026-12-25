import math

import numpy as np
import pytest

from igdir.core import arm, benchmark, kinematics as kin
from igdir.core.energy import Battery, sizing_report
from igdir.core.merak5 import CRITERIA, Context, Memory, Merak5, Target, Visit, belief, targets_from_world
from igdir.core.planner import STYLE_BY_ID, CostMap, Follower
from igdir.core.sensors import LIDAR_RANGE, Knowledge, corridor_clearance, lidar_scan
from igdir.core.simulation import MissionConfig, Simulation, run_headless
from igdir.core.world import World, WorldParams


@pytest.fixture(scope="module")
def world():
    return World(WorldParams())


def known(world):
    k = Knowledge(world)
    k.explored[:] = True
    k.rocks[:] = True
    k.hazards = {z.id for z in world.hazards}
    return k


# ---------------------------------------------------------------- arazi


def test_ultrasonic_sensors_look_ahead_and_back():
    """Rover'ın 1 m önünde ve 0,8 m arkasında birer engel, yanlarda duvar var. Yanları ultrasonikler görmez."""
    from igdir.core.sensors import LIDAR_RANGE, LIDAR_RAYS, ultrasonic

    scan = np.full(LIDAR_RAYS, LIDAR_RANGE)
    front = LIDAR_RAYS // 2
    scan[front - 6 : front + 7] = 1.0
    scan[:3] = scan[-2:] = 0.8
    scan[front // 2] = scan[front + front // 2] = 0.5
    r = ultrasonic(scan)
    assert set(r) == {"on_sol", "on_sag", "arka_sol", "arka_sag"}
    assert r["on_sol"] == pytest.approx(0.70, abs=0.02) and r["on_sag"] == pytest.approx(0.70, abs=0.02)
    assert r["arka_sol"] == pytest.approx(0.505, abs=0.02)
    assert set(ultrasonic(np.full(LIDAR_RAYS, LIDAR_RANGE)).values()) == {3.0}  # yankı yok


def test_world_is_deterministic():
    a, b = World(WorldParams(seed=5)), World(WorldParams(seed=5))
    assert np.array_equal(a.height_map, b.height_map)
    assert [(s.x, s.y, s.kind) for s in a.samples] == [(s.x, s.y, s.kind) for s in b.samples]
    assert not np.array_equal(a.height_map, World(WorldParams(seed=6)).height_map)


@pytest.mark.parametrize("seed", [1, 77, 4242])
def test_samples_and_base_are_clear_of_rocks_and_hazards(seed):
    w = World(WorldParams(seed=seed, rock_density=1.0, hazards=8))
    for x, y in [(s.x, s.y) for s in w.samples] + [w.base]:
        d = np.hypot(w.rocks["x"] - x, w.rocks["y"] - y) - w.rocks["r"]
        assert d.min() > 1.0
        assert w.hazard_at(x, y) is None


def test_payload_hides_true_science_value(world):
    text = str(world.payload()["samples"])
    assert "true_value" not in text and "prior" not in text


def test_params_are_clamped():
    p = WorldParams(size=500, craters=99, relief=4, samples=0, gravity="ay").clamped()
    assert (p.size, p.craters, p.relief, p.samples, p.gravity) == (128, 14, 1.0, 1, "earth")


# ---------------------------------------------------------------- süspansiyon


def test_flat_ground_gives_level_body():
    rho, beta, pivot = kin.solve_side(0.1, 0.1, 0.1)
    assert abs(rho) < 1e-9 and abs(beta) < 1e-9
    assert pivot == pytest.approx(kin.PZ)


@pytest.mark.parametrize("hubs", [(0.2, 0.1, 0.1), (0.1, 0.18, 0.1), (0.1, 0.1, 0.02), (0.22, 0.12, 0.05)])
def test_rocker_bogie_puts_every_wheel_on_the_ground(hubs):
    """Çözülen açılarla ileri kinematik, teker göbeklerini verilen yüksekliklere geri götürmeli."""
    rho, beta, pivot = kin.solve_side(*hubs)

    def rot(a, x, z):
        return x * math.cos(a) - z * math.sin(a), x * math.sin(a) + z * math.cos(a)

    _, fz = rot(rho, kin.XF - kin.PX, 0.1 - kin.PZ)
    _, bz = rot(rho, kin.BX - kin.PX, kin.BZ - kin.PZ)
    _, mz = rot(beta, kin.XM - kin.BX, 0.1 - kin.BZ)
    _, rz = rot(beta, kin.XR - kin.BX, 0.1 - kin.BZ)
    assert (pivot + fz, pivot + bz + mz, pivot + bz + rz) == pytest.approx(hubs, abs=1e-9)


def test_wheel_loads_sum_to_weight():
    for pitch, roll in [(0, 0), (0.2, 0), (0, -0.2), (0.15, 0.1)]:
        assert kin.wheel_loads(pitch, roll, 16.8, 9.81).sum() == pytest.approx(16.8 * 9.81 * math.cos(pitch) * math.cos(roll))


# ---------------------------------------------------------------- kol


@pytest.mark.parametrize("p", [(0.6, 0.11, 0.03), (0.5, 0.3, 0.4), (0.3, -0.25, 0.6), (0.1, 0.02, 0.52)])
@pytest.mark.parametrize("pitch", [-90, -60])
def test_arm_inverse_then_forward_returns_the_target(p, pitch):
    try:
        q = arm.inverse(*p, pitch_deg=pitch)
    except arm.Unreachable:
        pytest.skip("bu eğimde erişilemez")
    assert arm.forward(q)["tip"] == pytest.approx(p, abs=1e-9)


def test_arm_rejects_unreachable_point():
    with pytest.raises(arm.Unreachable):
        arm.inverse(2.0, 0, 0)


def test_arm_motion_converges_without_overshoot():
    a = arm.Arm()
    a.command(arm.POSES["ready"]["q"], 40)
    for _ in range(400):
        a.step(0.05)
        assert (a.q >= arm.LO - 1e-9).all() and (a.q <= arm.HI + 1e-9).all()
    assert a.q == pytest.approx(arm.POSES["ready"]["q"], abs=0.3)
    assert not a.busy


# ---------------------------------------------------------------- enerji


def test_battery_drains_by_the_energy_drawn():
    b = Battery(soc=0.8)
    for _ in range(3600):
        b.step(30, 1.0, 24)
    assert b.used_wh == pytest.approx(30, rel=1e-6)
    assert b.soc == pytest.approx(0.8 - 30 / b.capacity_wh, rel=1e-6)
    assert 9.9 < b.voltage < 12.6


def test_motor_sizing_has_margin():
    r = sizing_report()
    assert r["stall_margin"] > 2
    assert r["endurance_h"] > 1


# ---------------------------------------------------------------- algılama ve planlama


def test_lidar_range_matches_geometry(world):
    x, y = world.base
    scan = lidar_scan(world, x, y, 0.0, None)
    near = world.rocks[(world.rocks["h"] > 0.4)]
    d = np.hypot(near["x"] - x, near["y"] - y)
    r = near[int(np.argmin(d))]
    dist = math.hypot(r["x"] - x, r["y"] - y)
    if dist < LIDAR_RANGE - 1:
        k = int((math.atan2(r["y"] - y, r["x"] - x) + math.pi) / (2 * math.pi) * len(scan)) % len(scan)
        assert scan[max(k - 1, 0) : k + 2].min() <= dist - r["r"] * 0.7


def test_routes_avoid_lethal_cells(world):
    k = known(world)
    cm = CostMap(k)
    tree = cm.tree(*world.base, STYLE_BY_ID["guvenli"])
    found = 0
    for s in world.samples:
        r = tree.route(s.x, s.y)
        if r:
            found += 1
            j, i = cm.lookup(r.points)
            assert cm.lethal[j, i][2:-2].mean() < 0.02
            assert r.length >= math.hypot(s.x - world.base[0], s.y - world.base[1]) - 0.5
    assert found >= len(world.samples) - 1


def test_safe_route_is_never_riskier_than_fast_route(world):
    cm = CostMap(known(world))
    safe, fast = (cm.tree(*world.base, STYLE_BY_ID[s]) for s in ("guvenli", "hizli"))
    for s in world.samples:
        a, b = safe.route(s.x, s.y), fast.route(s.x, s.y)
        if a and b:
            assert a.risk <= b.risk + 0.02


def test_follower_reaches_the_goal():
    path = np.stack([np.linspace(0, 6, 25), np.sin(np.linspace(0, 3, 25))], axis=1)
    f, x, y, yaw = Follower(path), 0.0, 0.0, 1.5
    for _ in range(2000):
        v, w, done = f.command(x, y, yaw, 0.4)
        if done:
            break
        x, y, yaw = x + v * math.cos(yaw) * 0.05, y + v * math.sin(yaw) * 0.05, yaw + w * 0.05
    assert done and math.hypot(x - path[-1, 0], y - path[-1, 1]) < 0.25


# ---------------------------------------------------------------- MERAK-5


def ctx(world, **kw):
    base = dict(know=known(world), x=world.base[0], y=world.base[1], home=world.base, targets=targets_from_world(world), memory=Memory(), energy_wh=10, time_s=1800)
    return Context(**(base | kw))


def test_scores_equal_the_weighted_criteria(world):
    d = Merak5().evaluate(ctx(world, horizon_weight=0.0))
    assert sum(d["weights"].values()) == pytest.approx(1, abs=1e-3)
    for c in d["candidates"]:
        if not c["rejected"]:
            assert c["score"] == pytest.approx(sum(c["criteria"][k]["points"] for k in CRITERIA), abs=0.05)


def test_selected_candidate_has_the_best_score(world):
    d = Merak5().evaluate(ctx(world))
    ok = [c for c in d["candidates"] if not c["rejected"]]
    assert d["selected"] == max(ok, key=lambda c: c["score"])["id"]
    assert sum(c["p_best"] for c in ok) == pytest.approx(1, abs=0.01)


def test_constraints_reject_targets_and_choose_return(world):
    d = Merak5().evaluate(ctx(world, energy_wh=0.3))
    assert d["selected"] is None
    assert all(c["rejected"] for c in d["candidates"])
    assert "Üsse dönüş" in d["explanation"][0]


def test_risk_limit_rejects_risky_routes(world):
    limit = 0.02
    d = Merak5().evaluate(ctx(world, risk_max=limit))
    for c in d["candidates"]:
        if not c["rejected"]:
            assert c["route"]["risk"] <= limit


def test_science_weight_favours_valuable_target(world):
    w = {k: 0.0 for k in CRITERIA} | {"science": 1.0}
    d = Merak5().evaluate(ctx(world, weights=w, horizon_weight=0.0))
    ok = [c for c in d["candidates"] if not c["rejected"]]
    assert d["selected"] == max(ok, key=lambda c: c["belief"]["mean"])["id"]


def test_memory_updates_belief_of_same_kind():
    t = Target("B", "kil", 0, 0, 0.74, 0.17)
    before, s0 = belief(t, Memory())
    rich = Memory([Visit("A", "kil", 20, 20, 0.97, "sampled"), Visit("C", "kil", 30, 0, 0.95, "sampled")])
    after, s1 = belief(t, rich)
    assert after > before + 0.03
    assert s1 < s0
    assert belief(Target("D", "bazalt", 0, 0, 0.34, 0.17), rich)[0] == pytest.approx(belief(Target("D", "bazalt", 0, 0, 0.34, 0.17), Memory())[0])


def test_memory_penalises_nearby_repeat():
    m = Memory([Visit("A", "kil", 1, 1, 0.8, "sampled")])
    assert m.penalty(Target("B", "kil", 2, 2, 0.7, 0.1)) > 0.5
    assert m.penalty(Target("C", "kil", 60, 60, 0.7, 0.1)) < 0.05


def test_switch_margin_keeps_current_target(world):
    d = Merak5().evaluate(ctx(world))
    ok = [c for c in d["candidates"] if not c["rejected"]]
    second = ok[1]
    gap = ok[0]["score"] - second["score"]
    again = Merak5().evaluate(ctx(world, current=second["id"]))
    assert (again["selected"] == second["id"]) == (gap < Merak5.SWITCH_MARGIN)


# ---------------------------------------------------------------- bütünleşik görev


def test_autonomous_mission_collects_samples_and_returns():
    sim = run_headless(WorldParams(seed=2026), MissionConfig(), seed=3)
    m = sim.mission
    assert m.status == "completed" and m.returned
    assert len(m.samples) >= 2
    assert m.energy_used <= m.config.energy_budget_wh
    assert m.elapsed <= m.config.time_limit_s * 1.05
    assert math.hypot(sim.x - sim.world.base[0], sim.y - sim.world.base[1]) < 1.0


def test_estop_freezes_rover_and_pauses_mission():
    sim = Simulation(WorldParams(seed=2026), seed=1)
    sim.start_mission(MissionConfig())
    for _ in range(100):
        sim.step(0.05)
    assert sim.v > 0
    sim.emergency_stop()
    x, y = sim.x, sim.y
    sim.manual(0.5, 0)
    for _ in range(40):
        sim.step(0.05)
    assert (sim.x, sim.y) == (x, y)
    assert sim.mission.status == "paused"
    with pytest.raises(ValueError):
        sim.resume_mission()
    sim.release_estop()
    sim.resume_mission()
    for _ in range(100):
        sim.step(0.05)
    assert sim.v > 0


def test_collision_guard_stops_before_rock():
    sim = Simulation(WorldParams(seed=2026, rock_density=1.0), seed=1)
    w = sim.world
    r = w.rocks[np.argmax(np.where(np.hypot(w.rocks["x"], w.rocks["y"]) < 25, w.rocks["h"], 0))]
    ang = 0.3
    sim.x, sim.y = float(r["x"] - (r["r"] + 2.5) * math.cos(ang)), float(r["y"] - (r["r"] + 2.5) * math.sin(ang))
    sim.yaw = ang
    for _ in range(600):
        sim.manual(0.4, 0)
        sim.step(0.05)
    gap = math.hypot(r["x"] - sim.x, r["y"] - sim.y) - r["r"]
    assert gap > 0.4
    assert sim.obstacle_level == "stop"


def test_reverse_stops_before_rock_behind():
    sim = Simulation(WorldParams(seed=2026, rock_density=1.0), seed=1)
    w = sim.world
    r = w.rocks[np.argmax(np.where(np.hypot(w.rocks["x"], w.rocks["y"]) < 25, w.rocks["h"], 0))]
    ang = 0.3
    sim.x, sim.y = float(r["x"] + (r["r"] + 1.6) * math.cos(ang)), float(r["y"] + (r["r"] + 1.6) * math.sin(ang))
    sim.yaw = ang
    for _ in range(400):
        sim.manual(-0.3, 0)
        sim.step(0.05)
    assert math.hypot(r["x"] - sim.x, r["y"] - sim.y) - r["r"] > 0.4


def test_scan_plane_tilts_with_the_body():
    """Yokuşun dibinde burnu kalkan rover, tırmanabileceği yamacı duvar sanmamalı."""
    w = World(WorldParams(seed=3, rock_density=0.0, craters=0, hazards=0))
    slope = math.radians(14)
    w.height = lambda x, y: np.maximum(np.asarray(x, dtype=float), 0.0) * math.tan(slope)
    level, _ = corridor_clearance(lidar_scan(w, 0.0, 0.0, 0.0, None))
    tilted, _ = corridor_clearance(lidar_scan(w, 0.0, 0.0, 0.0, None, pitch=slope))
    assert level < 4
    assert tilted == LIDAR_RANGE


@pytest.mark.parametrize("seed", [1006, 1014])
def test_rover_returns_from_terrain_that_once_trapped_it(seed):
    """Bu iki arazide rover eskiden aynı engelin önünde görev süresi bitene kadar gidip geliyordu."""
    r = benchmark.run_one(benchmark.jobs([seed], strategies=("merak5",))[0])
    assert r["returned"] and r["status"] == "completed"
