"""Telemetri WebSocket'i. Oturum çerezi ve aynı köken zorunludur; oturum bitince bağlantı kapanır."""

from __future__ import annotations

import asyncio
import json
import math
from typing import Awaitable, Callable

import anyio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..deps import ws_session
from ..runtime import Client, Runtime

router = APIRouter()
EXPIRED = 4401


@router.websocket("/ws/telemetry")
async def telemetry(ws: WebSocket) -> None:
    if not ws_session(ws):
        await ws.close(code=EXPIRED)
        return
    await ws.accept()
    rt: Runtime = ws.app.state.runtime
    client = Client(ws)
    rt.greet(client)
    rt.clients.add(client)

    async def guard() -> None:
        while ws_session(ws):
            await asyncio.sleep(3)
        await ws.close(code=EXPIRED)

    async def reader() -> None:
        while True:
            try:
                m = json.loads(await ws.receive_text())
            except ValueError:
                continue
            if not isinstance(m, dict):
                continue
            if m.get("type") == "drive":
                try:
                    v, w = float(m.get("v", 0)), float(m.get("w", 0))
                except (TypeError, ValueError):
                    continue
                if math.isfinite(v) and math.isfinite(w):
                    await rt.drive(v, w)
            elif m.get("type") == "ping":
                client.push(json.dumps({"type": "pong", "t": m.get("t")}))

    async def until_done(work: Callable[[], Awaitable[None]]) -> None:
        """Üç görevden biri bitince (kopma, oturum sonu) diğerlerini de kapatır."""
        try:
            await work()
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            group.cancel_scope.cancel()

    try:
        async with anyio.create_task_group() as group:
            for work in (client.writer, guard, reader):
                group.start_soon(until_done, work)
    finally:
        rt.clients.discard(client)
