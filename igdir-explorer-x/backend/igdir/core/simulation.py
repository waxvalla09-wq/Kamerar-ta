"""Dijital ikiz: rover, arazi, sensörler, enerji ve otonomiyi tek adımda ilerleten simülasyon.

Aynı sınıf canlı sunucu döngüsünde (20 Hz), başsız testlerde, kıyaslamalarda ve kod editöründe kullanılır.
"""

from __future__ import annotations

import math
import uuid
from collections import deque
from concurrent.futures import Executor, Future
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from . import kinematics as kin
from .arm import POSES, Arm, Unreachable, inverse
from .energy import Battery, MotorBank, drive_power, hotel_load, rolling_force
from .merak5 import HORIZON_WEIGHT, PROFILES, Context, Memory, Merak5, Target, Visit, belief, normalize_weights, targets_from_world
from .planner import STYLE_BY_ID, CostMap, Follower, Route
from .text import tr
from .sensors import LIDAR_RANGE, Knowledge, Odometry, corridor_clearance, lidar_scan, to_geodetic
from .spec import LIMITS, SPEC, TRACK
from .world import HAZARD_KINDS, ROLLING, SAMPLE_KINDS, SAND, SLIP_GAIN, WorldParams, get_world, smoothstep

STRATEGIES = {
    "merak5": "MERAK-5",
    "nearest": "En yakın hedef",
    "science": "En yüksek değer",
    "random": "Rastgele",
}
APPROACH = 0.56  # rover merkezinin numuneye duruş uzaklığı (m)
CAM = SPEC["sensors"]["camera"]


def wrap(a: float) -> float:
    return math.atan2(math.sin(a), math.cos(a))


@dataclass
class MissionConfig:
    name: str = "Keşif görevi"
    strategy: str = "merak5"
    profile: str = "dengeli"
    weights: dict[str, float] | None = None
    energy_budget_wh: float = 8.0
    time_limit_s: float = 1200.0
    reserve: float = 0.15
    risk_max: float = 0.25
    horizon_weight: float = HORIZON_WEIGHT
    targets: list[str] | None = None  # None: bütün hedefler

    def validated(self) -> "MissionConfig":
        if self.strategy not in STRATEGIES:
            raise ValueError("Bilinmeyen strateji.")
        if self.profile not in PROFILES:
            raise ValueError("Bilinmeyen ağırlık profili.")
        if self.weights:
            self.weights = normalize_weights(self.weights)
        self.name = (self.name or "Keşif görevi").strip()[:80]
        self.energy_budget_wh = float(np.clip(self.energy_budget_wh, 0.5, 100))
        self.time_limit_s = float(np.clip(self.time_limit_s, 60, 4 * 3600))
        self.reserve = float(np.clip(self.reserve, 0, 1))
        self.risk_max = float(np.clip(self.risk_max, 0.01, 1))
        self.horizon_weight = float(np.clip(self.horizon_weight, 0, 0.8))
        return self


@dataclass
class Mission:
    config: MissionConfig
    t0: float
    energy0: float
    distance0: float
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = "active"  # active | paused | completed | aborted | failed
    phase: str = "evaluate"  # evaluate | navigate | align | sample | return
    target: str | None = None
    decisions: list[dict[str, Any]] = field(default_factory=list)
    samples: list[dict[str, Any]] = field(default_factory=list)
    incidents: list[dict[str, Any]] = field(default_factory=list)
    log: list[dict[str, Any]] = field(default_factory=list)
    track: list[tuple[float, float]] = field(default_factory=list)
    expected_value: float | None = None
    returned: bool = False
    elapsed: float = 0.0
    energy_used: float = 0.0
    distance: float = 0.0
    end_reason: str | None = None

    def success(self) -> dict[str, float]:
        """Görev başarı yüzdesi: 60 bilimsel kazanım + 20 üsse dönüş + 20 güvenlik."""
        got = sum(s["value"] for s in self.samples)
        ref = self.expected_value or 0.0
        science = 60.0 * min(got / ref, 1.0) if ref > 0 else 0.0
        home = 20.0 if self.returned else 0.0
        safety = 20.0 * max(0.0, 1 - 0.25 * len(self.incidents)) if self.samples or self.returned else 0.0
        return {"science": round(science, 1), "home": home, "safety": round(safety, 1), "total": round(science + home + safety, 1)}

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.config.name,
            "strategy": self.config.strategy,
            "strategy_name": STRATEGIES[self.config.strategy],
            "profile": self.config.profile,
            "status": self.status,
            "phase": self.phase,
            "target": self.target,
            "elapsed": round(self.elapsed, 1),
            "time_limit": self.config.time_limit_s,
            "energy_used": round(self.energy_used, 3),
            "energy_budget": self.config.energy_budget_wh,
            "distance": round(self.distance, 2),
            "samples": self.samples,
            "incidents": self.incidents,
            "success": self.success(),
            "returned": self.returned,
            "decision_count": len(self.decisions),
            "end_reason": self.end_reason,
        }


PHASE_NAMES = {
    "evaluate": "Karar veriliyor",
    "navigate": "Hedefe ilerliyor",
    "align": "Hedefe hizalanıyor",
    "sample": "Numune alınıyor",
    "return": "Üsse dönüyor",
}


