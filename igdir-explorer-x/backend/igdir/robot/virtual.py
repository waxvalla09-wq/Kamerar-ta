"""Sanal kart: kart yazılımının bilgisayarda çalışan hâli.

ESP32'ye yüklenen C++ kodu olduğu gibi g++ ile derlenir, yalnız donanım katmanı ve rover fiziği taklit edilir.
Portlar gerçek seri port gibi açılır, bu yüzden `bench.py` ve ROS düğümleri değişmeden denenir.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from pathlib import Path


def source() -> Path:
    """Kart yazılımının klasörü. ROS çalışma alanı kurulunca bu dosya kopyalanır, bu yüzden yukarı doğru aranır."""
    for d in Path(__file__).resolve().parents:
        if (d / "firmware" / "igdir_esp32" / "native").is_dir():
            return d / "firmware" / "igdir_esp32"
    raise RuntimeError("Kart yazılımının kaynağı (firmware/igdir_esp32) bulunamadı")


DIR = Path(os.environ.get("IGDIR_SANAL_DIZIN", "/tmp/igdir-sanal"))
PORTS = [str(DIR / "sol"), str(DIR / "sag")]
RADIO = str(DIR / "telsiz")


def build(out: Path | None = None) -> Path:
    """Kaynak değiştiyse derler, programın yolunu döndürür."""
    out = out or Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "igdir" / "sanal_kart"
    src = source()
    core = src / "components" / "igdir_core"
    sources = [src / "native" / "sanal_kart.cpp", *sorted((core / "src").glob("*.cpp"))]
    newest = max(f.stat().st_mtime for f in [*sources, src / "native" / "model.h", *(core / "include" / "igdir").glob("*.h")])
    if out.exists() and out.stat().st_mtime > newest:
        return out
    gxx = shutil.which("g++") or shutil.which("clang++")
    if not gxx:
        raise RuntimeError("Sanal kart için C++ derleyicisi gerekli: sudo apt install g++")
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(f"{out.name}.{os.getpid()}")  # aynı anda derleyen iki süreç birbirini bozmasın
    cmd = [gxx, "-std=c++20", "-O2", f"-I{core / 'include'}", f"-I{src / 'native'}", *map(str, sources), "-o", str(part), "-pthread"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"Sanal kart derlenemedi:\n{r.stderr[-2000:]}")
    os.replace(part, out)
    return out


class Virtual:
    """Çalışan sanal kart süreci. Testler ve ROS başlatma dosyası kullanır."""

    def __init__(self, directory: Path = DIR, program: Path | None = None) -> None:
        self.dir = directory
        self.ports = [str(directory / "sol"), str(directory / "sag")]
        self.radio = str(directory / "telsiz")
        self._proc = subprocess.Popen([str(program or build()), "--dizin", str(directory)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self._lock = threading.Lock()
        assert self._proc.stdout
        if not self._proc.stdout.readline().startswith("hazir"):
            raise RuntimeError("Sanal kart açılmadı")

    def tell(self, text: str) -> str:
        """Ortamı değiştirir: `dugme 1`, `egim 10`, `konum`…"""
        assert self._proc.stdin and self._proc.stdout
        with self._lock:
            self._proc.stdin.write(text + "\n")
            return self._proc.stdout.readline().strip()

    def pose(self) -> dict[str, float]:
        return json.loads(self.tell("konum"))

    def close(self) -> None:
        self._proc.terminate()
        self._proc.wait(timeout=3)

    def __enter__(self) -> Virtual:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
