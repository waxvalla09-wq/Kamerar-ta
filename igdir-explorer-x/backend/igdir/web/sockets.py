"""`websockets` paketinin tarayıcıdaki karşılığı.

Dışarıya bağlantı tarayıcının kendi WebSocket nesnesiyle kurulur. Tarayıcı kapı açamaz: `serve` yalnız aynı işçideki
bağlantıları kabul eder. Yazılım denemelerindeki sahte rover böyle çalışır.
"""

from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator, Awaitable, Callable
from urllib.parse import urlsplit

LOCAL = ("127.0.0.1", "localhost", "[::1]", "::1")


class WebSocketException(Exception):
    pass


class InvalidHandshake(WebSocketException):
    pass


class ConnectionClosed(WebSocketException):
    pass


class Unreachable(ConnectionError):
    """`advice` operatöre olduğu gibi gösterilir."""

    def __init__(self, advice: str) -> None:
        super().__init__(advice)
        self.advice = advice


class Connection:
    """İki uçtan biri. `None` iletisi bağlantının kapandığını bildirir."""

    def __init__(self) -> None:
        self._inbox: asyncio.Queue[str | bytes | None] = asyncio.Queue()
        self._open = True

    async def _put(self, data: str | bytes) -> None:
        raise NotImplementedError

    def _hang_up(self) -> None:
        raise NotImplementedError

    async def send(self, data: str | bytes) -> None:
        if not self._open:
            raise ConnectionClosed("Bağlantı kapalı.")
        await self._put(data)

    async def recv(self) -> str | bytes:
        data = await self._inbox.get() if self._open or not self._inbox.empty() else None
        if data is None:
            self._open = False
            raise ConnectionClosed("Bağlantı kapandı.")
        return data

    def __aiter__(self) -> AsyncIterator[str | bytes]:
        return self._read()

    async def _read(self) -> AsyncIterator[str | bytes]:
        while True:
            try:
                yield await self.recv()
            except ConnectionClosed:
                return

    async def close(self, code: int = 1000, reason: str = "") -> None:
        if self._open:
            self._open = False
            self._hang_up()


# ---------------------------------------------------------------- aynı işçinin içinde

_doors: dict[int, Callable[[Connection], Awaitable[None]]] = {}


class _Pipe(Connection):
    other: _Pipe

    async def _put(self, data: str | bytes) -> None:
        self.other._inbox.put_nowait(data)
        await asyncio.sleep(0)

    def _hang_up(self) -> None:
        self.other._inbox.put_nowait(None)


class _Socket:
    def __init__(self, port: int) -> None:
        self.port = port

    def getsockname(self) -> tuple[str, int]:
        return "127.0.0.1", self.port


class serve:  # noqa: N801 - asıl paketteki ad
    def __init__(self, handler: Callable[[Any], Awaitable[None]], host: str, port: int, **options: Any) -> None:
        self.port = port or max(_doors, default=50000) + 1
        self.sockets = [_Socket(self.port)]
        self._handler = handler

    async def __aenter__(self) -> serve:
        _doors[self.port] = self._handler
        return self

    async def __aexit__(self, *error: Any) -> None:
        del _doors[self.port]


async def _knock(handler: Callable[[Any], Awaitable[None]]) -> tuple[Connection, asyncio.Task[None]]:
    here, there = _Pipe(), _Pipe()
    here.other, there.other = there, here

    async def answer() -> None:
        try:
            await handler(there)
        except ConnectionClosed:
            pass
        finally:
            await there.close()

    return here, asyncio.create_task(answer())


# ---------------------------------------------------------------- dışarıya


class _Browser(Connection):
    def __init__(self, url: str) -> None:
        super().__init__()
        import js  # type: ignore[import-not-found]
        from pyodide.ffi import create_proxy  # type: ignore[import-not-found]

        if js.location.protocol == "https:" and not url.startswith("wss:") and not _local(url):
            raise Unreachable(REFUSAL)
        self.ready: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        try:
            self.ws = js.WebSocket.new(url)
        except Exception as e:  # tarayıcı adresi hiç denemeden reddetti
            raise Unreachable(REFUSAL) from e
        self.ws.binaryType = "arraybuffer"
        self._hooks = {"open": create_proxy(self._opened), "message": create_proxy(self._heard), "close": create_proxy(self._ended)}
        for name, hook in self._hooks.items():
            self.ws.addEventListener(name, hook)
        self._url = url

    def _opened(self, event: Any) -> None:
        if not self.ready.done():
            self.ready.set_result(None)

    def _heard(self, event: Any) -> None:
        self._inbox.put_nowait(event.data if isinstance(event.data, str) else event.data.to_bytes())

    def _ended(self, event: Any) -> None:
        if not self.ready.done():
            self.ready.set_exception(Unreachable(silence(self._url)))
        self._inbox.put_nowait(None)
        for name, hook in self._hooks.items():
            self.ws.removeEventListener(name, hook)
            hook.destroy()
        self._hooks = {}

    async def _put(self, data: str | bytes) -> None:
        if self.ws.readyState != 1:
            raise ConnectionClosed("Bağlantı kapalı.")
        self.ws.send(data)

    def _hang_up(self) -> None:
        self.ws.close()


def _local(url: str) -> bool:
    return urlsplit(url).hostname in LOCAL


REFUSAL = "Web sürümü yalnız wss:// ile başlayan adreslere ve bu cihazdaki (127.0.0.1) köprüye bağlanabilir. Tarayıcı, güvenli sayfadan şifresiz adrese izin vermez."


def silence(url: str) -> str:
    """Tarayıcı bağlanamama nedenini koda bildirmez."""
    if _local(url):
        return "Bu cihazda çalışan bir köprü bulunamadı."
    return "Adres yanıt vermedi ya da güvenlik sertifikası geçersiz. Tarayıcı ayrıntıyı bildirmez."


class connect:  # noqa: N801 - asıl paketteki ad
    """`async with connect(url) as ws` biçiminde kullanılır."""

    def __init__(self, url: str, *, open_timeout: float | None = 10, **options: Any) -> None:
        self._url, self._wait = url, open_timeout
        self._ws: Connection | None = None
        self._peer: asyncio.Task[None] | None = None

    async def __aenter__(self) -> Connection:
        port = urlsplit(self._url).port
        if _local(self._url) and port in _doors:
            self._ws, self._peer = await _knock(_doors[port])
            return self._ws
        ws = _Browser(self._url)
        try:
            await asyncio.wait_for(ws.ready, self._wait)
        except TimeoutError:
            ws._hang_up()
            raise
        self._ws = ws
        return ws

    async def __aexit__(self, *error: Any) -> None:
        if self._ws:
            await self._ws.close()
        if self._peer:
            await asyncio.gather(self._peer, return_exceptions=True)
