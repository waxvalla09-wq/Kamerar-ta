"""Belgelerin beslendiği proje verisi: ölçüler, seçili ürünler, bağlantı planı, ölçümler ve görevler."""

from __future__ import annotations

import json
import time
from datetime import datetime
from functools import cached_property, lru_cache
from typing import Any

from ..core import energy, sizing, spec, wiring
from ..core.benchmark import load_reference
from ..core.guide import guide
from ..core.spec import DATA_DIR, SPEC
from ..core.text import number
from ..server.db import Database
from ..server.materials import TIERS, Materials
from ..server.prints import Prints

TIER_NAMES = {"ekonomik": "Ekonomik", "orta": "Orta", "gelismis": "Gelişmiş"}
#: Tasarımdaki motorun (Pololu 37D 100:1) üreticisinin verdiği sürekli yük sınırı, kg·cm
CONT_KGCM = 10.0
MONTHS = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")


@lru_cache(maxsize=None)
def data(name: str) -> Any:
    return json.loads((DATA_DIR / f"{name}.json").read_text("utf-8"))


def day(value: float | str | None) -> str:
    """25 Aralık 2026"""
    if value is None:
        return "—"
    d = datetime.fromisoformat(value) if isinstance(value, str) else datetime.fromtimestamp(value)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def clock(value: float) -> str:
    return f"{day(value)}, {datetime.fromtimestamp(value):%H.%M}"


def tl(value: float | None, digits: int = 0) -> str:
    """101.603 TL"""
    if value is None:
        return "fiyat yok"
    return number(value, digits) + " TL"


def minutes(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60} dk {s % 60:02d} sn"


class Source:
    """Bir belgenin üretildiği andaki proje. Bütün değerler istendiğinde okunur."""

    def __init__(self, db: Database, now: float | None = None) -> None:
        self.db = db
        self.now = now or time.time()
        self.spec = SPEC

    # ---- kimlik

    @cached_property
    def identity(self) -> dict[str, Any]:
        """Operatörün kapaklar için girdiği bilgiler."""
        return {"team": "", "school": "", "advisor": "", "event": "", "members": []} | (self.db.get_setting("documents") or {})

    # ---- malzeme

    @cached_property
    def materials(self) -> Materials:
        return Materials(self.db)

    @cached_property
    def prices(self) -> dict[str, dict[str, Any]]:
        return self.materials.prices()

    @cached_property
    def tier(self) -> str:
        return self.materials.prefs()["tier"]

    @cached_property
    def every(self) -> dict[str, list[dict[str, Any]]]:
        return {t: self.materials.lines(t, self.prices) for t in TIERS}

    @property
    def lines(self) -> list[dict[str, Any]]:
        return self.every[self.tier]

    @cached_property
    def totals(self) -> dict[str, dict[str, Any]]:
        return {t: self.materials.totals(rows) for t, rows in self.every.items()}

    @cached_property
    def selection(self) -> dict[str, dict[str, Any] | None]:
        return self.materials.selection(self.lines)

    @cached_property
    def catalog(self) -> dict[str, Any]:
        return sizing.catalog()

    def item(self, id: str) -> dict[str, Any]:
        return self.materials.items[id]

    def product(self, id: str) -> dict[str, Any] | None:
        """Listede açık olan ürün."""
        s = self.selection.get(id)
        return s["option"] if s else None

    def product_name(self, id: str, none: str = "listede yok") -> str:
        p = self.product(id)
        return p["name"] if p else none

    def seller(self, line: dict[str, Any]) -> tuple[str, str]:
        """Seçili teklifin satıcı adı ve adresi."""
        option = self.materials.options[line["item"]][line["option"]]
        offer = next((f for f in option["offers"] if f["id"] == line["offer"]), None)
        return (self.catalog["sellers"][offer["seller"]]["name"], offer["url"]) if offer else ("", "")

    @cached_property
    def price_note(self) -> str:
        """Fiyatların kaynağı tek cümlede."""
        t = self.totals[self.tier]
        ok = t["by_source"]["dogrulandi"] + t["by_source"]["manuel"]
        if not t["total"] or ok / t["total"] < 0.005:
            return f"Fiyatlar {day(self.catalog['checked_at'])} tarihli arama kayıtlarından alındı ve satıcı sayfasında doğrulanmadı."
        return f"Toplamın %{ok / t['total'] * 100:.0f} kadarı satıcı sayfasında doğrulandı ya da elle girildi. Kalanı doğrulanmamış arama kaydıdır."

    # ---- elektrik, mekanik, enerji

    @cached_property
    def wiring(self) -> dict[str, Any]:
        return wiring.build(self.selection)

    @cached_property
    def fit(self) -> list[dict[str, Any]]:
        """Seçili ürünlerin rover'a uygunluk denetimleri."""
        return sizing.checks(self.selection)

    @cached_property
    def sizing(self) -> dict[str, float]:
        return energy.sizing_report()

    @cached_property
    def torques(self) -> dict[str, float]:
        return sizing.arm_torques()

    @cached_property
    def cutting(self) -> dict[str, Any]:
        return spec.cutting_plan()

    @cached_property
    def safe_slope(self) -> int:
        """Motorun sürekli yük sınırıyla çıkılabilen eğim, derece"""
        return round(sizing.slope_for_torque(CONT_KGCM))

    @cached_property
    def prints(self) -> dict[str, Any]:
        """Baskı listesi, malzeme seçimine ve operatörün girdiği ölçülere göre"""
        return Prints(self.db).state()

    # ---- kılavuz ve yazılım

    @cached_property
    def steps(self) -> list[dict[str, Any]]:
        return guide()["steps"]

    @cached_property
    def guide_groups(self) -> list[dict[str, Any]]:
        return guide()["groups"]

    @cached_property
    def software(self) -> dict[str, Any]:
        return data("software")

    @cached_property
    def parts(self) -> dict[str, Any]:
        return data("parts")

    # ---- ölçümler

    @cached_property
    def trials(self) -> dict[str, Any]:
        return data("trials")

    @cached_property
    def vision(self) -> dict[str, Any]:
        return data("vision_metrics")

    @cached_property
    def bench(self) -> dict[str, Any]:
        """Kayıtlı 40 arazilik karşılaştırma."""
        return load_reference() or {}

    @cached_property
    def modules(self) -> dict[str, dict[str, Any]]:
        """Bu kurulumda çalıştırılan modül denemelerinin son sonuçları."""
        return {r["module_id"]: {"ts": r["ts"], "ok": bool(r["ok"]), **json.loads(r["result"])} for r in self.db.all("SELECT * FROM module_tests")}
