"""Kamera yayını: rover'dan tarayıcıya giden yolun hızı, gecikmesi ve kare bütünlüğü."""

from __future__ import annotations

import asyncio
import base64
import glob
import hashlib
import time
from typing import Any

import cv2
import numpy as np

from ...core.text import num
from ...docs import blocks as b
from ...robot.mjpeg import complete
from ...server.bridge.cameras import CameraHub
from ...server.bridge.rosbridge import CAMERAS
from ..link import linked, until
from ..report import Report

SECONDS = 4.0


def _jpeg(part: bytes) -> bytes:
    return part[part.index(b"\r\n\r\n") + 4 : -2]


async def _watch(r: Report) -> tuple[list[tuple[float, float]], bytes]:
    async with linked() as (rover, bridge, _):
        made: dict[str, float] = {}
        draw = rover.picture

        def picture(name: str) -> dict[str, Any]:
            t = time.perf_counter()
            msg = draw(name)
            made[hashlib.sha1(base64.b64decode(msg["data"])).hexdigest()] = t
            return msg

        rover.picture = picture  # type: ignore[method-assign]
        hub = CameraHub(bridge, False)
        assert await until(lambda: bridge.connected)
        topics = {topic for _, topic in CAMERAS.values()}
        asked = lambda: {t for s in rover.clients.values() for t in s} & topics  # noqa: E731
        r.verify("İzleyen yokken görüntü istenmiyor", not asked(), note="Wi-Fi boşuna dolmaz.")

        delay, size, bad, first, last = [], 0, 0, None, b""
        start = time.perf_counter()
        view = hub.stream("ros-on")
        async for part in view:
            now, jpg = time.perf_counter(), _jpeg(part)
            first = first or now - start
            img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
            bad += img is None or img.shape[1] != 640
            at = made.get(hashlib.sha1(jpg).hexdigest())
            if at is None:
                bad += 1  # kare yolda değişmiş
            else:
                delay.append((now - start, (now - at) * 1000))
            size += len(jpg)
            last = jpg
            if now - start > SECONDS:
                break
        await view.aclose()
        took = time.perf_counter() - start
        r.check("Yayın açılınca ilk kare", (first or 9) * 1000, "ms", most=1000, digits=0)
        lost = len(made) - len(delay)
        r.check("Yolda kaybolan kare", 100 * lost / max(len(made), 1), "%", most=10, digits=0, note=f"Sahte rover {len(made)} kare gönderdi (saniyede {num(len(made) / took, 0)}), {len(delay)} tanesi geldi.")
        r.check("Karenin çizilmesinden tarayıcıya verilmesine kadar", float(np.percentile([d for _, d in delay], 95)) if delay else float("inf"), "ms", most=150, digits=0, note="Karelerin yüzde 95'i bu sürede geçti. Wi-Fi ve kameranın kendi gecikmesi buna eklenir.")
        r.check("Bozuk ya da değişmiş kare", bad, "", most=0, digits=0, note=f"{len(delay)} kare açılıp denetlendi.")
        r.info("Bir kameranın veri yolu yükü", size / took / 1024, "kB/s", digits=0, note="640 x 360 piksel.")

        r.step("Kameralar arasında geçiliyor")
        slow = 0.0
        for id in ("ros-direk", "ros-kol"):
            t0 = time.perf_counter()
            view = hub.stream(id)
            async for _ in view:
                slow = max(slow, time.perf_counter() - t0)
                break
            await view.aclose()
        r.check("Kamera değiştirme", slow * 1000 if slow else float("inf"), "ms", most=1000, digits=0)
        r.verify("İzleme bitince abonelikler kapandı", await until(lambda: not asked(), 2.0) is not None)
        return delay, last


def run(r: Report) -> None:
    r.step("Sahte rover'ın ön kamerası izleniyor")
    delay, last = asyncio.run(_watch(r))

    r.step("Eksik gönderen USB kamera karesi tamamlanıyor")
    bare, i = bytearray(last[:2]), 2
    while last[i + 1] != 0xDA:  # Huffman tabloları atılır, bazı USB kameralar böyle gönderir
        n = 2 + int.from_bytes(last[i + 2 : i + 4], "big")
        if last[i + 1] != 0xC4:
            bare += last[i : i + n]
        i += n
    bare += last[i:]
    full = complete(bytes(bare))
    img = cv2.imdecode(np.frombuffer(full, np.uint8), cv2.IMREAD_COLOR)
    whole = cv2.imdecode(np.frombuffer(last, np.uint8), cv2.IMREAD_COLOR)
    r.verify("Huffman tablosu göndermeyen USB kameranın karesi düzeltiliyor", b"\xff\xc4" not in bare[: bare.index(b"\xff\xda")] and img is not None and np.array_equal(img, whole))
    found = sorted(glob.glob("/dev/video*"))
    r.info("Bu bilgisayara takılı kamera", ", ".join(found) if found else "yok", note="Takılırsa Kameralar sayfasında kaynak olarak çıkar.")

    if delay:
        r.add(b.lines("Karelerin gecikmesi", [b.series("Gecikme", delay, digits=2)], "Süre (s)", "Gecikme (ms)", floor=0))
    h, w = whole.shape[:2]
    r.add(b.image(last, "Sahte rover'ın çizdiği kamera karesi", "Denemede yayınlanan son kare. Sahte rover çizer, gerçek kamera görüntüsü değildir.", width=w, height=h))
    if delay:
        r.summary = f"{len(delay)} karenin hepsi bozulmadan geldi, en çok {num(max(d for _, d in delay), 0)} ms gecikti."
