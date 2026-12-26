"""FastAPI uygulamasını kapı açmadan çalıştırır: istekler işçiye ileti olarak gelir, yanıtlar ileti olarak gider."""

from __future__ import annotations

import asyncio
import json
import logging
from http.cookies import SimpleCookie
from typing import Any, Protocol
from urllib.parse import unquote, urlsplit

from starlette.types import ASGIApp, Message, Scope

from ..server.security import COOKIE

log = logging.getLogger("igdir.web")
#: Sayfanın kendisine ait olan, iletiyle gelmesinin anlamı olmayan yanıt başlıkları
DROP = {"content-security-policy", "x-content-type-options", "x-frame-options", "referrer-policy", "permissions-policy", "set-cookie", "vary"}
DEVICE = "bu cihaz"


class Out(Protocol):
    """Yanıtın gittiği yer (JavaScript tarafı)"""

    def head(self, id: int, status: int, headers: str) -> None: ...
    def chunk(self, id: int, data: bytes) -> None: ...
    def end(self, id: int) -> None: ...
    def text(self, id: int, text: str) -> None: ...
    def closed(self, id: int, code: int) -> None: ...


class Host:
    def __init__(self, app: ASGIApp, out: Out, origin: str = "https://igdir.invalid") -> None:
        self.app, self.out = app, out
        self.origin = origin
        self.cookie = ""
        self._open: dict[int, asyncio.Queue[Message]] = {}
        self._tasks: set[asyncio.Task[None]] = set()

    def scope(self, kind: str, url: str, headers: list[tuple[str, str]]) -> Scope:
        u, at = urlsplit(url), urlsplit(self.origin)
        own = [("host", at.netloc), ("origin", self.origin)] + ([("cookie", f"{COOKIE}={self.cookie}")] if self.cookie else [])
        return {
            "type": kind, "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1", "scheme": at.scheme if kind == "http" else "wss", "path": unquote(u.path), "raw_path": u.path.encode(),
            "query_string": u.query.encode(), "root_path": "", "headers": [(k.lower().encode(), v.encode("latin-1", "replace")) for k, v in [*own, *headers]],
            "client": (DEVICE, 0), "server": (at.hostname or "", 443), "state": {},
        }  # fmt: skip

    def _start(self, id: int, work: Any) -> None:
        task = asyncio.ensure_future(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # ---------------------------------------------------------------- istek

    def request(self, id: int, method: str, url: str, headers: str, body: Any) -> None:
        """headers: JSON, [ad, değer] çiftleri. body: JavaScript bayt dizisi ya da None"""
        body = body.to_bytes() if hasattr(body, "to_bytes") else body
        inbox: asyncio.Queue[Message] = asyncio.Queue()
        inbox.put_nowait({"type": "http.request", "body": body or b"", "more_body": False})
        self._open[id] = inbox
        pairs = [tuple(h) for h in json.loads(headers)]
        if body is not None:
            pairs.append(("content-length", str(len(body))))
        self._start(id, self._answer(id, self.scope("http", url, pairs) | {"method": method}, inbox))

    async def _answer(self, id: int, scope: Scope, inbox: asyncio.Queue[Message]) -> None:
        begun = False

        async def send(m: Message) -> None:
            nonlocal begun
            if m["type"] == "http.response.start":
                begun = True
                rows = [(k.decode("latin-1").lower(), v.decode("latin-1")) for k, v in m.get("headers", [])]
                self._cookies([v for k, v in rows if k == "set-cookie"])
                self.out.head(id, m["status"], json.dumps([r for r in rows if r[0] not in DROP]))
            elif m.get("body"):
                self.out.chunk(id, bytes(m["body"]))

        try:
            await self.app(scope, inbox.get, send)
        except Exception:
            log.exception("%s %s", scope["method"], scope["path"])
            if not begun:
                self.out.head(id, 500, '[["content-type", "application/json"]]')
                self.out.chunk(id, json.dumps({"detail": {"code": "crash", "message": "Beklenmeyen bir hata oluştu."}}, ensure_ascii=False).encode())
        finally:
            self._open.pop(id, None)
            self.out.end(id)

    def _cookies(self, rows: list[str]) -> None:
        for row in rows:
            for name, m in SimpleCookie(row).items():
                if name == COOKIE:
                    self.cookie = "" if m["max-age"] == "0" else m.value

    def abort(self, id: int) -> None:
        """Sayfa yanıtı beklemekten vazgeçti ya da soketi kapattı."""
        if inbox := self._open.get(id):
            inbox.put_nowait({"type": "http.disconnect"} if id >= 0 else {"type": "websocket.disconnect", "code": 1001})

    # ---------------------------------------------------------------- telemetri soketi (kimliği eksidir)

    def connect(self, id: int, url: str) -> None:
        inbox: asyncio.Queue[Message] = asyncio.Queue()
        inbox.put_nowait({"type": "websocket.connect"})
        self._open[id] = inbox
        self._start(id, self._talk(id, self.scope("websocket", url, []) | {"subprotocols": []}, inbox))

    def write(self, id: int, text: str) -> None:
        if inbox := self._open.get(id):
            inbox.put_nowait({"type": "websocket.receive", "text": text})

    async def _talk(self, id: int, scope: Scope, inbox: asyncio.Queue[Message]) -> None:
        code = 1006

        async def send(m: Message) -> None:
            nonlocal code
            if m["type"] == "websocket.accept":
                self.out.head(id, 101, "[]")
            elif m["type"] == "websocket.send":
                self.out.text(id, m["text"])
            elif m["type"] == "websocket.close":
                code = m.get("code", 1000)

        try:
            await self.app(scope, inbox.get, send)
        except Exception:
            log.exception("%s", scope["path"])
        finally:
            self._open.pop(id, None)
            self.out.closed(id, code)
