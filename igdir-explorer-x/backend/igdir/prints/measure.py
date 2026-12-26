"""Baskı parçalarını belirleyen ürün ölçüleri: data/print_dims.json.

Her ölçünün durumu bellidir. "kaynak": üretici ya da satıcı belgesinde bulundu. "olc": bulunamadı ya da
kaynaklar çelişiyor, elinizdeki ürünü kumpasla ölçün. "ayar": ürüne değil yazıcınıza ya da tasarıma bağlıdır.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from functools import lru_cache
from typing import Any

from ..core.spec import DATA_DIR


@lru_cache(maxsize=1)
def table() -> dict[str, Any]:
    return json.loads((DATA_DIR / "print_dims.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def dims() -> dict[str, dict[str, Any]]:
    return {d["id"]: d for d in table()["dims"]}


class DimError(ValueError):
    """Bilinmeyen ölçü ya da sınır dışı değer"""


def clean(changes: Mapping[str, float] | None) -> dict[str, float]:
    """Kullanıcının verdiği ölçüleri denetler, listedekiyle aynı olanları atar"""
    out: dict[str, float] = {}
    for key, value in (changes or {}).items():
        d = dims().get(key)
        if d is None:
            raise DimError(f"Bilinmeyen ölçü: {key}")
        v = round(float(value), 2)
        if not d["min"] <= v <= d["max"]:
            raise DimError(f"{d['name']}: {d['min']:g} ile {d['max']:g} mm arasında olmalı.".replace(".", ",", 2))
        if v != d["value"]:
            out[key] = v
    return out


class Dims:
    """Ölçülere ad ile erişim. Hangi parçanın hangi ölçüyü kullandığı okurken kaydedilir."""

    def __init__(self, changes: Mapping[str, float] | None = None) -> None:
        self._values = {k: float(d["value"]) for k, d in dims().items()} | dict(changes or {})
        self.used: set[str] = set()

    def __getattr__(self, key: str) -> float:
        try:
            value = self.__dict__["_values"][key]
        except KeyError:
            raise AttributeError(key) from None
        self.used.add(key)
        return value
