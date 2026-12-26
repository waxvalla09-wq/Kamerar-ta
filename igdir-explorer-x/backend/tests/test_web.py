"""Web sürümünün Python tarafı. Tarayıcı olmadan, sayfanın yerine geçen nesnelerle denenir.

`app.prepare()` standart kitaplığın havuzlarını değiştirir. Onu çağıran denemeler bu yüzden ayrı süreçte çalışır (`away`).
Tarayıcının kendisiyle yapılan testler: `frontend/e2e`, `playwright.web.config.ts`.
"""

from __future__ import annotations

import asyncio
import json
import multiprocessing
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import pytest

from igdir.core.benchmark import run_one
from igdir.core.merak5 import Merak5
from igdir.web import jobs, process, shims, sockets
from igdir.web.host import Host
from igdir.web.store import COMPACT_AFTER, Replica, WebDatabase

ROOT = Path(__file__).resolve().parents[2]
SESSION = {"agent": "Deneme/1.0", "initial": True, "origin": "https://igdir.invalid", "failures": []}


def away(scenario: Callable[..., Any], *args: Any) -> Any:
    """Denemeyi temiz bir Python sürecinde çalıştırır."""
    with multiprocessing.get_context("spawn").Pool(1) as pool:
        return pool.apply(_run, (scenario.__name__, args))


def _run(name: str, args: tuple[Any, ...]) -> Any:
    from igdir.web import app

    _browser(sys.modules)
    app.prepare()
    return asyncio.run(globals()[name](*args))


def _browser(modules: Any, page: str = "https:", socket: Any = None) -> None:
    """Pyodide'nin verdiği modüllerin adları"""
    modules["js"] = SimpleNamespace(location=SimpleNamespace(protocol=page), WebSocket=socket)
    modules["pyodide"] = SimpleNamespace()
    modules["pyodide.ffi"] = SimpleNamespace(create_proxy=lambda f: f, create_once_callable=lambda f: f, to_js=lambda v: v)


# ---------------------------------------------------------------- sayfanın yerine geçen


class Page:
    """Sunucunun yanıtlarını, telemetrisini ve depoya yazdıklarını toplar."""

    def __init__(self) -> None:
        self.heads: dict[int, tuple[int, dict[str, str]]] = {}
        self.bodies: dict[int, bytes] = {}
        self.ends: dict[int, asyncio.Event] = {}
        self.said: list[dict[str, Any]] = []
        self.shut: list[int] = []
        self.copy: bytes | None = None
        self.rows: list[Any] = []

    def head(self, id: int, status: int, headers: str) -> None:
        self.heads[id] = status, dict(json.loads(headers))

    def chunk(self, id: int, data: bytes) -> None:
        self.bodies[id] = self.bodies.get(id, b"") + data

    def end(self, id: int) -> None:
        self.ends.setdefault(id, asyncio.Event()).set()

    def text(self, id: int, text: str) -> None:
        self.said.append(json.loads(text))

    def closed(self, id: int, code: int) -> None:
        self.shut.append(code)

    def keep(self, row: str) -> None:
        self.rows.append(json.loads(row))

    def store(self, data: bytes) -> None:
        self.copy, self.rows = bytes(data), []

    async def flush(self) -> bool:
        return True

    def free(self, kind: str) -> bool:
        return False

    def spawn(self, job: str, line: Any, end: Any) -> Any:
        raise AssertionError("Bu denemelerde süreç açılmaz")

    async def ask(self, host: Host, method: str, url: str, body: Any = None) -> tuple[int, Any]:
        id = len(self.ends) + 1
        self.ends[id] = asyncio.Event()
        raw = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
        host.request(id, method, url, json.dumps([["x-requested-with", "igdir"], ["content-type", "application/json"]]), raw)
        await asyncio.wait_for(self.ends[id].wait(), 30)
        status, data = self.heads[id][0], self.bodies.get(id, b"")
        return status, json.loads(data) if self.heads[id][1].get("content-type") == "application/json" else data


