"""Malzeme listesi: katalog, operatörün seçimleri ve fiyat kaynakları tek hesapta birleşir.

Fiyatın kaynağı her zaman saklanır:
  dogrulandi  satıcının sayfasından okundu (tarihiyle)
  manuel      operatör girdi
  arama       katalogdaki arama kaydı, sayfada doğrulanmadı
  kur         dolar fiyatı, operatörün girdiği kurla çevrildi
"""

from __future__ import annotations

import csv
import io
import math
import time
from datetime import datetime
from typing import Any

from ..core import sizing
from ..core.sizing import catalog
from .db import Database

TIERS = ("ekonomik", "orta", "gelismis")
VAT = 1.20
SOURCE_LABEL = {"dogrulandi": "Satıcı sayfasında doğrulandı", "manuel": "Elle girildi", "arama": "Doğrulanamadı (arama kaydı)", "kur": "Doğrulanamadı (dolar fiyatı kurla çevrildi)", None: "Fiyat yok"}
STOCK_LABEL = {"var": "Stokta", "yok": "Tükendi", "celiskili": "Çelişkili bilgi", "bilinmiyor": "Bilinmiyor"}


class Materials:
    def __init__(self, db: Database) -> None:
        self.db = db
        self.items = {i["id"]: i for i in catalog()["items"]}
        self.options = {i["id"]: {o["id"]: o for o in i["options"]} for i in catalog()["items"]}
        self.keys = {f["id"] for i in catalog()["items"] for o in i["options"] for f in o["offers"]} | {o["id"] for i in catalog()["items"] for o in i["options"] if not o["offers"]}

    # ---- ayarlar

    def prefs(self) -> dict[str, Any]:
        return {"tier": "orta", "budget": None, "usd_rate": None} | (self.db.get_setting("materials") or {})

    def set_prefs(self, **changes: Any) -> None:
        self.db.set_setting("materials", self.prefs() | changes)

    # ---- fiyat

    def prices(self) -> dict[str, dict[str, Any]]:
        """Her teklifin geçerli fiyatı ve stok bilgisi."""
        rate = self.prefs()["usd_rate"]
        manual = {r["key"]: r for r in self.db.all("SELECT * FROM manual_prices")}
        last = {r["offer_id"]: r for r in self.db.all("SELECT * FROM offer_checks WHERE id IN (SELECT MAX(id) FROM offer_checks GROUP BY offer_id)")}
        good = {r["offer_id"]: r for r in self.db.all("SELECT * FROM offer_checks WHERE id IN (SELECT MAX(id) FROM offer_checks WHERE ok = 1 GROUP BY offer_id)")}
        day = datetime.fromisoformat(catalog()["checked_at"]).timestamp()
        out: dict[str, dict[str, Any]] = {}
        for item in self.items.values():
            for o in item["options"]:
                for f in o["offers"] or [{"id": o["id"], "price": None, "stock": "bilinmiyor"}]:
                    seen, ok = last.get(f["id"]), good.get(f["id"])
                    row: dict[str, Any] = {"value": None, "source": None, "at": None, "stock": f["stock"], "stock_at": day, "stock_checked": False}
                    usd = f.get("usd")
                    if ok and ok["currency"] == "TRY":
                        row |= {"value": ok["price"], "source": "dogrulandi", "at": ok["ts"]}
                    elif ok and ok["currency"] == "USD":
                        usd = ok["price"] / VAT
                    if row["value"] is None and f["price"] is not None:
                        row |= {"value": f["price"], "source": "arama", "at": day}
                    if row["value"] is None and usd and rate:
                        row |= {"value": round(usd * rate * VAT, 2), "source": "kur", "at": day}
                    if m := manual.get(f["id"]):
                        row |= {"value": m["price"], "source": "manuel", "at": m["updated_at"]}
                    if seen:
                        row["checked_at"], row["error"], row["page_title"] = seen["ts"], seen["error"], seen["title"]
                        if seen["ok"] and seen["availability"]:
                            row |= {"stock": seen["availability"], "stock_at": seen["ts"], "stock_checked": True}
                    out[f["id"]] = row
        return out

    @staticmethod
    def best_offer(option: dict[str, Any], prices: dict[str, dict[str, Any]]) -> str:
        """Stokta olmadığı bilinen teklif en sona kalır, kalanların en ucuzu seçilir."""
        ids = [f["id"] for f in option["offers"]] or [option["id"]]
        return min(ids, key=lambda i: (prices[i]["value"] is None, prices[i]["stock"] == "yok", prices[i]["value"] or 0))

    # ---- satırlar

    def _need(self, item: str, tier: str) -> float:
        """Kalemin birim cinsinden ihtiyacı. Yapılandırmada yoksa öteki yapılandırmalardan alınır."""
        for t in (tier, "orta", "gelismis", "ekonomik"):
            if p := catalog()["tiers"][t]["picks"][item]:
                return p["qty"] * self.options[item][p["option"]].get("units", 1)
        return 1

    def lines(self, tier: str, prices: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
        rows = {r["item_id"]: r for r in self.db.all("SELECT * FROM bom_lines WHERE tier = ?", (tier,))}
        out = []
        for id, item in self.items.items():
            pick, row = catalog()["tiers"][tier]["picks"][id], rows.get(id) or {}
            option = self.options[id].get(row.get("option_id") or "") or self.options[id][pick["option"] if pick else item["options"][0]["id"]]
            included = bool(pick) if row.get("included") is None else bool(row["included"])
            auto = max(1, math.ceil(self._need(id, tier) / option.get("units", 1) - 1e-6))
            qty = row.get("qty") or auto
            ids = [f["id"] for f in option["offers"]] or [option["id"]]
            offer = row.get("offer_id") if row.get("offer_id") in ids else self.best_offer(option, prices)
            p = prices[offer]
            made = bool(option.get("make"))
            out.append({
                "item": id, "included": included, "option": option["id"], "offer": offer, "qty": qty, "auto_qty": auto,
                "changed": bool(row), "made": made, "unit_price": 0.0 if made else p["value"], "source": "uretim" if made else p["source"], "at": p["at"],
                "stock": "uretim" if made else p["stock"], "stock_checked": p["stock_checked"], "total": 0.0 if made else None if p["value"] is None else round(p["value"] * qty, 2),
            })
        return out

    def selection(self, lines: list[dict[str, Any]]) -> dict[str, dict[str, Any] | None]:
        return {r["item"]: {"option": self.options[r["item"]][r["option"]], "qty": r["qty"]} if r["included"] else None for r in lines}

    def totals(self, lines: list[dict[str, Any]]) -> dict[str, Any]:
        on = [r for r in lines if r["included"]]
        by = {s: round(sum(r["total"] or 0 for r in on if r["source"] == s), 2) for s in ("dogrulandi", "manuel", "arama", "kur")}
        cats: dict[str, float] = {c["id"]: 0.0 for c in catalog()["categories"]}
        for r in on:
            cats[self.items[r["item"]]["category"]] += r["total"] or 0
        return {
            "total": round(sum(by.values()), 2), "by_source": by, "by_category": {k: round(v, 2) for k, v in cats.items()}, "count": len(on),
            "missing": [r["item"] for r in on if r["total"] is None], "out_of_stock": [r["item"] for r in on if r["stock"] == "yok"],
        }

    def state(self, tier: str | None = None) -> dict[str, Any]:
        prefs = self.prefs()
        tier = tier if tier in TIERS else prefs["tier"]
        prices = self.prices()
        every = {t: self.lines(t, prices) for t in TIERS}
        lines = every[tier]
        result = sizing.checks(self.selection(lines))
        buys = {r["item_id"]: {k: r[k] for k in ("status", "note", "paid", "updated_at")} for r in self.db.all("SELECT * FROM purchases")}
        done = [b for b in buys.values() if b["status"] in ("siparis", "geldi")]
        times = self.db.one("SELECT MAX(ts) AS last, MAX(CASE WHEN ok = 1 THEN ts END) AS good FROM offer_checks") or {}
        return {
            "tier": tier, "prefs": prefs, "lines": lines, "totals": self.totals(lines), "tiers": {t: {**{k: v for k, v in self.totals(rows).items() if k in ("total", "count", "missing", "by_source", "out_of_stock")}, "changed": sum(r["changed"] for r in rows), "checks": sizing.summary(sizing.checks(self.selection(rows)))} for t, rows in every.items()},
            "checks": result, "check_counts": sizing.summary(result), "prices": prices, "purchases": buys, "spent": round(sum(b["paid"] or 0 for b in done), 2),
            "photos": {r["option_id"]: {"seller": r["seller"], "at": r["ts"]} for r in self.db.all("SELECT option_id, seller, ts FROM photos")},
            "snapshot_at": catalog()["checked_at"], "last_check_at": times.get("last"), "last_verified_at": times.get("good"),
        }

    def update_line(self, tier: str, item: str, changes: dict[str, Any]) -> None:
        old = self.db.one("SELECT * FROM bom_lines WHERE tier = ? AND item_id = ?", (tier, item)) or {"included": None, "option_id": None, "offer_id": None, "qty": None}
        new = {k: changes.get(k, old[k]) for k in ("included", "option_id", "offer_id", "qty")}
        if "option_id" in changes and changes["option_id"] != old["option_id"]:
            # Yeni ürünün paket adedi ve satıcıları farklıdır
            new |= {"offer_id": changes.get("offer_id"), "qty": changes.get("qty")}
        self.db.run(
            "INSERT INTO bom_lines (tier, item_id, included, option_id, offer_id, qty) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (tier, item_id) DO UPDATE SET included = excluded.included, option_id = excluded.option_id, offer_id = excluded.offer_id, qty = excluded.qty",
            (tier, item, None if new["included"] is None else int(new["included"]), new["option_id"], new["offer_id"], new["qty"]),
        )

    def csv(self, tier: str) -> bytes:
        """Excel'in Türkçe sürümünde doğrudan açılan dosya: noktalı virgül ayraç, ondalık virgül."""
        prices = self.prices()
        cats = {c["id"]: c["name"] for c in catalog()["categories"]}
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
        w.writerow(["Kategori", "Kalem", "Ürün", "Marka", "Model", "Adet", "Birim fiyat (TL, KDV dahil)", "Toplam (TL)", "Fiyat durumu", "Fiyat tarihi", "Stok", "Satıcı", "Bağlantı", "Kullanıldığı yer", "Neden gerekli"])

        def money(v: float | None) -> str:
            return "" if v is None else f"{v:.2f}".replace(".", ",")

        def text(v: Any) -> str:
            s = str(v or "")
            return "'" + s if s[:1] in ("=", "+", "-", "@") else s

        lines = [r for r in self.lines(tier, prices) if r["included"]]
        for r in lines:
            item, o = self.items[r["item"]], self.options[r["item"]][r["option"]]
            f = next((f for f in o["offers"] if f["id"] == r["offer"]), None)
            w.writerow([cats[item["category"]], item["name"], text(o["name"]), text(o["brand"]), text(o["model"]), r["qty"], money(r["unit_price"]), money(r["total"]), "Kendi üretiminiz" if r["made"] else SOURCE_LABEL[r["source"]],
                        datetime.fromtimestamp(r["at"]).strftime("%d.%m.%Y") if r["at"] and not r["made"] else "", "" if r["made"] else STOCK_LABEL[r["stock"]], catalog()["sellers"][f["seller"]]["name"] if f else "", f["url"] if f else "", item["where"], item["why"]])
        t = self.totals(lines)
        w.writerow([])
        w.writerow(["Toplam", "", "", "", "", "", "", money(t["total"]), f"Doğrulanan {money(t['by_source']['dogrulandi'])} TL", time.strftime("%d.%m.%Y")])
        if t["missing"]:
            w.writerow(["Fiyatı olmayan kalemler", ", ".join(self.items[i]["name"] for i in t["missing"])])
        return ("\ufeff" + buf.getvalue()).encode("utf-8")
