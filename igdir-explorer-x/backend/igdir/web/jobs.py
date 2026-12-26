"""Ağır hesapları öteki işçilere verir. Verilemezse hesap burada yapılır, sonuç aynıdır.

İki tür iş vardır: `hemen` (süren görevin kararı) yalnız boş bir yardımcı varsa gönderilir, `sira` (karşılaştırma görevleri)
yardımcılar arasında paylaştırılır.
"""

from __future__ import annotations

import pickle
from concurrent.futures import Future
from itertools import count
from typing import Any, Callable, Protocol

from ..core.benchmark import run_one
from ..core.merak5 import Context, Merak5
from ..core.mission import decide
from ..core.simulation import Simulation

Call = tuple[Callable[..., Any], tuple[Any, ...]]


class Workers(Protocol):
    def free(self, kind: str) -> bool: ...
    def send(self, id: int, kind: str, call: bytes) -> None: ...


def decide_away(engine: Merak5, ctx: Context, strategy: str, first: bool) -> tuple[dict[str, Any], Merak5]:
    return decide(engine, ctx, strategy, first=first, rng=None), engine  # type: ignore[arg-type]


class Jobs:
    def __init__(self, workers: Workers) -> None:
        self.workers = workers
        self._ids = count(1)
        self._waiting: dict[int, tuple[Future[Any], Call, Callable[[Any], Any]]] = {}

    def offload(self, f: Callable[..., Any], args: tuple[Any, ...]) -> Future[Any] | None:
        plan = self._plan(f, args)
        if plan is None or not self.workers.free(plan[0]):
            return None
        kind, call, finish = plan
        out: Future[Any] = Future()
        id = next(self._ids)
        self._waiting[id] = out, (f, args), finish
        self.workers.send(id, kind, pickle.dumps(call, 5))
        return out

    @staticmethod
    def _plan(f: Callable[..., Any], args: tuple[Any, ...]) -> tuple[str, Call, Callable[[Any], Any]] | None:
        if f is run_one:
            return "sira", (f, args), lambda r: r
        owner, func = getattr(f, "__self__", None), getattr(f, "__func__", None)
        if func is Merak5.evaluate:
            return "hemen", (f, args), lambda r: r
        if func is Simulation._decide and owner.mission.config.strategy != "random":

            def finish(r: tuple[dict[str, Any], Merak5]) -> dict[str, Any]:
                owner.engine = r[1]  # rastgele sayı üretecinin yeni durumu
                return r[0]

            return "hemen", (decide_away, (owner.engine, args[0], owner.mission.config.strategy, not owner.mission.decisions)), finish
        return None

    def done(self, id: int, answer: bytes | None) -> None:
        """answer None ise işçi kapandı: hesap burada yapılır."""
        answer = answer.to_bytes() if hasattr(answer, "to_bytes") else answer
        out, (f, args), finish = self._waiting.pop(id)
        try:
            if answer is None:
                out.set_result(f(*args))
                return
            ok, value = pickle.loads(answer)
            out.set_result(finish(value)) if ok else out.set_exception(value)
        except Exception as e:  # noqa: BLE001 - hata sonucu bekleyene ulaşır
            out.set_exception(e)


def perform(call: bytes) -> bytes:
    """Yardımcı işçide çalışan taraf."""
    f, args = pickle.loads(call.to_bytes() if hasattr(call, "to_bytes") else call)
    try:
        return pickle.dumps((True, f(*args)), 5)
    except Exception as e:  # noqa: BLE001 - hata isteyene ulaşır
        return pickle.dumps((False, e), 5)