async def opened(page: Page, copy: bytes | None = None, log: Any = (), **session: Any) -> Any:
    from igdir.web import app

    server = app.Server(page)
    await server.start(copy, json.dumps(list(log)), json.dumps(SESSION | session), json.dumps({"browser": "Deneme 1", "cores": 8, "quota": 10e9, "usage": 1e9}))
    return server


async def until(test: Callable[[], Any], limit: float = 20.0) -> None:
    end = time.monotonic() + limit
    while not test():
        assert time.monotonic() < end, "Beklenen olmadı"
        await asyncio.sleep(0.05)


# ---------------------------------------------------------------- sunucunun tamamı


async def _whole() -> dict[str, Any]:
    page = Page()
    server = await opened(page, failures=[time.time() - 60])
    ask = lambda *a: page.ask(server.host, *a)  # noqa: E731
    out: dict[str, Any] = {"session": await ask("GET", "/api/auth/session"), "system": await ask("GET", "/api/system"), "security": await ask("GET", "/api/system/security")}
    out["login"] = await ask("POST", "/api/auth/login", {"password": "x" * 12})
    server.host.connect(-1, "/ws/telemetry")
    await until(lambda: len([m for m in page.said if m["type"] == "state"]) > 3)
    out["opened"] = page.heads[-1][0]
    await ask("PUT", "/api/system/rover", {"url": "wss://rover.invalid"})
    out["rows"] = [sql for sql, _ in page.rows]
    out["backup"] = (await ask("GET", "/api/system/backup"))[1]
    out["broken"] = await ask("POST", "/api/system/restore", b"bu bir yedek degil")
    await ask("PUT", "/api/system/rover", {"url": ""})
    out["restored"] = await ask("POST", "/api/system/restore", out["backup"])
    out["rover"] = json.loads(server.db.one("SELECT value FROM settings WHERE key = 'rosbridge_url'")["value"])
    out["logout"] = await ask("POST", "/api/auth/logout")
    await until(lambda: page.shut)
    out["after"] = (await ask("GET", "/api/system"))[0], server.allowed(False)
    out["again"] = json.loads(server.admit(json.dumps(SESSION)))
    out["back"] = (await ask("GET", "/api/system"))[0]
    out["missing"] = await ask("GET", "/api/yok")
    out["shut"] = page.shut
    return out


@pytest.fixture(scope="module")
def whole() -> dict[str, Any]:
    return away(_whole)


def test_session_opens_without_a_password_reaching_python(whole):
    status, body = whole["session"]
    assert status == 200 and body["authenticated"] and body["session"]["idle_s" if "idle_s" in body["session"] else "expires_at"]
    assert whole["login"][0] == 409


def test_system_page_hides_what_the_browser_does_not_tell(whole):
    status, s = whole["system"]
    assert status == 200
    assert s["cpu"] is None and s["ram"] is None and s["cpu_count"] == 8
    assert s["python"].endswith("(WebAssembly)") and s["disk_free_gb"] == 9.0


def test_security_page_describes_this_version(whole):
    found = {c["id"]: c for c in whole["security"][1]["checks"]}
    assert found["password"]["level"] == "warning"  # ilk parola hiç değiştirilmedi
    assert found["attempts"]["level"] == "info" and "1 hatalı" in found["attempts"]["title"]
    assert found["data"]["level"] == "warning"  # tarayıcı depoyu kalıcı saymadı
    assert whole["security"][1]["options"] == []


def test_telemetry_flows_and_closes_with_the_session(whole):
    assert whole["opened"] == 101
    assert whole["shut"] and whole["shut"][0] in (1000, 4401, 1008)


def test_sessions_are_not_written_to_the_browser(whole):
    assert whole["rows"] and not [r for r in whole["rows"] if " sessions" in r]


