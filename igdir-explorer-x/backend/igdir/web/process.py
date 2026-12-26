"""Alt süreçlerin yerine geçen işçi: betikler, modül denemeleri ve taslaklar kendi Python'unda çalışır.

Üst taraf (`WebLab`, `Process`) sunucunun işçisinde, alt taraf (`run`) yeni açılan işçide çalışır. İşçi iş bitince kapatılır.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import sys
import time
from pathlib import Path
from typing import Any, Callable, Protocol

from ..server.config import PROJECT_ROOT, Settings
from ..server.db import Database
from ..server.software import SoftwareLab
from .shims import LATER


class Child(Protocol):
    def kill(self) -> None: ...


#: İş tanımı, gelen satır ve çıkış kodu -> çalışan işçi
Spawn = Callable[[str, Callable[[str], None], Callable[[int, str], None]], Child]


class _Input:
    """Standart girdi: kapanınca iş başlar."""

    def __init__(self, begin: Callable[[bytes], None]) -> None:
        self._data, self._begin = b"", begin

    def write(self, data: bytes) -> None:
        self._data += data

    def close(self) -> None:
        self._begin(self._data)


class Process:
    """asyncio'nun süreç nesnesinin `SoftwareLab` tarafından kullanılan bölümü."""

    def __init__(self, spawn: Spawn, args: list[str], files: dict[str, str], piped: bool) -> None:
        self.stdout, self.stderr = asyncio.StreamReader(limit=32 * 1024**2), asyncio.StreamReader()
        self.returncode: int | None = None
        self._spawn, self._job = spawn, {"args": args, "files": files}
        self._ended = asyncio.Event()
        self._child: Child | None = None
        self.stdin = _Input(self._begin) if piped else None
        if not piped:
            self._begin(b"")

    def _begin(self, data: bytes) -> None:
        if self.returncode is None:
            self._child = self._spawn(json.dumps(self._job | {"stdin": data.decode()}, ensure_ascii=False), self._line, self._exit)

    def _line(self, text: str) -> None:
        if self.returncode is None:
            self.stdout.feed_data(text.encode())

    def _exit(self, code: int, trouble: str = "") -> None:
        if self.returncode is None:
            self.returncode = code
            if trouble:
                self.stderr.feed_data(trouble.encode())
            self.stdout.feed_eof()
            self.stderr.feed_eof()
            self._ended.set()

    async def wait(self) -> int:
        await self._ended.wait()
        return self.returncode or 0

    def kill(self) -> None:
        if self._child:
            self._child.kill()
        self._exit(-9)


class WebLab(SoftwareLab):
    def __init__(self, settings: Settings, db: Database, spawn: Spawn) -> None:
        super().__init__(settings, db)
        self._spawn = spawn
        self._files: dict[str, str] = {}

    async def _open(self, args: list[str], cwd: str, home: str, piped: bool) -> Any:
        files, self._files = self._files, {}
        return Process(self._spawn, args, files, piped)

    def _kill(self, proc: Any) -> None:
        proc.kill()

    async def _copy(self, folder: str, files: dict[str, str]) -> str:
        """Yeni işçinin dosyaları zaten kendisine aittir. Taslaklar orada asıllarının üstüne yazılır."""
        self._files = files
        return folder


# ---------------------------------------------------------------- yeni işçide


class _Clock:
    """Olay döngüsünün beklediği yer. İşçide başka iş yoktur, bu yüzden beklerken durmasında sakınca yoktur."""

    def select(self, timeout: float | None) -> list[Any]:
        if timeout:
            time.sleep(timeout)
        return []

    def close(self) -> None:
        pass


class _Loop(asyncio.BaseEventLoop):
    """Ağ beklemeyen olay döngüsü. Tarayıcının döngüsü eşzamanlı koddan yürütülemez, denemeler ise `asyncio.run` kullanır."""

    def __init__(self) -> None:
        super().__init__()
        self._selector = _Clock()

    def _process_events(self, events: list[Any]) -> None:
        pass

    def _write_to_self(self) -> None:
        pass


def _run_loop(main: Any, *, debug: bool | None = None, loop_factory: Any = None) -> Any:
    outer = asyncio._get_running_loop()
    asyncio._set_running_loop(None)
    try:
        with asyncio.Runner(debug=debug, loop_factory=_Loop) as runner:
            return runner.run(main)
    finally:
        asyncio._set_running_loop(outer)


def _place(files: dict[str, str]) -> None:
    """Taslakları yazar. Asıl kodun derlenmiş ve önceden yüklenmiş hâlleri bırakılır, yoksa deneme onunla yapılır."""
    for path, text in files.items():
        file = PROJECT_ROOT / path
        file.write_text(text, "utf-8", newline="\n")
        for old in (file.parent / "__pycache__").glob(f"{file.stem}.*.pyc"):
            old.unlink()
    if files:
        for name in [n for n in sys.modules if n.startswith("igdir.") and not n.startswith("igdir.web") and n not in LATER]:
            del sys.modules[name]
        importlib.invalidate_caches()


def run(job: str, write: Callable[[str], None]) -> int:
    """`python -m igdir.software.run …` ve `python -I …/sandbox.py` komutlarının karşılığı. Dönen: çıkış kodu"""
    spec = json.loads(job)
    _place(spec["files"])
    asyncio.run = _run_loop  # type: ignore[assignment]

    def emit(event: dict[str, Any]) -> None:
        write(json.dumps(event, ensure_ascii=False) + "\n")

    args = spec["args"]
    if args[0] == "-m":
        from ..software.run import serve

        serve([a for a in args[2:] if not a.startswith("--")], emit, draft="--taslak" in args)
        return 0
    from ..software.sandbox import execute

    execute(json.loads(spec["stdin"]), emit, str(Path("/tmp")))
    return 0


def _rest() -> None:
    """`time.sleep` işçiyi boşa döndürmesin, hesap bütçesine de sayılmasın.

    Tarayıcıda işlemci süresi ölçülemez: `process_time` geçen süreyi verir. Beklenen süre ondan düşülür.
    """
    import js  # type: ignore[import-not-found]
    from pyodide.ffi import can_run_sync, run_sync  # type: ignore[import-not-found]

    spin, clock, pause = time.sleep, time.perf_counter, js.igdirPause
    began, slept = clock(), 0.0

    def sleep(seconds: float) -> None:
        nonlocal slept
        t = clock()
        if seconds > 0.002 and can_run_sync():
            run_sync(pause(seconds * 1000))
        else:
            spin(max(seconds, 0))
        slept += clock() - t

    time.sleep = sleep
    time.process_time = lambda: clock() - began - slept


def ready() -> None:
    """Betiğin ilk çalıştırmada beklemeyeceği paketleri önceden yükler."""
    from ..software import sdk  # noqa: F401

    _rest()


assert sys.platform == "emscripten" or "pytest" in sys.modules, "Yalnız web sürümünde kullanılır."
