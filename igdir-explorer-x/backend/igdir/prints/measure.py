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
from ..core.text import tr
from .piece import wanted


@lru_cache(maxsize=1)
def table() -> dict[str, Any]:
    return json.loads((DATA_DIR / "print_dims.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def dims() -> dict[str, dict[str, Any]]:
    return {d["id"]: d for d in table()["dims"]}


class DimError(ValueError):
    """Bilinmeyen ölçü ya da sınır dışı değer"""


def clean(changes: Mapping[str, float] | None) -> dict[str, float]:
    """Kullanıcının verdiği ölçüleri denetler"""
    out: dict[str, float] = {}
    for key, value in (changes or {}).items():
        d = dims().get(key)
        if d is None:
            raise DimError(f"Bilinmeyen ölçü: {key}")
        v = round(float(value), 2)
        if not d["min"] <= v <= d["max"]:
            raise DimError(tr(f"{d['name']}: {d['min']:g} ile {d['max']:g} mm arasında olmalı."))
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


def resolve(options: Mapping[str, str | None], manual: Mapping[str, float] | None = None) -> tuple[dict[str, float], list[dict[str, Any]]]:
    """Malzeme listesindeki ürünlere ve elle girilen değerlere göre geçerli ölçüler.

    Dönen ilk değer temel ölçülerden farklı olanlardır, parçalar bunlarla üretilir. İkincisi ölçü gruplarıdır:
    her ölçünün değeri, durumu ("kaynak", "olc", "ayar" ya da "elle") ve kaynağı.
    """
    manual = manual or {}
    groups: dict[str, dict[str, Any]] = {}
    values: dict[str, float] = {}
    for g in table()["groups"]:
        option = options.get(g["item"]) if g["item"] else None
        preset = g["presets"].get(option) or g["presets"].get("*")
        groups[g["id"]] = {
            "id": g["id"], "name": g["name"], "item": g["item"], "option": option, "note": g["note"], "shown": wanted(g.get("when"), options),
            "misfit": g.get("misfit", {}).get(option),
            # Üründen ürüne değişen ölçüler bu ürün için bulunamadıysa öteki ürünün değeri yalnız başlangıçtır
            "unknown": bool(g["item"] and option and g["presets"] and preset is None), "dims": [],
        }  # fmt: skip
    for d in dims().values():
        g, spec = groups[d["group"]], next(x for x in table()["groups"] if x["id"] == d["group"])
        preset = (spec["presets"].get(g["option"]) or spec["presets"].get("*") or {}) if g["item"] else {}
        value, status, source = d["value"], d["status"], d["source"]
        if d["id"] in preset.get("values", {}):
            value, source = preset["values"][d["id"]], preset["source"]
            status = "kaynak" if preset["verified"] else "olc"
        elif g["unknown"] and status == "kaynak":
            status, source = "olc", None
        start = value
        if d["id"] in manual:
            value, status = manual[d["id"]], "elle"
        if value != d["value"]:
            values[d["id"]] = float(value)
        g["dims"].append({"id": d["id"], "name": d["name"], "value": value, "start": start, "min": d["min"], "max": d["max"], "status": status, "source": source, "note": d["note"]})
    return values, list(groups.values())
