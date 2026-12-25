"""USB kameradan MJPEG kareleri, yeniden sıkıştırmadan.

Kamera zaten JPEG gönderir. Kareyi açıp yeniden sıkıştırmak rover bilgisayarını boşuna yorar, bu yüzden olduğu gibi alınır.
"""

from __future__ import annotations

import threading
import time
from functools import lru_cache

import cv2
import numpy as np


@lru_cache(maxsize=1)
def _tables() -> bytes:
    """JPEG standardının Huffman tabloları, OpenCV'nin yazdığı bir kareden."""
    jpg = cv2.imencode(".jpg", np.zeros((16, 16, 3), np.uint8))[1].tobytes()
    out, i = b"", 2
    while jpg[i + 1] != 0xDA:
        n = 2 + int.from_bytes(jpg[i + 2 : i + 4], "big")
        if jpg[i + 1] == 0xC4:
            out += jpg[i : i + n]
        i += n
    return out


def complete(jpeg: bytes) -> bytes:
    """Bazı UVC kameralar Huffman tablolarını göndermez, tarayıcı böyle kareyi açamaz. Eksikse eklenir."""
    scan = jpeg.find(b"\xff\xda")
    if scan < 0 or jpeg.find(b"\xff\xc4", 0, scan) >= 0:
        return jpeg
    return jpeg[:scan] + _tables() + jpeg[scan:]


class Camera:
    """Son kareyi tutan kamera. `want` yanlışken aygıt kapalı kalır, kopan kamera kendiliğinden yeniden açılır."""

    def __init__(self, device: str, width: int, height: int, rate: float) -> None:
        self.device, self.size, self.rate = device, (width, height), rate
        self.want = threading.Event()
        self.error: str | None = None
        self.jpeg: bytes | None = None
        self.count = 0
        self._new = threading.Condition()
        self._closing = False
        self._thread = threading.Thread(target=self._run, name=f"kamera {device}", daemon=True)
        self._thread.start()

    def _open(self) -> cv2.VideoCapture | None:
        cap = cv2.VideoCapture(self.device, cv2.CAP_V4L2)
        if not cap.isOpened():
            self.error = f"{self.device} açılamadı. Kamera takılı mı?"
            return None
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter.fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.size[0])
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.size[1])
        cap.set(cv2.CAP_PROP_FPS, self.rate)
        cap.set(cv2.CAP_PROP_CONVERT_RGB, 0)
        return cap

    def _run(self) -> None:
        cap: cv2.VideoCapture | None = None
        misses = 0
        while not self._closing:
            if not self.want.is_set():
                if cap:
                    cap.release()
                    cap = None
                self.want.wait(0.5)
                continue
            if cap is None:
                cap, misses = self._open(), 0
                if cap is None:
                    time.sleep(2.0)
                    continue
            ok, raw = cap.read()
            if ok and raw is not None and raw.size:
                misses, self.error = 0, None
                # Kamera MJPEG vermiyorsa OpenCV açılmış kare döndürür, o zaman burada sıkıştırılır
                data = raw.tobytes() if raw.ndim < 3 or raw.shape[0] == 1 or raw.shape[1] == 1 else cv2.imencode(".jpg", raw)[1].tobytes()
                if data[:2] == b"\xff\xd8":
                    with self._new:
                        self.jpeg, self.count = complete(data), self.count + 1
                        self._new.notify_all()
            else:
                misses += 1
                if misses > 10:
                    self.error = f"{self.device} görüntü vermiyor."
                    cap.release()
                    cap = None
                    time.sleep(1.0)
        if cap:
            cap.release()

    def wait(self, after: int, timeout: float = 0.5) -> tuple[int, bytes] | None:
        """`after` sayılı kareden sonraki ilk yeni kare."""
        with self._new:
            if self._new.wait_for(lambda: self.count > after, timeout) and self.jpeg:
                return self.count, self.jpeg
        return None

    def close(self) -> None:
        self._closing = True
        self.want.set()
        self._thread.join(timeout=2.0)
