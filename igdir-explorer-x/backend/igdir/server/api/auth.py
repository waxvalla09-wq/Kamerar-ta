from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response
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
    auth.logout(request.cookies.get(COOKIE))
    await rt.disarm("Oturum kapatıldı.")
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")
    return {"ok": True}


@router.post("/keepalive")
def keepalive(session: CurrentSession) -> dict:
    """Kullanıcı etkinliğinde çağrılır; boşta kalma sayacını sıfırlar."""
    return {"session": session.public()}


@router.post("/password")
def change_password(body: PasswordBody, request: Request, auth: Auth, _: CurrentSession) -> dict:
    try:
        auth.change_password(body.current.get_secret_value(), body.new.get_secret_value(), request.cookies.get(COOKIE))
    except AuthError as e:
        _raise(e)
    return {"ok": True}


@router.get("/audit")
def audit(db: Db, _: CurrentSession) -> list[dict]:
    return db.all("SELECT ts, event, detail, ip FROM audit ORDER BY id DESC LIMIT 60")
