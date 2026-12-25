"""Sistem sayfası uçları: sunucu ölçümleri, güvenlik denetimi, rover adresi ve yedek."""

from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from .. import system
from ..bridge.rosbridge import probe
from ..deps import Auth, Conf, Db, Rt, client_ip, fail, require_session

router = APIRouter(prefix="/api/system", dependencies=[Depends(require_session)], tags=["system"])


class RoverBody(BaseModel):
    #: Boş bırakılırsa `.env` dosyasındaki adrese dönülür
    url: str = Field("", max_length=200)


def _address(body: RoverBody) -> str:
    try:
        return system.rover_url(body.url)
    except ValueError as e:
        raise fail(422, "address", str(e))


@router.get("")
def state(rt: Rt, conf: Conf, db: Db) -> dict[str, Any]:
    return system.measure(conf, db) | {"mode": rt.mode, "clients": len(rt.clients), "loop": round(rt.load * 100, 1)}


@router.get("/security")
def security(request: Request, conf: Conf, db: Db, auth: Auth) -> dict[str, Any]:
    proto = request.headers.get("x-forwarded-proto") if conf.trust_proxy else None
    found = system.checks(
        conf, db, auth, https=(proto or request.url.scheme) == "https", host=request.url.hostname or "", ip=client_ip(request), forwarded="x-forwarded-for" in request.headers,
    )
    return {"checks": found, "options": system.options(conf), "password_locked": conf.admin_password_hash is not None}


@router.get("/rover")
def rover(rt: Rt, conf: Conf) -> dict[str, Any]:
    return {"url": rt.ros.url, "default": conf.rosbridge_url, "custom": rt.db.get_setting("rosbridge_url") is not None, "connected": rt.ros.connected, "source": rt.ros.source, "error": rt.ros.error}


@router.put("/rover")
async def set_rover(body: RoverBody, request: Request, rt: Rt, conf: Conf, db: Db) -> dict[str, Any]:
    url = _address(body) if body.url.strip() else None
    if url == conf.rosbridge_url:
        url = None
    if (url or conf.rosbridge_url) != rt.ros.url:
        db.audit("rover_address", url or conf.rosbridge_url, client_ip(request))
    await rt.set_rover(url)
    return rover(rt, conf)


@router.post("/rover/test")
async def test_rover(body: RoverBody) -> dict[str, Any]:
    """Adrese kısa süre bağlanır. Komut göndermez, kayıtlı adresi değiştirmez."""
    url = _address(body)
    return {"url": url} | await probe(url)


@router.get("/backup")
def backup(request: Request, db: Db) -> Response:
    db.audit("backup", "", client_ip(request))
    name = f"igdir-explorer-x-yedek-{time.strftime('%Y-%m-%d')}.db"
    return Response(system.backup(db), media_type="application/vnd.sqlite3", headers={"Content-Disposition": f'attachment; filename="{name}"'})
