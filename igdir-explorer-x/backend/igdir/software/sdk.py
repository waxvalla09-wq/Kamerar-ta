"""Betiklerin `import rover` ile kullandığı komutlar. Yalnız kendi sanal rover'ını sürer, platformdaki rover'a dokunmaz."""

from __future__ import annotations

import difflib
import inspect
import math
import time as _clock
from typing import Any, Callable, NamedTuple

import numpy as np

from ..core.merak5 import Context, Memory
from ..core.merak5 import Target as _Target
from ..core.mission import MissionConfig
from ..core.sensors import LIDAR_RANGE, LIDAR_RAYS, ultrasonic
from ..core.simulation import Simulation, wrap
from ..core.spec import LIMITS
from ..core.text import num
from ..core.world import SAMPLE_KINDS, WorldParams

DT = 0.05  # elle sürüşte adım (s), platformdaki simülasyonla aynı
FAST_DT = 0.1  # görev ve hedefe gidişte
MAX_TIME = 3600.0  # bir betiğin kullanabileceği simülasyon süresi (s)
MAX_LINES, MAX_CHARS = 2000, 200_000
ANGLES = np.degrees(-math.pi + np.arange(LIDAR_RAYS) * math.tau / LIDAR_RAYS)


class RoverError(Exception):
    """Rover komutu yerine getiremedi. `try` ile yakalanabilir."""


class Pose(NamedTuple):
    x: float
    y: float
    yaw: float


class Reading(NamedTuple):
    angle: float
    distance: float | None


class Battery(NamedTuple):
    percent: float
    voltage: float
    used_wh: float


class Target(NamedTuple):
    id: str
    kind: str
    x: float
    y: float
    expected: float
    status: str


class Sample(NamedTuple):
    id: str
    kind: str
    value: float


class Candidate(NamedTuple):
    id: str
    score: float | None
    rejected: str | None
    value: float
    distance: float | None
    energy_wh: float | None
    risk: float | None


