"""MERAK-5: doğru kararı baştan belli olan küçük durumlar ve sanal arazide birkaç tam görev."""

from __future__ import annotations

import time

import numpy as np

from ...core.gridworld import GridWorld
from ...core.merak5 import Context, Memory, Merak5, Target, Visit, belief
from ...core.mission import MissionConfig
from ...core.simulation import run_headless
from ...core.text import num
from ...core.world import WorldParams
from ...docs import blocks as b
from ..report import Report

HOME = (-7.0, 0.0)


def _arena(wall: bool = False) -> GridWorld:
    """20 x 20 m boş alan. `wall`: sağ üst köşe dört yandan kapalıdır."""
    g = np.zeros((400, 400), np.int8)
    if wall:
        g[280:284, 280:] = 100
        g[280:, 280:284] = 100
    return GridWorld(g, 0.05, (-10.0, -10.0))


def _decide(targets: list[Target], memory: Memory | None = None, wall: bool = False, **kw) -> dict:
    know = _arena(wall).knowledge()
    base = dict(know=know, x=HOME[0], y=HOME[1], home=HOME, targets=targets, memory=memory or Memory(), energy_wh=10.0, time_s=1800.0, horizon_weight=0.0)
    return Merak5(seed=3).evaluate(Context(**(base | kw)))


def _of(d: dict, id: str) -> dict:
    return next(c for c in d["candidates"] if c["id"] == id)


def _cases(r: Report) -> int:
    """Kararı elle söylenebilen durumlar. Dönen değer doğru karar sayısı."""
    kil = lambda id, x, y, v=0.74: Target(id, "kil", x, y, v, 0.05)  # noqa: E731
    rows: list[tuple[str, str, str, bool]] = []

    def case(text: str, want: str, got: str | None, ok: bool | None = None) -> None:
        rows.append((text, want, got or "Üsse dönüş", (got or "Üsse dönüş") == want if ok is None else ok))

    d = _decide([Target("A", "kil", 0, 4, 0.9, 0.05), Target("B", "bazalt", 0, -4, 0.3, 0.05)])
    case("Aynı uzaklıkta, biri daha değerli iki hedef", "A", d["selected"])
    d = _decide([kil("A", 7, 2), kil("B", -3, 0)])
    case("Aynı değerde, biri çok daha yakın iki hedef", "B", d["selected"])
    d = _decide([kil("A", 6, 6), kil("B", 0, 0, 0.35)], wall=True)
    case("Değerli hedef dört yanı kapalı bölgede", "B", d["selected"])
    d = _decide([kil("A", 6, 0)], energy_wh=0.2)
    case("Enerji gidip dönmeye yetmiyor", "Üsse dönüş", d["selected"])
    d = _decide([kil("A", 6, 0)], time_s=20.0)
    case("Süre gidip dönmeye yetmiyor", "Üsse dönüş", d["selected"])
    d = _decide([kil("A", 0, 3), Target("B", "sulfat", 0, -3, 0.72, 0.05)], memory=Memory([Visit("Z", "kil", 1.0, 3.5, 0.75, "sampled")]))
    case("Birinin hemen yanından daha önce numune alınmış", "B", d["selected"])
    for text, want, got, ok in rows:
        r.verify(text, ok, got, f"Beklenen: {want}")
    return sum(ok for *_, ok in rows)


def _memory(r: Report) -> None:
    t = Target("B", "kil", 0, 0, 0.74, 0.17)
    m0, s0 = belief(t, Memory())
    rich, s1 = belief(t, Memory([Visit("A", "kil", 20, 20, 0.97, "sampled"), Visit("C", "kil", 30, 0, 0.95, "sampled")]))
    poor, _ = belief(t, Memory([Visit("A", "kil", 20, 20, 0.35, "sampled"), Visit("C", "kil", 30, 0, 0.3, "sampled")]))
    r.verify("Aynı türden iyi sonuç beklentiyi yükseltiyor, kötü sonuç düşürüyor", rich > m0 > poor, f"{num(poor, 2)} < {num(m0, 2)} < {num(rich, 2)}")
    r.verify("Yeni gözlem belirsizliği azaltıyor", s1 < s0, f"{num(s0, 3)} → {num(s1, 3)}")
    d = _decide([Target("A", "kil", 0, 4, 0.9, 0.05), Target("B", "bazalt", 0, -4, 0.3, 0.05)])
    c = _of(d, "A")
    r.check("Puan, ölçütlerin ağırlıklı toplamından en çok ne kadar sapıyor", abs(c["score"] - sum(v["points"] for v in c["criteria"].values())), "puan", most=0.05, digits=3, note="Ekranda görülen gerekçe, kararı veren hesabın kendisidir.")


def _missions(r: Report) -> str:
    rows, done = [], 0
    for seed in (201, 202, 203):
        sim = run_headless(WorldParams(seed=seed), MissionConfig(strategy="merak5", energy_budget_wh=6.0, time_limit_s=900), seed=seed)
        m = sim.mission
        assert m
        done += m.returned
        rows.append((seed, len(m.samples), sum(s["value"] for s in m.samples), m.energy_used, m.elapsed, m.returned, len(m.incidents)))
    r.check("Üsse dönerek biten görev", 100 * done / len(rows), "%", least=100, digits=0, note="Üç yeni arazi, 6 Wh ve 15 dakika sınırıyla.")
    r.check("Enerji sınırını aşan görev", sum(e > 6.0 for *_, e, _, _, _ in rows), "", most=0, digits=0)
    got = sum(n for _, n, *_ in rows)
    r.check("Toplanan numune", got, "", least=6, digits=0)
    r.add(b.table(
        ["Arazi", "Numune", "Toplam değer", "Enerji", "Süre", "Üsse döndü"],
        [[seed, n, num(v, 2), f"{num(e, 1)} Wh", f"{int(t // 60)} dk {int(t % 60)} s", "evet" if back else "hayır"] for seed, n, v, e, t, back, _ in rows], "rrrrrl", caption="Sanal arazide otonom görevler.",
    ))
    return f"üç otonom görevde {got} numune toplayıp her seferinde üsse döndü" if done == len(rows) else f"üç görevin {done} tanesinde üsse döndü"


def run(r: Report) -> None:
    r.step("Kararı belli olan durumlar soruluyor")
    right = _cases(r)
    _memory(r)
    r.step("Karar süresi ölçülüyor")
    t = [Target(chr(65 + i), "kil", 8 * np.cos(i), 8 * np.sin(i), 0.5 + 0.05 * (i % 6), 0.1) for i in range(8)]
    know, ms = _arena().knowledge(), []
    for _ in range(4):
        t0 = time.perf_counter()
        Merak5(seed=1).evaluate(Context(know=know, x=0, y=0, home=HOME, targets=t, memory=Memory(), energy_wh=10, time_s=1800))
        ms.append((time.perf_counter() - t0) * 1000)
    r.check("Sekiz hedef arasında karar verme süresi", float(np.median(ms)), "ms", most=1500, digits=0)
    r.step("Sanal arazide üç otonom görev yürütülüyor")
    text = _missions(r)
    r.summary = f"MERAK-5 altı durumun {right} tanesinde beklenen kararı verdi, {text}."
