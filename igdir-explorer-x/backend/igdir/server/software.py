"""Yazılım Merkezi'nin işleri: modül denemeleri, taslak denemeleri ve betikler. Hepsi ayrı süreçte çalışır."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import signal
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, AsyncIterator, Coroutine, Iterable

from ..core.spec import DATA_DIR
from ..docs.blocks import code
from ..software.checks import CHECKS
from .config import PROJECT_ROOT, Settings
from .db import Database

BACKEND = PROJECT_ROOT / "backend"
#: Taslağın yazılabildiği yerler ve dosya türleri
EDITABLE = ("backend/igdir/", "backend/tests/", "ros2_ws/src/")
SUFFIXES = {".py", ".yaml", ".xml", ".json"}
MAX_SCRIPTS = 2
#: Betiğin gerçek zamana bağlı çalışırken alabileceği en uzun süre (s)
MAX_WALL = 1800.0
Event = dict[str, Any]


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    return json.loads((DATA_DIR / "software.json").read_text("utf-8"))


def modules() -> dict[str, dict[str, Any]]:
    return {m["id"]: m for m in catalog()["modules"]}


def sources() -> set[str]:
    """Ekranda açılabilen dosyalar: yalnız modüllerin listelediği yollar."""
    return {f["path"] for m in catalog()["modules"] for f in m["files"]}


def editable(path: str) -> bool:
    return path in sources() and path.startswith(EDITABLE) and Path(path).suffix in SUFFIXES


def clean_env(home: str) -> dict[str, str]:
    """Çalıştırılan sürece verilen ortam. Parola ve ayarlar geçirilmez."""
    keep = {k: v for k in ("PATH", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "LD_LIBRARY_PATH") if (v := os.environ.get(k))}
    return keep | {"HOME": home, "USERPROFILE": home, "TMPDIR": home, "TEMP": home, "TMP": home, "LANG": "C.UTF-8", "OMP_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}


def overlay(target: Path, drafts: dict[str, str]) -> None:
    """Projenin denemelerin okuduğu bölümünü kopyalar, taslakları kopyanın üstüne yazar. Asıl dosyalar değişmez."""
    skip = shutil.ignore_patterns("__pycache__", ".pio", "build")
    for folder in ("backend/igdir", "backend/tests", "ros2_ws/src", "scripts", "ml", "firmware"):
        if (PROJECT_ROOT / folder).is_dir():
            shutil.copytree(PROJECT_ROOT / folder, target / folder, symlinks=True, ignore=skip)
    shutil.copy2(BACKEND / "pyproject.toml", target / "backend")
    for path, text in drafts.items():
        (target / path).write_text(text, "utf-8", newline="\n")


class SoftwareLab:
    def __init__(self, settings: Settings, db: Database) -> None:
        self.settings, self.db = settings, db
        self.queue: list[str] = []
        self.running: dict[str, Any] | None = None
        self._turn = asyncio.Lock()  # denemeler ölçüm yapar, iki tanesi aynı anda çalışırsa süreler bozulur
        self._worker: asyncio.Task[None] | None = None
        self._current: asyncio.subprocess.Process | None = None
        self._live: set[asyncio.subprocess.Process] = set()
        self._reapers: set[asyncio.Task[None]] = set()
        self._cleaners: set[asyncio.Task[None]] = set()
        self.scripts = 0  # o anda çalışan betik sayısı
        self._stale: tuple[float, dict[str, bool]] = (0.0, {})

    # ------------------------------------------------------------------ süreç

    async def _open(self, args: list[str], cwd: str, home: str, piped: bool) -> asyncio.subprocess.Process:
        return await asyncio.create_subprocess_exec(
            sys.executable, *args, cwd=cwd, env=clean_env(home), limit=32 * 1024**2, start_new_session=True,
            stdin=asyncio.subprocess.PIPE if piped else asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )

    async def _lines(self, args: list[str], cwd: str, home: str, wall: float, stdin: bytes | None = None, check: bool = False) -> AsyncIterator[Event]:
        """Süreci çalıştırır, yazdığı JSON satırlarını verir. Okuyan vazgeçerse ya da süre dolarsa süreç durdurulur."""
        proc = await self._open(args, cwd, home, stdin is not None)
        self._live.add(proc)
        if check:
            self._current = proc
        said = asyncio.create_task(_tail(proc.stderr))
        end = time.monotonic() + wall
        ended = False
        try:
            if stdin is not None:
                proc.stdin.write(stdin)  # type: ignore[union-attr]
                proc.stdin.close()  # type: ignore[union-attr]
            while True:
                try:
                    line = await asyncio.wait_for(proc.stdout.readline(), max(0.01, end - time.monotonic()))  # type: ignore[union-attr]
                except asyncio.TimeoutError:
                    yield {"t": "error", "at": None, "line": None, "kind": "", "text": f"{wall:.0f} saniyelik süre doldu, çalışma durduruldu."}
                    return
                if not line:
                    break
                event = json.loads(line)
                ended = ended or event["t"] in ("end", "result")
                yield event
            code_ = await proc.wait()
            if not ended:
                text = (await said).strip()
                why = "Süreç durduruldu." if code_ < 0 else f"Süreç {code_} koduyla kapandı."
                yield {"t": "error", "at": None, "line": None, "kind": "", "text": why, "detail": text[-3000:]}
        finally:
            # İptal sırasında beklenemez: durdurma hemen, temizlik ayrı görevde yapılır
            self._kill(proc)
            if self._current is proc:
                self._current = None
            _keep(self._reapers, self._reap(proc, said))

    def _kill(self, proc: asyncio.subprocess.Process) -> None:
        try:
            if hasattr(os, "killpg"):
                os.killpg(proc.pid, signal.SIGKILL)
            elif proc.returncode is None:
                proc.kill()
        except (ProcessLookupError, PermissionError):
            pass

    async def _reap(self, proc: asyncio.subprocess.Process, said: asyncio.Task[str]) -> None:
        await proc.wait()
        said.cancel()
        self._live.discard(proc)

    def _drop(self, folder: str) -> None:
        """Geçici klasörü, içindeki süreçler kapandıktan sonra siler."""
        async def work() -> None:
            await asyncio.gather(*self._reapers, return_exceptions=True)
            await asyncio.to_thread(shutil.rmtree, folder, True)

        _keep(self._cleaners, work())

    # ------------------------------------------------------------------ modül denemeleri

    def enqueue(self, ids: Iterable[str]) -> None:
        """Kuyruğa ekler. Süren ya da sırada olan modül ikinci kez eklenmez."""
        now = self.running["module"] if self.running and not self.running["draft"] else None
        self.queue += [m for m in CHECKS if m in set(ids) and m not in self.queue and m != now]
        if self.queue and (self._worker is None or self._worker.done()):
            self._worker = asyncio.create_task(self._work())

    def cancel(self) -> None:
        """Kuyruğu boşaltır, süren denemeyi durdurur. Önceki sonuç yerinde kalır."""
        self.queue.clear()
        if self.running and not self.running["draft"]:
            self.running["stopped"] = True
            if self._current:
                self._kill(self._current)

    async def _work(self) -> None:
        while self.queue:
            async with self._turn:
                if not self.queue:
                    return
                module = self.queue.pop(0)
                self.running = {"module": module, "draft": False, "step": "Başlatılıyor", "since": time.time(), "stopped": False}
                try:
                    await self._run(module)
                finally:
                    self.running = None

    async def _run(self, module: str) -> None:
        home, result, trouble = tempfile.mkdtemp(prefix="igdir-"), None, None
        try:
            async for e in self._lines(["-m", "igdir.software.run", module, "--json"], str(BACKEND), home, self._limit(module), check=True):
                if e["t"] == "step" and self.running:
                    self.running["step"] = e["text"]
                elif e["t"] == "result":
                    result = e["result"]
                elif e["t"] == "error":
                    trouble = e
        except Exception as e:  # noqa: BLE001 - kuyruk bir modül yüzünden durmasın
            trouble = {"text": f"{type(e).__name__}: {e}"}
        finally:
            self._drop(home)
        if self.running and self.running["stopped"]:
            return
        result = result or broken(trouble or {"text": "Sonuç gelmedi."})
        self.db.run(
            "INSERT INTO module_tests (module_id, ts, ok, result) VALUES (?, ?, ?, ?) ON CONFLICT (module_id) DO UPDATE SET ts = excluded.ts, ok = excluded.ok, result = excluded.result",
            (module, time.time(), int(result["ok"]), json.dumps(result, ensure_ascii=False)),
        )
        self._stale = (0.0, {})

    @staticmethod
    def _limit(module: str) -> float:
        return 60 + 8 * modules()[module]["test"]["seconds"]

    async def draft(self, module: str, files: dict[str, str]) -> AsyncIterator[Event]:
        """Değiştirilmiş dosyalarla deneme. Projenin geçici kopyasında çalışır, sonucu saklanmaz."""
        if self._turn.locked():
            yield {"t": "step", "text": "Önceki denemenin bitmesi bekleniyor"}
        folder = tempfile.mkdtemp(prefix="igdir-taslak-")
        try:
            async with self._turn:
                self.running = {"module": module, "draft": True, "step": "", "since": time.time(), "stopped": False}
                try:
                    yield {"t": "step", "text": "Proje geçici klasöre kopyalanıyor"}
                    cwd = await self._copy(folder, files)
                    async for e in self._lines(["-m", "igdir.software.run", module, "--json", "--taslak"], cwd, folder, self._limit(module)):
                        if e["t"] == "error":
                            yield {"t": "result", "module": module, "result": broken(e)}
                        else:
                            yield e
                finally:
                    self.running = None
        finally:
            self._drop(folder)

    async def _copy(self, folder: str, files: dict[str, str]) -> str:
        """Taslakların deneneceği proje kopyası. Dönen: çalışma klasörü"""
        root = Path(folder).resolve() / "proje"
        await asyncio.to_thread(overlay, root, files)
        return str(root / "backend")

    # ------------------------------------------------------------------ betikler

    async def script(self, text: str, world: dict[str, Any], pace: float) -> AsyncIterator[Event]:
        """Betiği kısıtlı süreçte çalıştırır. Okuyan bağlantıyı kapatınca betik de durur."""
        self.scripts += 1
        folder = tempfile.mkdtemp(prefix="igdir-betik-")
        compute = self.settings.code_runner_timeout_s
        job = json.dumps({"code": text, "world": world, "pace": pace, "compute_s": compute}).encode()
        try:
            async for e in self._lines(["-I", str(BACKEND / "igdir" / "software" / "sandbox.py")], folder, folder, MAX_WALL if pace else compute * 3 + 15, job):
                yield e
        finally:
            self.scripts -= 1
            self._drop(folder)

    # ------------------------------------------------------------------ durum

    def state(self) -> dict[str, Any]:
        rows = {r["module_id"]: r for r in self.db.all("SELECT module_id, ts, ok, result FROM module_tests")}
        stale = self._outdated(rows)
        results = {}
        for id, r in rows.items():
            d = json.loads(r["result"])
            results[id] = {"ts": r["ts"], "ok": bool(r["ok"]), "summary": d["summary"], "passed": d["passed"], "total": d["total"], "took_s": d["took_s"], "stale": stale.get(id, False)}
        now = self.running
        return {
            "running": now and {"module": now["module"], "draft": now["draft"], "step": now["step"], "elapsed": round(time.time() - now["since"], 1)},
            "queue": list(self.queue), "results": results,
        }

    def result(self, module: str) -> dict[str, Any] | None:
        r = self.db.one("SELECT ts, result FROM module_tests WHERE module_id = ?", (module,))
        return r and json.loads(r["result"]) | {"ts": r["ts"], "stale": self._outdated({module: r}).get(module, False)}

    def _outdated(self, rows: dict[str, dict[str, Any]]) -> dict[str, bool]:
        """Denemenin okuduğu bir dosya sonradan değiştiyse sonuç eskidir."""
        at, known = self._stale
        if time.monotonic() - at > 5 or not known.keys() >= rows.keys():
            seen: dict[str, float] = {}

            def changed(path: str) -> float:
                if path not in seen:
                    try:
                        seen[path] = (PROJECT_ROOT / path).stat().st_mtime
                    except OSError:
                        seen[path] = float("inf")
                return seen[path]

            known = known | {id: any(changed(p) > r["ts"] for p in json.loads(r["result"]).get("used", [])) for id, r in rows.items()}
            self._stale = (time.monotonic(), known)
        return known

    async def close(self) -> None:
        self.queue.clear()
        if self._worker:
            self._worker.cancel()
        for proc in list(self._live):
            self._kill(proc)
        await asyncio.gather(*([self._worker] if self._worker else []), *self._reapers, *self._cleaners, return_exceptions=True)


def _keep(tasks: set[asyncio.Task[None]], work: Coroutine[Any, Any, None]) -> None:
    """Arka plan görevi başlatır ve bitene kadar saklar."""
    task = asyncio.create_task(work)
    tasks.add(task)
    task.add_done_callback(tasks.discard)


async def _tail(stream: asyncio.StreamReader | None, keep: int = 16_000) -> str:
    """Hata çıktısının sonu. Boru dolup süreç beklemesin diye hepsi okunur."""
    data = b""
    while stream and (chunk := await stream.read(4096)):
        data = (data + chunk)[-keep:]
    return data.decode("utf-8", "replace")


def broken(trouble: Event) -> dict[str, Any]:
    """Sonuç üretemeden kapanan denemenin kaydı."""
    row = {"name": "Deneme sonuna kadar çalıştı", "value": "hayır", "unit": "", "limit": "", "state": "fail", "note": trouble["text"]}
    blocks = [code(trouble["detail"], "text")] if trouble.get("detail") else []
    return {"ok": False, "summary": f"Deneme yarıda kaldı: {trouble['text']}", "passed": 0, "total": 1, "checks": [row], "blocks": blocks, "took_s": 0.0, "used": []}
