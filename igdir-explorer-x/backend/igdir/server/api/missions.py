"""Görevler ve MERAK-5 karar motoru uçları."""

from __future__ import annotations

import asyncio
import json
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ...core import benchmark
from ...core.merak5 import CRITERIA, CRITERION_NAMES, HORIZON_WEIGHT, PROFILES, Context, Memory, Merak5, Target
from ...core.mission import STRATEGIES, MissionConfig
from ...core.world import WorldParams
from ..deps import Db, Rt, fail, require_session
from .ops import demo_only

router = APIRouter(prefix="/api", dependencies=[Depends(require_session)], tags=["missions"])


class MissionBody(BaseModel):
    name: str = Field("Keşif görevi", max_length=80)
    strategy: Literal["merak5", "nearest", "science", "random"] = "merak5"
    profile: Literal["dengeli", "bilim", "guvenli", "enerji"] = "dengeli"
    weights: dict[str, float] | None = None
    energy_budget_wh: float = Field(8, ge=0.5, le=100)
    time_limit_s: float = Field(1200, ge=60, le=14400)
    reserve: float = Field(0.15, ge=0, le=1)
    risk_max: float = Field(0.25, ge=0.01, le=1)
    horizon_weight: float = Field(HORIZON_WEIGHT, ge=0, le=0.8)
    targets: list[str] | None = Field(None, max_length=12)


class EvaluateBody(BaseModel):
    profile: Literal["dengeli", "bilim", "guvenli", "enerji"] = "dengeli"
    weights: dict[str, float] | None = None
    energy_wh: float = Field(8, ge=0.1, le=200)
    time_s: float = Field(1200, ge=10, le=14400)
    reserve: float = Field(0.15, ge=0, le=1)
    risk_max: float = Field(0.25, ge=0.01, le=1)
    horizon_weight: float = Field(HORIZON_WEIGHT, ge=0, le=0.8)


class BenchmarkBody(BaseModel):
    seeds: int = Field(12, ge=4, le=40)
    first_seed: int = Field(100, ge=0, le=900_000)
    energy_budget_wh: float = Field(8, ge=2, le=30)
    time_limit_s: float = Field(1200, ge=300, le=3600)
    profile: Literal["dengeli", "bilim", "guvenli", "enerji"] = "dengeli"


@router.get("/merak5/profiles")
def profiles() -> dict:
    return {
        "criteria": [{"id": c, "name": CRITERION_NAMES[c]} for c in CRITERIA],
        "profiles": [{"id": k, **v} for k, v in PROFILES.items()],
        "strategies": [{"id": k, "name": v} for k, v in STRATEGIES.items()],
        "horizon_weight": HORIZON_WEIGHT,
    }


@router.post("/merak5/evaluate", dependencies=[Depends(demo_only)])
async def evaluate(body: EvaluateBody, rt: Rt) -> dict:
    """Görev başlatmadan, rover'ın şu anki bilgisiyle deneme kararı üretir."""
    sim = rt.sim
    ctx = Context(
        know=sim.know.snapshot(), x=sim.x, y=sim.y, home=sim.world.base,
        targets=[Target(**t.__dict__) for t in sim.targets.values()], memory=Memory(list(sim.memory.visits)),
        energy_wh=body.energy_wh, time_s=body.time_s, reserve=body.reserve, risk_max=body.risk_max, profile=body.profile,
        weights=body.weights, horizon_weight=body.horizon_weight, night=sim.night, trigger="Deneme değerlendirmesi",
    )
    try:
        return await asyncio.to_thread(Merak5(11).evaluate, ctx)
    except ValueError as e:
        raise fail(422, "weights", str(e))


@router.get("/merak5/memory")
def memory(rt: Rt) -> dict:
    sim = rt.sim
    kinds = {}
    for v in sim.memory.visits:
        kinds.setdefault(v.kind, 0)
        kinds[v.kind] += 1
    from ...core.world import SAMPLE_KINDS

    return {
        "visits": [asdict(v) for v in sim.memory.visits],
        "kinds": [
            {"kind": k, "name": s["name"], "note": s["note"], "base": s["base"], "count": kinds.get(k, 0), "learned": round(s["base"] + sim.memory.kind_effect(k)[0], 3), "sigma": round(sim.memory.kind_effect(k)[1] ** 0.5, 3)}
            for k, s in SAMPLE_KINDS.items()
        ],
        "explored": round(sim.know.explored_ratio, 4),
    }


@router.delete("/merak5/memory", dependencies=[Depends(demo_only)])
def clear_memory(rt: Rt) -> dict:
    if rt.sim.mission and rt.sim.mission.status in ("active", "paused"):
        raise fail(409, "mission_active", "Görev sürerken hafıza silinemez.")
    rt.clear_memory()
    return {"ok": True}


# ---------------------------------------------------------------------- görevler


