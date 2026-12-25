"""Rover komutları, arazi ve çalışma kipi."""

from __future__ import annotations

import math
import platform
import time
from typing import Literal

import psutil
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from websockets import WebSocketException

from ... import __version__
from ...core.arm import POSES, Unreachable, forward, inverse
from ...core.energy import sizing_report
from ...core.spec import SPEC, cutting_plan
from ...core.world import WorldParams
from ..bridge.cameras import BOUNDARY
from ..bridge.rosbridge import ARM_JOINTS
from ..deps import Conf, Db, Rt, fail, require_session
from ..runtime import TIMESCALES

router = APIRouter(prefix="/api", dependencies=[Depends(require_session)], tags=["ops"])
_started = time.time()


class ModeBody(BaseModel):
    mode: Literal["demo", "live"]


class ArmBody(BaseModel):
    armed: bool
    confirm: str = ""


class GoalBody(BaseModel):
    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)


class JointBody(BaseModel):
    q: list[float] | None = Field(None, min_length=5, max_length=5)
    pose: str | None = None
    tip: list[float] | None = Field(None, min_length=3, max_length=3)
    pitch: float = Field(-90, ge=-180, le=180)
    gripper: float | None = Field(None, ge=0, le=100)


class MastBody(BaseModel):
    pan: float = Field(0, ge=-180, le=180)
    tilt: float = Field(0, ge=-90, le=90)
    auto: bool = False


class EnvBody(BaseModel):
    night: bool | None = None
    safety: bool | None = None
    timescale: int | None = None
    speed_limit: float | None = Field(None, ge=0.05, le=SPEC["limits"]["max_speed"])


class WorldBody(BaseModel):
    seed: int = Field(2026, ge=0, le=999_999)
    size: int = 96
    relief: float = Field(0.5, ge=0, le=1)
    craters: int = Field(6, ge=0, le=14)
    rock_density: float = Field(0.45, ge=0, le=1)
    sand: float = Field(0.4, ge=0, le=1)
    samples: int = Field(7, ge=1, le=12)
    hazards: int = Field(4, ge=0, le=10)
    gravity: Literal["earth", "mars"] = "earth"


LOCKED = "Donanım komutları sunucuda kapalı (IGDIR_ALLOW_HARDWARE_COMMANDS=false)."


def demo_only(rt: Rt) -> None:
    if rt.mode != "demo":
        raise fail(409, "live_mode", "Bu işlem yalnızca demo kipinde yapılabilir.")


def hardware_ready(rt: Rt) -> None:
    if not rt.settings.allow_hardware_commands:
        raise fail(403, "hardware_locked", LOCKED)
    if not rt.armed:
        raise fail(409, "not_armed", "Donanım kilitli. Önce hareket iznini onaylayın.")
    if not rt.ros.connected:
        raise fail(503, "no_link", "ROS 2 köprüsü bağlı değil.")


@router.get("/system")
def system(rt: Rt, conf: Conf) -> dict:
    """Platform sunucusunun gerçek ölçümleri. Rover verisi değildir."""
    vm = psutil.virtual_memory()
    return {
        "version": __version__, "python": platform.python_version(), "os": f"{platform.system()} {platform.release()}",
        "uptime_s": round(time.time() - _started), "cpu": psutil.cpu_percent(interval=None), "cpu_count": psutil.cpu_count(),
        "ram": vm.percent, "ram_total_gb": round(vm.total / 1e9, 1), "mode": rt.mode, "clients": len(rt.clients),
        "hardware_commands": conf.allow_hardware_commands, "rosbridge_url": conf.rosbridge_url, "code_runner": conf.code_runner_enabled,
        "price_check": conf.price_check_enabled, "session_idle_minutes": conf.session_idle_minutes,
        "password_managed_by_env": conf.admin_password_hash is not None,
    }


@router.get("/engineering")
def engineering() -> dict:
    return {"sizing": sizing_report(), "spec": SPEC, "cutting": cutting_plan()}


# ---------------------------------------------------------------------- kip


@router.post("/ops/mode")
async def set_mode(body: ModeBody, rt: Rt, db: Db) -> dict:
    await rt.set_mode(body.mode)
    db.audit("mode", body.mode)
    return rt.hello()


@router.get("/ops/link")
def link(rt: Rt) -> dict:
    return rt.ros.status() | {"mode": rt.mode, "armed": rt.armed, "hardware_commands": rt.settings.allow_hardware_commands}


@router.post("/ops/arm-hardware")
async def arm_hardware(body: ArmBody, rt: Rt, db: Db) -> dict:
    """Gerçek motorlara komut göndermek için operatörün açık onayı gerekir."""
    if body.armed:
        if rt.mode != "live":
            raise fail(409, "demo_mode", "Donanım izni yalnızca canlı kipte verilebilir.")
        if not rt.settings.allow_hardware_commands:
            raise fail(403, "hardware_locked", LOCKED)
        if body.confirm.strip().upper() != "ONAY":
            raise fail(400, "confirm", "Hareket iznini açmak için ONAY yazın.")
        rt.arm()
    else:
        await rt.disarm("Operatör kapattı.")
    db.audit("hardware_armed" if body.armed else "hardware_disarmed")
    return rt.hello()


# ---------------------------------------------------------------------- arazi


@router.get("/world")
def world(rt: Rt) -> dict:
    return rt.sim.world.payload() | {"rev": rt.world_rev}


@router.post("/world", dependencies=[Depends(demo_only)])
async def generate(body: WorldBody, rt: Rt) -> dict:
    await rt.generate_world(WorldParams(**body.model_dump()))
    return {"rev": rt.world_rev}


# ---------------------------------------------------------------------- rover


