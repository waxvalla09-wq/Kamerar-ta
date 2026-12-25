from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, SecretStr

from ..deps import Auth, Conf, CurrentSession, Db, Rt, check_csrf, client_ip, fail
from ..security import COOKIE, AuthError

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginBody(BaseModel):
    password: SecretStr = Field(max_length=256)


class PasswordBody(BaseModel):
    current: SecretStr = Field(max_length=256)
    new: SecretStr = Field(max_length=256)


def _raise(e: AuthError) -> None:
    err = fail(e.status, e.code, e.message, {"Retry-After": str(e.retry_after)} if e.retry_after else None)
    err.detail |= {k: v for k, v in (("retry_after", e.retry_after), ("attempts_left", e.attempts_left)) if v is not None}  # type: ignore[operator]
    raise err


@router.get("/session")
def session_info(request: Request, auth: Auth) -> dict:
    """Oturum açık mı? Giriş ekranı bunu parola istemeden önce sorar."""
    s = auth.validate(request.cookies.get(COOKIE))
    return {"authenticated": bool(s), "configured": auth.configured, "session": s.public() if s else None}


@router.post("/login", dependencies=[Depends(check_csrf)])
def login(body: LoginBody, request: Request, response: Response, auth: Auth, conf: Conf) -> dict:
    try:
        token, s = auth.login(body.password.get_secret_value(), client_ip(request), request.headers.get("user-agent", ""))
    except AuthError as e:
        _raise(e)
    response.set_cookie(
        COOKIE, token, max_age=conf.session_max_hours * 3600, httponly=True, samesite="strict",
        secure=conf.cookie_secure or request.url.scheme == "https", path="/",
    )
    return {"session": s.public()}


@router.post("/logout", dependencies=[Depends(check_csrf)])
async def logout(request: Request, response: Response, auth: Auth, rt: Rt) -> dict:
    auth.logout(request.cookies.get(COOKIE), client_ip(request))
    await rt.disarm("Oturum kapatıldı.")
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")
    return {"ok": True}


@router.post("/keepalive")
def keepalive(session: CurrentSession) -> dict:
    """Kullanıcı etkinliğinde çağrılır; boşta kalma sayacını sıfırlar."""
    return {"session": session.public()}


@router.post("/password")
async def change_password(body: PasswordBody, request: Request, auth: Auth, rt: Rt, _: CurrentSession) -> dict:
    """Öteki oturumları da kapatır ve hareket iznini düşürür."""
    try:
        await run_in_threadpool(auth.change_password, body.current.get_secret_value(), body.new.get_secret_value(), request.cookies.get(COOKIE), client_ip(request))
    except AuthError as e:
        _raise(e)
    await rt.disarm("Parola değiştirildi.")
    return {"ok": True}


@router.get("/sessions")
def sessions(auth: Auth, session: CurrentSession) -> list[dict[str, Any]]:
    return auth.sessions(session)


@router.delete("/sessions")
async def close_others(request: Request, auth: Auth, rt: Rt, session: CurrentSession) -> dict[str, int]:
    """Bu oturum dışındaki bütün oturumları kapatır."""
    closed = auth.close_sessions(session, ip=client_ip(request))
    if closed:
        await rt.disarm("Öteki oturumlar kapatıldı.")
    return {"closed": closed}


@router.delete("/sessions/{id}")
async def close_one(id: str, request: Request, auth: Auth, rt: Rt, session: CurrentSession) -> dict[str, int]:
    if not auth.close_sessions(session, id, client_ip(request)):
        raise fail(404, "not_found", "Bu oturum zaten kapanmış.")
    await rt.disarm("Bir oturum kapatıldı.")
    return {"closed": 1}


#: Denetim kaydı süzgeçleri
AUDIT = {
    "guvenlik": ("login_ok", "login_failed", "logout", "password_changed", "password_reset_cli", "session_closed", "backup", "restore_cli"),
    "rover": ("mode", "rover_address", "hardware_armed", "hardware_disarmed", "estop", "estop_release", "live_mission"),
    "yazilim": ("script_run", "draft_test"),
}


@router.get("/audit")
def audit(db: Db, _: CurrentSession, group: Literal["guvenlik", "rover", "yazilim"] | None = None, before: int | None = None, limit: int = Query(40, ge=1, le=200)) -> list[dict[str, Any]]:
    """En yeni kayıt başta. `before`: bu numaradan eskiler."""
    events = AUDIT[group] if group else ()
    where = f"event IN ({', '.join('?' * len(events))}) AND " if events else ""
    return db.all(f"SELECT id, ts, event, detail, ip FROM audit WHERE {where}id < ? ORDER BY id DESC LIMIT ?", (*events, before or 2**62, limit))
