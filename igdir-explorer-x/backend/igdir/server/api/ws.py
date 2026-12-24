"""Telemetri WebSocket'i. Oturum çerezi ve aynı köken zorunludur; oturum bitince bağlantı kapanır."""

from __future__ import annotations

import asyncio
import json
import math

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

    tasks = [asyncio.create_task(c) for c in (client.writer(), guard(), reader())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            if (e := t.exception()) and not isinstance(e, (WebSocketDisconnect, RuntimeError)):
                raise e
    finally:
        rt.clients.discard(client)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
