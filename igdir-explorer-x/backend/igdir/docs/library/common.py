"""Birden çok belgede geçen bölümler."""

from __future__ import annotations

import re
from itertools import zip_longest

from ...core.energy import rolling_force
from ...core.text import num
from ..blocks import Block, note, table
from ..source import CONT_KGCM, TIER_NAMES, Source, tl

SLOGAN = "Beyond Navigation. Towards Autonomous Discovery."


def share(v: float, digits: int = 0) -> str:
    """0..1 arası oranı yüzde yazar."""
    return f"%{num(v * 100, digits)}"


def outer(s: Source) -> tuple[float, float, float]:
    """Rover'ın uzunluğu, genişliği ve yüksekliği (m), kol katlı."""
    g, w = s.spec["geometry"], s.spec["wheel"]
    return g["wheel_x"]["front"] - g["wheel_x"]["rear"] + 2 * w["radius"], g["track"] + w["width"], g["mast"]["head_z"] + 0.045


def rover_facts(s: Source) -> list[tuple[str, str]]:
    """Rover'ın özellikleri: ad ve değer."""
    a, b, c = outer(s)
    z, lim, bat, sen = s.sizing, s.spec["limits"], s.spec["battery"], s.spec["sensors"]
    links = s.spec["arm"]["links"]
    return [
        ("Ölçü", f"{a * 1000:.0f} x {b * 1000:.0f} x {c * 1000:.0f} mm (uzunluk, genişlik, yükseklik)"),
        ("Kütle", f"{num(z['mass_kg'], 1)} kg, %10 pay içinde (hesap)"),
        ("Hareket", "6 teker, 6 motor, rocker-bogie süspansiyon"),
        ("Hız", f"en çok {num(lim['max_speed'], 1)} m/s"),
        ("Eğim", f"en çok {lim['max_slope_deg']}°, {s.safe_slope}° üstü kısa süreli"),
        ("Engel", f"{num(lim['nav_step'] * 100)} cm basamağı aşar (Gazebo). Daha yükseğin çevresinden dolaşır."),
        ("Batarya", f"{bat['chemistry']}, {num(bat['nominal_v'], 1)} V, {num(bat['capacity_ah'])} Ah"),
        ("Çalışma süresi", f"{num(z['endurance_h'], 1)} saat, {num(z['range_km'], 1)} km (düz zemin, hesap)"),
        ("Robotik kol", f"5 eklem, omuzdan uca {(links['upper'] + links['fore'] + links['wrist']) * 1000:.0f} mm, 150 g yük"),
        ("Numune", "tutucu, küçük matkap ve 6 tüplü karusel"),
        ("Algılama", f"LiDAR ({num(sen['lidar']['range'])} m), stereo direk kamerası, ön ve kol kamerası, {sen['ultrasonic']['count']} ultrasonik, IMU, GNSS"),
        ("Bilgisayar", f"{s.product_name('ana_bilgisayar')}, iki ESP32-S3 kartı"),
        ("Haberleşme", "5 GHz Wi-Fi ve yedek 433 MHz telsiz"),
    ]


def unmeasured(s: Source) -> int:
    """Belgesi bulunamayan, ürün gelince kumpasla ölçülecek baskı ölçüleri"""
    return sum(d["status"] == "olc" for g in s.prints["groups"] for d in g["dims"])


def status_rows(s: Source) -> list[list[str]]:
    """Projenin parçaları ve bugünkü durumları."""
    n = s.wiring["summary"]
    t = s.totals[s.tier]
    ok = t["by_source"]["dogrulandi"] + t["by_source"]["manuel"]
    price = "Doğrulandı" if t["total"] and ok / t["total"] > 0.97 else "Fiyatlar doğrulanmadı" if ok <= 0 else "Fiyatlar kısmen doğrulandı"
    unsure = f", {n['warn'] + n['unknown']} konuda ölçüm gerekiyor" if n["warn"] + n["unknown"] else ""
    return [
        ["Mekanik tasarım ve 3B model", "Tamam", "Ölçüler tek dosyadan okunur. 3B model, simülasyon ve URDF aynı ölçüyü kullanır."],
        ["Baskı ve kesim dosyaları", "Hazır, basılmadı", f"{s.prints['totals']['files']} baskı dosyası, {len(s.prints['plates'])} levha çizimi. {unmeasured(s)} ürün ölçüsü elde doğrulanacak."],
        ["Elektrik tasarımı", "Tamam", f"{len(s.wiring['wires'])} telin planı ve {len(s.wiring['checks'])} denetim: {n['ok']} uygun{unsure}."],
        ["Malzeme araştırması", price, f"{len(s.catalog['items'])} kalem, {len(s.catalog['sellers'])} satıcı."],
        ["Simülasyon ve MERAK-5", "Çalışıyor", "40 rastgele arazide üç yöntemle karşılaştırıldı."],
        ["ROS 2 yazılımı", "Gazebo'da çalışıyor", f"{len(s.trials['missions'])} otonom görev tamamlandı."],
        ["Kart yazılımı", "Derlendi", "16 birim testi geçti. Gerçek kartta denenmedi."],
        ["Üretim ve montaj", "Başlamadı", "16 adımlık kılavuz hazır."],
        ["Saha denemesi", "Yapılmadı", "Deneme planı kılavuzun 14, 15 ve 16. adımındadır."],
    ]


