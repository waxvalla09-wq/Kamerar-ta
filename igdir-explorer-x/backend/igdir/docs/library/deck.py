"""Yarışma sunumu. Ekranda sunum kipiyle gösterilir, PDF olarak 16:9 sayfalara yazılır."""

from __future__ import annotations

from typing import Any

from ...core.merak5 import CRITERIA, CRITERION_NAMES, PROFILES
from ...core.text import num
from .. import art
from ..blocks import Block, bars, figure, table
from ..source import TIER_NAMES, Source, data, minutes, tl
from .common import SLOGAN, outer
from .engine import example_plan
from .intro import FAR_KM, NEAR_KM, flow_drawing, light_minutes
from .stock import cost_chart


def slide(title: str, text: str = "", points: list[str] | None = None, visual: Block | None = None, stats: list[tuple[str, str, str]] | None = None, note: str = "", layout: str = "split", shift: float = 0) -> dict[str, Any]:
    """`layout`: cover, split (solda metin, sağda görsel) ya da full (görsel bütün genişlikte)."""
    return {"layout": layout, "title": title, "text": text, "points": points or [], "visual": visual, "stats": stats or [], "note": note, "shift": shift}


def build(s: Source) -> list[dict[str, Any]]:
    z, q, w = s.sizing, s.identity, s.wiring
    lo, hi = light_minutes()
    a, b, c = outer(s)
    rows = {r["strategy"]: r for r in s.bench["result"]["strategies"]}
    m = rows["merak5"]
    ex = data("example_mission")
    done = s.trials["missions"]
    total = s.totals[s.tier]
    who = " · ".join(x for x in (q["team"], q["school"], q["event"]) if x)
    near = "En yakın hedefe gitmekle arasında anlamlı fark yok." if not rows["nearest"]["significant"] else f"En yakın hedefe gitmekten %{num(rows['nearest']['gain_pct'])} fazla."
    hero = figure("hero-genis.jpg", "Rover Mars benzeri arazide")
    return [x for x in [
        slide("İĞDIR-EXPLORER X", "Nereye gideceğine kendisi karar veren keşif aracı", [who or SLOGAN], hero, layout="cover") if hero else slide("İĞDIR-EXPLORER X", "Nereye gideceğine kendisi karar veren keşif aracı", [who] if who else []),
        slide("Uzaktaki araç her adımı soramaz", "Mars'a giden komut ışık hızıyla bile dakikalar sürer. Araç beklemek yerine karar vermeli, kararını da açıklamalıdır.", stats=[
            (f"{num(NEAR_KM / 1e6)} - {num(FAR_KM / 1e6)}", "milyon km", "Mars'ın Dünya'ya uzaklığı"), (f"{num(lo)} - {num(hi)}", "dk", "Komutun tek yönde yolculuğu"), (f"{num(2 * lo)} - {num(2 * hi)}", "dk", "Bir sorunun yanıtı")],
            points=["Engelden kaçmak yetmez: hangi hedefin gitmeye değdiği de seçilmelidir.", "Enerji ve süre sınırlıdır, dönüşe pay kalmalıdır.", "Her gözlem beklentiyi değiştirir, karar yenilenir."]),
        slide("Bir görev altı adımda yürür", visual=flow_drawing(), layout="full", note="Aynı karar kodu simülasyonda, Gazebo'da ve rover'da çalışır."),
        slide("Rover", visual=figure("govde.jpg", "Rover'ın 3B modeli"), points=[
            f"{a * 1000:.0f} x {b * 1000:.0f} x {c * 1000:.0f} mm, {num(z['mass_kg'], 1)} kg", "6 teker, 6 motor, rocker-bogie", f"{num(z['endurance_h'], 1)} saat, {num(z['range_km'], 1)} km", "5 eklemli kol, 6 numune tüpü", "LiDAR, stereo, 3 kamera, 4 ultrasonik, IMU, GNSS"], note="Kütle, süre ve menzil hesaptır. Rover henüz üretilmedi."),
        slide("Altı teker her zaman yerde", "Rocker-bogie kollar ve güvertedeki çubuk gövdeyi altı tekerin ortalamasında tutar.", ["Bir teker engele çıkınca gövde bunun altıda biri kadar yükselir.", f"20° eğimde teker başına {num(z['torque_per_wheel_kgcm'], 1)} kg·cm gerekir, motorun durma torku bunun {num(z['stall_margin'], 1)} katıdır.", "Gazebo'da 6 cm basamağı aştı, 8 cm'yi aşamadı."], figure("patlatilmis.jpg", "Rover'ın patlatılmış görünümü"), note="3B modelin patlatılmış görünümü."),
        slide("Durdurma, yazılıma bağlı değil", "Acil durdurma düğmesi motor ve servo gücünü röleyle keser. Bilgisayar açık kalır.", visual=art.power(w), layout="full",
              note=f"{len(w['wires'])} tel, seçilen ürünlerin belgelerine göre planlandı. {len(w['checks'])} elektrik denetiminin {w['summary']['ok']} tanesi uygun, {w['summary']['warn'] + w['summary']['unknown']} konu ölçüm ya da belge bekliyor."),
        slide("Aynı kod, üç ortam", "Karar, planlama ve kol hesabı tek pakettedir. Simülasyon, Gazebo ve rover aynı paketi çağırır.", visual=art.stack(s.software["layers"], s.software["modules"]), layout="full"),
        slide("MERAK-5 nasıl karar verir", "Her hedef altı ölçütle puanlanır. Dönüşe enerji bırakmayan ya da riski yüksek olan elenir. Sonra kalan bütçeyle en iyi hedef sırası aranır.", [
            "Bilimsel değer: beklenen değer ve yenilik", "Bilinmeyen alan: yolda ilk kez görülecek yer", "Risk: yol boyunca olay olasılığı", "Enerji ve süre: numune ve dönüş içinde", "Hafıza: önceki ziyaretler ve başarısızlıklar"],
            bars("Dengeli profilin ağırlıkları", [CRITERION_NAMES[k] for k in CRITERIA], [100 * PROFILES["dengeli"]["weights"][k] for k in CRITERIA], "%", 0)),
        slide("Her kararın gerekçesi var", ex["decisions"][0]["explanation"][0], [ex["decisions"][0]["explanation"][1], ex["decisions"][0]["explanation"][-1]], example_plan(ex, ex["decisions"][0]), note=f"Örnek görev, {ex['seed']} tohumlu arazi, simülasyon."),
        slide("Karşılaştırma: 40 arazi, dört yöntem", f"En yüksek değerli hedefe gitmekten %{num(rows['science']['gain_pct'])}, rastgele seçimden %{num(rows['random']['gain_pct'])} fazla bilimsel değer. {near}", [f"Görevlerin {'hepsinde' if m['return_rate'] == 1 else '%' + num(100 * m['return_rate']) + ' kadarında'} üsse döndü.", "Aynı arazi, aynı rota planlayıcı, aynı bütçe."],
              bars("Görev başına bilimsel değer", [r["name"] for r in rows.values()], [r["value"] for r in rows.values()], "", 2, errors=[r["value_ci"] for r in rows.values()]), note="Simülasyon. İnce çizgi %95 güven aralığıdır."),
        slide("Gazebo'da tam görev", "Rover haritasını çıkardı, hedeflerini seçti, numuneleri aldı ve başlangıca döndü. Durdurulan görev kaldığı yerden sürdü.", visual=table(["Görev", "Numune", "Süre", "Yol", "Enerji"], [[r["name"], r["samples"], minutes(r["time_s"]), f"{num(r['distance_m'], 1)} m", f"{num(r['energy_wh'], 2)} Wh"] for r in done], "lrrrr"),
              points=["Kutuların haritadaki yer hatası 3 - 4 cm", "Beklenmeyen engelde 0,1 - 0,2 saniyede durdu", "Operatör araya girince hedef iptal oldu"], note="Numuneyi tutma Gazebo'da geometriyle hesaplandı. Gerçek rover'da denenmedi."),
        slide("Dijital ikiz", "Platform rover'ı tasarımdan göreve kadar tek yerden yönetir.", ["3B laboratuvar, kamera merkezi ve simülasyon", "Malzeme, şema ve 16 adımlık üretim kılavuzu", "Rover bağlanınca aynı ekran gerçek ölçümü gösterir", "Gelmeyen ölçüm simülasyonla doldurulmaz"], figure("ekran-simulasyon.jpg", "Simülasyon sayfası")),
        slide("Birbirinden bağımsız durdurma yolları", visual=table(["Katman", "Ne zaman", "Ölçülen"], [
            ["Acil durdurma düğmesi", "Basılınca ya da teli kopunca", "Donanım, denenmedi"], ["Kontrol kartı", "0,5 saniye komut gelmezse", "Birim testi"], ["Yazılımsal durdurma", "Ekrandan, telsizden", "0,18 s, sanal kart"],
            ["Çarpışma denetçisi", "Yakına engel girince", "0,1 - 0,2 s, Gazebo"], ["Bağlantı denetimi", "Platform 5 saniye susarsa", "4,7 s, Gazebo"]], widths=[34, 38, 28]), layout="full"),
        slide(f"Maliyet: {tl(total['total'])}", f"{TIER_NAMES[s.tier]} yapılandırma, {total['count']} kalem, KDV dahil.", [f"{TIER_NAMES[k]}: {tl(v['total'])}" for k, v in s.totals.items() if k != s.tier] + ([f"{len(total['missing'])} kalemin fiyatı bulunamadı, toplama girmedi."] if total["missing"] else []), cost_chart(s), note=s.price_note),
        slide("Bugün ve sonrası", visual=table(["Hazır", "Sırada"], [
            ["Mekanik tasarım, baskı ve kesim dosyaları", "Fiyat doğrulama ve satın alma"], ["Elektrik planı ve şemalar", "Kesim, baskı ve montaj"], ["Simülasyon ve MERAK-5", "Kart yazılımının gerçek kartta denenmesi"], ["ROS 2 yazılımı, Gazebo'da", "Sehpada ve yerde ilk hareket"], ["Malzeme listesi ve üretim kılavuzu", "Otonom navigasyon ve tam görev"]], widths=[50, 50]), layout="full"),
    ] if x]
