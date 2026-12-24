"""Ortak bağımlılıklar: servis erişimi, oturum zorunluluğu ve CSRF denetimi."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, HTTPException, Request, WebSocket
from starlette.requests import HTTPConnection

from .config import Settings
from .db import Database
from .runtime import Runtime
from .security import COOKIE, AuthService, Session

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def fail(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message}, headers)


def auth_service(conn: HTTPConnection) -> AuthService:
    return conn.app.state.auth


def database(conn: HTTPConnection) -> Database:
    return conn.app.state.db


def runtime(conn: HTTPConnection) -> Runtime:
    return conn.app.state.runtime


def settings_dep(conn: HTTPConnection) -> Settings:
    return conn.app.state.settings


def client_ip(conn: HTTPConnection) -> str:
    if conn.app.state.settings.trust_proxy and (fwd := conn.headers.get("x-forwarded-for")):
        return fwd.split(",")[-1].strip()[:64]
    return conn.client.host if conn.client else "bilinmiyor"


def same_origin(conn: HTTPConnection) -> bool:
    origin = conn.headers.get("origin")
    return origin is None or urlsplit(origin).netloc == conn.headers.get("host")


def check_csrf(request: Request) -> None:
    if request.method in SAFE_METHODS:
        return
    if not same_origin(request) or request.headers.get("x-requested-with") != "igdir":
        raise fail(403, "csrf", "İstek bu uygulamadan gelmiyor.")


def require_session(request: Request) -> Session:
    check_csrf(request)
    auth: AuthService = request.app.state.auth
    session = auth.validate(request.cookies.get(COOKIE), touch=request.method not in SAFE_METHODS)
    if not session:
        raise fail(401, "no_session", "Oturum yok ya da süresi doldu.")
    return session


def ws_session(ws: WebSocket) -> Session | None:
    return ws.app.state.auth.validate(ws.cookies.get(COOKIE)) if same_origin(ws) else None


Auth = Annotated[AuthService, Depends(auth_service)]
Db = Annotated[Database, Depends(database)]
Rt = Annotated[Runtime, Depends(runtime)]
Conf = Annotated[Settings, Depends(settings_dep)]
CurrentSession = Annotated[Session, Depends(require_session)]
