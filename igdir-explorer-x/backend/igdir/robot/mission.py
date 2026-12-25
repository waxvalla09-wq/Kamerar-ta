"""Gerçek rover'da MERAK-5 görevi: karar, navigasyon, hizalanma, numune ve dönüş.

ROS'a bağımlı değildir. Rover'dan istediği her şey `Body` arayüzündedir; ROS düğümü ve testler onu ayrı ayrı karşılar.
Kararlar simülasyondakiyle aynı motordan çıkar. İki fark vardır: yolu Nav2 sürer ve numunenin bilimsel değerini ölçen bir
aygıt yoktur. Bu yüzden değer alanı boş kalır, kayıtta yalnız gidilirken beklenen değer yazar.
"""

from __future__ import annotations

import math
from concurrent.futures import Executor, Future
from dataclasses import asdict
from typing import Any, Protocol

import numpy as np

from ..core.merak5 import Context, Memory, Merak5, Target, Visit, belief
from ..core.mission import STRATEGIES, Mission, MissionConfig, decide
from ..core.planner import STYLE_BY_ID, CostMap
from ..core.sensors import Knowledge
from ..core.text import tr
from ..core.world import SAMPLE_KINDS
from .collect import REACH

STANDOFF = 0.95  # Nav2'nin rover'ı bırakacağı uzaklık (m). Kalanını hizalanma tamamlar
HOME_RADIUS = 0.5
CLOSE, CLOSE_S = 0.35, 6.0  # Nav2 hedefe bu kadar yaklaşıp bu süre oyalanırsa kalan işi hizalanma üstlenir (m, s)
EXPECTED_SIGMA = 0.12  # operatörün verdiği beklenen değerin belirsizliği
ALIGN_LIMIT_S = 60.0
VIEW_NEAR = 0.72  # direk kamerası bundan yakını göremez (m)
CONFIRM_S = 4.0  # rover geri çekildikten sonra kameradan yeni görüntü beklenecek süre
SAME_PLACE = 0.08  # bu kadar yakında görülen taş, alınması gereken taştır (m)
TUBES = 6


class Body(Protocol):
    def pose(self) -> tuple[float, float, float] | None:
        """Harita ekseninde konum (m) ve yön (rad)."""

    def energy(self) -> tuple[float, float] | None:
        """Açılıştan beri harcanan ve bataryada kalan enerji (Wh)."""

    def knowledge(self) -> Knowledge | None:
        """Haritadan üretilen bilgi."""

    def navigate(self, x: float, y: float, yaw: float) -> None: ...

    def nav_state(self) -> str:
        """active, done ya da failed"""

    def drive(self, v: float, w: float) -> None: ...

    def sighting(self, x: float, y: float) -> tuple[float, float] | None:
        """Kameranın bu noktanın yakınında gördüğü numunenin harita konumu."""

    def looked(self, since: float) -> bool:
        """Kamera bu andan sonra numune yerine baktı mı?"""

    def collect(self, x: float, y: float, tube: int, drill: bool) -> None: ...

    def collect_state(self) -> tuple[str, str]:
        """(active, done ya da failed), açıklama"""

    def halt(self) -> None:
        """Süren navigasyonu, sürüşü ve kol hareketini bırakır."""

    def event(self, level: str, text: str, source: str) -> None: ...


def wrap(a: float) -> float:
    return math.remainder(a, 2 * math.pi)


def read_targets(rows: list[dict[str, Any]]) -> dict[str, Target]:
    """Operatörün girdiği hedefler: kimlik, tür, haritadaki yer ve beklenen değer (0-1)."""
    out: dict[str, Target] = {}
    for r in rows:
        id = str(r.get("id", "")).strip()[:8]
        if not id or id in out:
            raise ValueError("Her hedefin ayrı bir adı olmalı.")
        if r.get("kind") not in SAMPLE_KINDS:
            raise ValueError(f"Hedef {id}: bilinmeyen tür.")
        try:
            x, y, v = float(r["x"]), float(r["y"]), float(r.get("expected", SAMPLE_KINDS[r["kind"]]["base"]))
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Hedef {id}: konum ya da beklenen değer sayı değil.") from None
        if not all(map(math.isfinite, (x, y, v))) or max(abs(x), abs(y)) > 500 or not 0 <= v <= 1:
            raise ValueError(f"Hedef {id}: konum ya da beklenen değer sınır dışında.")
        out[id] = Target(id, r["kind"], x, y, v, EXPECTED_SIGMA)
    if not out:
        raise ValueError("Görev için en az bir hedef girin.")
    return out


