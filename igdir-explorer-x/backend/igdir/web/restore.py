"""Yedeği geri yükleyen uç. Yalnız web sürümünde vardır, asıl sürümde bu iş uçbirimden yapılır."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request

from ..server import system
from ..server.deps import Db, client_ip, fail, require_session

router = APIRouter(prefix="/api/system", dependencies=[Depends(require_session)])


@router.post("/restore")
async def restore(request: Request, db: Db) -> dict[str, Any]:
    """Yanıt gelince kayıtlar depoya yazılmıştır, sayfa yenilenir."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "yedek.db"
        file.write_bytes(await request.body())
        try:
            rows = system.restore(db, file)
        except ValueError as e:
            raise fail(422, "backup", str(e)) from None
    db.audit("restore_cli", f"{sum(rows.values())} kayıt", client_ip(request))
    if not await request.app.state.flush():
        raise fail(507, "storage", "Tarayıcı, kayıtları deposuna yazmaya izin vermedi. Cihazda yer açıp yeniden deneyin.")
    return {"rows": rows}
