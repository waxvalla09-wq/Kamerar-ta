"""Gerçek rover'da görev: hedef listesi, başlatma ve denetim. Kararları rover'daki MERAK-5 düğümü verir."""

from __future__ import annotations

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from websockets import WebSocketException

from ...core.merak5 import HORIZON_WEIGHT
from ...core.mission import MissionConfig
from ...core.world import SAMPLE_KINDS
from ...robot.mission import read_targets
from ..deps import Db, Rt, fail, require_session
from .ops import hardware_ready

router = APIRouter(prefix="/api/live", dependencies=[Depends(require_session)], tags=["live"])
KEY = "live_targets"
Kind = Literal["kil", "sulfat", "karbonat", "hematit", "bazalt", "olivin"]


class TargetBody(BaseModel):
    id: str = Field(min_length=1, max_length=8, pattern=r"^[\w-]+$")
    kind: Kind
    x: float = Field(ge=-500, le=500)
    y: float = Field(ge=-500, le=500)
    expected: float = Field(ge=0, le=1)


class TargetsBody(BaseModel):
    targets: list[TargetBody] = Field(max_length=12)


class LiveMissionBody(BaseModel):
    name: str = Field("Saha görevi", min_length=1, max_length=80)
    strategy: Literal["merak5", "nearest", "science", "random"] = "merak5"
    profile: Literal["dengeli", "bilim", "guvenli", "enerji"] = "dengeli"
    energy_budget_wh: float = Field(8, ge=0.5, le=100)
    time_limit_s: float = Field(1200, ge=60, le=14400)
    reserve: float = Field(0.15, ge=0, le=1)
    risk_max: float = Field(0.25, ge=0.01, le=1)
    horizon_weight: float = Field(HORIZON_WEIGHT, ge=0, le=0.8)
    drill: bool = False


class LightBody(BaseModel):
    level: float = Field(ge=0, le=1)


def live_only(rt: Rt) -> None:
    if rt.mode != "live":
        raise fail(409, "demo_mode", "Bu işlem canlı kipte yapılır.")


def _targets(db: Db) -> list[dict]:
    return db.get_setting(KEY, [])


@router.get("/targets")
def targets(db: Db) -> dict:
    return {"targets": _targets(db), "kinds": [{"id": k, "name": s["name"], "base": s["base"]} for k, s in SAMPLE_KINDS.items()]}


@router.put("/targets")
def set_targets(body: TargetsBody, db: Db) -> dict:
    rows = [t.model_dump() for t in body.targets]
    if len({r["id"] for r in rows}) != len(rows):
        raise fail(422, "targets", "Her hedefin ayrı bir adı olmalı.")
    db.set_setting(KEY, rows)
    return {"targets": rows}


@router.post("/mission", dependencies=[Depends(live_only)])
async def start(body: LiveMissionBody, rt: Rt, db: Db) -> dict:
    hardware_ready(rt)
    if (rt.ros.mission_status() or {}).get("status") in ("active", "paused"):
        raise fail(409, "mission", "Rover'da zaten süren bir görev var.")
    rows = _targets(db)
    try:
        read_targets(rows)
        config = asdict(MissionConfig(**body.model_dump(exclude={"drill"})).validated())
    except ValueError as e:
        raise fail(422, "mission", str(e))
    config.pop("targets", None)
    try:
        await rt.ros.mission({"cmd": "start", "config": config, "targets": rows, "drill": body.drill})
    except (ConnectionError, OSError, WebSocketException):
        raise fail(503, "no_link", "Komut iletilemedi: ROS 2 bağlantısı yok.")
    db.audit("live_mission", body.name)
    return {"ok": True}


@router.post("/mission/{action}", dependencies=[Depends(live_only)])
async def control(action: Literal["pause", "resume", "abort"], rt: Rt) -> dict:
    """Durdurmak için hareket izni gerekmez, sürdürmek için gerekir."""
    if (rt.ros.mission_status() or {}).get("status") not in ("active", "paused"):
        raise fail(409, "no_mission", "Rover'da süren görev yok.")
    if action == "resume":
        hardware_ready(rt)
    try:
        await rt.ros.mission({"cmd": action})
    except (ConnectionError, OSError, WebSocketException):
        raise fail(503, "no_link", "Komut iletilemedi: ROS 2 bağlantısı yok.")
    return {"ok": True}


@router.post("/light", dependencies=[Depends(live_only)])
async def light(body: LightBody, rt: Rt) -> dict:
    hardware_ready(rt)
    await rt.ros.light(body.level)
    return {"ok": True}
