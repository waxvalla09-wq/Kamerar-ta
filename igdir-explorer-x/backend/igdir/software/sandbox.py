"""Betiği ayrı süreçte, kısıtlı izinlerle çalıştırır. Olayları satır satır JSON olarak yazar.

Sunucu bu dosyayı `python -I` ile açar ve işi standart girdiden verir. Ağ, başka program çalıştırma ve proje dosyalarına
yazma kapalıdır. Bu, kazayla verilecek zarara karşı bir önlemdir: kötü niyetli koda karşı tam bir duvar değildir.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve()
FILE = "betik.py"
MEMORY = 3 * 1024**3
#: Kapalı işlemler: denetim olayı -> ileti
CLOSED = {
    "subprocess.Popen": "Betik başka program çalıştıramaz.", "os.system": "Betik başka program çalıştıramaz.", "os.exec": "Betik başka program çalıştıramaz.",
    "os.posix_spawn": "Betik başka program çalıştıramaz.", "os.spawn": "Betik başka program çalıştıramaz.", "os.fork": "Betik yeni süreç açamaz.", "os.forkpty": "Betik yeni süreç açamaz.",
    "pty.spawn": "Betik başka program çalıştıramaz.", "os.kill": "Betik başka süreçleri durduramaz.", "ctypes.dlopen": "Betik sistem kütüphanesi yükleyemez.", "ctypes.dlsym": "Betik sistem kütüphanesi yükleyemez.",
}
#: Dosya değiştiren işlemler ve yol bağımsız değişkenlerinin sayısı
CHANGES = {"os.remove": 1, "os.rename": 2, "os.rmdir": 1, "os.mkdir": 1, "os.link": 2, "os.symlink": 2, "os.truncate": 1, "os.chmod": 1, "os.chown": 1, "os.utime": 1, "shutil.rmtree": 1, "shutil.move": 2}
LOOPBACK = ("127.0.0.1", "::1", "localhost")


def guard(writable: list[str], readable: list[str] | None = None, loopback: bool = False, programs: tuple[str, ...] = ()) -> None:
    """Süreç bitene kadar geçerli kısıtlar. `readable` verilmezse okuma serbesttir, `programs` çalıştırılabilen dosyalardır."""
    real, inside = os.path.realpath, lambda path, roots: any(path == r or path.startswith(r + os.sep) for r in roots)
    write, read = [real(p) for p in writable], None if readable is None else [real(p) for p in readable]
    changing = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

    def check(path: Any, roots: list[str], text: str) -> None:
        if isinstance(path, (str, bytes)) and not inside(real(os.fsdecode(path)), roots):
            raise PermissionError(f"{text}: {os.fsdecode(path)}")

    def hook(event: str, args: tuple[Any, ...]) -> None:
        if event == "open":
            path, _, flags = args
            if isinstance(path, int) or path in ("/dev/null", "nul"):
                return
            if isinstance(flags, int) and flags & changing:
                check(path, write, "Betik yalnız geçici klasöre yazabilir")
            elif read is not None:
                check(path, read, "Betik bu dosyayı okuyamaz")
        elif event in CLOSED:
            if event == "subprocess.Popen" and str(args[0]) in programs or event == "ctypes.dlopen" and args[0] is None:
                return
            if event == "os.posix_spawn" and programs:
                return
            raise PermissionError(CLOSED[event])
        elif event in CHANGES:
            for path in args[: CHANGES[event]]:
                check(path, write, "Betik yalnız geçici klasöre yazabilir")
        elif event in ("socket.connect", "socket.bind", "socket.sendto"):
            if not (loopback and isinstance(args[1], tuple) and args[1][0] in LOOPBACK):
                raise PermissionError("Betik ağa bağlanamaz.")
        elif event in ("socket.getaddrinfo", "socket.gethostbyname") and not (loopback and args[0] in (*LOOPBACK, None)):
            raise PermissionError("Betik ağa bağlanamaz.")
        elif event == "sqlite3.connect" and args[0] != ":memory:":
            check(args[0], write, "Betik bu veritabanını açamaz")

    sys.addaudithook(hook)


def python_folders() -> list[str]:
    """Python'un kendi dosyaları ve kurulu paketler. Projenin klasörü ve içindeki veritabanı bunlara girmez."""
    found = {p for p in (sys.prefix, sys.base_prefix, os.path.dirname(os.__file__), *sys.path) if p and os.path.exists(p)}  # kitaplık tek zip dosyası da olabilir
    return [*(found - {str(HERE.parents[2])}), "/usr/share/zoneinfo", "/etc/localtime"]


