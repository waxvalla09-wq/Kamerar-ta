"""Proje tanıtım dosyası."""

from __future__ import annotations

from ...core.text import num
from .. import art
from ..blocks import Block, bars, bullets, facts, figure, h, p, table
from ..source import Source
from .common import honest, rover_facts, status_table, tier_table

#: Işığın Mars ile Dünya arasındaki yolu: en yakın 54,6, en uzak 401 milyon km
NEAR_KM, FAR_KM, LIGHT_KM_S = 54.6e6, 401e6, 299_792.458

PAGES = [
    ["Komuta merkezi", "Rover'ın durumu, 3B görünümü, uyarılar ve etkin görev."],
    ["Rover laboratuvarı", "Parça parça incelenen 3B model. Patlatılmış görünüm, teker, kol ve kamera denemesi."],
    ["Kamera merkezi", "Ön, kol ve panorama kameraları. Simülasyonda sahneden, gerçekte USB kameradan ya da rover'dan gelir."],
    ["Simülasyon", "Üretilen Mars benzeri arazide sürüş, sensörler, harita ve otonom görev."],
    ["MERAK-5", "Kararın puanları, gerekçesi, hafızası ve yöntemlerin karşılaştırması."],
    ["Malzeme ve satın alma", "Türkiye satıcılarından ürünler, üç yapılandırma, bütçe ve satın alma takibi."],
    ["Üretim kılavuzu", "16 adım: parça, alet, montaj yeri, bağlantı şeması, test ve güvenlik."],
    ["Baskı parçaları", "Parçaların STL ve 3MF, metal plakaların DXF dosyaları. Ölçü ya da ürün değişince yeniden üretilir."],
    ["Yazılım merkezi", "10 modülün kaynağı, kurulumu ve sanal denemesi. Rover'ı süren betikler."],
    ["Canlı operasyon", "ROS 2 ile bağlanan rover'ın ölçümleri, kameraları ve görevi."],
    ["Belgeler", "Bu belge ve öteki raporlar. Proje değiştikçe yeniden üretilir, PDF olarak indirilir."],
    ["Sistem", "Parola, oturumlar, denetim kaydı, bağlantı ayarları ve sunucunun durumu."],
]

FLOW = [
    ("Hedefler", "Yörünge verisi ya da operatör, incelenecek noktaları ve beklenen değerlerini verir."),
    ("Karar", "MERAK-5 hedefleri puanlar. Dönüşe enerji bırakmayanı eler, en iyisini seçer."),
    ("Sürüş", "Nav2 yolu çizer. LiDAR, stereo ve ultrasonik engelden korur."),
    ("Numune", "Kamera taşın yerini ölçer, kol taşı alıp karuseldeki tüpe bırakır."),
    ("Öğrenme", "Sonuç hafızaya girer. Aynı türdeki öteki hedeflerin beklentisi değişir."),
    ("Dönüş", "Kalan hedefler bitince ya da pay azalınca rover üsse döner ve rapor yazılır."),
]


def flow_drawing(caption: str = "") -> Block:
    return art.pipeline(FLOW, "Bir görev nasıl geçer", caption)


def bench_chart(s: Source, caption: str = "") -> Block:
    rows = s.bench["result"]["strategies"]
    return bars("Görev başına toplanan bilimsel değer", [r["name"] for r in rows], [r["value"] for r in rows], "", 2, errors=[r["value_ci"] for r in rows], caption=caption)


def bench_text(s: Source) -> str:
    q = {r["strategy"]: r for r in s.bench["result"]["strategies"]}
    m, a, b, c = q["merak5"], q["nearest"], q["science"], q["random"]
    near = (
        f"En yakın hedefe gitme yöntemine göre farkı ise {num(a['gain'], 2)} ± {num(a['gain_ci'], 2)}: **bu fark istatistiksel olarak anlamlı değildir**, iki yöntem bu arazilerde başa baştır."
        if not a["significant"] else f"En yakın hedefe gitme yönteminden %{num(a['gain_pct'])} fazla değer topladı."
    )
    return f"MERAK-5 aynı {m['runs']} arazide, en yüksek değerli hedefe giden yöntemden %{num(b['gain_pct'])}, rastgele seçimden %{num(c['gain_pct'])} fazla bilimsel değer topladı. {near}"


