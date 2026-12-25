"""Gerçek kamera kaynakları: sunucuya bağlı USB kamera (OpenCV) ve rover'ın ROS 2 görüntü konuları."""

from __future__ import annotations

import asyncio
import glob
import threading
import time
from typing import Any, AsyncIterator

import cv2

from .rosbridge import CAMERAS, RosBridge

BOUNDARY = "igdirframe"
SILENT_S = 6.0  # bu süre kare gelmezse yayın kapanır, arayüz "görüntü gelmiyor" der


class UsbCamera:
    """Tek USB kamerayı ayrı iş parçacığında okur. İzleyen kalmayınca cihazı bırakır."""

    def __init__(self, index: int):
        self.index = index
        self.frame: bytes | None = None
        self.error: str | None = None
        self.viewers = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def acquire(self) -> None:
        self.viewers += 1
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self.frame, self.error = None, None
            self._thread = threading.Thread(target=self._read, daemon=True, name=f"usbcam-{self.index}")
            self._thread.start()

    def release(self) -> None:
        self.viewers = max(0, self.viewers - 1)
        if self.viewers == 0:
            self._stop.set()

    def _read(self) -> None:
        cap = cv2.VideoCapture(self.index)
        try:
            if not cap.isOpened():
                self.error = f"/dev/video{self.index} açılamadı."
                return
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            misses = 0
            while not self._stop.is_set():
                ok, img = cap.read()
                if not ok:
                    misses += 1
                    if misses > 30:
                        self.error = "Kameradan görüntü alınamıyor."
                        return
                    time.sleep(0.03)
                    continue
                misses = 0
                ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
                if ok:
                    self.frame = jpg.tobytes()
        finally:
            cap.release()


class CameraHub:
    def __init__(self, ros: RosBridge, usb_enabled: bool):
        self.ros, self.usb_enabled = ros, usb_enabled
        self._usb: dict[int, UsbCamera] = {}

    def sources(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self.usb_enabled:
            for path in sorted(glob.glob("/dev/video*")):
                tail = path.removeprefix("/dev/video")
                if tail.isdigit():
                    out.append({"id": f"usb-{tail}", "kind": "usb", "name": f"USB kamera ({path})", "available": True})
        out += [{"id": id, "kind": "ros2", "name": name, "topic": topic, "available": self.ros.connected} for id, (name, topic) in CAMERAS.items()]
        return out

    async def stream(self, source: str) -> AsyncIterator[bytes]:
        def part(jpg: bytes) -> bytes:
            return b"--" + BOUNDARY.encode() + b"\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n"

        last: bytes | None = None
        if source in CAMERAS:
            await self.ros.watch(source)
            try:
                deadline = time.time() + SILENT_S
                while self.ros.connected and time.time() < deadline:
                    hit = self.ros.frames.get(source)
                    if hit and hit[1] is not last:
                        last, deadline = hit[1], time.time() + SILENT_S
                        yield part(last)
                    await asyncio.sleep(0.03)
            finally:
                await self.ros.unwatch(source)
            return
        cam = self._usb.setdefault(int(source.removeprefix("usb-")), UsbCamera(int(source.removeprefix("usb-"))))
        cam.acquire()
        try:
            deadline = time.time() + SILENT_S
            while cam.error is None:
                if cam.frame is not None and cam.frame is not last:
                    last = cam.frame
                    deadline = time.time() + SILENT_S
                    yield part(last)
                elif time.time() > deadline:
                    return
                await asyncio.sleep(0.03)
        finally:
            cam.release()
