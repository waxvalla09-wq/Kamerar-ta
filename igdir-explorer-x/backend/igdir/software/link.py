"""Denemelerde kullanılan sahte rover ve ona gerçek WebSocket üzerinden bağlanan platform köprüsü."""

from __future__ import annotations

import asyncio
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Callable

from ..robot.fake import SahteRover
from ..server.bridge.rosbridge import RosBridge


async def until(ready: Callable[[], Any], limit: float = 4.0) -> float | None:
    """`ready` doğru olana kadar bekler. Geçen süre (s), olmazsa None."""
    t0 = time.perf_counter()
    while not ready():
        if time.perf_counter() - t0 > limit:
            return None
        await asyncio.sleep(0.005)
    return time.perf_counter() - t0


@asynccontextmanager
async def linked(speed: float = 1.0) -> AsyncIterator[tuple[SahteRover, RosBridge, list[str]]]:
    """Aynı bilgisayarda, boş bir kapıda çalışan sahte rover. Köprünün bildirdiği olaylar listeye yazılır."""
    from websockets.asyncio.server import serve

    rover, events = SahteRover("sanal", speed), []
    async with serve(rover.client, "127.0.0.1", 0, max_size=None) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        body = asyncio.create_task(rover.loop())
        bridge = RosBridge(f"ws://127.0.0.1:{port}", lambda level, text, source: events.append(text))
        bridge.start()
        try:
            yield rover, bridge, events
        finally:
            await bridge.stop()
            body.cancel()
            await asyncio.gather(body, return_exceptions=True)