def light_minutes() -> tuple[float, float]:
    return NEAR_KM / LIGHT_KM_S / 60, FAR_KM / LIGHT_KM_S / 60


def build(s: Source) -> list[Block | None]:
    lo, hi = light_minutes()
    return [
        h("Amaç"),
        p("İĞDIR-EXPLORER X, **nereye gideceğine kendisi karar veren** altı tekerlekli bir keşif aracı ve onu tasarımdan göreve kadar yöneten platformdur."),
        p(f"Dünya ile Mars arasındaki uzaklık 55 ile 401 milyon km arasında değişir. Işık bu yolu {num(lo)} ile {num(hi)} dakikada alır, bir sorunun yanıtı {num(2 * lo)} ile {num(2 * hi)} dakika sonra gelir. Böyle bir araç adım adım uzaktan sürülemez."),
        p("Engelden kaçması da yetmez. Enerjisi ve süresi sınırlı olduğu için hangi hedefin gitmeye değdiğini, hangisinin riskli ya da uzak olduğunu araç kendisi tartmalıdır. Proje bu kararı MERAK-5 adlı motora verir ve motorun her kararını gerekçesiyle gösterir."),
        h("Rover"),
        figure("govde.jpg", "Rover'ın önden ve yandan görünümü", "3B model. Bütün ölçüler tasarım dosyasından okunur."),
        facts(rover_facts(s)),
        honest(s),
        h("Bir görev"),
        flow_drawing(),
        p("Aynı görev üç ortamda yürür: platformun kendi simülasyonunda, Gazebo'daki rover'da ve gerçek rover'da. Karar motoru ve görev kuralları üçünde de aynı koddur."),
        h("MERAK-5"),
        p("MERAK-5 altı ölçüte bakar: bilimsel değer, bilinmeyen alan, engel riski, enerji, süre ve keşif hafızası. Bir hedefin yalnız kendi puanını değil, arkasından hangi hedeflere sıra kalacağını da hesaplar."),
        bench_chart(s, "40 rastgele arazi, 8 Wh enerji ve 20 dakika süre sınırı, simülasyon. İnce çizgi %95 güven aralığıdır."),
        p(bench_text(s)),
        h("Platform"),
        p("Platform tarayıcıda çalışır. Rover bağlı değilken simülasyonu gösterir ve ekranda bunu her zaman yazar. Rover bağlanınca aynı ekranlar gerçek ölçümü gösterir, gelmeyen ölçümün yerine simülasyon değeri konmaz."),
        figure("ekran-simulasyon.jpg", "Simülasyon sayfasının ekran görüntüsü", "Simülasyon sayfası: arazi, rover, rota ve sensörler."),
        table(["Sayfa", "Ne işe yarar"], PAGES, widths=[26, 74]),
        h("Projenin durumu"),
        status_table(s),
        h("Maliyet"),
        tier_table(s),
        h("Sıradaki işler"),
        bullets([
            "Satın almadan önce fiyat ve stokların satıcı sayfasında doğrulanması.",
            "Parçaların alınması, kesim ve baskı. Kılavuzun 1 - 4. adımları.",
            "Elektronik, güç ve sensörlerin montajı. Her adımın sonundaki test geçilmeden sonrakine geçilmez.",
            "Kart yazılımının gerçek kartta denenmesi, kalibrasyon.",
            "Tekerler havada, sonra yerde ilk hareket. Ardından otonom navigasyon ve tam görev.",
        ], ordered=True),
    ]