class FieldMission:
    def __init__(self, body: Body, memory: Memory | None = None, executor: Executor | None = None, seed: int = 5) -> None:
        self.body = body
        self.memory = memory or Memory()
        self.executor = executor
        self.engine = Merak5(seed)
        self.rng = np.random.default_rng(seed)
        self.mission: Mission | None = None
        self.targets: dict[str, Target] = {}
        self.decision: dict[str, Any] | None = None
        self.home = (0.0, 0.0, 0.0)
        self._future: Future | None = None
        self._last = 0.0
        self._meter: float | None = None
        self._left = 0.0
        self._pose = (0.0, 0.0, 0.0)
        self._silent: dict[str, float] = {}
        self._aim: tuple[float, float] = (0.0, 0.0)
        self._goal: tuple[float, float] = (0.0, 0.0)
        self._near: float | None = None
        self._since = 0.0
        self._still = 0.0
        self._guard = 0.0
        self._tries = 0
        self._folded: float | None = None  # kolun katlandığı an
        self._backed: float | None = None  # rover'ın geri çekilip durduğu an
        self._missed = self._told = ""
        self.drill = False

    # ------------------------------------------------------------------ operatör

    @property
    def active(self) -> bool:
        return bool(self.mission and self.mission.status == "active")

    def start(self, config: MissionConfig, targets: list[dict[str, Any]], now: float, drill: bool = False) -> Mission:
        """`drill`: numune önce matkapla gevşetilir. Yüzeyde duran taşlarda gerekmez."""
        if self.mission and self.mission.status in ("active", "paused"):
            raise ValueError("Zaten süren bir görev var.")
        config = config.validated()
        rows = read_targets(targets)
        pose, energy, know = self.body.pose(), self.body.energy(), self.body.knowledge()
        if pose is None:
            raise ValueError("Rover'ın haritadaki yeri bilinmiyor. Navigasyon açık mı?")
        if energy is None:
            raise ValueError("Batarya ölçümü gelmiyor, enerji bütçesi izlenemez.")
        if know is None:
            raise ValueError("Harita gelmedi.")
        config.targets = list(rows)
        self.targets, self.home, self._pose = rows, pose, pose
        self._meter, self._left = energy
        self._silent, self.decision, self._tries, self.drill = {}, None, 0, drill
        self._folded, self._missed, self._told = None, "", ""
        self._last = now
        self.mission = Mission(config, now, energy[0], 0.0)
        self.mission.track.append((round(pose[0], 2), round(pose[1], 2)))
        self._log("info", f"Görev başladı: {config.name}. Karar yöntemi {STRATEGIES[config.strategy]}.", "GÖREV")
        self._begin_evaluate("Görev başladı")
        return self.mission

    def pause(self, reason: str) -> None:
        if self.active:
            assert self.mission
            self.mission.status = "paused"
            self._future = None
            self.body.halt()
            self._log("warning", f"Görev duraklatıldı. {reason}", "GÖREV")

    def resume(self, now: float) -> None:
        m = self.mission
        if not m or m.status != "paused":
            raise ValueError("Duraklatılmış görev yok.")
        m.status = "active"
        self._last, self._silent = now, {}
        self._log("info", "Görev sürdürülüyor.", "GÖREV")
        if m.phase == "return":
            self._begin_return()
        else:
            self._begin_evaluate("Görev sürdürüldü")

    def abort(self, reason: str = "Operatör görevi sonlandırdı.") -> None:
        if self.mission and self.mission.status in ("active", "paused"):
            self.body.halt()
            self._finish("aborted", reason)

    def incident(self, kind: str, text: str) -> None:
        """Motor sıkışması, devrilme sınırı gibi olaylar. Görev başarısından düşülür."""
        m = self.mission
        if m and m.status == "active":
            x, y, _ = self._pose
            m.incidents.append({"t": round(m.elapsed, 1), "x": round(x, 2), "y": round(y, 2), "kind": kind, "text": tr(text)})
            self._log("warning", text, "GÜVENLİK")

    # ------------------------------------------------------------------ zaman adımı

    def step(self, now: float) -> None:
        """Saniyede birkaç kez çağrılır. Görev yoksa ya da duraklatıldıysa bir şey yapmaz."""
        m = self.mission
        dt, self._last = max(now - self._last, 0.0), now
        if not m or m.status not in ("active", "paused"):
            return
        self._measure(m, dt)
        if m.status != "active":
            return
        if gone := next((k for k, s in self._silent.items() if s > 4.0), None):
            self.pause({"pose": "Konum bilgisi gelmiyor.", "energy": "Batarya ölçümü gelmiyor."}[gone])
            return
        if m.elapsed > m.config.time_limit_s and m.phase not in ("return", "sample"):
            self._log("warning", "Görev süresi doldu.", "GÖREV")
            self._begin_return()
            return
        getattr(self, f"_{m.phase}")(now)

    def _measure(self, m: Mission, dt: float) -> None:
        pose, energy = self.body.pose(), self.body.energy()
        for name, value in (("pose", pose), ("energy", energy)):
            self._silent[name] = 0.0 if value is not None else self._silent.get(name, 0.0) + dt
        if pose:
            m.distance += math.hypot(pose[0] - self._pose[0], pose[1] - self._pose[1])
            self._pose = pose
            lx, ly = m.track[-1]
            if math.hypot(pose[0] - lx, pose[1] - ly) > 0.25:
                m.track.append((round(pose[0], 2), round(pose[1], 2)))
        if energy:
            used, self._left = energy
            # Kart yeniden başlarsa sayaç sıfırlanır; harcanan enerji kaldığı yerden sürer
            m.energy_used += used - self._meter if self._meter is not None and used >= self._meter else used
            self._meter = used
        if m.status == "active":
            m.elapsed += dt

    # ------------------------------------------------------------------ karar

    def _budget(self) -> float:
        m = self.mission
        assert m
        return min(m.config.energy_budget_wh - m.energy_used, self._left * 0.9)

    def _evaluate(self, now: float) -> None:
        """Karar ayrı iş parçacığında çıkar, burada yalnız sonucu beklenir."""
        if self._future is not None and self._future.done():
            fut, self._future = self._future, None
            self._apply(fut.result())

    def _begin_evaluate(self, trigger: str) -> None:
        m = self.mission
        assert m
        m.phase = "evaluate"
        know = self.body.knowledge()
        if know is None:
            self.pause("Harita gelmiyor.")
            return
        cfg = m.config
        ctx = Context(
            know=know, x=self._pose[0], y=self._pose[1], home=self.home[:2],
            targets=[Target(**t.__dict__) for t in self.targets.values() if t.status == "open"], memory=Memory(list(self.memory.visits)),
            energy_wh=self._budget(), time_s=cfg.time_limit_s - m.elapsed, reserve=cfg.reserve, risk_max=cfg.risk_max,
            profile=cfg.profile, weights=cfg.weights, horizon_weight=cfg.horizon_weight, current=m.target, trigger=trigger,
        )
        args = (self.engine, ctx, cfg.strategy, not m.decisions, self.rng)
        if self.executor is None:
            self._apply(decide(*args))
        else:
            self._future = self.executor.submit(decide, *args)

    def _apply(self, d: dict[str, Any]) -> None:
        m = self.mission
        if not m or m.status != "active":
            return
        d = {"seq": len(m.decisions) + 1, "t": round(m.elapsed, 1), "strategy": m.config.strategy} | d
        self.decision = d
        m.decisions.append(d)
        if m.expected_value is None:
            by = {c["id"]: c["belief"]["mean"] for c in d["candidates"]}
            m.expected_value = sum(by.get(i, 0.0) for i in d["reference_plan"]) or None
        self._log("info", d["explanation"][0], "MERAK-5" if m.config.strategy == "merak5" or not d["selected"] else "GÖREV")
        if d["selected"] is None:
            self._begin_return()
            return
        m.target = d["selected"]
        t = self.targets[m.target]
        self._aim = (t.x, t.y)
        x, y, _ = self._pose
        if math.hypot(t.x - x, t.y - y) < STANDOFF + 0.3:
            self._begin_align()
            return
        # Rover, planlanan yolun hedefe STANDOFF kala vardığı noktada hedefe dönük durur
        pts = np.array(d["route"] or [[t.x, t.y]])
        far = np.flatnonzero(np.hypot(pts[:, 0] - t.x, pts[:, 1] - t.y) > 0.3)
        px, py = pts[far[-1]] if len(far) else (x, y)
        ang = math.atan2(t.y - py, t.x - px)
        self._goal, self._near = (t.x - STANDOFF * math.cos(ang), t.y - STANDOFF * math.sin(ang)), None
        self.body.navigate(*self._goal, ang)
        m.phase = "navigate"

    # ------------------------------------------------------------------ evreler

    def _navigate(self, now: float) -> None:
        m = self.mission
        assert m and m.target
        state = self.body.nav_state()
        if state == "done":
            self._begin_align()
        elif state == "failed":
            self._fail("Nav2 hedefe gidemedi")
        elif math.dist(self._pose[:2], self._goal) < CLOSE:
            self._near = self._near or now
            if now - self._near > CLOSE_S:
                self.body.halt()
                self._begin_align()
        elif now - self._guard > 5.0:
            self._guard = now
            if short := self._too_far():
                self.body.halt()
                self._log("warning", short, "GÜVENLİK")
                self._begin_return()

    def _too_far(self) -> str | None:
        """Kalan bütçe dönüşe ancak yetiyorsa nedenini söyler. Ölçülen ortalama güç hesaptan yüksekse ölçülen kullanılır."""
        m, know = self.mission, self.body.knowledge()
        assert m
        if know is None:
            return None
        back = CostMap(know).tree(*self._pose[:2], STYLE_BY_ID["guvenli"]).route(*self.home[:2])
        if back is None:
            return None
        measured = m.energy_used / m.elapsed * back.time_s if m.elapsed > 10 else 0.0
        if max(back.energy_wh, measured) * (1 + m.config.reserve) > self._budget():
            return f"Kalan enerji dönüş payına indi ({self._budget():.2f} Wh)."
        if back.time_s * (1 + m.config.reserve) > m.config.time_limit_s - m.elapsed:
            return "Kalan süre ancak dönüşe yetiyor."
        return None

    def _begin_align(self) -> None:
        m = self.mission
        assert m
        m.phase, self._since, self._still = "align", self._last, 0.0

    def _align(self, now: float) -> None:
        m = self.mission
        assert m and m.target
        t = self.targets[m.target]
        if now - self._since > ALIGN_LIMIT_S:
            self._fail("Rover numunenin önüne yerleşemedi")
            return
        if seen := self.body.sighting(t.x, t.y):
            off = math.hypot(seen[0] - t.x, seen[1] - t.y)
            if off > 0.04 and self._told != t.id:
                self._told = t.id
                self._log("info", f"Kamera {t.id} numunesini verilen yerin {off * 100:.0f} cm uzağında gördü. Hedef düzeltildi.", "ALGILAMA")
            # Görev duraklatılıp sürdürülse de düzeltme kaybolmaz: taş çok yakındayken kamera onu yeniden göremez
            t.x, t.y = self._aim = seen
        x, y, yaw = self._pose
        err = wrap(math.atan2(self._aim[1] - y, self._aim[0] - x) - yaw)
        dist = math.hypot(self._aim[0] - x, self._aim[1] - y)
        near, far = REACH[self.drill]
        if abs(err) > (0.06 if self._still == 0 else 0.1):
            self._still = 0.0
            self.body.drive(0.0, math.copysign(min(max(abs(err) * 1.4, 0.18), 0.45), err))
        elif not near < dist < far:
            self._still = 0.0
            gap = dist - (near + far) / 2
            self.body.drive(math.copysign(min(max(abs(gap), 0.05), 0.12), gap), 0.0)
        else:
            self.body.drive(0.0, 0.0)
            self._still = self._still or now
            if now - self._still > 1.0:
                m.phase, self._folded, self._backed = "sample", None, None
                self.body.collect(*self._aim, min(len(m.samples) + 1, TUBES), self.drill)
                self._log("info", f"Hedef {t.id} üzerinde numune alma başladı.", "KOL")

    def _sample(self, now: float) -> None:
        m = self.mission
        assert m and m.target
        state, text = self.body.collect_state()
        if state == "failed":
            self._fail(text or "Numune alınamadı", "KOL")
        elif state == "done":
            self._folded = self._folded or now
            seen = self._confirm(now)
            if seen is not None:
                self._collected(seen)

    def _confirm(self, now: float) -> bool | None:
        """Tutucuda algılayıcı yoktur. Taşın alındığını, yerinde olmadığını gören kamera doğrular.

        Kolun altı kameranın görüşü dışındadır, rover önce biraz geri çekilir. Matkapla gevşetilen zeminde iz kalır ve taş
        sanılabilir, orada bakılmaz. None: henüz belli değil.
        """
        m = self.mission
        assert m and m.target and self._folded is not None
        if self.drill:
            return False
        if self._backed is None:
            near = math.dist(self._pose[:2], self._aim) < VIEW_NEAR
            if near and now - self._folded < 5.0:
                self.body.drive(-0.12, 0.0)
                return None
            self.body.drive(0.0, 0.0)
            self._backed = math.inf if near else now
        if not self.body.looked(self._backed + 0.5):
            if now - self._backed < CONFIRM_S and self._backed < math.inf:
                return None
            why = "Kamera görüntüsü yok" if self._backed < math.inf else "Rover geri çekilemedi"
            self._log("warning", f"{why}, numunenin alındığı doğrulanamadı.", "ALGILAMA")
            return False
        seen = self.body.sighting(*self._aim)
        if not seen or math.dist(seen, self._aim) > SAME_PLACE:
            return True
        if self._missed == m.target:
            self._fail("Taş iki denemede de alınamadı", "KOL")
        else:
            self._missed = m.target
            self._log("warning", f"Taş {m.target} yerinde duruyor, tutucu boş kapandı. Yeniden deneniyor.", "ALGILAMA")
            self._begin_align()
        return None

    def _collected(self, confirmed: bool) -> None:
        m = self.mission
        assert m and m.target
        t = self.targets[m.target]
        mean, _ = belief(t, self.memory)
        t.status = "sampled"
        self.memory.visits.append(Visit(t.id, t.kind, t.x, t.y, round(mean, 3), "collected", round(m.elapsed, 1)))
        m.samples.append({
            "id": t.id, "kind": t.kind, "name": SAMPLE_KINDS[t.kind]["name"], "value": None, "expected": round(mean, 3), "tube": min(len(m.samples) + 1, TUBES), "confirmed": confirmed,
            "t": round(m.elapsed, 1), "x": round(self._aim[0], 2), "y": round(self._aim[1], 2),
        })
        self._log("success", f"Numune {t.id} {len(m.samples)} numaralı tüpe bırakıldı: {SAMPLE_KINDS[t.kind]['name']}.", "KOL")
        m.target = None
        if len(m.samples) >= TUBES:
            self._begin_return()
        else:
            self._begin_evaluate("Numune tamamlandı")

    def _fail(self, why: str, source: str = "NAVİGASYON") -> None:
        m = self.mission
        assert m and m.target
        self.body.halt()
        t = self.targets[m.target]
        t.failures += 1
        self._log("warning", f"Hedef {t.id}: {why}.", source)
        m.target = None
        self._begin_evaluate(why)

    def _return(self, now: float) -> None:
        m = self.mission
        assert m
        state = self.body.nav_state()
        if state == "done" or self._home_gap() < HOME_RADIUS * 0.6:
            self.body.halt()
            m.returned = True
            self._finish("completed", "Rover başlangıç noktasına döndü.")
        elif state == "failed":
            self._tries += 1
            if self._tries >= 3:
                self._finish("failed", "Başlangıç noktasına dönülemedi. Rover'ı elle getirin.")
            else:
                self._log("warning", "Dönüş yolu açılmadı, yeniden deneniyor.", "NAVİGASYON")
                self.body.navigate(*self.home)

    def _begin_return(self) -> None:
        m = self.mission
        assert m
        m.phase, m.target = "return", None
        if self._home_gap() < HOME_RADIUS:
            m.returned = True
            self._finish("completed", "Rover başlangıç noktasında, tamamlanabilecek hedef kalmadı.")
            return
        self._tries = 0
        self.body.navigate(*self.home)

    def _home_gap(self) -> float:
        return math.hypot(self._pose[0] - self.home[0], self._pose[1] - self.home[1])

    def _finish(self, status: str, reason: str) -> None:
        m = self.mission
        assert m
        self._future = None
        m.status, m.end_reason, m.target = status, reason, None
        self._log("info" if status == "completed" else "warning", f"Görev bitti. {reason}", "GÖREV")

    def _log(self, level: str, text: str, source: str) -> None:
        text = tr(text)
        if self.mission:
            self.mission.log.append({"t": round(self.mission.elapsed, 1), "level": level, "source": source, "text": text})
        self.body.event(level, text, source)

    # ------------------------------------------------------------------ kayıt

    def status(self) -> dict[str, Any] | None:
        """Saniyede bir yayınlanan özet: görevin durumu, hedefleri ve başlangıç noktası."""
        if not self.mission:
            return None
        rows = [{"id": t.id, "kind": t.kind, "x": t.x, "y": t.y, "status": t.status} for t in self.targets.values()]
        return self.mission.summary() | {"home": [round(v, 2) for v in self.home[:2]], "targets": rows, "drill": self.drill}

    def record(self) -> dict[str, Any] | None:
        """Görevin tam kaydı: platform bunu saklar ve rapora çevirir."""
        m = self.mission
        if not m:
            return None
        return {
            "id": m.id,
            "summary": m.summary(),
            "detail": {"config": asdict(m.config), "decisions": m.decisions, "log": m.log, "track": m.track, "expected_value": m.expected_value, "targets": [asdict(t) for t in self.targets.values()], "home": [round(v, 3) for v in self.home], "drill": self.drill},
        }