class Simulation:
    def __init__(self, params: WorldParams | None = None, *, seed: int = 1, memory: Memory | None = None,
                 executor: Executor | None = None, soc: float = 0.96, lidar_period: float = 0.1, stochastic: bool = True):
        self.world = get_world((params or WorldParams()).clamped())
        self.rng = np.random.default_rng(seed)
        self.engine = Merak5(seed)
        self.executor = executor
        self.memory = memory or Memory()
        self.lidar_period = lidar_period
        self.stochastic = stochastic
        self.night = False
        self.safety = True  # LiDAR tabanlı çarpışma önleme
        self.initial_soc = soc
        self.events: deque[dict[str, Any]] = deque(maxlen=400)
        self._event_seq = 0
        self.t = 0.0
        self.reset_rover()

    # ------------------------------------------------------------------ kurulum

    def reset_rover(self) -> None:
        w = self.world
        self.x, self.y = w.base
        self.yaw = w.base_yaw
        self.v = self.w = 0.0
        self.cmd = (0.0, 0.0)
        self.mode = "idle"  # idle | manual | goal | mission
        self.estop = False
        self.speed_limit = 0.4
        self.distance = 0.0
        self.know = Knowledge(w)
        self.battery = Battery(soc=self.initial_soc)
        self.motors = MotorBank()
        self.arm = Arm()
        self.pan = self.tilt = 0.0
        self.pan_target = self.tilt_target = 0.0
        self.mast_auto = True
        self.targets: dict[str, Target] = {t.id: t for t in targets_from_world(w)}
        self.odom = Odometry(self.x, self.y, self.yaw)
        self.route: Route | None = None
        self.follower: Follower | None = None
        self.goal: tuple[float, float] | None = None
        self.mission: Mission | None = None
        self.decision: dict[str, Any] | None = None
        self.scan = np.full(SPEC["sensors"]["lidar"]["rays"], LIDAR_RANGE)
        self.clearance = (LIDAR_RANGE, 0.0)
        self.behind = LIDAR_RANGE
        self.obstacle_level = "clear"
        self.wheel_angle = np.zeros(6)
        self.wheel_rate = np.zeros(6)
        self.slip = 0.0
        self.power = 0.0
        self.cpu, self.ram, self.cpu_temp = 24.0, 38.0, 41.0
        self.hazard_id: str | None = None
        self.lateral = 0.0
        self.near = w.rocks_near(self.x, self.y, 1.0)
        self.susp = kin.settle(w, self.x, self.y, self.yaw, self.near)
        self._lidar_clock = 0.0
        self._replan_clock = 0.0
        self._planned_risk = 1.0
        self._blocked_since: float | None = None
        self._seen_rev = -1
        self._pending: Future | None = None
        self._pending_ctx: Context | None = None
        self._seq: list[tuple[str, float, str]] = []
        self._dwell = 0.0
        self._stuck_until = 0.0
        self._backoff_until = 0.0
        #: Yolun son tıkandığı yer ve aynı yerde kaçıncı kez tıkandığı
        self._jam: tuple[float, float] | None = None
        self._jams = 0
        #: Dönüş yolu kalmadığında açılır: eğim sınırı gevşer, hız düşer
        self.rescue = False
        self._risk_len = 0.0
        self._believed: dict[str, float] = {}
        self._scan_now()

    def log(self, level: str, text: str, source: str = "SİSTEM") -> None:
        text = tr(text)
        self._event_seq += 1
        e = {"seq": self._event_seq, "t": round(self.t, 1), "level": level, "source": source, "text": text}
        self.events.append(e)
        if self.mission and self.mission.status in ("active", "paused"):
            self.mission.log.append({"t": round(self.mission.elapsed, 1), "level": level, "source": source, "text": text})

    # ------------------------------------------------------------------ komutlar

    def manual(self, v: float, w: float) -> None:
        if self.estop:
            return
        if (v or w) and self.mode in ("goal", "mission"):
            if self.mission and self.mission.status == "active":
                self.pause_mission("Manuel kontrole geçildi.")
            self.follower = None
            self.mode = "manual"
        if v or w:
            self.mode = "manual"
        elif self.mode == "manual":
            self.mode = "idle"
        if self.mode in ("manual", "idle"):
            lim = LIMITS["max_speed"]
            self.cmd = (float(np.clip(v, -lim, lim)), float(np.clip(w, -LIMITS["max_yaw_rate"], LIMITS["max_yaw_rate"])))

    def go_to(self, x: float, y: float) -> Route:
        if self.estop:
            raise ValueError("Acil durdurma etkin. Önce sıfırlayın.")
        if self.mission and self.mission.status == "active":
            raise ValueError("Görev sürüyor. Önce görevi durdurun.")
        half = self.world.half - 2
        if max(abs(x), abs(y)) > half:
            raise ValueError("Hedef, haritanın dışında.")
        route = CostMap(self.know, self.night).tree(self.x, self.y, STYLE_BY_ID["dengeli"]).route(x, y)
        if route is None:
            raise ValueError("Bu noktaya güvenli rota bulunamadı.")
        self._follow(route, 0.22)
        self.goal = (float(x), float(y))
        self.mode = "goal"
        self.log("info", f"Hedef koordinat ({x:.1f}, {y:.1f}). Rota {route.length:.1f} m, {route.energy_wh:.2f} Wh.", "NAVİGASYON")
        return route

    def stop(self) -> None:
        if self.mission and self.mission.status == "active":
            self.pause_mission("Operatör durdurdu.")
        self.mode, self.cmd, self.follower, self.goal, self.route = "idle", (0.0, 0.0), None, None, None

    def emergency_stop(self, reason: str = "Operatör acil durdurma bastı.") -> None:
        if self.mission and self.mission.status == "active":
            self.pause_mission("Acil durdurma.")
        self.estop = True
        self.mode, self.cmd, self.follower = "idle", (0.0, 0.0), None
        self.v = self.w = 0.0
        self.arm.target = self.arm.q.copy()
        self.log("critical", reason, "GÜVENLİK")

    def release_estop(self) -> None:
        if self.estop:
            self.estop = False
            self.log("info", "Acil durdurma sıfırlandı.", "GÜVENLİK")

    def set_mast(self, pan: float, tilt: float) -> None:
        m = SPEC["mast"]
        self.mast_auto = False
        self.pan_target = float(np.clip(pan, m["pan"]["min"], m["pan"]["max"]))
        self.tilt_target = float(np.clip(tilt, m["tilt"]["min"], m["tilt"]["max"]))

    def move_arm(self, q: list[float] | None = None, pose: str | None = None, gripper: float | None = None) -> None:
        if self.estop:
            raise ValueError("Acil durdurma etkin.")
        if self.mission and self.mission.status == "active" and self.mission.phase == "sample":
            raise ValueError("Numune alma sürüyor. Kol şu an otonom kontrolde.")
        if pose:
            q = POSES[pose]["q"]
        self.arm.command(q if q is not None else self.arm.target, gripper)

    # ------------------------------------------------------------------ görev

    def start_mission(self, config: MissionConfig) -> Mission:
        config = config.validated()
        if self.estop:
            raise ValueError("Acil durdurma etkin. Önce sıfırlayın.")
        if self.mission and self.mission.status in ("active", "paused"):
            raise ValueError("Zaten süren bir görev var.")
        if config.targets is not None and not set(config.targets) <= set(self.targets):
            raise ValueError("Seçilen hedeflerden biri bu arazide yok.")
        self.mission = Mission(config, self.t, self.battery.used_wh, self.distance)
        self.mission.track.append((round(self.x, 2), round(self.y, 2)))
        self.mode = "mission"
        self.follower = None
        self.rescue = False
        self.log("info", f"Görev başladı: {config.name}. Karar yöntemi {STRATEGIES[config.strategy]}.", "GÖREV")
        self._request_decision("Görev başladı")
        return self.mission

    def pause_mission(self, reason: str) -> None:
        m = self.mission
        if m and m.status == "active":
            m.status = "paused"
            self._pending = None
            self.follower, self.cmd, self.mode = None, (0.0, 0.0), "idle"
            self.log("warning", f"Görev duraklatıldı. {reason}", "GÖREV")

    def resume_mission(self) -> None:
        m = self.mission
        if not m or m.status != "paused":
            raise ValueError("Duraklatılmış görev yok.")
        if self.estop:
            raise ValueError("Acil durdurma etkin. Önce sıfırlayın.")
        m.status, self.mode = "active", "mission"
        self._seq = []
        self.arm.command(POSES["home"]["q"], 0)
        self.log("info", "Görev sürdürülüyor.", "GÖREV")
        if m.phase == "return":
            self._begin_return("Görev sürdürüldü")
        else:
            self._request_decision("Görev sürdürüldü")

    def abort_mission(self, reason: str = "Operatör görevi sonlandırdı.") -> None:
        m = self.mission
        if m and m.status in ("active", "paused"):
            self._finish("aborted", reason)

    def _finish(self, status: str, reason: str) -> None:
        m = self.mission
        assert m
        self.log("info" if status == "completed" else "warning", f"Görev bitti. {reason}", "GÖREV")
        m.status, m.end_reason, m.target = status, reason, None
        self._pending = None
        self.follower, self.route, self.goal, self.cmd, self.mode = None, None, None, (0.0, 0.0), "idle"

    def _energy_left(self) -> float:
        m = self.mission
        assert m
        return min(m.config.energy_budget_wh - m.energy_used, self.battery.remaining_wh * 0.9)

    def _open_targets(self) -> list[Target]:
        m = self.mission
        assert m
        ids = m.config.targets
        return [t for t in self.targets.values() if t.status == "open" and (ids is None or t.id in ids)]

    def _request_decision(self, trigger: str) -> None:
        m = self.mission
        assert m
        m.phase = "evaluate"
        cfg = m.config
        ctx = Context(
            know=self.know if self.executor is None else self.know.snapshot(),
            x=self.x, y=self.y, home=self.world.base,
            targets=[Target(**t.__dict__) for t in self._open_targets()],
            memory=Memory(list(self.memory.visits)),
            energy_wh=self._energy_left(), time_s=cfg.time_limit_s - m.elapsed,
            reserve=cfg.reserve, risk_max=cfg.risk_max, profile=cfg.profile, weights=cfg.weights,
            horizon_weight=cfg.horizon_weight, current=m.target, night=self.night, trigger=trigger,
        )
        if self.executor is None:
            self._apply_decision(self._decide(ctx))
        else:
            self._pending = self.executor.submit(self._decide, ctx)

    def _decide(self, ctx: Context) -> dict[str, Any]:
        """MERAK-5 kararı. Kıyas stratejileri de aynı kısıtlar ve aynı rota planlayıcıyla çalışır."""
        m = self.mission
        assert m
        s = m.config.strategy
        if s != "merak5" and m.decisions:
            ctx.horizon_weight = 0.0  # ufuk planı kıyas stratejilerinde yalnızca başarı referansı için gerekir
        d = self.engine.evaluate(ctx)
        d["reference_plan"] = d["plan"]
        if s == "merak5" or not d["selected"]:
            return d
        ok = [c for c in d["candidates"] if not c["rejected"]]
        if ctx.current and any(c["id"] == ctx.current for c in ok):
            pick = next(c for c in ok if c["id"] == ctx.current)
        elif s == "nearest":
            pick = min(ok, key=lambda c: c["route"]["length"])
        elif s == "science":
            pick = max(ok, key=lambda c: c["belief"]["mean"])
        else:
            pick = ok[int(self.rng.integers(len(ok)))]
        for c in ok:
            c["status"] = "selected" if c is pick else "eligible"
        d["selected"], d["route"] = pick["id"], pick["route"]["points"]
        d["route_summary"] = {k: v for k, v in pick["route"].items() if k != "points"}
        d["alternatives"], d["plan"] = [], [pick["id"]]
        d["explanation"] = [f"{STRATEGIES[s]} stratejisi hedef {pick['id']} noktasını seçti. MERAK-5 puanı kullanılmadı."]
        return d

    def _apply_decision(self, d: dict[str, Any]) -> None:
        m = self.mission
        if not m or m.status != "active":
            return
        d = {"seq": len(m.decisions) + 1, "t": round(m.elapsed, 1), "strategy": m.config.strategy} | d
        self.decision = d
        m.decisions.append(d)
        if m.expected_value is None:
            by = {c["id"]: c["belief"]["mean"] for c in d["candidates"]}
            m.expected_value = sum(by.get(i, 0.0) for i in d["reference_plan"]) or None
        if d["selected"] is None:
            self.log("info", d["explanation"][0], "MERAK-5")
            self._begin_return(d["explanation"][0])
            return
        prev, m.target = m.target, d["selected"]
        if prev != m.target:
            self.log("info", d["explanation"][0], "MERAK-5" if m.config.strategy == "merak5" else "GÖREV")
        t = self.targets[m.target]
        route = CostMap(self.know, self.night).tree(self.x, self.y, STYLE_BY_ID[d["route_summary"]["style"]]).route(t.x, t.y)
        if route is None:
            t.failures += 1
            self._request_decision("Rota kapandı")
            return
        self._follow(route, APPROACH)
        self.goal = (t.x, t.y)
        m.phase = "navigate"
        self._believed[t.id] = belief(t, self.memory)[0]

    def _begin_return(self, reason: str) -> None:
        m = self.mission
        assert m
        m.target = None
        if math.hypot(self.x - self.world.base[0], self.y - self.world.base[1]) < 0.8:
            m.returned = True
            self._finish("completed", "Rover üste, tamamlanabilecek hedef kalmadı.")
            return
        route = None if self.rescue else CostMap(self.know, self.night).tree(self.x, self.y, STYLE_BY_ID["guvenli"]).route(*self.world.base)
        if route is None:
            route = CostMap(self.know, self.night, rescue=True).tree(self.x, self.y, STYLE_BY_ID["guvenli"]).route(*self.world.base)
            if route is None:
                self._finish("failed", "Üsse dönüş rotası bulunamadı.")
                return
            if not self.rescue:
                self.rescue = True
                self.log("warning", "Eğim sınırı içinde dönüş yolu kalmadı. Kurtarma kipi: daha dik yola izin verildi, hız düşürüldü.", "GÜVENLİK")
        self._follow(route, 0.45)
        self.goal = self.world.base
        m.phase = "return"

    def _follow(self, route: Route, tolerance: float) -> None:
        self.route = route
        self.follower = Follower(route.points, tolerance)
        self._seen_rev = self.know.revision
        self._blocked_since = None
        self._planned_risk = route.risk

    # ------------------------------------------------------------------ zaman adımı

    def step(self, dt: float) -> None:
        self.t += dt
        m = self.mission
        running = bool(m and m.status == "active")
        if self._pending is not None and self._pending.done():
            fut, self._pending = self._pending, None
            self._apply_decision(fut.result())

        v_cmd, w_cmd = self._autonomy(dt) if self.mode in ("goal", "mission") else self.cmd
        if self.estop or self.t < self._stuck_until or self.battery.soc <= 0.02:
            v_cmd = w_cmd = 0.0
        v_cmd, w_cmd = self._collision_guard(v_cmd, w_cmd)
        self._drive(v_cmd, w_cmd, dt)
        self._body(dt)

        self._lidar_clock += dt
        if self._lidar_clock >= self.lidar_period:
            self._lidar_clock = 0.0
            self._scan_now()
        if running and m:
            m.elapsed += dt
            m.energy_used = self.battery.used_wh - m.energy0
            m.distance = self.distance - m.distance0
            lx, ly = m.track[-1]
            if math.hypot(self.x - lx, self.y - ly) > 0.5:
                m.track.append((round(self.x, 2), round(self.y, 2)))
            if m.elapsed > m.config.time_limit_s and m.phase != "return" and m.status == "active":
                self.log("warning", "Görev süresi doldu.", "GÖREV")
                self._begin_return("Süre doldu")
            if m.status == "active" and self.battery.soc <= 0.02:
                self._finish("failed", "Batarya tükendi.")

    def _autonomy(self, dt: float) -> tuple[float, float]:
        m = self.mission
        if self.mode == "mission":
            assert m
            if m.phase == "evaluate":
                return 0.0, 0.0
            if m.phase == "align":
                return self._align()
            if m.phase == "sample":
                self._sample(dt)
                return 0.0, 0.0
        if self.follower is None:
            return 0.0, 0.0
        if self.t < self._backoff_until:
            return -0.18, 0.0
        if self._tilt_guard():
            return 0.0, 0.0

        self._replan_clock += dt
        if self._replan_clock > 1.0:
            self._replan_clock = 0.0
            if self._needs_replan():
                return 0.0, 0.0
        assert self.follower
        v, w, done = self.follower.command(self.x, self.y, self.yaw, self.speed_limit * self._slope_factor() * (0.5 if self.rescue else 1.0))
        if done:
            self.follower = None
            if self.mode == "goal":
                self.log("info", "Hedef koordinata ulaşıldı.", "NAVİGASYON")
                self.mode, self.goal, self.route = "idle", None, None
            elif m and m.phase == "return":
                m.returned = True
                self._finish("completed", "Rover üsse döndü.")
            elif m:
                m.phase = "align"
            return 0.0, 0.0
        return v, w

    def _slope_factor(self) -> float:
        tilt = math.degrees(max(abs(self.susp.pitch), abs(self.susp.roll)))
        return 1 - 0.5 * float(smoothstep(6, 18, tilt))

    def _tilt_guard(self) -> bool:
        """Eğim tasarım sınırını aşarsa geri çekilir ve öndeki bölgeyi geçilmez olarak öğrenir."""
        if math.degrees(max(abs(self.susp.pitch), abs(self.susp.roll))) < LIMITS["max_slope_deg"] + (8 if self.rescue else 3):
            return False
        ahead = 0.55
        spot = self.x + ahead * math.cos(self.yaw), self.y + ahead * math.sin(self.yaw)
        self.know.mark_steep(*spot)
        if self.rescue:
            self.know.mark_closed(*spot, 0.5)
        self._backoff_until = self.t + 5.0
        self._seen_rev = -1
        self.log("warning", "Eğim sınırı aşıldı. Rover geri çekiliyor, bölge geçilmez olarak işaretlendi.", "GÜVENLİK")
        return True

    def _route_risk(self, cm: CostMap, path: np.ndarray) -> float:
        return cm.evaluate(path).risk if len(path) > 1 else 0.0

    def _needs_replan(self) -> bool:
        """Yeni bilgi rotayı ya da kararı geçersiz kıldı mı?"""
        m = self.mission
        stuck = self._blocked_since is not None and self.t - self._blocked_since > 2.0
        changed = self.know.revision != self._seen_rev
        if self.mode == "mission" and m and m.phase == "navigate" and m.target:
            t = self.targets[m.target]
            now = belief(t, self.memory)[0]
            if abs(now - self._believed.get(t.id, now)) > 0.07:
                self._believed[t.id] = now
                self._request_decision(f"Hedef {t.id} için yeni gözlem: beklenen değer {now:.2f}")
                return True
        if not (changed or stuck):
            return False
        self._seen_rev = self.know.revision
        assert self.follower
        cm = CostMap(self.know, self.night, rescue=self.rescue)
        rest = self.follower.path[self.follower.index :]
        blocked = cm.blocked(rest)
        risk = self._route_risk(cm, rest)
        riskier = risk > self._planned_risk + 0.05
        if not (stuck or blocked or riskier):
            self._planned_risk = min(self._planned_risk, risk)
            return False
        why = "Yol tıkandı" if stuck else "Rota üzerinde yeni engel" if blocked else "Rota riski yükseldi"
        self._blocked_since = None
        if stuck and self._unjam():
            return True
        if self.mode == "goal" and self.goal:
            route = cm.tree(self.x, self.y, STYLE_BY_ID["dengeli"]).route(*self.goal)
            if route is None:
                self.log("warning", "Hedefe güvenli yol kalmadı.", "NAVİGASYON")
                self.mode, self.follower, self.goal, self.route = "idle", None, None, None
            else:
                self._follow(route, 0.22)
                self.log("info", f"{why}. Rota yeniden çizildi ({route.length:.1f} m).", "NAVİGASYON")
            return True
        assert m
        if m.phase == "return":
            self._begin_return(why)
        else:
            if stuck and m.target:
                self.targets[m.target].failures += 1
            self._request_decision(why)
        return True

    def _unjam(self) -> bool:
        """Yeni rota aynı yerde yine tıkandıysa geri çekilir ve engelin çevresini kapatır. Olmuyorsa operatör çağırır."""
        again = self._jam is not None and math.hypot(self.x - self._jam[0], self.y - self._jam[1]) < 0.9
        self._jams = self._jams + 1 if again else 0
        self._jam = (self.x, self.y)
        if self._jams == 0:
            return False
        if self._jams > 8:
            self._jams, self._jam = 0, None
            self.log("critical", "Rover bu noktadan kendi başına çıkamıyor. Operatör desteği gerekiyor.", "NAVİGASYON")
            if self.mode == "mission":
                self.pause_mission("Rover sıkıştı.")
            else:
                self.mode, self.follower, self.goal, self.route = "idle", None, None, None
            return True
        d, bearing = self.clearance
        ang = self.yaw + (bearing if d < 1.2 else 0.0)
        reach = min(d, 0.8) / max(math.cos(bearing), 0.5) if d < 1.2 else 0.6
        self.know.mark_closed(self.x + reach * math.cos(ang), self.y + reach * math.sin(ang), 0.5)
        self._backoff_until = self.t + 4.0
        self._seen_rev = -1
        self.log("warning", "Rota aynı yerde yine tıkandı. Rover geri çekiliyor, engelin çevresi kapatıldı.", "NAVİGASYON")
        return True

    def _align(self) -> tuple[float, float]:
        m = self.mission
        assert m and m.target
        t = self.targets[m.target]
        err = wrap(math.atan2(t.y - self.y, t.x - self.x) - self.yaw)
        dist = math.hypot(t.x - self.x, t.y - self.y)
        if abs(err) > 0.05:
            return 0.0, float(np.clip(err * 1.6, -0.5, 0.5))
        if dist > APPROACH + 0.05:
            return 0.12, 0.0
        if dist < APPROACH - 0.08:
            return -0.12, 0.0
        if abs(self.v) + abs(self.w) > 0.02:
            return 0.0, 0.0
        m.phase = "sample"
        bx, by, bz = self.to_body(t.x, t.y, float(self.world.height(t.x, t.y)))
        try:
            touch = inverse(bx, by, bz + 0.02)
            hover = inverse(bx, by, bz + 0.2)
        except Unreachable:
            t.failures += 1
            self.log("warning", f"Hedef {t.id} kolun erişimi dışında kaldı.", "KOL")
            m.target = None
            self._request_decision("Numune alınamadı")
            return 0.0, 0.0
        self._seq = [
            ("hover", 0.8, "Kol numune üzerine alınıyor"),
            ("touch", 9.0, "Karot alınıyor"),
            ("hover", 0.4, "Numune kaldırılıyor"),
            ("deposit", 1.2, "Numune depoya bırakılıyor"),
            ("home", 0.0, "Kol katlanıyor"),
        ]
        self._seq_q = {"hover": hover, "touch": touch, "deposit": POSES["deposit"]["q"], "home": POSES["home"]["q"]}
        self._start_arm_step()
        self.log("info", f"Hedef {t.id} üzerinde numune alma başladı.", "KOL")
        return 0.0, 0.0

    def _start_arm_step(self) -> None:
        name, dwell, _ = self._seq[0]
        self.arm.command(self._seq_q[name], 45 if name in ("hover", "deposit") else 12)
        self._dwell = dwell

    def _sample(self, dt: float) -> None:
        m = self.mission
        assert m and m.target
        if self.arm.busy:
            return
        self._dwell -= dt
        if self._dwell > 0:
            return
        done = self._seq.pop(0)[0]
        if self._seq:
            self._start_arm_step()
            if done == "deposit":
                self._store_sample()
            return
        m.target = None
        self._request_decision("Numune tamamlandı")

    def _store_sample(self) -> None:
        m = self.mission
        assert m and m.target
        t = self.targets[m.target]
        truth = next(s.true_value for s in self.world.samples if s.id == t.id)
        t.measured = float(np.clip(truth + (self.rng.normal(0, 0.02) if self.stochastic else 0), 0, 1))
        t.status = "sampled"
        self.memory.visits.append(Visit(t.id, t.kind, t.x, t.y, round(t.measured, 3), "sampled", round(m.elapsed, 1)))
        m.samples.append({"id": t.id, "kind": t.kind, "name": SAMPLE_KINDS[t.kind]["name"], "value": round(t.measured, 3), "t": round(m.elapsed, 1), "x": round(t.x, 2), "y": round(t.y, 2)})
        self.log("success", f"Numune {t.id} depolandı: {SAMPLE_KINDS[t.kind]['name']}, ölçülen değer {t.measured:.2f}.", "KOL")

    # ------------------------------------------------------------------ fizik

    def _collision_guard(self, v: float, w: float) -> tuple[float, float]:
        d = self.clearance[0]
        stop, slow = LIMITS["obstacle_stop"], LIMITS["obstacle_slow"]
        self.obstacle_level = "stop" if d < stop else "slow" if d < slow else "clear"
        if not self.safety or v <= 0:
            if v <= 0:
                self._blocked_since = None if self.obstacle_level != "stop" else self._blocked_since
                if v < 0 and self.safety and self.behind < stop:
                    return 0.0, w
            return v, w
        if d < stop:
            if self._blocked_since is None:
                self._blocked_since = self.t
                self.log("warning", f"Engel {d:.2f} m önde. İleri hareket durduruldu.", "GÜVENLİK")
            return 0.0, w
        self._blocked_since = None
        if d < slow:
            v *= 0.35 + 0.65 * (d - stop) / (slow - stop)
        return v, w

    def _drive(self, v_cmd: float, w_cmd: float, dt: float) -> None:
        a = LIMITS["max_accel"] * dt * (3 if self.estop else 1)
        self.v += float(np.clip(v_cmd - self.v, -a, a))
        aw = 1.6 * dt
        self.w += float(np.clip(w_cmd - self.w, -aw, aw))
        if abs(self.v) < 1e-4 and not v_cmd:
            self.v = 0.0
        if abs(self.w) < 1e-4 and not w_cmd:
            self.w = 0.0

        w = self.world
        ttype = w.terrain_type(self.x, self.y)
        pitch = self.susp.pitch
        climb = pitch if self.v >= 0 else -pitch
        slip = 0.015 + SLIP_GAIN[ttype] * max(math.tan(climb), 0.0) * 0.9 + (0.03 if ttype == SAND else 0)
        hazard = w.hazard_at(self.x, self.y)
        if hazard:
            slip += 0.45 * hazard.severity
        self.slip = float(min(slip, 0.92))
        moving = abs(self.v) > 0.005 or abs(self.w) > 0.01

        left, right = kin.wheel_speeds(self.v, self.w)
        self.wheel_rate = np.array([left] * 3 + [right] * 3)
        self.wheel_angle = (self.wheel_angle + self.wheel_rate * dt) % (2 * math.pi)
        vg, wg = self.v * (1 - self.slip), self.w * (1 - 0.35 * self.slip)
        if moving:
            mid = self.yaw + wg * dt / 2
            cp = math.cos(pitch)
            nx = self.x + vg * cp * math.cos(mid) * dt
            ny = self.y + vg * cp * math.sin(mid) * dt
            lim = w.half - 1.0
            nx, ny = float(np.clip(nx, -lim, lim)), float(np.clip(ny, -lim, lim))
            if self._hits_rock(nx, ny):
                self.v = 0.0
                if self._blocked_since is None:
                    self._blocked_since = self.t
            else:
                self.distance += math.hypot(nx - self.x, ny - self.y)
                self._incidents(math.hypot(nx - self.x, ny - self.y), hazard)
                self.x, self.y = nx, ny
            self.yaw = wrap(self.yaw + wg * dt)
            self.near = w.rocks_near(self.x, self.y, 1.0)
            self.susp = kin.settle(w, self.x, self.y, self.yaw, self.near)
        self.odom.step(self.v, self.w, dt, self.rng)

        # Kuvvet, akım, güç
        crr = float(ROLLING[ttype]) + (0.18 * hazard.severity if hazard else 0)
        force = max(rolling_force(crr, climb, w.g), 0.0) if abs(self.v) > 0.005 else 0.0
        loads = kin.wheel_loads(self.susp.pitch, self.susp.roll, _MASS, w.g)
        share = loads / loads.sum()
        scrub = 0.55 * loads * 0.72 * min(abs(self.w) / 0.5, 1.0) * 0.5
        self.motors.step(force * share + scrub, moving, dt, self.ambient)
        self.power = (drive_power(self.v, self.w, crr, climb, w.g) if moving else 0.0) + hotel_load(
            moving=moving, computing=self._pending is not None or self.mode == "mission", lights=self.night, arm=self.arm.busy or self._drilling,
        )
        self.battery.step(self.power, dt, self.ambient)
        if hazard and self.hazard_id != hazard.id:
            self.log("warning", f"Tehlikeli bölge {hazard.id}: {HAZARD_KINDS[hazard.kind]}. Kayma arttı.", "ARAZİ")
        self.hazard_id = hazard.id if hazard else None

    @property
    def ambient(self) -> float:
        return 6.0 if self.night else 24.0

    @property
    def _drilling(self) -> bool:
        return bool(self._seq and self._seq[0][0] == "touch" and not self.arm.busy)

    def _hits_rock(self, x: float, y: float) -> bool:
        near = self.near
        if not len(near):
            return False
        rk = self.world.rocks[near]
        rk = rk[rk["h"] > LIMITS["max_step"]]
        if not len(rk):
            return False
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        dx, dy = rk["x"] - x, rk["y"] - y
        bx, by = np.abs(c * dx + s * dy), np.abs(-s * dx + c * dy)
        gap = np.hypot(np.maximum(bx - 0.45, 0), np.maximum(by - 0.35, 0)) - rk["r"] * 0.85
        now_dx, now_dy = rk["x"] - self.x, rk["y"] - self.y
        closing = np.hypot(dx, dy) < np.hypot(now_dx, now_dy)
        return bool(((gap < 0) & closing).any())

    def _incidents(self, ds: float, hazard: Any) -> None:
        """Gerçek arazi riskine göre rastgele olay üretir. Olay süre ve enerji kaybettirir."""
        if not self.stochastic or not self.mission or self.mission.status != "active":
            return
        slope = self.world.slope_at(self.x, self.y)
        p = 0.012 * float(smoothstep(11, 24, slope)) + (hazard.severity * 0.055 if hazard else 0.0)
        if p > 0 and self.rng.random() < p * ds:
            kind = {"kum_tuzagi": "Tekerler kuma battı", "gevsek_yamac": "Yamaçta kayma", "yarik": "Teker yarığa sıkıştı"}.get(
                hazard.kind if hazard else "", "Dik eğimde patinaj")
            self._stuck_until = self.t + 40.0
            self.battery.step(110.0, 40.0, self.ambient)
            self.mission.incidents.append({"t": round(self.mission.elapsed, 1), "text": kind, "x": round(self.x, 2), "y": round(self.y, 2)})
            self.log("warning", f"{kind}. Kurtarma manevrası 40 s sürüyor.", "ARAZİ")

    def _body(self, dt: float) -> None:
        if not self.estop:
            self.arm.step(dt)
            if self.mast_auto:
                self._auto_mast()
            for cur, tgt, rate in (("pan", self.pan_target, 70.0), ("tilt", self.tilt_target, 45.0)):
                now = getattr(self, cur)
                setattr(self, cur, now + float(np.clip(tgt - now, -rate * dt, rate * dt)))
        busy = self._pending is not None or (self.mission is not None and self.mission.phase == "evaluate" and self.mission.status == "active")
        load = 21 + (17 if self.v or self.w else 0) + (34 if busy else 0) + (8 if self.mode == "mission" else 0)
        k = min(dt / 2.5, 1.0)
        self.cpu += (load + self.rng.normal(0, 5) - self.cpu) * k
        self.ram += (37 + 9 * self.know.explored_ratio * 2 + (6 if self.mode == "mission" else 0) - self.ram) * min(dt / 12, 1.0)
        self.cpu_temp += (self.ambient + 15 + 0.36 * self.cpu - self.cpu_temp) * min(dt / 45, 1.0)
        tilt = math.degrees(max(abs(self.susp.pitch), abs(self.susp.roll)))
        if tilt > 32 and not self.estop:
            self.emergency_stop(f"Devrilme koruması: eğim {tilt:.0f} derece.")

    def _auto_mast(self) -> None:
        t = self.targets.get(self.mission.target) if self.mission and self.mission.target else None
        if t and math.hypot(t.x - self.x, t.y - self.y) < 14:
            d = math.hypot(t.x - self.x, t.y - self.y)
            self.pan_target = float(np.clip(math.degrees(wrap(math.atan2(t.y - self.y, t.x - self.x) - self.yaw)), -170, 170))
            self.tilt_target = float(np.clip(-math.degrees(math.atan2(0.9, max(d, 0.3))), -45, 10))
        elif self.v:
            self.pan_target = 32 * math.sin(self.t * 0.35)
            self.tilt_target = -8.0
        else:
            self.pan_target, self.tilt_target = 0.0, -5.0

    def _scan_now(self) -> None:
        self.scan = lidar_scan(self.world, self.x, self.y, self.yaw, self.rng, self.susp.pitch, self.susp.roll)
        self.clearance = corridor_clearance(self.scan, 0.37)
        self.behind = corridor_clearance(self.scan, 0.37, back=True)[0]
        for kind, val in self.know.observe(self.x, self.y, self.yaw, self.scan):
            if kind == "hazard":
                z = next(h for h in self.world.hazards if h.id == val)
                self.log("warning", f"Yeni tehlikeli bölge haritaya işlendi: {z.id}, {HAZARD_KINDS[z.kind]}.", "ALGILAMA")
        self._observe_targets()

    def _observe_targets(self) -> None:
        look = self.yaw + math.radians(self.pan)
        for t in self.targets.values():
            if t.status != "open":
                continue
            d = math.hypot(t.x - self.x, t.y - self.y)
            if d > CAM["range"] or abs(wrap(math.atan2(t.y - self.y, t.x - self.x) - look)) > math.radians(CAM["fov_deg"] / 2):
                continue
            sigma = 0.05 + 0.018 * d
            if t.remote is None or sigma < t.remote[1] - 0.03:
                truth = next(s.true_value for s in self.world.samples if s.id == t.id)
                first = t.remote is None
                t.remote = (float(np.clip(truth + self.rng.normal(0, sigma), 0, 1)), sigma)
                if first:
                    self.log("info", f"Hedef {t.id} kamerada görüldü ({d:.1f} m). Değer tahmini güncellendi.", "ALGILAMA")

    # ------------------------------------------------------------------ dönüşümler ve durum

    def body_origin(self) -> tuple[np.ndarray, np.ndarray]:
        """Gövde ekseninin (base_footprint) dünya konumu ve dönüş matrisi."""
        cy, sy = math.cos(self.yaw), math.sin(self.yaw)
        cp, sp = math.cos(-self.susp.pitch), math.sin(-self.susp.pitch)
        cr, sr = math.cos(self.susp.roll), math.sin(self.susp.roll)
        rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
        ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
        rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
        rot = rz @ ry @ rx
        pivot = np.array([self.x, self.y, self.susp.z])
        return pivot - rot @ np.array([0, 0, kin.PZ]), rot

    def to_body(self, x: float, y: float, z: float) -> tuple[float, float, float]:
        o, rot = self.body_origin()
        p = rot.T @ (np.array([x, y, z]) - o)
        return float(p[0]), float(p[1]), float(p[2])

    def comms(self) -> dict[str, Any]:
        bx, by = self.world.base
        d = max(math.hypot(self.x - bx, self.y - by), 1.0)
        rssi = -36 - 21 * math.log10(d)
        s = np.linspace(0, 1, 24)[1:-1]
        z0, z1 = float(self.world.height(bx, by)) + 2.5, float(self.world.height(self.x, self.y)) + 0.85
        blocked = self.world.height(bx + (self.x - bx) * s, by + (self.y - by) * s) > z0 + (z1 - z0) * s
        if blocked.any():
            rssi -= 11
        q = float(np.clip((rssi + 90) / 45, 0, 1))
        return {
            "rssi": round(rssi, 1), "quality": round(q, 3), "los": not bool(blocked.any()),
            "latency_ms": round(9 + 46 * (1 - q) ** 2 + 0.05 * d, 1), "loss": round(0.2 + 6 * (1 - q) ** 3, 2), "range_m": round(d, 1),
        }

    def alerts(self) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []

        def add(level: str, code: str, text: str) -> None:
            out.append({"level": level, "code": code, "text": tr(text)})

        if self.estop:
            add("critical", "ESTOP", "Acil durdurma etkin. Motorlar kilitli.")
        soc = self.battery.soc * 100
        if soc < 10:
            add("critical", "BAT", f"Batarya kritik: %{soc:.0f}")
        elif soc < 25:
            add("warning", "BAT", f"Batarya düşük: %{soc:.0f}")
        hot = float(self.motors.temp.max())
        if hot > 80:
            add("critical", "MOT", f"Motor sıcaklığı {hot:.0f} °C")
        elif hot > 62:
            add("warning", "MOT", f"Motor sıcaklığı {hot:.0f} °C")
        if self.cpu_temp > 75:
            add("warning", "CPU", f"İşlemci sıcaklığı {self.cpu_temp:.0f} °C")
        tilt = math.degrees(max(abs(self.susp.pitch), abs(self.susp.roll)))
        if tilt > 18:
            add("warning", "TILT", f"Gövde eğimi {tilt:.0f} derece")
        if self.hazard_id:
            add("warning", "HAZ", f"Rover tehlikeli bölgede: {self.hazard_id}")
        if self.obstacle_level == "stop":
            add("warning", "OBS", f"Engel {self.clearance[0]:.2f} m önde")
        if not self.safety:
            add("warning", "SAFE", "Çarpışma önleme kapalı")
        if self.t < self._stuck_until:
            add("warning", "STUCK", f"Kurtarma manevrası: {self._stuck_until - self.t:.0f} s")
        return out

    def snapshot(self) -> dict[str, Any]:
        s = self.susp
        z = float(self.world.height(self.x, self.y))
        lat, lon, alt = to_geodetic(self.x, self.y, z)
        r1 = lambda a: [round(float(v), 1) for v in a]  # noqa: E731
        r3 = lambda a: [round(float(v), 3) for v in a]  # noqa: E731
        f = self.follower
        return {
            "t": round(self.t, 2),
            "mode": self.mode,
            "estop": self.estop,
            "night": self.night,
            "safety": self.safety,
            "pose": {"x": round(self.x, 3), "y": round(self.y, 3), "z": round(s.z - kin.PZ, 3), "yaw": round(self.yaw, 4), "pitch": round(s.pitch, 4), "roll": round(s.roll, 4)},
            "suspension": {"rocker": r3(s.rocker), "bogie": r3(s.bogie)},
            "wheels": {"angle": r3(self.wheel_angle), "rate": r3(self.wheel_rate), "temp": r1(self.motors.temp), "current": [round(float(v), 2) for v in self.motors.current], "slip": round(self.slip, 3)},
            "velocity": {"v": round(self.v * (1 - self.slip), 3), "w": round(self.w, 3), "limit": self.speed_limit},
            "odometer": round(self.distance, 2),
            "battery": {"soc": round(self.battery.soc, 4), "voltage": round(self.battery.voltage, 2), "current": round(self.battery.current, 2), "power": round(self.power, 1), "temp": round(self.battery.temp, 1), "used_wh": round(self.battery.used_wh, 3), "remaining_wh": round(self.battery.remaining_wh, 1)},
            "computer": {"cpu": round(self.cpu, 1), "ram": round(self.ram, 1), "temp": round(self.cpu_temp, 1)},
            "devices": {"camera": "ok", "lidar": "ok", "imu": "ok", "gnss": "ok", "arm": "ok"},
            "comms": self.comms(),
            "gnss": {"lat": round(lat, 7), "lon": round(lon, 7), "alt": round(alt, 1), "sats": 12},
            "arm": {"q": r1(self.arm.q), "gripper": round(self.arm.gripper, 1), "tip": r3(self.arm.tip()), "busy": self.arm.busy, "drilling": self._drilling, "step": self._seq[0][2] if self._seq else None},
            "mast": {"pan": round(self.pan, 1), "tilt": round(self.tilt, 1), "auto": self.mast_auto},
            "obstacle": {"distance": round(self.clearance[0], 2) if self.clearance[0] < LIDAR_RANGE else None, "bearing": round(math.degrees(self.clearance[1]), 1), "level": self.obstacle_level},
            "terrain": {"type": self.world.terrain_type(self.x, self.y), "slope": round(self.world.slope_at(self.x, self.y), 1), "hazard": self.hazard_id},
            "nav": {"goal": [round(self.goal[0], 2), round(self.goal[1], 2)] if self.goal else None, "remaining": round(f.remaining(self.x, self.y), 1) if f else None},
            "explored": round(self.know.explored_ratio, 4),
            "mission": self.mission.summary() | {"phase_name": PHASE_NAMES.get(self.mission.phase, "")} if self.mission else None,
            "alerts": self.alerts(),
        }


_MASS = float(sum(m["kg"] for m in SPEC["mass_budget"]))
assert TRACK > 0


def run_headless(params: WorldParams, config: MissionConfig, *, seed: int = 1, dt: float = 0.25, max_s: float | None = None,
                 stochastic: bool = True) -> Simulation:
    """Görevi gerçek zamandan bağımsız, mümkün olan en hızlı biçimde sonuna kadar yürütür."""
    sim = Simulation(params, seed=seed, lidar_period=0.5, stochastic=stochastic)
    sim.start_mission(config)
    limit = max_s or config.time_limit_s * 1.6
    while sim.mission and sim.mission.status == "active" and sim.t < limit:
        sim.step(dt)
    if sim.mission and sim.mission.status == "active":
        sim._finish("failed", "Görev, izin verilen simülasyon süresinde bitmedi.")
    elif sim.mission and sim.mission.status == "paused":
        sim._finish("failed", "Rover güvenlik nedeniyle durdu ve başsız çalışmada operatör yok.")
    return sim
