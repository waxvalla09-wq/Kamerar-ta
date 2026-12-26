"""Sunucunun tarayıcıdaki kurulumu. JavaScript tarafı (`frontend/src/web/worker.ts`) buradaki işlevleri çağırır.

Aynı kod üç görevde çalışır: `Server` canlı döngüyü ve veritabanını taşır, `Helper` onu bekletmemek için ağır istekleri
(görüntü algılama, belgeler, baskı dosyaları) yanıtlar, `jobs.perform` tek bir hesabı yapar.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
from contextlib import AsyncExitStack
from types import SimpleNamespace
from typing import Any

from . import shims

#: Sunucunun ayarları. Tarayıcıda `.env` dosyası yoktur
SETTINGS = {
    "DATA_DIR": "/veri", "STATIC_DIR": "/yok", "PRICE_CHECK_ENABLED": "false", "USB_CAMERA_ENABLED": "false", "ALLOW_HARDWARE_COMMANDS": "false", "CODE_RUNNER_TIMEOUT_S": "120",
}  # fmt: skip
#: Süren görevin son hâli. Sayfa kapanırsa sonraki açılışta görev geçmişine girer
DRAFT, DRAFT_S = "yarim_gorev", 10.0


def prepare() -> None:
    """Sunucunun kodu yüklenmeden önce bir kez çağrılır."""
    os.makedirs("/veri", exist_ok=True)
    os.environ.update({f"IGDIR_{k}": v for k, v in SETTINGS.items()})
    shims.install()


class Server:
    """`link`: JavaScript nesnesi. Yanıtları sayfaya, kayıtları depoya, işleri öteki işçilere iletir."""

    def __init__(self, link: Any) -> None:
        self.link = link
        self._life = AsyncExitStack()

    async def start(self, data: bytes | None, log: str, session: str, device: str) -> None:
        from ..server import system as real_system
        from ..server.main import app, services
        from . import system
        from .auth import WebAuth
        from .host import DEVICE, Host
        from .jobs import Jobs
        from .process import WebLab
        from .store import WebDatabase

        given = json.loads(session)
        system.device.update(json.loads(device))
        for name in ("measure", "checks", "options"):
            setattr(real_system, name, getattr(system, name))
        settings = app_settings()
        self.db = WebDatabase(_bytes(data), json.loads(log), self.link.keep, self.link.store)
        self.auth = WebAuth(self.db, settings)
        self.auth.initial = bool(given.get("initial"))
        self.jobs = Jobs(self.link)
        shims.offload = self.jobs.offload
        self.app = app
        app.router.lifespan_context = _nothing  # type: ignore[assignment]
        app.include_router(extra(self.link))
        self.host = Host(app, self.link, given["origin"])
        self._close_draft()
        await self._life.enter_async_context(services(app, settings, self.db, self.auth, WebLab(settings, self.db, self.link.spawn)))
        for at in given.get("failures", []):
            self.db.run("INSERT INTO audit (ts, event, detail, ip) VALUES (?, 'login_failed', '', ?)", (at, DEVICE))
        self.admit(session)
        self._drafts = asyncio.create_task(self._keep_draft())

    def _close_draft(self) -> None:
        """Önceki açılışta yarıda kalan görevi geçmişe yazar."""
        for sql, args in self.db.get_setting(DRAFT, []):
            self.db.run(sql, args)
        self.db.run("DELETE FROM settings WHERE key = ?", (DRAFT,))

    async def _keep_draft(self) -> None:
        rt, kept = self.app.state.runtime, False
        while True:
            await asyncio.sleep(DRAFT_S)
            m = rt.sim.mission
            if m and m.status in ("active", "paused"):
                rows = _Rows()
                cut = copy.copy(m)
                cut.status, cut.end_reason = "aborted", "Sayfa kapandı, görev yarıda kaldı."
                rt.store_mission(cut, rows)
                self.db.set_setting(DRAFT, rows)
                kept = True
            elif kept:
                self.db.run("DELETE FROM settings WHERE key = ?", (DRAFT,))
                kept = False

    def admit(self, session: str) -> str:
        """Sayfa parolayı Google'a doğrulattı ya da süren oturumu yeniledi. Dönen: oturumun süresi (JSON)"""
        from .host import DEVICE

        s = json.loads(session)
        self.host.cookie = self.auth.admit(s["agent"], s.get("created"), s.get("seen"))
        if not s.get("created"):
            self.db.audit("login_ok", "", DEVICE)
        found = self.auth.validate(self.host.cookie)
        assert found
        return json.dumps(found.public())

    def observe(self, device: str) -> None:
        """Sayfanın bildirdiği ölçümler (depo, bellek)"""
        from . import system

        system.device.update(json.loads(device))

    def allowed(self, touch: bool) -> bool:
        """Yardımcıya gidecek isteğin oturumu geçerli mi?"""
        return self.auth.validate(self.host.cookie, touch) is not None

    async def password_changed(self) -> None:
        from .host import DEVICE

        self.auth.initial = False
        self.db.audit("password_changed", "", DEVICE)
        await self.app.state.runtime.disarm("Parola değiştirildi.")

    def replay(self, writes: str) -> None:
        """Yardımcının yaptığı değişiklikler"""
        for sql, args in json.loads(writes):
            self.db.run(sql, args)

    def running(self, mission_id: str) -> str:
        """Henüz kaydedilmemiş görevin raporu istenirse içeriği yardımcıya verilir."""
        rt = self.app.state.runtime
        current = rt.sim.mission is not None and rt.sim.mission.id == mission_id or rt.mode == "live"
        if not current:
            return ""
        from fastapi import HTTPException

        from ..server.api.missions import mission

        try:
            return json.dumps(mission(mission_id, self.db, rt), ensure_ascii=False)
        except HTTPException:
            return ""


