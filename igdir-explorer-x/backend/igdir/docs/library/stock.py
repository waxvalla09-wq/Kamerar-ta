"""Malzeme listesi ve maliyet raporu."""

from __future__ import annotations

from typing import Any

from ...core.text import num
from ..blocks import Block, bars, bullets, facts, h, note, p, page, table
from ..source import TIER_NAMES, Source, day, tl
from .common import tier_table

STOCK = {"var": "var", "yok": "tükenmiş", "bilinmiyor": "bilinmiyor"}
SOURCE = {"dogrulandi": "satıcı sayfası", "manuel": "elle girildi", "arama": "doğrulanmadı", "kur": "dövizden çevrildi", None: "—"}


def on(s: Source, tier: str | None = None) -> list[dict[str, Any]]:
    return [r for r in s.every[tier or s.tier] if r["included"]]


def option(s: Source, r: dict[str, Any]) -> dict[str, Any]:
    return s.materials.options[r["item"]][r["option"]]


def line_row(s: Source, r: dict[str, Any]) -> list[str]:
    it, o = s.item(r["item"]), option(s, r)
    name, url = s.seller(r)
    price = tl(r["unit_price"], 2) if r["unit_price"] is not None else "fiyatı yok"
    return [it["name"], o["name"], f"{num(r['qty'], 0 if float(r['qty']).is_integer() else 1)} {it['unit']}", price, tl(r["total"], 2) if r["total"] is not None else "—", f"[{name}]({url})" if url else "rover'da üretilir" if r["made"] else "satıcı bulunamadı", STOCK.get(r["stock"], "—") + (" *" if r["stock"] in ("var", "yok") and not r["stock_checked"] else "")]


def by_category(s: Source) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    rows = on(s)
    return [(c, [r for r in rows if s.item(r["item"])["category"] == c["id"]]) for c in s.catalog["categories"]]


def names(s: Source, ids: list[str]) -> str:
    return ", ".join(s.item(i)["name"] for i in ids)


def materials(s: Source) -> list[Block | None]:
    t = s.totals[s.tier]
    out: list[Block | None] = [
        h("Özet"),
        facts([
            ("Yapılandırma", TIER_NAMES[s.tier]),
            ("Kalem", f"{t['count']} açık kalem, {len(s.catalog['items'])} kalemlik katalogdan"),
            ("Toplam", f"{tl(t['total'], 2)}, KDV dahil"),
            ("Fiyat tarihi", day(max((r["at"] for r in on(s) if r["at"]), default=None))),
            ("Fiyatı bulunamayan", names(s, t["missing"]) or "yok"),
            ("Tükenmiş görünen", names(s, t["out_of_stock"]) or "yok"),
        ]),
        note(s.price_note + " Satın almadan önce fiyatı, stoku ve ürünün sürümünü bağlantıdaki sayfada denetleyin.", "warning", "Fiyatlar"),
        p("Adetler rover'ın ölçülerinden ve bağlantı planından hesaplanır, kablo ve vida gibi kalemlerde pay vardır. Stok sütunundaki yıldız, bilginin satıcı sayfasında doğrulanmadığını gösterir."),
        page(True),
    ]
    for c, rows in by_category(s):
        out += [h(f"{c['name']}"), p(c["summary"]), table(["Kalem", "Ürün", "Adet", "Birim fiyat", "Toplam", "Satıcı", "Stok"], [line_row(s, r) for r in rows], "llrrrll", widths=[19, 30, 9, 11, 11, 11, 9]) if rows else p("Bu yapılandırmada açık kalem yok."), p(f"Kategori toplamı: **{tl(t['by_category'][c['id']], 2)}**") if rows else None]
    alt = []
    for r in on(s):
        it = s.item(r["item"])
        rest = [o["name"] for o in it["options"] if o["id"] != r["option"]]
        alt.append([it["name"], option(s, r)["name"], "; ".join(rest) or "—"])
    out += [
        page(False), h("Seçenek ürünler"),
        p("Ürün tükenirse kullanılabilecek seçenekler. Seçenek değişince adetler, uygunluk denetimi ve şemalar da değişir, değişikliği platformda yapın."),
        table(["Kalem", "Seçili", "Seçenekler"], alt, widths=[21, 32, 47]),
        h("Nerede kullanılır"),
        table(["Kalem", "Yeri", "Neden gerekli"], [[s.item(r["item"])["name"], s.item(r["item"])["where"], s.item(r["item"])["why"]] for r in on(s)], widths=[20, 33, 47]),
    ]
    return out


def differences(s: Source) -> list[list[str]]:
    """Üç yapılandırmada farklı ürün seçilen kalemler."""
    rows = []
    pick = {t: {r["item"]: r for r in q} for t, q in s.every.items()}
    for it in s.catalog["items"]:
        got = [pick[t].get(it["id"]) for t in s.every]
        cells = [option(s, r)["name"] if r and r["included"] else "—" for r in got]
        if len(set(cells)) > 1:
            rows.append([it["name"], *cells])
    return rows