def status_table(s: Source) -> Block:
    return table(["İş", "Durum", "Dayanak"], status_rows(s), widths=[27, 21, 52])


def honest(s: Source) -> Block:
    return note("Rover henüz üretilmedi. Bu belgedeki kütle, akım, süre ve eğim değerleri hesaptır. Hareket ve görev sonuçları simülasyondan ya da Gazebo'dan gelir, yanında yazılıdır.", "info", "Sayıların kaynağı")


def tier_table(s: Source) -> Block:
    rows = []
    for t, q in s.totals.items():
        rows.append([TIER_NAMES[t] + (" (seçili)" if t == s.tier else ""), str(q["count"]), tl(q["total"]), str(len(q["missing"])), str(len(q["out_of_stock"]))])
    return table(["Yapılandırma", "Kalem", "Toplam, KDV dahil", "Fiyatı olmayan", "Tükenmiş görünen"], rows, "lrrrr", caption=s.price_note)


def torque_rows(s: Source) -> list[list[str]]:
    """Eğime göre teker başına gereken tork."""
    import math

    out = []
    for deg, crr, name in ((0, 0.11, "Düz zemin"), (0, 0.21, "Düz zemin, gevşek kum"), (s.safe_slope, 0.15, f"{s.safe_slope}° eğim"), (20, 0.15, "20° eğim")):
        f = rolling_force(crr, math.radians(deg), 9.81)
        kg = f * s.spec["wheel"]["radius"] / 6 / 0.0980665
        out.append([name, f"{num(f, 1)} N", f"{num(kg, 1)} kg·cm", "sürekli" if round(kg, 1) <= CONT_KGCM else "kısa süreli"])
    return out


def identity_rows(s: Source) -> list[tuple[str, str]]:
    """Kapakta görünen takım bilgileri. Girilmeyen alan yazılmaz."""
    q = s.identity
    return [(k, q[id]) for k, id in (("Takım", "team"), ("Kurum", "school"), ("Danışman", "advisor"), ("Etkinlik", "event")) if q[id]]


def product_links(s: Source) -> dict[str, str]:
    """Bağlantı planında kullanılan ürün belgeleri: adres ve ad."""
    out: dict[str, str] = {}
    for d in s.wiring["devices"]:
        if d["source"]:
            name, label = re.sub(r" \d$", "", d["name"]), d["source"]["label"]
            out.setdefault(d["source"]["url"], label if name.split()[0].lower() in label.lower() else f"{name}: {label}")
    return out


def references(s: Source) -> Block:
    """Projede kullanılan belgelerin bağlantıları: solda yazılım, sağdaki iki sütunda ürünler."""
    soft: dict[str, str] = {}
    for m in s.software["modules"]:
        for d in m["docs"]:
            soft.setdefault(d["url"], d["title"])
    parts = product_links(s)
    for st in s.steps:
        for d in st["docs"]:
            if d["url"] not in soft:
                parts.setdefault(d["url"], d["label"])
    col = lambda q: [f"[{text}]({url})" for url, text in sorted(q.items(), key=lambda x: x[1].lower())]
    a, b = col(soft), col(parts)
    n = (len(b) + 1) // 2
    return table(["Yazılım", "Ürün ve montaj", ""], [list(r) for r in zip_longest(a, b[:n], b[n:], fillvalue="")], widths=[32, 34, 34])
