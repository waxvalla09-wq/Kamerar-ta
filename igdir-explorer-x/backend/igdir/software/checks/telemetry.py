"""Telemetri: sunucunun canlı döngüsü birkaç saniye çalıştırılır, mesajların düzeni ve komutların gecikmesi ölçülür."""

from __future__ import annotations

import asyncio
import json
import tempfile
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from ...core.text import num
from ...docs import blocks as b
from ...server import runtime
from ...server.config import Settings
from ...server.db import Database
from ..link import until
from ..report import Report

NAMES = {"state": "Durum", "scan": "LiDAR", "map": "Keşif haritası", "route": "Rota", "decision": "Karar", "events": "Olaylar", "hello": "Selamlama"}


class _Screen:
    """Tarayıcının yerine geçer: gelen mesajı zamanıyla saklar."""

    def __init__(self) -> None:
        self.log: list[tuple[float, str, str]] = []
        self.state: dict = {}

    def push(self, text: str, droppable: bool = False) -> None:
        kind = text[9 : text.index('"', 9)]  # {"type":"state",...
        self.log.append((time.perf_counter(), kind, text))
        if kind == "state":
            self.state = json.loads(text)["data"]


async def _measure(r: Report, folder: str) -> list[tuple[float, str, str]]:
    settings = Settings(_env_file=None, data_dir=Path(folder), usb_camera_enabled=False)  # type: ignore[call-arg]
    rt = runtime.Runtime(settings, Database(":memory:"))
    screen = _Screen()
    rt.clients.add(screen)  # type: ignore[arg-type]
    rt.start()
    try:
        speed = lambda: abs(screen.state["velocity"]["v"])  # noqa: E731
        await until(lambda: bool(screen.state))
        await asyncio.sleep(1.5)

        r.step("Sürüş komutu veriliyor ve bırakılıyor")
        t0 = time.perf_counter()
        await rt.drive(0.3, 0.0)
        go = await until(lambda: speed() > 0.01)
        while time.perf_counter() - t0 < 1.6:
            await rt.drive(0.3, 0.0)
            await asyncio.sleep(0.1)
        top = speed()
        stop = await until(lambda: speed() < 0.005, 5.0)  # tuş bırakıldı, komut kesildi
        await asyncio.sleep(1.0)
        r.check("Komuttan hareketin ekranda görünmesine kadar", (go or 9) * 1000, "ms", most=200, digits=0)
        r.check("Komut kesilince durma süresi", stop or 99, "s", most=runtime.DEADMAN_S["demo"] + 1.2, digits=1, note=f"{num(top, 2)} m/s hızda bırakıldı. Sunucu {num(runtime.DEADMAN_S['demo'], 0)} s komut gelmezse durdurur, sonra rover yavaşlar.")
        return screen.log
    finally:
        await rt.close()


def run(r: Report) -> None:
    r.step("Canlı döngü çalışıyor")
    with tempfile.TemporaryDirectory() as folder:
        log = asyncio.run(_measure(r, folder))
    span = log[-1][0] - log[0][0]
    at = np.array([t for t, kind, _ in log if kind == "state"])
    gap = np.diff(at) * 1000
    r.check("Durum mesajının sıklığı", len(gap) / (at[-1] - at[0]), "Hz", least=19, most=21, digits=1)
    r.check("Mesaj aralığındaki sapma", float(np.percentile(np.abs(gap - runtime.TICK * 1000), 95)), "ms", most=15, digits=1, note="Aralıkların yüzde 95'i bu kadar sapıyor, beklenen aralık 50 ms.")
    sizes: dict[str, list[int]] = defaultdict(list)
    for _, kind, text in log:
        sizes[kind].append(len(text.encode()))
    total = sum(sum(v) for v in sizes.values()) / span / 1024
    r.check("Bir ekranın veri yükü", total, "kB/s", most=250, digits=0)
    r.check("Durum mesajının boyu", float(np.median(sizes["state"])) / 1024, "kB", most=8, digits=1)
    r.verify("Her mesaj geçerli JSON", all(json.loads(t) and "NaN" not in t for _, _, t in log), f"{len(log)} mesaj")
    kinds = sorted(sizes, key=lambda k: -sum(sizes[k]))
    r.add(
        b.lines("Durum mesajları arasındaki süre", [b.series("Aralık", zip(at[1:] - at[0], gap), digits=2)], "Süre (s)", "Aralık (ms)", refs=[(runtime.TICK * 1000, "Beklenen")], floor=0),
        b.bars("Mesaj türlerinin veri yükü", [NAMES.get(k, k) for k in kinds], [sum(sizes[k]) / span / 1024 for k in kinds], "kB/s"),
    )
    r.summary = f"Ekrana saniyede {num(len(gap) / (at[-1] - at[0]), 0)} durum mesajı gidiyor, bir ekran {num(total, 0)} kB/s kullanıyor."
