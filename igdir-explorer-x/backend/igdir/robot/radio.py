"""Yer telsizi: rover'dan gelen satırları gösterir, uzaktan durdurma yollar.

Durdurma satırı sağ kontrol kartında çözülür, rover bilgisayarı kilitlenmiş olsa da çalışır. Kart durduğunu
bildirene kadar saniyede bir yinelenir.
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from collections.abc import Callable

import serial

from .protocol import RADIO_STOP

DONE = "IGDIR DURDU"


class Ground:
    def __init__(self, port: str, on_line: Callable[[str], None] | None = None) -> None:
        self.serial = serial.Serial(port, 9600, timeout=0.2)
        self.on_line = on_line
        self.stopped = threading.Event()
        self._running = True
        self._thread = threading.Thread(target=self._read, daemon=True)
        self._thread.start()

    def _read(self) -> None:
        buf = b""
        while self._running:
            try:
                buf += self.serial.read(self.serial.in_waiting or 1)
            except (serial.SerialException, OSError, TypeError):
                return
            *lines, buf = buf.split(b"\n")
            for raw in lines:
                text = raw.decode("utf-8", "replace").strip("\r")
                if text == DONE:
                    self.stopped.set()
                if text and self.on_line:
                    self.on_line(text)

    def send(self, text: str) -> None:
        self.serial.write(text.encode() + b"\n")

    def stop(self, tries: int = 10) -> bool:
        """Rover durduğunu bildirene kadar durdurma yollar."""
        self.stopped.clear()
        for _ in range(tries):
            self.serial.write(RADIO_STOP)
            if self.stopped.wait(1.0):
                return True
        return False

    def close(self) -> None:
        self._running = False
        self._thread.join(timeout=0.5)
        self.serial.close()


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="telsiz.py", description="Yer telsizi. Enter'a basmak rover'ı durdurur.")
    a.add_argument("--port", default="/dev/ttyUSB0", metavar="YOL")
    a.add_argument("--dur", action="store_true", help="durdurma yollar ve çıkar")
    q = a.parse_args(argv)
    try:
        g = Ground(q.port, lambda t: sys.stdout.write(f"{time.strftime('%H:%M:%S')} {t}\n") and sys.stdout.flush())
    except serial.SerialException as e:
        print(f"Yapılamadı. {q.port} açılamadı: {e}", file=sys.stderr)
        return 1
    try:
        if q.dur:
            return _stop(g)
        print("Dinleniyor. Enter: ROVER'I DURDUR. Yazılan başka metin olduğu gibi gönderilir. Çıkış: Ctrl+C")
        while True:
            text = input().strip()
            if text:
                g.send(text)
            else:
                _stop(g)
    except (KeyboardInterrupt, EOFError):
        return 0
    finally:
        g.close()


def _stop(g: Ground) -> int:
    print("Durdurma gönderiliyor…", flush=True)
    if g.stop():
        print("Rover durduğunu bildirdi.")
        return 0
    print("ROVER YANIT VERMEDİ. Üstündeki kırmızı düğmeye basın.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