class Rover:
    """Her komut simülasyonu ilerletir ve iş bitince döner."""

    def __init__(self, params: WorldParams, emit: Callable[[dict[str, Any]], None], pace: float = 0.0, budget_s: float = 60.0) -> None:
        self._sim = Simulation(params, seed=1, lidar_period=0.1)
        self._emit, self._pace, self._budget = emit, pace, budget_s
        self._wall = _clock.monotonic()
        self._shown = -1.0
        self._route: Any = None
        self._seen = max((e["seq"] for e in self._sim.events), default=0)
        self._quiet = False
        self._lines = self._chars = 0
        self._samples: list[Sample] = []
        self.home = (round(self._sim.world.base[0], 2), round(self._sim.world.base[1], 2))
        self._show()

    def __getattr__(self, name: str) -> Any:
        """Yalnız bulunamayan adlar için çağrılır: yanlış yazılan komutun doğrusunu önerir."""
        if name.startswith("_"):
            raise AttributeError(name)
        near = difflib.get_close_matches(name, ["home", *(m for m in dir(type(self)) if not m.startswith("_"))], 1, 0.5)
        raise AttributeError(f"rover.{name} diye bir komut yok." + (f" rover.{near[0]} mi demek istediniz?" if near else ""))

    # ------------------------------------------------------------------ hareket

    def drive(self, v: float, w: float = 0.0, seconds: float = 1.0) -> None:
        """`v` m/s ileri (eksi: geri) ve `w` rad/s sola dönüş hızıyla `seconds` saniye sürer."""
        self._check(v, w, seconds)
        end = self._sim.t + min(seconds, MAX_TIME)
        while self._sim.t < end - 1e-6:
            self._sim.manual(float(v), float(w))
            self._step(DT)
        self._sim.manual(0.0, 0.0)

    def move(self, meters: float, speed: float = 0.3) -> float:
        """Düz gider (eksi: geri) ve gidebildiği yolu döndürür. Önü kapanırsa durur."""
        self._check(meters, speed)
        s, side = self._sim, 1 if meters >= 0 else -1
        x, y, yaw = s.x, s.y, s.yaw
        gone, still = 0.0, 0.0
        while gone < abs(meters) - 0.005:
            left = abs(meters) - gone
            v = min(abs(speed), LIMITS["max_speed"], math.sqrt(2 * LIMITS["max_accel"] * 0.7 * left) + 0.02)
            s.manual(side * v, float(np.clip(1.5 * wrap(yaw - s.yaw), -0.4, 0.4)))
            self._step(DT)
            gone = side * ((s.x - x) * math.cos(yaw) + (s.y - y) * math.sin(yaw))
            still = still + DT if abs(s.v) < 0.01 else 0.0
            if still > 1.5:
                self.log("Yol kapalı, rover durdu.")
                break
        self._halt()
        return round(side * ((s.x - x) * math.cos(yaw) + (s.y - y) * math.sin(yaw)), 3)

    def turn(self, degrees: float, rate: float = 0.6) -> float:
        """Yerinde döner, artı değer soladır. Dönebildiği açıyı döndürür."""
        self._check(degrees, rate)
        s, want, done, last = self._sim, math.radians(degrees), 0.0, self._sim.yaw
        limit = s.t + abs(want) / 0.1 + 10
        while abs(want - done) > 0.008 and s.t < limit:
            err = want - done
            w = min(abs(rate), LIMITS["max_yaw_rate"], math.sqrt(1.6 * abs(err)) * 0.8 + 0.03)
            s.manual(0.0, math.copysign(w, err))
            self._step(DT)
            done, last = done + wrap(s.yaw - last), s.yaw
        self._halt()
        return round(math.degrees(done + wrap(s.yaw - last)), 2)

    def goto(self, x: float, y: float) -> None:
        """Haritadaki noktaya kendi planladığı yoldan gider. Yol yoksa ya da varamazsa RoverError verir."""
        self._check(x, y)
        s = self._sim
        try:
            s.go_to(float(x), float(y))
        except ValueError as e:
            raise RoverError(str(e)) from None
        while s.mode == "goal":
            self._step(FAST_DT)
        if math.dist((s.x, s.y), (x, y)) > 0.5:
            raise RoverError("Hedefe varılamadı: " + (s.events[-1]["text"] if s.events else "yol kapandı."))
        self._halt()

    def stop(self) -> None:
        """Durur."""
        self._halt()

    def wait(self, seconds: float) -> None:
        """Yerinde bekler."""
        self._check(seconds)
        end = self._sim.t + seconds
        while self._sim.t < end - 1e-6:
            self._step(DT)

    # ------------------------------------------------------------------ ölçüm

    def pose(self) -> Pose:
        """Konum (m) ve yön (derece, sola artar). Simülasyonun kendisinden gelir, hatasızdır."""
        s = self._sim
        return Pose(round(s.x, 3), round(s.y, 3), round(math.degrees(s.yaw), 2))

    def scan(self) -> list[Reading]:
        """Son LiDAR turu: 240 ışının açısı (derece, 0 ön, sola artar) ve uzaklığı (m, engel yoksa None)."""
        return [Reading(round(float(a), 1), None if d >= LIDAR_RANGE - 0.001 else round(float(d), 3)) for a, d in zip(ANGLES, self._sim.scan)]

    def front(self) -> float:
        """Rover'ın genişliğinde, öndeki ilk engele uzaklık (m). Yol açıksa 12."""
        return round(float(self._sim.clearance[0]), 3)

    def ultrasonic(self) -> dict[str, float | None]:
        """Dört ultrasonik sensörün ölçümü (m): on_sol, on_sag, arka_sol, arka_sag."""
        return {k: None if v is None else round(float(v), 3) for k, v in ultrasonic(self._sim.scan).items()}

    def battery(self) -> Battery:
        """Doluluk (yüzde), gerilim (V) ve harcanan enerji (Wh)."""
        b = self._sim.battery
        return Battery(round(b.soc * 100, 1), round(b.voltage, 2), round(b.used_wh, 3))

    def targets(self) -> list[Target]:
        """Numune hedefleri: ad, tür, yer, beklenen değer (0 - 1) ve durum (`open` ya da `sampled`)."""
        return [Target(t.id, SAMPLE_KINDS[t.kind]["name"], round(t.x, 2), round(t.y, 2), round(t.measured if t.measured is not None else t.orbital, 2), t.status) for t in self._sim.targets.values()]

    def time(self) -> float:
        """Betiğin başından beri geçen simülasyon süresi (s)."""
        return round(self._sim.t, 2)

    # ------------------------------------------------------------------ kol, kamera, görev

    def look(self, pan: float, tilt: float = 0.0) -> None:
        """Direk kamerasını çevirir (derece, sola ve yukarı artar)."""
        self._check(pan, tilt)
        s = self._sim
        s.set_mast(pan, tilt)
        while max(abs(s.pan - s.pan_target), abs(s.tilt - s.tilt_target)) > 0.5:
            self._step(DT)

    def arm(self, pose: str) -> None:
        """Kolu hazır bir duruşa götürür: home, ready, sample, inspect, deposit."""
        from ..core.arm import POSES

        if pose not in POSES:
            raise RoverError("Böyle bir duruş yok. Olanlar: " + ", ".join(POSES))
        self._sim.move_arm(pose=pose)
        while self._sim.arm.busy:
            self._step(DT)

    def sample(self, id: str) -> Sample:
        """Hedefe yanaşır, numuneyi alır ve kolu katlar. Alınamazsa RoverError verir."""
        s = self._sim
        t = s.targets.get(str(id))
        if t is None:
            raise RoverError(f"{id} adında hedef yok.")
        if t.status != "open":
            raise RoverError(f"{id} hedefinden numune zaten alındı.")
        self._quiet = True  # tek hedeflik görevin kendi iletileri betiğin çıktısını doldurmasın
        try:
            m = s.start_mission(MissionConfig(name="Betik", strategy="nearest", energy_budget_wh=60, time_limit_s=3000, risk_max=1.0, targets=[t.id]))
            while m.status == "active" and m.phase != "return":
                self._step(FAST_DT)
            if m.status in ("active", "paused"):
                s.abort_mission("Betik")
            self._show_events()
        finally:
            self._quiet = False
        self._halt()
        if not m.samples:
            why = next((e["text"] for e in reversed(m.log) if e["level"] in ("warning", "critical") and e["source"] != "GÖREV"), "güvenli yol bulunamadı.")
            raise RoverError(f"{id} hedefinden numune alınamadı: {why}")
        got = m.samples[-1]
        out = Sample(got["id"], got["name"], got["value"])
        self._samples.append(out)
        self._emit({"t": "sample", "at": self.time(), "id": out.id, "kind": out.kind, "value": out.value, "x": got["x"], "y": got["y"]})
        return out

    def mission(self, strategy: str = "merak5", profile: str = "dengeli", energy_wh: float = 8.0, minutes: float = 20.0, risk: float = 0.25) -> dict[str, Any]:
        """Tam otonom görev. `strategy`: merak5, nearest, science ya da random. Özetini sözlük olarak döndürür."""
        s = self._sim
        try:
            m = s.start_mission(MissionConfig(name="Betik görevi", strategy=strategy, profile=profile, energy_budget_wh=energy_wh, time_limit_s=minutes * 60, risk_max=risk))
        except (ValueError, KeyError) as e:
            raise RoverError(str(e)) from None
        had = 0
        while m.status == "active":
            self._step(FAST_DT)
            for got in m.samples[had:]:
                self._samples.append(Sample(got["id"], got["name"], got["value"]))
                self._emit({"t": "sample", "at": self.time(), "id": got["id"], "kind": got["name"], "value": got["value"], "x": got["x"], "y": got["y"]})
            had = len(m.samples)
        if m.status == "paused":
            s.abort_mission("Rover yardımsız sürdüremedi.")
        self._halt()
        return {
            "samples": [v["id"] for v in m.samples], "value": round(sum(v["value"] for v in m.samples), 3), "energy_wh": round(m.energy_used, 2),
            "distance_m": round(m.distance, 1), "minutes": round(m.elapsed / 60, 1), "returned": m.returned,
        }

    def candidates(self, energy_wh: float = 8.0, minutes: float = 20.0, risk: float = 0.25, profile: str = "dengeli") -> list[Candidate]:
        """MERAK-5'in hedefleri şu anki yerden değerlendirmesi, en iyisi başta. Elenenlerin `rejected` alanında nedeni yazar."""
        s = self._sim
        open_ = [_Target(**t.__dict__) for t in s.targets.values() if t.status == "open"]
        if not open_:
            return []
        try:
            d = s.engine.evaluate(Context(know=s.know, x=s.x, y=s.y, home=s.world.base, targets=open_, memory=Memory(list(s.memory.visits)), energy_wh=energy_wh, time_s=minutes * 60, risk_max=risk, profile=profile, night=s.night))
        except KeyError:
            raise RoverError("Böyle bir ağırlık profili yok.") from None
        rows = [
            Candidate(c["id"], None if c["rejected"] else round(c["score"], 1), c["rejected"] or None, round(c["belief"]["mean"], 2), *((round(c["route"]["length"], 1), round(c["route"]["energy_wh"], 2), round(c["route"]["risk"], 3)) if c["route"] else (None, None, None)))
            for c in d["candidates"]
        ]
        return sorted(rows, key=lambda c: (c.rejected is not None, -(c.score or 0)))

    # ------------------------------------------------------------------ çıktı

    def log(self, text: Any) -> None:
        """Çıktı bölümüne zamanıyla birlikte yazar."""
        self._write("log", str(text))

    def plot(self, name: str, value: float) -> None:
        """Adı verilen grafiğe şu anki değeri ekler."""
        self._check(value)
        self._emit({"t": "plot", "name": str(name)[:40], "at": self.time(), "value": round(float(value), 4)})

    def mark(self, x: float, y: float, text: str = "") -> None:
        """Haritaya işaret koyar."""
        self._check(x, y)
        self._emit({"t": "mark", "x": round(float(x), 2), "y": round(float(y), 2), "text": str(text)[:40]})

    # ------------------------------------------------------------------ iç işler

    def _write(self, kind: str, text: str) -> None:
        if self._lines > MAX_LINES or self._chars > MAX_CHARS:
            return
        self._lines, self._chars = self._lines + 1, self._chars + len(text)
        if self._lines > MAX_LINES or self._chars > MAX_CHARS:
            text = "Çıktı çok uzadı, kalanı gösterilmiyor."
        self._emit({"t": kind, "at": self.time(), "text": text[:4000]})

    @staticmethod
    def _check(*values: Any) -> None:
        for v in values:
            if isinstance(v, bool) or not isinstance(v, (int, float, np.integer, np.floating)) or not math.isfinite(v):
                raise RoverError(f"Komutta sonlu bir sayı bekleniyordu, {v!r} geldi.")

    def _halt(self) -> None:
        s = self._sim
        s.manual(0.0, 0.0)
        for _ in range(100):
            if abs(s.v) + abs(s.w) < 0.002:
                break
            self._step(DT)

    def _step(self, dt: float) -> None:
        s = self._sim
        if s.t > MAX_TIME:
            raise RoverError(f"Betik bir saatlik simülasyon sınırını aştı ({num(MAX_TIME, 0)} s).")
        s.step(dt)
        if s.estop:
            raise RoverError("Rover acil durdu: " + s.events[-1]["text"])
        if s.t - self._shown >= 0.25:
            self._show()
        if self._pace:
            ahead = s.t / self._pace - (_clock.monotonic() - self._wall)
            if ahead > 0.01:
                _clock.sleep(min(ahead, 0.5))
            elif ahead < -0.5:  # yavaş kalan betik sonra hızlanıp yetişmeye çalışmaz
                self._wall = _clock.monotonic() - s.t / self._pace
        if _clock.process_time() > self._budget:
            raise RoverError(f"Hesaplama süresi doldu ({num(self._budget, 0)} s).")

    def _show_events(self) -> None:
        for e in list(self._sim.events):
            if e["seq"] > self._seen:
                self._seen = e["seq"]
                if not self._quiet or e["level"] == "warning" and e["source"] != "GÖREV":
                    self._emit({"t": "event", "at": self.time(), "level": e["level"], "source": e["source"], "text": e["text"]})

    def _show(self) -> None:
        s = self._sim
        self._shown = s.t
        self._emit({"t": "pose", "at": round(s.t, 2), "x": round(s.x, 2), "y": round(s.y, 2), "yaw": round(s.yaw, 3), "v": round(s.v, 2)})
        if s.route is not self._route:
            self._route = s.route
            self._emit({"t": "route", "points": s.route.polyline(2) if s.route else None})
        self._show_events()

    def _stats(self) -> dict[str, Any]:
        s = self._sim
        return {
            "time_s": round(s.t, 1), "distance_m": round(s.distance, 1), "energy_wh": round(s.battery.used_wh, 2), "samples": [v._asdict() for v in self._samples],
            "from_home_m": round(math.dist((s.x, s.y), s.world.base), 2),
        }


def reference() -> list[dict[str, str]]:
    """Komutların listesi, ekrandaki yardım için."""
    out = [{"name": "home", "call": "rover.home", "doc": "Başlangıç noktası (x, y)."}]
    for name, f in inspect.getmembers(Rover, inspect.isfunction):
        if not name.startswith("_"):
            args = [p for p in inspect.signature(f).parameters.values() if p.name != "self"]
            call = ", ".join(p.name if p.default is p.empty else f"{p.name}={p.default!r}" for p in args)
            out.append({"name": name, "call": f"rover.{name}({call})", "doc": inspect.getdoc(f) or "", "line": str(f.__code__.co_firstlineno)})
    out[1:] = sorted(out[1:], key=lambda r: int(r.pop("line")))
    return out
