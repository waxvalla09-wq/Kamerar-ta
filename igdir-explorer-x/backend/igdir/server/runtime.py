"""Canlı döngü: demo simülasyonunu yürütür ya da gerçek rover verisini okur ve bağlı arayüzlere yayınlar."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from typing import Any, Callable

import numpy as np
from fastapi import WebSocket, WebSocketDisconnect
from websockets import WebSocketException

from ..core.merak5 import Memory, Visit
from ..core.mission import Mission
from ..core.simulation import Simulation
from ..core.world import WorldParams
from .bridge.rosbridge import NAV_STATUS, RosBridge
from .config import Settings
from .db import Database

log = logging.getLogger("igdir.runtime")
TICK = 0.05
#: Bu kadar süre komut gelmezse rover durur. Simülasyonda pay geniş: yavaş bilgisayarda sürüş takılmasın
DEADMAN_S = {"demo": 1.0, "live": 0.5}
TIMESCALES = (1, 2, 4, 8)
#: Hareket izni açıkken bu kadar süre hiçbir platform ekranı açık değilse izin düşer
ALONE_S = 10.0
#: Rover bir hedefe ya da görev komutuna en geç bu sürede yanıt verir
ANSWER_S = 4.0


def world_key(p: WorldParams) -> str:
    return hashlib.sha1(json.dumps(asdict(p), sort_keys=True).encode()).hexdigest()[:16]


class Client:
    """Yavaş istemci eski kareleri biriktirmez: durum karesinin yalnızca en yenisi tutulur."""

    def __init__(self, ws: WebSocket):
        self.ws = ws
        self.queue: deque[str] = deque()
        self.latest: str | None = None
        self.wake = asyncio.Event()

    def push(self, text: str, droppable: bool = False) -> None:
        if droppable:
            self.latest = text
        else:
            if len(self.queue) > 400:
                self.queue.popleft()
            self.queue.append(text)
        self.wake.set()

    async def writer(self) -> None:
        try:
            while True:
                await self.wake.wait()
                self.wake.clear()
                while self.queue:
                    await self.ws.send_text(self.queue.popleft())
                if self.latest is not None:
                    text, self.latest = self.latest, None
                    await self.ws.send_text(text)
        except (WebSocketDisconnect, RuntimeError):
            return


class Runtime:
    def __init__(self, settings: Settings, db: Database):
        self.settings, self.db = settings, db
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="merak5")
        self.mode = "demo"
        self.armed = False
        self.timescale = 1
        self.clients: set[Client] = set()
        self.live_events: deque[dict[str, Any]] = deque(maxlen=200)
        self._live_seq = 0
        self.load = 0.0  # döngünün bir adımda kullandığı sürenin adım aralığına oranı
        self.ros = RosBridge(db.get_setting("rosbridge_url") or settings.rosbridge_url, self._live_event, self._store_live, self._arrived)
        self._alone_since: float | None = None
        self._sent_live_map = self._sent_live_plan = 0
        self._live_goal: list[float] | None = None
        self._task: asyncio.Task | None = None
        self._deadline = 0.0
        self._seq = 0
        self._sent_event = 0
        self._sent_live_event = 0
        self._sent_decision: Any = None
        self._sent_live_decision = 0
        self._sent_route: Any = None
        self._sent_map = -1
        self._sent_cells = -1
        self._saved_mission: str | None = None
        self._last_drive = (0.0, 0.0)
        self.world_rev = 0
        params = WorldParams(**db.get_setting("world", {})) if db.get_setting("world") else WorldParams()
        self.sim = self._make_sim(params)
        # Sunucu yeniden başlayınca tarayıcıdaki eski arazi önbelleği kullanılmasın
        self.world_rev = int(time.time())

    # ------------------------------------------------------------------ simülasyon

    def _make_sim(self, params: WorldParams) -> Simulation:
        sim = Simulation(params, seed=int(time.time()) % 100_000, executor=self.pool, memory=self._load_memory(params))
        self._mark_sampled(sim)
        return sim

    def _load_memory(self, params: WorldParams) -> Memory:
        rows = self.db.all("SELECT target, kind, x, y, value, outcome, t FROM memory WHERE world_key = ? ORDER BY id", (world_key(params),))
        return Memory([Visit(**r) for r in rows])

    @staticmethod
    def _mark_sampled(sim: Simulation) -> None:
        for v in sim.memory.visits:
            if v.outcome == "sampled" and v.target in sim.targets:
                sim.targets[v.target].status = "sampled"
                sim.targets[v.target].measured = v.value

    async def generate_world(self, params: WorldParams) -> None:
        params = params.clamped()
        sim = await asyncio.to_thread(self._make_sim, params)
        self._save_mission(force=True)
        sim.night, sim.safety = self.sim.night, self.sim.safety
        self.sim = sim
        self.db.set_setting("world", asdict(params))
        self._world_changed()
        sim.log("info", f"Yeni arazi üretildi. Tohum {params.seed}, {len(sim.world.rocks)} kaya, {len(sim.world.samples)} hedef.", "ARAZİ")

    def _world_changed(self) -> None:
        self.world_rev += 1
        self._sent_event = 0
        self._sent_map = self._sent_cells = -1
        self._sent_decision = self._sent_route = None
        self.broadcast({"type": "world", "rev": self.world_rev})

    def reset(self) -> None:
        self._save_mission(force=True)
        self.sim.reset_rover()
        self._mark_sampled(self.sim)
        self._sent_map = self._sent_cells = -1
        self._sent_decision = self._sent_route = None
        self.sim.log("info", "Rover üs noktasına alındı, keşif haritası sıfırlandı.", "SİSTEM")
        self.broadcast({"type": "decision", "decision": None})
        self.broadcast({"type": "route", "points": None, "goal": None})

    def clear_memory(self) -> None:
        self.db.run("DELETE FROM memory WHERE world_key = ?", (world_key(self.sim.world.params),))
        self.sim.memory.visits.clear()
        for t in self.sim.targets.values():
            t.status, t.measured, t.failures = "open", None, 0
        self.sim.log("info", "Keşif hafızası silindi.", "MERAK-5")

    # ------------------------------------------------------------------ kip

    def _live_event(self, level: str, text: str, source: str) -> None:
        self._live_seq += 1
        self.live_events.append({"seq": self._live_seq, "t": time.time(), "level": level, "source": source, "text": text})

    async def set_mode(self, mode: str) -> None:
        if mode == self.mode:
            return
        if mode == "live":
            self.sim.stop()
            self.mode = "live"
            self._live_event("info", f"Canlı kip açıldı. {self.ros.url} aranıyor.", "SİSTEM")
            self.ros.start()
        else:
            await self.disarm("Demo kipine dönüldü.")
            await self.ros.stop()
            self.mode = "demo"
            self.sim.log("info", "Demo kipine dönüldü.", "SİSTEM")
        self.armed = self.ros.operator = False
        self._live_goal = None
        self._sent_decision = self._sent_route = None
        self._sent_map = self._sent_cells = -1
        self.broadcast(self.hello())

    async def set_rover(self, url: str | None) -> None:
        """Rover'daki köprünün adresini değiştirir. None: `.env` dosyasındaki adres. Canlı kipteyse yeni adrese bağlanır."""
        self.db.set_setting("rosbridge_url", url)
        url = url or self.settings.rosbridge_url
        if url == self.ros.url:
            return
        await self.disarm("Rover adresi değişti.")
        if self.mode == "live":
            await self.ros.stop()
        self.ros.url, self.ros.error = url, None
        if self.mode == "live":
            self._live_event("info", f"Rover adresi değişti. {url} aranıyor.", "SİSTEM")
            self.ros.start()

    def arm(self) -> None:
        """Hareket izni. Açık kaldığı sürece rover'a operatör sinyali gider."""
        self.armed = self.ros.operator = True
        self._live_event("warning", "Donanım hareket izni AÇILDI.", "GÜVENLİK")
        self.broadcast(self.hello())

    async def disarm(self, reason: str) -> None:
        """İzin düşerken rover durdurulur. Sıfır hız, otonom sürüşü de keser ve görevi duraklatır."""
        if not self.armed:
            return
        self.armed = self.ros.operator = False
        self._last_drive = (0.0, 0.0)
        if self.ros.connected:
            await self._safe_drive(0.0, 0.0)
        self._live_event("info", f"Donanım hareket izni kapandı. {reason}", "GÜVENLİK")
        self.db.audit("hardware_disarmed", reason)
        self.broadcast(self.hello())

    async def _check_alone(self) -> None:
        if not self.armed or self.clients:
            self._alone_since = None
        elif self._alone_since is None:
            self._alone_since = time.monotonic()
        elif time.monotonic() - self._alone_since > ALONE_S:
            await self.disarm("Açık platform ekranı kalmadı.")

    async def _safe_drive(self, v: float, w: float) -> None:
        try:
            await self.ros.drive(v, w)
        except (ConnectionError, OSError, WebSocketException) as e:
            log.warning("cmd_vel gönderilemedi: %s", e)

    # ------------------------------------------------------------------ sürüş (ölü adam anahtarı burada)

    async def drive(self, v: float, w: float) -> None:
        self._deadline = time.monotonic() + DEADMAN_S[self.mode]
        if self.mode == "demo":
            self.sim.manual(v, w)
        elif self.armed and self.settings.allow_hardware_commands:
            self._last_drive = (v, w)
            await self._safe_drive(v, w)

    async def _check_deadman(self) -> None:
        if time.monotonic() < self._deadline:
            return
        if self.mode == "demo":
            if self.sim.mode == "manual":
                self.sim.manual(0.0, 0.0)
        elif self._last_drive != (0.0, 0.0):
            self._last_drive = (0.0, 0.0)
            await self._safe_drive(0.0, 0.0)

    # ------------------------------------------------------------------ döngü

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name="runtime")

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.ros.stop()
        self._save_mission(force=True)
        self.pool.shutdown(wait=False, cancel_futures=True)

    async def _loop(self) -> None:
        n = 0
        nxt = time.monotonic()
        while True:
            began = time.monotonic()
            try:
                await self._check_deadman()
                await self._check_alone()
                if self.mode == "demo":
                    sim = self.sim
                    for _ in range(self.timescale):
                        sim.step(TICK)
                    self._save_mission()
                self._publish(n)
            except Exception:
                log.exception("Döngü adımı başarısız")
            n += 1
            self.load += 0.02 * ((time.monotonic() - began) / TICK - self.load)
            nxt += TICK
            delay = nxt - time.monotonic()
            if delay < -0.5:  # uzun duraklamadan sonra birikmiş adımları kovalamaz
                nxt = time.monotonic()
                delay = 0
            await asyncio.sleep(max(delay, 0.001))

    def hello(self) -> dict[str, Any]:
        return {
            "type": "hello", "mode": self.mode, "world_rev": self.world_rev, "timescale": self.timescale, "armed": self.armed,
            "hardware_commands": self.settings.allow_hardware_commands, "server_time": time.time(),
        }

    def broadcast(self, msg: dict[str, Any], droppable: bool = False) -> None:
        if self.clients:
            text = json.dumps(msg, ensure_ascii=False, separators=(",", ":"))
            for c in self.clients:
                c.push(text, droppable)

    def state(self) -> dict[str, Any]:
        self._seq += 1
        live = self.mode == "live"
        return {
            "type": "state", "seq": self._seq, "ts": time.time(), "mode": self.mode, "timescale": self.timescale, "armed": self.armed,
            "link": {"connected": self.ros.connected, "url": self.ros.url, "error": self.ros.error} if live else None,
            "data": self.ros.snapshot() if live else self.sim.snapshot(),
        }

    def scan(self) -> list[int] | None:
        if self.mode == "live":
            return self.ros.scan()
        r = self.sim.scan
        return np.where(r >= 11.999, -1, np.round(r * 100)).astype(int).tolist()

    def map_state(self) -> dict[str, Any]:
        k = self.sim.know
        return {
            "type": "map", "explored": k.packed(), "rocks": base64.b64encode(np.packbits(k.rocks).tobytes()).decode(), "hazards": sorted(k.hazards),
            "targets": [
                {"id": t.id, "status": t.status, "measured": t.measured, "observed": t.remote is not None, "failures": t.failures} for t in self.sim.targets.values()
            ],
        }

    def route_state(self) -> dict[str, Any]:
        s = self.sim
        return {"type": "route", "points": s.route.polyline(2) if s.route and s.follower else None, "goal": list(s.goal) if s.goal else None}

    def grid_state(self) -> dict[str, Any]:
        """Rover'ın çıkardığı ya da yüklediği harita (doluluk ızgarası)."""
        return {"type": "grid", "grid": (self.ros.map | {"rev": self.ros.map_rev}) if self.ros.map else None}

    def live_route(self) -> dict[str, Any]:
        plan = self.ros.plan
        return {"type": "route", "points": plan, "goal": plan[-1] if plan else self._live_goal}

    def _arrived(self, result: str) -> None:
        """Operatörün verdiği hedefin sonucu. Görevin kendi hedeflerini rover'daki düğüm bildirir."""
        if self._live_goal is None:
            return
        self._live_goal = None
        level, text = {"done": ("success", "Hedefe varıldı."), "failed": ("warning", "Hedefe gidilemedi, navigasyon vazgeçti.")}.get(result, ("info", "Hedefe gidiş kesildi."))
        self._live_event(level, text, "NAVİGASYON")

    async def answered(self, ready: Callable[[], bool]) -> bool:
        """Rover'ın komuta yanıt vermesini bekler. Köprü, komutu dinleyen düğüm olup olmadığını söylemez."""
        end = time.monotonic() + ANSWER_S
        while not ready():
            if time.monotonic() > end:
                return False
            await asyncio.sleep(0.05)
        return True

    async def live_goal(self, x: float, y: float) -> bool:
        """Navigasyon hedefi alınca True döner"""
        sent = time.time()
        await self.ros.goal(x, y)
        if not await self.answered(lambda: self.ros.heard(NAV_STATUS, sent)):
            return False
        self._live_goal = [x, y]
        self._live_event("info", f"Navigasyon hedefi gönderildi: {x:.1f}, {y:.1f} m".replace(".", ","), "OPERATÖR")
        self.broadcast(self.live_route())
        return True

    async def live_mission(self, command: dict[str, Any]) -> str | None:
        """Görevi rover'a başlatır. Başlamazsa nedenini döndürür."""
        old, seq = (self.ros.mission_status() or {}).get("id"), self._live_seq
        await self.ros.mission(command)
        why: list[str] = []

        def ready() -> bool:
            why[:] = [e["text"] for e in self.live_events if e["seq"] > seq and e["text"].startswith("Görev komutu kabul edilmedi")]
            return bool(why) or (self.ros.mission_status() or {}).get("id") not in (None, old)

        if not await self.answered(ready):
            return "Rover'daki görev düğümü yanıt vermedi. mission.launch.py çalışıyor mu?"
        return why[-1] if why else None

    def _publish(self, n: int) -> None:
        if not self.clients:
            return
        self.broadcast(self.state(), droppable=True)
        if n % 4 == 0:
            self.broadcast({"type": "scan", "ranges": self.scan()})
        if self.mode == "live":
            fresh = [e for e in self.live_events if e["seq"] > self._sent_live_event]
            if fresh:
                self._sent_live_event = fresh[-1]["seq"]
                self.broadcast({"type": "events", "events": fresh})
            if self.ros.decision_rev != self._sent_live_decision:
                self._sent_live_decision = self.ros.decision_rev
                self.broadcast({"type": "decision", "decision": self.ros.decision})
            if self.ros.map_rev != self._sent_live_map:
                self._sent_live_map = self.ros.map_rev
                self.broadcast(self.grid_state())
            if self.ros.plan_rev != self._sent_live_plan:
                self._sent_live_plan = self.ros.plan_rev
                self.broadcast(self.live_route())
            return
        sim = self.sim
        fresh = [e for e in sim.events if e["seq"] > self._sent_event]
        if fresh:
            self._sent_event = fresh[-1]["seq"]
            self.broadcast({"type": "events", "events": fresh})
        if sim.decision is not self._sent_decision:
            self._sent_decision = sim.decision
            self.broadcast({"type": "decision", "decision": sim.decision})
        key = (id(sim.route) if sim.follower else None, sim.goal)
        if key != self._sent_route:
            self._sent_route = key
            self.broadcast(self.route_state())
        if n % 20 == 0:
            cells = int(sim.know.explored.sum()) + sum(hash((t.status, t.failures)) % 997 for t in sim.targets.values())
            if cells != self._sent_cells or sim.know.revision != self._sent_map:
                self._sent_cells, self._sent_map = cells, sim.know.revision
                self.broadcast(self.map_state())

    def greet(self, client: Client) -> None:
        """Yeni bağlanan istemciye eksiksiz başlangıç durumu gönderir."""
        msgs: list[dict[str, Any]] = [self.hello(), self.state(), {"type": "scan", "ranges": self.scan()}]
        if self.mode == "demo":
            msgs += [self.map_state(), self.route_state(), {"type": "decision", "decision": self.sim.decision}, {"type": "events", "events": list(self.sim.events)[-80:], "reset": True}]
        else:
            msgs += [self.grid_state(), self.live_route(), {"type": "decision", "decision": self.ros.decision}, {"type": "events", "events": list(self.live_events)[-80:], "reset": True}]
        for m in msgs:
            client.push(json.dumps(m, ensure_ascii=False, separators=(",", ":")))

    # ------------------------------------------------------------------ kayıt

    def _save_mission(self, force: bool = False) -> None:
        m = self.sim.mission
        if not m or m.id == self._saved_mission:
            return
        if m.status in ("active", "paused"):
            if not force:
                return
            self.sim.abort_mission("Oturum değişti, görev sonlandırıldı.")
        self._saved_mission = m.id
        self.store_mission(m)

    def _store_live(self, record: dict[str, Any]) -> None:
        """Rover'ın biten görev kaydı. Köprüye her bağlanışta yeniden gelir, ikinci kez yazılmaz."""
        id, s, detail = str(record["id"]), record["summary"], record["detail"]
        if self.db.one("SELECT id FROM missions WHERE id = ?", (id,)):
            return
        self.db.run(
            "INSERT INTO missions (id, created_at, name, strategy, status, mode, world, summary, detail) VALUES (?, ?, ?, ?, ?, 'live', ?, ?, ?)",
            (id, float(record.get("ended_at") or time.time()), s["name"], s["strategy"], s["status"], json.dumps({"source": record.get("source")}), json.dumps(s, ensure_ascii=False), json.dumps(detail, ensure_ascii=False)),
        )
        self._live_event("success", f"Görev kaydı alındı: {s['name']}.", "GÖREV")

    def store_mission(self, m: Mission, db: Any = None) -> None:
        """db: kaydın yazılacağı yer. Verilmezse sunucunun veritabanı"""
        db = self.db if db is None else db
        world = asdict(self.sim.world.params)
        detail = {"config": asdict(m.config), "decisions": m.decisions, "log": m.log, "track": m.track, "expected_value": m.expected_value}
        db.run(
            "INSERT OR REPLACE INTO missions (id, created_at, name, strategy, status, mode, world, summary, detail) VALUES (?, ?, ?, ?, ?, 'demo', ?, ?, ?)",
            (m.id, time.time(), m.config.name, m.config.strategy, m.status, json.dumps(world), json.dumps(m.summary(), ensure_ascii=False), json.dumps(detail, ensure_ascii=False)),
        )
        key = world_key(self.sim.world.params)
        for s in m.samples:
            db.run(
                "INSERT INTO memory (world_key, mission_id, target, kind, x, y, value, outcome, t, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'sampled', ?, ?)",
                (key, m.id, s["id"], s["kind"], s["x"], s["y"], s["value"], s["t"], time.time()),
            )