def limits(compute_s: float) -> None:
    """İşlemci süresi, bellek ve dosya boyu sınırları. Windows'ta yoktur, orada sunucu süreyi denetler."""
    try:
        import resource
    except ImportError:
        return
    for what, soft in ((resource.RLIMIT_CPU, int(compute_s) + 2), (resource.RLIMIT_AS, MEMORY), (resource.RLIMIT_FSIZE, 20 * 1024**2), (resource.RLIMIT_CORE, 0)):
        hard = resource.getrlimit(what)[1]
        cap = soft + (10 if what == resource.RLIMIT_CPU else 0)
        top = cap if hard == resource.RLIM_INFINITY else min(cap, hard)
        resource.setrlimit(what, (min(soft, top), top))
    if hasattr(__import__("signal"), "SIGXCPU"):
        import signal

        def over(*_: Any) -> None:
            raise TimeoutError("Hesaplama süresi doldu. Betikte bitmeyen bir döngü olabilir.")

        signal.signal(signal.SIGXCPU, over)


def _where(error: BaseException) -> int | None:
    """Hatanın betikteki satırı."""
    if isinstance(error, SyntaxError) and error.filename == FILE:
        return error.lineno
    rows = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == FILE]
    return rows[-1] if rows else None


class _Console:
    """`print` çıktısını olaya çevirir."""

    encoding, errors = "utf-8", "replace"

    def __init__(self, write: Callable[[str, str], None]) -> None:
        self._write, self._rest = write, ""

    def write(self, text: str) -> int:
        *lines, self._rest = (self._rest + text).split("\n")
        for line in lines:
            self._write("print", line)
        if len(self._rest) > 4000:
            self.close()
        return len(text)

    def close(self) -> None:
        if self._rest:
            self._write("print", self._rest)
            self._rest = ""

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False


def main() -> None:
    job = json.loads(sys.stdin.buffer.read())
    out = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)  # kütüphanelerin yazdığı yazı olaylara karışmasın

    def emit(event: dict[str, Any]) -> None:
        out.write(json.dumps(event, ensure_ascii=False) + "\n")
        if event["t"] != "pose" or job.get("pace"):
            out.flush()

    sys.path.insert(0, str(HERE.parents[2]))
    execute(job, emit, os.getcwd())
    out.flush()


def execute(job: dict[str, Any], emit: Callable[[dict[str, Any]], None], folder: str) -> None:
    """Betiği bu süreçte çalıştırır. Kısıtlar süreç kapanana kadar kalkmaz. `folder`: yazabildiği klasör"""
    from igdir.core.world import WorldParams
    from igdir.software.sdk import Rover, RoverError

    rover = Rover(WorldParams(**job["world"]), emit, float(job.get("pace", 0)), float(job.get("compute_s", 60)))
    rover.RoverError = RoverError  # type: ignore[attr-defined]
    sys.modules["rover"] = rover  # type: ignore[assignment]
    limits(float(job.get("compute_s", 60)))
    guard([folder, tempfile.gettempdir()], [str(HERE.parents[1]), folder, *python_folders()])
    console = _Console(rover._write)
    sys.stdout = sys.stderr = console  # type: ignore[assignment]
    error: BaseException | None = None
    try:
        code = compile(job["code"], FILE, "exec")
        exec(code, {"__name__": "__main__", "__file__": FILE})
    except SystemExit:
        pass
    except BaseException as e:  # noqa: BLE001 - her hata kullanıcıya gösterilir
        error = e
    console.close()
    if error is not None:
        text = error.msg if isinstance(error, SyntaxError) else str(error)
        if isinstance(error, MemoryError):
            text = f"Betik {MEMORY // 1024**3} GB bellek sınırını aştı."
        own = isinstance(error, (RoverError, PermissionError, TimeoutError, MemoryError))
        emit({"t": "error", "at": rover.time(), "line": _where(error), "kind": "" if own else type(error).__name__, "text": text or type(error).__name__})
    rover._show()
    emit({"t": "end", "ok": error is None, "stats": rover._stats()})


if __name__ == "__main__":
    main()