@router.post("/missions", dependencies=[Depends(demo_only)])
def start(body: MissionBody, rt: Rt) -> dict:
    try:
        m = rt.sim.start_mission(MissionConfig(**body.model_dump()))
    except ValueError as e:
        raise fail(409, "mission", str(e))
    return m.summary()


@router.post("/missions/current/{action}", dependencies=[Depends(demo_only)])
def control(action: Literal["pause", "resume", "abort"], rt: Rt) -> dict:
    sim = rt.sim
    if not sim.mission or sim.mission.status not in ("active", "paused"):
        raise fail(409, "no_mission", "Süren görev yok.")
    try:
        if action == "pause":
            sim.pause_mission("Operatör duraklattı.")
        elif action == "resume":
            sim.resume_mission()
        else:
            sim.abort_mission()
    except ValueError as e:
        raise fail(409, "mission", str(e))
    return sim.mission.summary()


@router.get("/missions")
def history(db: Db) -> list[dict]:
    rows = db.all("SELECT id, created_at, name, strategy, status, mode, world, summary FROM missions ORDER BY created_at DESC LIMIT 200")
    return [r | {"world": json.loads(r["world"]), "summary": json.loads(r["summary"])} for r in rows]


@router.get("/missions/{mission_id}")
def mission(mission_id: str, db: Db, rt: Rt) -> dict:
    cur = rt.sim.mission
    if cur and cur.id == mission_id:
        return {
            "id": cur.id, "created_at": time.time(), "name": cur.config.name, "strategy": cur.config.strategy, "status": cur.status, "mode": "demo",
            "world": asdict(rt.sim.world.params), "summary": cur.summary(),
            "detail": {"config": asdict(cur.config), "decisions": cur.decisions, "log": cur.log, "track": cur.track, "expected_value": cur.expected_value},
        }
    row = db.one("SELECT * FROM missions WHERE id = ?", (mission_id,))
    if row:
        return row | {k: json.loads(row[k]) for k in ("world", "summary", "detail")}
    live = rt.ros.mission_status() if rt.mode == "live" else None
    if live and live["id"] == mission_id:
        # Rover'daki görevin tam kaydı bitince gelir. O zamana kadar buraya ulaşan kararlar gösterilir
        return {
            "id": mission_id, "created_at": time.time(), "name": live["name"], "strategy": live["strategy"], "status": live["status"], "mode": "live",
            "world": {"source": rt.ros.source}, "summary": live,
            "detail": {"config": {}, "decisions": [d for d in rt.ros.decisions if d.get("mission") == mission_id], "log": [], "track": [], "expected_value": None, "home": live.get("home")},
        }
    raise fail(404, "not_found", "Görev kaydı bulunamadı.")


@router.delete("/missions/{mission_id}")
def delete(mission_id: str, db: Db) -> dict:
    if not db.run("DELETE FROM missions WHERE id = ?", (mission_id,)):
        raise fail(404, "not_found", "Görev kaydı bulunamadı.")
    return {"ok": True}


# ---------------------------------------------------------------------- kıyaslama


_bench: dict[str, Any] = {"running": False, "done": 0, "total": 0, "error": None}


@router.get("/merak5/benchmark")
def benchmark_status(db: Db) -> dict:
    row = db.one("SELECT * FROM benchmarks ORDER BY id DESC LIMIT 1")
    last = {"created_at": row["created_at"], "params": json.loads(row["params"]), "result": json.loads(row["result"])} if row else benchmark.load_reference()
    return {"status": _bench, "last": last}


@router.post("/merak5/benchmark")
async def run_benchmark(body: BenchmarkBody, db: Db) -> dict:
    if _bench["running"]:
        raise fail(409, "busy", "Kıyaslama zaten sürüyor.")
    seeds = list(range(body.first_seed, body.first_seed + body.seeds))
    jobs = benchmark.jobs(seeds, energy=body.energy_budget_wh, time_limit=body.time_limit_s, profile=body.profile)
    _bench.update(running=True, done=0, total=len(jobs), error=None)

    async def work() -> None:
        loop = asyncio.get_running_loop()
        pool = ProcessPoolExecutor(max_workers=benchmark.workers())
        try:
            rows = []
            for fut in asyncio.as_completed([loop.run_in_executor(pool, benchmark.run_one, j) for j in jobs]):
                rows.append(await fut)
                _bench["done"] = len(rows)
            result = benchmark.aggregate(rows)
            db.run("INSERT INTO benchmarks (created_at, params, result) VALUES (?, ?, ?)", (time.time(), body.model_dump_json(), json.dumps(result, ensure_ascii=False)))
        except Exception as e:  # sonuç arayüze hata olarak taşınır
            _bench["error"] = f"{type(e).__name__}: {e}"[:200]
        finally:
            _bench["running"] = False
            pool.shutdown(wait=False, cancel_futures=True)

    _bench["task"] = None
    task = asyncio.create_task(work())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"status": _bench}


_tasks: set[asyncio.Task] = set()
_ = WorldParams