class Helper:
    """Ağır isteklerin kopyası: canlı döngüsü yoktur, veritabanını her istekten önce sunucudan alır."""

    def __init__(self, link: Any) -> None:
        self.link = link

    def start(self) -> None:
        from ..server.main import app
        from .host import Host
        from .store import Replica

        self.db = Replica()
        self.given: dict[str, Any] | None = None
        app.router.lifespan_context = _nothing  # type: ignore[assignment]
        app.state.settings, app.state.db = app_settings(), self.db
        app.state.auth = SimpleNamespace(validate=lambda token, touch=False: SimpleNamespace(public=dict))  # oturumu sunucu denetledi
        app.state.runtime = SimpleNamespace(mode="demo", sim=SimpleNamespace(mission=None), clients=())
        from ..server.api import documents

        find = documents.find_mission
        documents.find_mission = lambda id, db, rt: self.given if self.given and self.given["id"] == id else find(id, db, rt)
        self.host = Host(app, self.link)

    def load(self, data: Any, mission: str) -> None:
        if data:
            self.db.load(_bytes(data))
        self.given = json.loads(mission) if mission else None

    def take(self) -> str:
        return json.dumps(self.db.take(), ensure_ascii=False)


class _Rows(list[tuple[str, list[Any]]]):
    """Veritabanına yazılacak satırları biriktirir."""

    def run(self, sql: str, args: Any = ()) -> None:
        self.append((sql, list(args)))


def _bytes(data: Any) -> Any:
    """JavaScript bayt dizisinin Python karşılığı"""
    return data.to_bytes() if hasattr(data, "to_bytes") else data


class _nothing:  # noqa: N801 - lifespan yerine geçen boş bağlam
    def __init__(self, app: Any) -> None:
        pass

    async def __aenter__(self) -> None:
        pass

    async def __aexit__(self, *error: Any) -> None:
        pass


def app_settings() -> Any:
    from ..server.config import get_settings

    return get_settings()


def extra(link: Any) -> Any:
    """Yalnız web sürümünde olan uçlar."""
    import tempfile
    from pathlib import Path

    from fastapi import APIRouter, Depends, Request

    from ..server import system
    from ..server.deps import Db, Rt, client_ip, fail, require_session

    router = APIRouter(prefix="/api/system", dependencies=[Depends(require_session)])

    @router.post("/restore")
    async def restore(request: Request, db: Db, rt: Rt) -> dict[str, Any]:
        """Yedeği geri yükler. Asıl sürümde bu iş uçbirimden yapılır. Yanıt gelince kayıtlar depoya yazılmıştır, sayfa yenilenir."""
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "yedek.db"
            file.write_bytes(await request.body())
            try:
                rows = system.restore(db, file)
            except ValueError as e:
                raise fail(422, "backup", str(e)) from None
        db.audit("restore_cli", f"{sum(rows.values())} kayıt", client_ip(request))
        if not await link.flush():
            raise fail(507, "storage", "Tarayıcı, kayıtları deposuna yazmaya izin vermedi. Cihazda yer açıp yeniden deneyin.")
        return {"rows": rows}

    return router