def test_backup_is_restored_and_nonsense_is_refused(whole):
    assert whole["backup"][:15] == b"SQLite format 3"
    assert whole["broken"][0] == 422 and whole["broken"][1]["detail"]["message"]
    assert whole["restored"][0] == 200
    assert whole["rover"] == "wss://rover.invalid:443"


def test_logout_locks_the_server_until_the_next_login(whole):
    assert whole["logout"][0] == 200
    assert whole["after"] == (401, False)
    assert whole["again"] and whole["back"] == 200
    assert whole["missing"][0] == 404


async def _interrupted() -> tuple[bytes | None, list[Any], str]:
    from igdir.web import app

    app.DRAFT_S = 0.3
    page = Page()
    server = await opened(page)
    status, body = await page.ask(server.host, "POST", "/api/missions", {"name": "Yarım kalan", "strategy": "nearest", "energy_budget_wh": 5, "time_limit_s": 600})
    assert status == 200, body
    await until(lambda: any(app.DRAFT in str(r) for r in page.rows) or page.copy and app.DRAFT.encode() in page.copy)
    return page.copy, page.rows, server.app.state.runtime.sim.mission.id


async def _history(copy: bytes | None, rows: list[Any], finished: str = "") -> tuple[list[dict[str, Any]], Any]:
    if finished:
        # Sayfa kapanmadan hemen önce görev bitmiş ve kaydedilmişti
        draft = json.loads(next(args[1] for sql, args in reversed(rows) if args and args[0] == "yarim_gorev"))
        sql, args = draft[0]
        rows = [*rows, [sql, [*args[:4], "completed", *args[5:]]]]
    page = Page()
    server = await opened(page, copy, rows)
    listed = (await page.ask(server.host, "GET", "/api/missions"))[1]
    return listed["missions"] if isinstance(listed, dict) else listed, server.db.get_setting("yarim_gorev")


def test_interrupted_mission_enters_the_history():
    copy, rows, id = away(_interrupted)
    missions, draft = away(_history, copy, rows)
    assert [(m["id"], m["status"]) for m in missions] == [(id, "aborted")]
    assert draft is None
    missions, _ = away(_history, copy, rows, id)
    assert [(m["id"], m["status"]) for m in missions] == [(id, "completed")]


# ---------------------------------------------------------------- olmayan paketler ve havuzlar


async def _shims() -> dict[str, Any]:
    import concurrent.futures as futures

    import httpx
    import serial
    from argon2.exceptions import VerifyMismatchError

    out: dict[str, Any] = {"class": issubclass(VerifyMismatchError, Exception), "timeout": httpx.Timeout is httpx.Timeout}
    try:
        serial.serial_for_url("COM3")
    except RuntimeError as e:
        out["refused"] = str(e)
    order: list[str] = []
    pool = futures.ProcessPoolExecutor(max_workers=4)
    first, second = (shims._run_in_executor(asyncio.get_running_loop(), pool, order.append, t) for t in "ab")
    order.append("önce")
    await asyncio.gather(first, second)
    out["order"] = order
    with futures.ThreadPoolExecutor() as p:
        out["map"] = list(p.map(abs, [-1, -2]))
        out["error"] = type(p.submit(int, "x").exception()).__name__
    out["thread"] = await asyncio.to_thread(int, "7", base=8)
    return out


def test_absent_packages_import_but_refuse_to_work():
    out = away(_shims)
    assert out["class"] and out["timeout"]
    assert out["refused"] == "serial.serial_for_url web sürümünde yok."
    # Havuza verilen iş çağıranı bekletmez, sırası gelince yapılır
    assert out["order"] == ["önce", "a", "b"]
    assert out["map"] == [1, 2] and out["error"] == "ValueError" and out["thread"] == 7


# ---------------------------------------------------------------- hesap işçileri


class Idle:
    """Boş hesap işçileri"""

    def __init__(self, free: bool = True) -> None:
        self.sent: list[tuple[int, str, bytes]] = []
        self._free = free

    def free(self, kind: str) -> bool:
        return self._free

    def send(self, id: int, kind: str, call: bytes) -> None:
        self.sent.append((id, kind, call))


