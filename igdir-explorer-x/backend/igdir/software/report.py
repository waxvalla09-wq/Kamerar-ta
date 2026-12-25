"""Bir modül denemesinin sonucu: ölçümler, sınırlar ve çizimler."""

from __future__ import annotations

import math
import time
from typing import Any, Callable

from ..core.text import num
from ..docs.blocks import Block


class Report:
    """`check` sınırı olan ölçümdür, denemenin geçip geçmediğini belirler. `info` yalnız bilgidir."""

    def __init__(self, on_step: Callable[[str], None] | None = None) -> None:
        self.rows: list[dict[str, Any]] = []
        self.blocks: list[Block] = []
        self.summary = ""
        self._step = on_step or (lambda text: None)
        self._start = time.perf_counter()

    def step(self, text: str) -> None:
        """Ekranda süren işi gösterir."""
        self._step(text)

    def check(self, name: str, value: float, unit: str = "", *, least: float | None = None, most: float | None = None, digits: int = 2, note: str = "") -> bool:
        ok = math.isfinite(value) and (least is None or value >= least) and (most is None or value <= most)
        limit = " - ".join(num(v, digits) for v in (least, most) if v is not None)
        limit = limit if None not in (least, most) else ("en az " if most is None else "en çok ") + limit
        self._row(name, num(value, digits) if math.isfinite(value) else "ölçülemedi", unit, limit, "ok" if ok else "fail", note)
        return ok

    def verify(self, name: str, ok: bool, value: str = "", note: str = "") -> bool:
        """Evet / hayır denetimi."""
        self._row(name, value or ("evet" if ok else "hayır"), "", "", "ok" if ok else "fail", note)
        return bool(ok)

    def info(self, name: str, value: float | str, unit: str = "", *, digits: int = 2, note: str = "") -> None:
        self._row(name, value if isinstance(value, str) else num(value, digits), unit, "", "info", note)

    def skip(self, name: str, note: str) -> None:
        """Bu bilgisayarda yapılamayan denetim. Sonucu etkilemez ama gizlenmez."""
        self._row(name, "yapılamadı", "", "", "skip", note)

    def add(self, *blocks: Block) -> None:
        self.blocks += blocks

    def _row(self, name: str, value: str, unit: str, limit: str, state: str, note: str) -> None:
        self.rows.append({"name": name, "value": value, "unit": unit, "limit": limit, "state": state, "note": note})

    def result(self) -> dict[str, Any]:
        done = [r for r in self.rows if r["state"] in ("ok", "fail")]
        bad = [r for r in done if r["state"] == "fail"]
        return {
            "ok": bool(done) and not bad, "summary": self.summary or (f"{len(done)} denetimin hepsi geçti." if not bad else f"{len(done)} denetimin {len(bad)} tanesi kaldı."),
            "passed": len(done) - len(bad), "total": len(done), "checks": self.rows, "blocks": self.blocks, "took_s": round(time.perf_counter() - self._start, 1),
        }
