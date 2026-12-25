"""Gerçek rover'ın görev mantığı, odometri ve harita uyarlaması. ROS gerekmez."""

import math

import numpy as np
import pytest

from igdir.core.gridworld import GridWorld
from igdir.core.mission import MissionConfig
from igdir.core.planner import STYLE_BY_ID, CostMap
from igdir.robot.collect import REACH, plan
from igdir.robot.mission import FieldMission, read_targets
from igdir.robot.odometry import Odometry, Ramp

DT = 0.2


def field(wall: bool = True) -> np.ndarray:
    """10 x 10 m alan, 5 cm çözünürlük: çevre duvarı ve ortada 3 m'lik engel."""
    g = np.zeros((200, 200), dtype=np.int8)
    g[:3] = g[-3:] = 100
    g[:, :3] = g[:, -3:] = 100
    if wall:
        g[60:120, 100:104] = 100
    return g


class Fake:
    """Nav2'nin ve kolun yerine geçen, planlanan yolu sabit hızla izleyen rover."""

    def __init__(self) -> None:
        self.world = GridWorld(field(), 0.05, (-2.0, -5.0))
        self.x, self.y, self.yaw = 0.0, 0.0, 0.0
        self.used, self.left = 3.0, 80.0
        self.path: list = []
        self.state = "done"
        self.cmd = (0.0, 0.0)
        self.arm = ("done", "")
        self.arm_left = 0.0
        self.stones: dict[tuple[float, float], tuple[float, float]] = {}
        self.events: list[tuple[str, str]] = []
        self.blind = False
        self.fail_nav = 0
        self.dither = False  # Nav2 varışta yönünü bir türlü tutturamıyor
        self.fail_arm = 0
        self.tubes: list[int] = []
        self.slip = 0  # tutucunun boş kapanacağı deneme sayısı
        self.dark = False  # kamera görüntüsü yok
        self.burn = 0.0012  # Wh/s

    def pose(self):
        return None if self.blind else (self.x, self.y, self.yaw)

    def energy(self):
        return self.used, self.left

    def knowledge(self):
        return self.world.knowledge()

    def navigate(self, x, y, yaw):
        self.cmd = (0.0, 0.0)
        if self.fail_nav:
            self.fail_nav -= 1
            self.state = "failed"
            return
        r = CostMap(self.knowledge()).tree(self.x, self.y, STYLE_BY_ID["dengeli"]).route(x, y)
        assert r is not None
        self.path, self.goal_yaw, self.state = [tuple(p) for p in r.points], yaw, "active"

    def nav_state(self):
        return self.state

    def drive(self, v, w):
        self.cmd = (v, w)

    def sighting(self, x, y):
        return next((s for s in self.stones.values() if math.dist(s, (x, y)) < 0.35 and math.dist(s, (self.x, self.y)) < 1.6), None)

    def looked(self, since):
        return not self.dark

    def collect(self, x, y, tube, drill):
        self.drilled, self.at = drill, (x, y)
        bx = (x - self.x) * math.cos(self.yaw) + (y - self.y) * math.sin(self.yaw)
        by = -(x - self.x) * math.sin(self.yaw) + (y - self.y) * math.cos(self.yaw)
        self.reach = (bx, by)
        self.tubes.append(tube)
        self.arm, self.arm_left = ("active", ""), 20.0

    def collect_state(self):
        return self.arm

    def halt(self):
        self.path, self.cmd = [], (0.0, 0.0)
        self.state = "failed" if self.state == "active" else self.state

    def event(self, level, text, source):
        self.events.append((level, text))

    def step(self, dt=DT):
        self.used += self.burn * dt
        self.left -= self.burn * dt
        if self.state == "active":
            go = 0.3 * dt
            while go > 0 and self.path:
                d = math.dist((self.x, self.y), self.path[0])
                if d <= go:
                    self.x, self.y = self.path.pop(0)
                    go -= d
                else:
                    self.x += (self.path[0][0] - self.x) * go / d
                    self.y += (self.path[0][1] - self.y) * go / d
                    go = 0
            if not self.path:
                self.yaw = self.goal_yaw + 0.2  # Nav2 yönü tam tutturmaz
                self.state = "active" if self.dither else "done"
        v, w = self.cmd
        self.yaw += w * dt
        self.x += v * math.cos(self.yaw) * dt
        self.y += v * math.sin(self.yaw) * dt
        if self.arm[0] == "active":
            self.arm_left -= dt
            if self.arm_left <= 0:
                self.arm = ("failed", "Numune kolun erişimi dışında") if self.fail_arm else ("done", "")
                if not self.fail_arm and not self.slip:
                    self.stones = {k: v for k, v in self.stones.items() if math.dist(v, self.at) > 0.05}
                self.fail_arm, self.slip = max(self.fail_arm - 1, 0), max(self.slip - 1, 0)