JOB = {"seed": 3, "strategy": "nearest", "energy": 1.0, "time_limit": 60.0, "profile": "dengeli", "horizon": 0.35}


def test_comparison_runs_are_given_to_the_workers():
    workers = Idle()
    j = jobs.Jobs(workers)
    out = j.offload(run_one, (JOB,))
    [(id, kind, call)] = workers.sent
    assert kind == "sira" and out is not None and not out.done()
    j.done(id, jobs.perform(call))
    assert out.result() == run_one(JOB)


def test_only_known_work_leaves_the_server():
    assert jobs.Jobs(Idle()).offload(sorted, ([2, 1],)) is None
    assert jobs.Jobs(Idle(free=False)).offload(run_one, (JOB,)) is None


def test_failed_job_reaches_the_caller():
    workers = Idle()
    j = jobs.Jobs(workers)
    out = j.offload(Merak5(1).evaluate, (None,))
    id, kind, call = workers.sent[0]
    assert kind == "hemen" and out is not None
    j.done(id, jobs.perform(call))
    assert isinstance(out.exception(), AttributeError)


def test_dead_worker_does_not_block_the_server():
    async def scenario() -> None:
        workers = Idle()
        j = jobs.Jobs(workers)
        out = j.offload(run_one, (JOB,))
        assert out is not None
        j.done(workers.sent[0][0], None)
        assert not out.done()  # hesap, çağıran bittikten sonra yapılır
        assert (await asyncio.wrap_future(out))["strategy"] == "nearest"

    asyncio.run(scenario())


# ---------------------------------------------------------------- kayıtlar


def test_changes_are_replayed_after_reopening():
    rows: list[Any] = []
    db = WebDatabase(keep=lambda r: rows.append(json.loads(r)), store=lambda d: None)
    db.set_setting("deneme", {"ad": "İğdır"})
    db.run("DELETE FROM sessions")
    db.audit("login_ok", "", "bu cihaz")
    version = db.version
    assert len(rows) == 2 and version == 2
    copies: list[bytes] = []
    again = WebDatabase(None, rows, None, copies.append)
    assert again.get_setting("deneme") == {"ad": "İğdır"}
    assert len(copies) == 1  # yinelenen değişiklikler tek kopyada birleşir
    assert WebDatabase(copies[0]).get_setting("deneme") == {"ad": "İğdır"}


def test_many_changes_become_one_copy():
    kept, copies = [], []
    db = WebDatabase(keep=kept.append, store=copies.append)
    for i in range(COMPACT_AFTER + 1):
        db.set_setting("sayi", i)
    assert len(kept) == COMPACT_AFTER and len(copies) == 1
    db.retry()  # bir değişiklik yazılamadı
    db.set_setting("sayi", -1)
    assert len(copies) == 2 and WebDatabase(copies[1]).get_setting("sayi") == -1


def test_helper_sends_its_changes_back():
    db, copy = WebDatabase(), Replica()
    db.set_setting("a", 1)
    copy.load(db.image())
    assert copy.get_setting("a") == 1
    copy.set_setting("a", 2)
    for sql, args in copy.take():
        db.run(sql, args)
    assert db.get_setting("a") == 2 and copy.take() == []


# ---------------------------------------------------------------- süreçlerin yerine geçen işçi


