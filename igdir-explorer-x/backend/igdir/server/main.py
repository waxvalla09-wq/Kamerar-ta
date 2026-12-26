"""FastAPI uygulaması. Çalıştırma: python -m igdir.server"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import MutableHeaders
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from websockets import WebSocketException

from .api import auth, documents, guide, live, materials, missions, ops, prints, software, system, vision, ws
from .bridge.cameras import CameraHub
from .config import Settings, get_settings
from .db import Database
from .prices import PriceChecker
from .runtime import Runtime
from .security import AuthService
from .software import SoftwareLab

CSP = "; ".join([
    "default-src 'self'", "script-src 'self'", "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob: https:", "font-src 'self' data:",
    "connect-src 'self' blob: data: ws: wss:", "worker-src 'self' blob:", "media-src 'self' blob:", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'none'",
])
HEADERS = {
    "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(self), microphone=(), geolocation=()",
}  # fmt: skip


class SecurityHeaders:
    """Her yanıta güvenlik başlıklarını ekler. Düz ASGI'dir: tarayıcı isteği yarıda bırakınca günlüğe hata yazılmaz."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def reply(message: Message) -> None:
            if message["type"] == "http.response.start":
                h = MutableHeaders(scope=message)
                h.update(HEADERS)
                if scope["path"].startswith("/api/"):
                    h.setdefault("Cache-Control", "no-store")
            await send(message)

        await self.app(scope, receive, reply if scope["type"] == "http" else send)


@asynccontextmanager
async def services(app: FastAPI, settings: Settings, db: Database, auth: AuthService, lab: SoftwareLab) -> AsyncIterator[None]:
    """Uçların kullandığı parçalar. Uygulama kapanınca hepsi durur."""
    app.state.settings, app.state.db, app.state.auth = settings, db, auth
    rt = Runtime(settings, db)
    rt.cameras = CameraHub(rt.ros, settings.usb_camera_enabled)
    app.state.runtime = rt
    app.state.prices = PriceChecker(db, settings.data_dir, settings.price_check_enabled)
    app.state.software = lab
    rt.start()
    yield
    await app.state.software.close()
    await app.state.prices.stop()
    await rt.close()
    db.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db = Database(settings.data_dir / "igdir.db")
        async with services(app, settings, db, AuthService(db, settings), SoftwareLab(settings, db)):
            yield

    app = FastAPI(title="İĞDIR-EXPLORER X", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(GZipMiddleware, minimum_size=2000)
    app.add_middleware(SecurityHeaders)

    async def link_lost(request: Request, error: Exception) -> JSONResponse:
        """Rover'a komut gönderilirken bağlantı yoktu ya da o anda koptu."""
        return JSONResponse({"detail": {"code": "no_link", "message": "Komut iletilemedi: ROS 2 bağlantısı yok."}}, 503)

    app.add_exception_handler(ConnectionError, link_lost)
    app.add_exception_handler(WebSocketException, link_lost)

    for r in (auth.router, ops.router, missions.router, live.router, vision.router, materials.router, guide.router, prints.router, software.router, documents.router, system.router, ws.router):
        app.include_router(r)

    @app.get("/api/{path:path}", include_in_schema=False)
    def unknown_api(path: str) -> JSONResponse:
        return JSONResponse({"detail": {"code": "not_found", "message": "Böyle bir uç nokta yok."}}, 404)

    static: Path = settings.static_dir
    if (static / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            file = (static / path).resolve()
            if path and file.is_file() and file.is_relative_to(static.resolve()):
                return FileResponse(file)
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})
    else:

        @app.get("/", include_in_schema=False)
        def no_ui() -> JSONResponse:
            return JSONResponse({"detail": {"code": "no_ui", "message": "Arayüz derlenmemiş. Önce 'python3 yonet.py kur' çalıştırın."}}, 503)

    return app


app = create_app()