TARGETS = [
    {"id": "A", "kind": "kil", "x": 5.0, "y": 1.0, "expected": 0.8},
    {"id": "B", "kind": "hematit", "x": 2.0, "y": 3.0, "expected": 0.5},
    {"id": "C", "kind": "bazalt", "x": 6.0, "y": -3.0, "expected": 0.3},
]


def run(m: FieldMission, body: Fake, seconds: float, start: float = 0.0, until=lambda: False) -> float:
    t = start
    while t < start + seconds and not until() and m.mission.status == "active":
        body.step()
        t += DT
        m.step(t)
    return t


@pytest.fixture
def body() -> Fake:
    return Fake()


def begin(body: Fake, targets=TARGETS, drill=False, **cfg) -> FieldMission:
    m = FieldMission(body)
    m.start(MissionConfig(**cfg), targets, 0.0, drill)
    return m


def test_whole_mission(body):
    body.stones[(5.0, 1.0)] = (5.1, 1.12)
    m = begin(body)
    run(m, body, 900)
    s = m.mission.summary()
    assert s["status"] == "completed" and s["returned"]
    assert math.hypot(body.x, body.y) < 0.5
    assert sorted(x["id"] for x in s["samples"]) == ["A", "B", "C"]
    assert body.tubes == [1, 2, 3]
    # Değeri ölçen aygıt yok: alan boş kalır, başarı beklenen değerle hesaplanır
    assert all(x["value"] is None for x in s["samples"]) and s["measured"] is False
    assert s["success"]["total"] == pytest.approx(100, abs=1)
    assert s["energy_used"] == pytest.approx(s["elapsed"] * body.burn, rel=0.02)
    assert m.memory.kind_effect("kil")[0] == 0  # beklenen değer hafızaya ölçüm gibi girmez
    a = next(x for x in s["samples"] if x["id"] == "A")
    assert (a["x"], a["y"]) == (5.1, 1.12)  # kameranın gördüğü yer
    assert 0.45 < body.reach[0] < 0.64 and abs(body.reach[1]) < 0.09
    assert any("Kamera A numunesini" in t for _, t in body.events)
    rec = m.record()
    assert rec["detail"]["decisions"][0]["selected"] and len(rec["detail"]["track"]) > 10
    # Canlı haritada görünen özet: eve dönülen yer ve hedeflerin son durumu
    st = m.status()
    assert st["status"] == "completed" and st["home"] == [0, 0] and st["drill"] is False
    assert {t["id"]: t["status"] for t in st["targets"]} == dict.fromkeys("ABC", "sampled")


@pytest.mark.parametrize("drill", [False, True])
def test_arm_can_reach_from_every_stop(body, drill):
    """Hizalanmanın bıraktığı her duruşta kol numuneye yetişir."""
    m = begin(body, TARGETS[:1], drill=drill)
    run(m, body, 400, until=lambda: m.mission.phase == "sample")
    assert body.drilled is drill
    near, far = REACH[drill]
    assert near < body.reach[0] < far
    for d in np.linspace(near, far, 5):
        for a in (-0.1, 0.0, 0.1):
            plan(d * math.cos(a), d * math.sin(a), 0.0, 1, drill)


def test_failed_target_is_dropped(body):
    body.fail_arm = 2
    m = begin(body, TARGETS[:2])
    run(m, body, 900)
    s = m.mission.summary()
    assert s["status"] == "completed" and len(s["samples"]) >= 1
    assert sum(t.failures for t in m.targets.values()) == 2


@pytest.mark.parametrize("slip, count", [(1, 1), (3, 0)])
def test_empty_gripper_is_noticed(body, slip, count):
    """Tutucu boş kapanınca kamera taşı yerinde görür: yeniden denenir, olmuyorsa hedef bırakılır."""
    body.stones[(5.0, 1.0)] = (5.0, 1.05)
    body.slip = slip
    m = begin(body, TARGETS[:1])
    run(m, body, 900)
    s = m.mission.summary()
    assert len(s["samples"]) == count and body.tubes[:2] == [1, 1]
    assert any("tutucu boş kapandı" in t for _, t in body.events)
    if count:
        assert s["samples"][0]["confirmed"] is True and len(body.tubes) == 2
    else:
        assert m.targets["A"].failures == 2 and len(body.tubes) == 3


@pytest.mark.parametrize("dark, drill", [(True, False), (False, True)])
def test_unconfirmed_sample_says_so(body, dark, drill):
    body.dark = dark
    m = begin(body, TARGETS[:1], drill=drill)
    run(m, body, 900)
    assert [x["confirmed"] for x in m.mission.samples] == [False]
    assert any("doğrulanamadı" in t for _, t in body.events) is dark


def test_energy_guard_turns_back(body):
    body.burn = 0.06  # hesaptan çok daha yüksek tüketim
    m = begin(body, TARGETS[2:], energy_budget_wh=1.6)
    run(m, body, 900)
    s = m.mission.summary()
    assert s["status"] == "completed" and s["returned"] and s["energy_used"] < 2.0
    assert any("dönüş payına indi" in t for _, t in body.events)