def test_draft_replaces_the_preloaded_code(tmp_path):
    """Taslak denemesi, işçi açılırken yüklenmiş asıl kodla değil değiştirilen dosyayla yapılır."""
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    for folder in ("backend/igdir", "ros2_ws/src", "scripts", "firmware"):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=skip)
    shutil.copy2(ROOT / "backend/pyproject.toml", tmp_path / "backend")
    arm = (ROOT / "backend/igdir/core/arm.py").read_text("utf-8")
    script = tmp_path / "dene.py"
    script.write_text("""
import json, sys
import pytest  # process.py yalnız tarayıcıda ve testlerde yüklenir
from igdir.web import app, process
app.prepare()
from igdir.software import sdk  # `process.ready` bunu yükler
import igdir.core.arm
files = json.loads(sys.stdin.read())
process.run(json.dumps({"args": ["-m", "igdir.software.run", "kol", "--json", "--taslak"], "files": files, "stdin": ""}), lambda line: print(line, end=""))
""", "utf-8")
    ok = {}
    for name, text in (("aynı", arm), ("bozuk", arm + "\n\ndef inverse(*a, **k): raise Unreachable('taslak')\n")):
        run = subprocess.run([sys.executable, str(script)], cwd=tmp_path / "backend", env={"PYTHONPATH": str(tmp_path / "backend"), "PATH": ""}, input=json.dumps({"backend/igdir/core/arm.py": text}), capture_output=True, text=True, timeout=120)
        assert run.returncode == 0, run.stderr[-2000:]
        ok[name] = json.loads(run.stdout.splitlines()[-1])["result"]["ok"]
    assert ok == {"aynı": True, "bozuk": False}


def test_process_object_reads_like_a_real_one():
    async def scenario() -> list[Any]:
        killed: list[bool] = []

        def spawn(job: str, line: Callable[[str], None], end: Callable[[int, str], None]) -> Any:
            data = json.loads(json.loads(job)["stdin"])
            line(json.dumps({"t": "end", "code": data["code"]}) + "\n")
            if data["code"] != "sürüyor":
                end(3, "sorun")
            return SimpleNamespace(kill=lambda: killed.append(True))

        done = process.Process(spawn, ["-I", "sandbox.py"], {}, True)
        done.stdin.write(json.dumps({"code": "bitti"}).encode())
        done.stdin.close()
        lines = [json.loads(await done.stdout.readline()), await done.stdout.readline(), await done.wait(), (await done.stderr.read()).decode()]
        busy = process.Process(spawn, ["-I", "sandbox.py"], {}, True)
        busy.stdin.write(json.dumps({"code": "sürüyor"}).encode())
        busy.stdin.close()
        busy.kill()
        return [*lines, await busy.wait(), killed]

    assert asyncio.run(scenario()) == [{"t": "end", "code": "bitti"}, b"", 3, "sorun", -9, [True]]


# ---------------------------------------------------------------- rover'a bağlantı


def test_fake_rover_in_the_same_worker_is_reached():
    async def scenario() -> list[Any]:
        async def echo(ws: Any) -> None:
            async for m in ws:
                await ws.send(m * 2)

        async with sockets.serve(echo, "127.0.0.1", 0) as server:
            url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}"
            async with sockets.connect(url) as ws:
                await ws.send("ab")
                got = [await ws.recv()]
            try:
                await ws.recv()
            except sockets.ConnectionClosed:
                got.append("kapandı")
        return got

    assert asyncio.run(scenario()) == ["abab", "kapandı"]


@pytest.mark.parametrize(("page", "url", "tried"), [
    ("https:", "ws://192.168.1.50:9090", False), ("https:", "wss://rover.invalid", True), ("https:", "ws://127.0.0.1:9090", True), ("http:", "ws://192.168.1.50:9090", True),
])
def test_insecure_address_is_refused_from_a_secure_page(monkeypatch, page, url, tried):
    class Blocked:
        @staticmethod
        def new(url: str) -> Any:
            raise ZeroDivisionError  # buraya gelindiyse adres denenmiştir

    modules: dict[str, Any] = {}
    _browser(modules, page, Blocked)
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)

    async def scenario() -> BaseException:
        try:
            async with sockets.connect(url):
                raise AssertionError
        except sockets.Unreachable as e:
            return e

    e = asyncio.run(scenario())
    assert "yalnız wss://" in str(e) and isinstance(e.__cause__, ZeroDivisionError) is tried