def seller_table(s: Source) -> Block:
    got: dict[str, list[float]] = {}
    for r in on(s):
        name = s.seller(r)[0]
        if name:
            q = got.setdefault(name, [0, 0.0])
            q[0], q[1] = q[0] + 1, q[1] + (r["total"] or 0)
    rows = sorted(got.items(), key=lambda q: -q[1][1])
    return table(["Satıcı", "Kalem", "Tutar"], [[k, str(int(n)), tl(v, 2) if v else "fiyat yok"] for k, (n, v) in rows], "lrr")


def cost_chart(s: Source, caption: str = "") -> Block:
    t = s.totals[s.tier]["by_category"]
    return bars(f"Kategoriye göre maliyet, {TIER_NAMES[s.tier].lower()} yapılandırma", [c["name"] for c in s.catalog["categories"]], [t[c["id"]] for c in s.catalog["categories"]], "TL", 0, caption=caption)


def cost(s: Source) -> list[Block | None]:
    t = s.totals[s.tier]
    rows = sorted((r for r in on(s) if r["total"]), key=lambda r: -r["total"])[:12]
    cats = s.catalog["categories"]
    limit = s.materials.prefs()["budget"]
    buys = {r["item_id"]: r for r in s.db.all("SELECT * FROM purchases")}
    done = [b for b in buys.values() if b["status"] in ("siparis", "geldi")]
    paid = sum(b["paid"] or 0 for b in done)
    src = t["by_source"]
    out: list[Block | None] = [
        h("Özet"),
        p(f"{TIER_NAMES[s.tier]} yapılandırmanın malzeme toplamı **{tl(t['total'], 2)}**, KDV dahil. Kargo, alet, işçilik ve yedek parça bu tutarda yoktur."),
        note(s.price_note, "warning", "Fiyatların kaynağı"),
        tier_table(s),
    ]
    if limit:
        left = limit - t["total"]
        out.append(p(f"Belirlenen bütçe {tl(limit)}. Liste bütçenin {tl(abs(left))} {'altında' if left >= 0 else 'üstünde'}."))
    if done:
        out.append(p(f"{len(done)} kalem sipariş edildi ya da geldi, ödenen tutar {tl(paid, 2)}."))
    out += [
        h("Kategoriye göre"),
        cost_chart(s),
        table(["Kategori", *[TIER_NAMES[q] for q in s.totals]], [[c["name"], *[tl(q["by_category"][c["id"]]) for q in s.totals.values()]] for c in cats] + [["**Toplam**", *[f"**{tl(q['total'])}**" for q in s.totals.values()]]], "lrrr"),
        h("En pahalı kalemler"),
        table(["Kalem", "Ürün", "Adet", "Toplam", "Pay"], [[s.item(r["item"])["name"], option(s, r)["name"], str(num(r["qty"])), tl(r["total"], 2), f"%{num(100 * r['total'] / t['total'], 1)}"] for r in rows], "llrrr", widths=[23, 41, 8, 17, 11]),
        p(f"Bu {len(rows)} kalem toplamın %{num(100 * sum(r['total'] for r in rows) / t['total'])} kadarıdır. Bütçe daralırsa önce bunların seçeneklerine bakın.") if t["total"] else None,
        h("Yapılandırmalar arasındaki fark"),
        p("Üç yapılandırma aynı rover'ı kurar. Farklı ürün seçilen kalemler:"),
        table(["Kalem", *[TIER_NAMES[q] for q in s.every]], differences(s), widths=[19, 27, 27, 27]),
        h("Fiyatı olmayanlar"),
        bullets([f"{s.item(i)['name']}: {'satıcı sayfasında fiyat görülemedi' if option(s, next(r for r in s.lines if r['item'] == i))['offers'] else 'yerel hırdavat ya da kesim atölyesinden alınır'}." for i in t["missing"]]) if t["missing"] else p("Bütün kalemlerin fiyatı var."),
        p("Fiyatı olmayan kalem toplama eklenmez. Bu yüzden gerçek maliyet yukarıdaki toplamdan yüksek olacaktır.") if t["missing"] else None,
        h("Fiyatların kaynağı"),
        table(["Kaynak", "Tutar", "Anlamı"], [
            ["Satıcı sayfası", tl(src["dogrulandi"], 2), "Ürün sayfası açılıp okundu."],
            ["Elle girilen", tl(src["manuel"], 2), "Operatör girdi."],
            ["Arama kaydı", tl(src["arama"], 2), "Arama sonucunda görüldü, sayfada doğrulanmadı."],
            ["Dövizden çevrilen", tl(src["kur"], 2), "Girilen kurla hesaplandı."],
        ], "lrl", widths=[24, 22, 54]),
        h("Satıcılara göre"),
        seller_table(s),
        h("Satın alırken"),
        bullets([
            "Fiyatı ve stoku satıcı sayfasında denetleyin, platformda elle girin ya da yeniden denetletin.",
            "Tükenmiş görünen kalemlerde önce seçenek ürüne bakın.",
            "Kargo ücretini azaltmak için siparişleri yukarıdaki tabloya göre satıcıda toplayın.",
            "Batarya kargosu bazı satıcılarda ayrı kurala bağlıdır, siparişten önce sorun.",
        ]),
    ]
    return out