def test_time_limit(body):
    m = begin(body, time_limit_s=90)
    run(m, body, 900)
    assert m.mission.returned and m.mission.elapsed < 90 + 30


def test_pause_and_resume(body):
    m = begin(body)
    t = run(m, body, 20)
    m.pause("Elle sürüşe geçildi.")
    where = body.x, body.y
    for _ in range(20):
        body.step()
        m.step(t := t + DT)
    assert (body.x, body.y) == where and m.mission.status == "paused"
    before = m.mission.elapsed
    m.resume(t)
    run(m, body, 900, t)
    assert m.mission.status == "completed" and m.mission.elapsed > before


def test_lost_pose_pauses(body):
    m = begin(body)
    t = run(m, body, 10)
    body.blind = True
    t = run(m, body, 20, t)
    assert m.mission.status == "paused" and "Konum" in m.mission.log[-1]["text"]


def test_nav_failures(body):
    m = begin(body, TARGETS[:1])
    body.state, body.path, body.fail_nav = "failed", [], 9
    run(m, body, 200)
    s = m.mission.summary()
    assert not s["samples"] and m.targets["A"].failures == 2 and s["status"] == "completed"  # rover hiç uzaklaşmadı


def test_dithering_at_the_goal_is_cut_short(body):
    body.dither = True
    m = begin(body, TARGETS[:1])
    run(m, body, 120, until=lambda: m.mission.phase == "sample")
    assert m.mission.phase == "sample" and body.state == "failed"


def test_return_gives_up(body):
    m = begin(body, TARGETS[:1])
    run(m, body, 900, until=lambda: m.mission.phase == "sample")
    body.fail_nav = 9
    run(m, body, 300)
    assert m.mission.status == "failed" and "elle getirin" in m.mission.end_reason


def test_abort_and_incidents(body):
    m = begin(body)
    run(m, body, 10)
    m.incident("STALL", "Sol ön motor sıkıştı.")
    m.abort()
    s = m.mission.summary()
    assert s["status"] == "aborted" and len(s["incidents"]) == 1
    with pytest.raises(ValueError):
        m.resume(20.0)


@pytest.mark.parametrize("rows, text", [
    ([], "en az bir"), ([{"id": "A", "kind": "altın", "x": 1, "y": 1}], "tür"), ([{"id": "A", "kind": "kil", "x": "?", "y": 1}], "sayı değil"),
    ([{"id": "A", "kind": "kil", "x": 1, "y": 1}] * 2, "ayrı"), ([{"id": "A", "kind": "kil", "x": 1, "y": float("nan")}], "sınır"),
])
def test_bad_targets(rows, text):
    with pytest.raises(ValueError, match=text):
        read_targets(rows)


def test_grid_world():
    w = GridWorld(field(), 0.05, (-2.0, -5.0))
    k = w.knowledge()
    assert w.cell == 0.25 and w.half >= 8
    assert w.occupied[w.to_cell(3.1, -1.0)] and k.closed[w.to_cell(3.4, -1.0)] and not k.closed[w.to_cell(1.0, 0.0)]
    assert not k.explored[w.to_cell(-5.0, 0.0)]
    r = CostMap(k).tree(0, -1, STYLE_BY_ID["dengeli"]).route(6, -1)
    assert r.length > 6.2 and r.risk < 0.1  # duvarın çevresinden dolaşır
    pts = r.points
    assert not k.closed[tuple(np.array([w.to_cell(*p) for p in pts[2:-2]]).T)].any()


def test_odometry():
    o = Odometry(0.1, 0.93)
    ang = [0.0] * 6
    o.update(ang, 0.02)
    for _ in range(500):  # düz 2 m, sağ ön teker patinajda
        ang = [a + 0.04 for a in ang]
        ang[3] += 0.03
        o.update(ang, 0.02)
    assert o.x == pytest.approx(2.0, abs=1e-6) and o.y == pytest.approx(0) and o.v == pytest.approx(0.2)
    ang = [5000.0] * 6  # kart yeniden başladı
    assert not o.update(ang, 0.02) and o.x == pytest.approx(2.0)
    turn = math.pi / 2 * 0.93 / 2 / 0.1
    for _ in range(100):
        ang = [a + (-turn if i < 3 else turn) / 100 for i, a in enumerate(ang)]
        o.update(ang, 0.02)
    assert o.yaw == pytest.approx(math.pi / 2, abs=1e-6)
    assert not o.update([None] * 6, 0.02) and o.v == 0


def test_ramp():
    r = Ramp()
    for _ in range(10):
        v, _ = r.step(0.4, 0.0, 0.05)
    assert v == pytest.approx(0.2)
    for _ in range(5):
        v, _ = r.step(0.0, 0.0, 0.05)
    assert v == pytest.approx(0.0)