@router.post("/rover/goal")
async def goal(body: GoalBody, rt: Rt) -> dict:
    if rt.mode == "live":
        hardware_ready(rt)
        if (rt.ros.mission_status() or {}).get("status") == "active":
            raise fail(409, "mission_active", "Görev sürerken ayrı hedef verilemez. Önce görevi duraklatın.")
        try:
            if not await rt.live_goal(body.x, body.y):
                raise fail(504, "nav_silent", "Rover'daki navigasyon yanıt vermedi. nav.launch.py ya da mission.launch.py çalışıyor mu?")
        except ValueError as e:
            raise fail(409, "goal_rejected", str(e))
        return {"ok": True}
    try:
        route = rt.sim.go_to(body.x, body.y)
    except ValueError as e:
        raise fail(409, "goal_rejected", str(e))
    return {"ok": True, "route": route.summary()}


@router.post("/rover/stop")
async def stop(rt: Rt) -> dict:
    """Canlı kipte hareket izni gerekmez: sıfır hız komutu otonom sürüşü de keser."""
    if rt.mode == "live":
        if not rt.settings.allow_hardware_commands:
            raise fail(403, "hardware_locked", LOCKED + " Gerekirse acil durdurmayı kullanın.")
        await rt.ros.drive(0.0, 0.0)
    else:
        rt.sim.stop()
    return {"ok": True}


@router.post("/rover/estop")
async def estop(rt: Rt, db: Db) -> dict:
    """Acil durdurma, donanım izni kapalıyken de gönderilir."""
    db.audit("estop", rt.mode)
    if rt.mode == "live":
        try:
            await rt.ros.request_estop(True)
            await rt.ros.drive(0.0, 0.0)
        except (ConnectionError, OSError, WebSocketException):
            raise fail(503, "no_link", "Komut iletilemedi: ROS 2 bağlantısı yok. Rover üzerindeki fiziksel acil durdurma düğmesini kullanın.")
        finally:
            await rt.disarm("Acil durdurma.")
    else:
        rt.sim.emergency_stop()
    return {"ok": True}


@router.post("/rover/estop/release")
async def release(rt: Rt, db: Db) -> dict:
    db.audit("estop_release", rt.mode)
    if rt.mode == "live":
        await rt.ros.request_estop(False)
    else:
        rt.sim.release_estop()
    return {"ok": True}


@router.post("/rover/reset", dependencies=[Depends(demo_only)])
def reset(rt: Rt) -> dict:
    rt.reset()
    return {"ok": True}


@router.post("/rover/env", dependencies=[Depends(demo_only)])
def environment(body: EnvBody, rt: Rt) -> dict:
    sim = rt.sim
    if body.night is not None:
        sim.night = body.night
    if body.safety is not None and body.safety != sim.safety:
        sim.safety = body.safety
        sim.log("info" if body.safety else "warning", f"Çarpışma önleme {'açıldı' if body.safety else 'kapatıldı'}.", "GÜVENLİK")
    if body.speed_limit is not None:
        sim.speed_limit = body.speed_limit
    if body.timescale is not None:
        if body.timescale not in TIMESCALES:
            raise fail(400, "timescale", "Zaman ölçeği 1, 2, 4 veya 8 olabilir.")
        rt.timescale = body.timescale
        rt.broadcast(rt.hello())
    return {"ok": True}


@router.get("/rover/arm/poses")
def poses() -> list[dict]:
    return [{"id": k, "name": v["name"], "q": [round(float(a), 1) for a in v["q"]]} for k, v in POSES.items()]


@router.post("/rover/arm")
async def move_arm(body: JointBody, rt: Rt) -> dict:
    q = body.q
    try:
        if body.tip:
            q = inverse(*body.tip, pitch_deg=body.pitch).tolist()
        elif body.pose:
            if body.pose not in POSES:
                raise fail(404, "pose", "Böyle bir kol pozu yok.")
            q = [float(a) for a in POSES[body.pose]["q"]]
        if rt.mode == "live":
            hardware_ready(rt)
            names, pos = list(ARM_JOINTS) if q else [], [math.radians(a) for a in q] if q else []
            if body.gripper is not None:
                names, pos = names + ["kol_tutucu"], pos + [body.gripper / 1000]
            await rt.ros.joints("/arm/command", names, pos)
        else:
            rt.sim.move_arm(q, gripper=body.gripper)
    except Unreachable as e:
        raise fail(422, "unreachable", str(e))
    except ValueError as e:
        raise fail(409, "arm_busy", str(e))
    return {"q": [round(a, 1) for a in q] if q else None, "tip": [round(v, 3) for v in forward(q)["tip"]] if q else None}


@router.post("/rover/mast")
async def move_mast(body: MastBody, rt: Rt) -> dict:
    if rt.mode == "live":
        if body.auto:
            raise fail(409, "live_mode", "Otomatik tarama yalnızca demo kipinde var.")
        hardware_ready(rt)
        await rt.ros.joints("/mast/command", ["mast_pan", "mast_tilt"], [math.radians(body.pan), math.radians(body.tilt)])
    elif body.auto:
        rt.sim.mast_auto = True
    else:
        rt.sim.set_mast(body.pan, body.tilt)
    return {"ok": True}


# ---------------------------------------------------------------------- gerçek kameralar


@router.get("/cameras")
def cameras(rt: Rt) -> list[dict]:
    return rt.cameras.sources()


@router.get("/cameras/{source}/stream")
async def camera_stream(source: str, rt: Rt) -> StreamingResponse:
    if source not in {s["id"] for s in rt.cameras.sources() if s["available"]}:
        raise fail(404, "camera", "Kamera kaynağı bağlı değil.")
    return StreamingResponse(rt.cameras.stream(source), media_type=f"multipart/x-mixed-replace; boundary={BOUNDARY}", headers={"Cache-Control": "no-store"})
