"""Mekanik tasarım."""

from __future__ import annotations

from ...core.text import num, number
from .. import art
from ..blocks import Block, bars, bullets, facts, figure, h, note, p, table
from ..source import Source
from .common import outer, torque_rows


def print_table(s: Source) -> Block:
    """Listedeki ürünlerle basılması gereken kalemler"""
    rows = []
    for e in s.prints["entries"]:
        on = [q for q in e["pieces"] if q["needed"]]
        if on:
            rows.append([e["name"], str(len(on)), str(sum(q["qty"] for q in on)), e["material"], number(e["grams"], 0), f"{e['step_no']}. {e['step_title']}"])
    t = s.prints["totals"]
    rows.append(["Toplam", str(t["files"]), str(t["copies"]), "", number(sum(t["grams"].values()), 0), ""])
    return table(["Kalem", "Dosya", "Parça", "Malzeme", "Filaman (g)", "Adım"], rows, "lrrlrl", widths=[34, 9, 9, 12, 13, 23], caption=f"Filaman miktarı {s.prints['slicer']} sonucudur, değiştirilen ölçülerde hacimden hesaplanır.")


def print_text(s: Source) -> str:
    t = s.prints["totals"]
    grams = ", ".join(f"{num(v / 1000, 1)} kg {k}" for k, v in t["grams"].items())
    return (
        f"Parçalar {s.prints['bed_mm']:.0f} x {s.prints['bed_mm']:.0f} mm tablaya sığacak biçimde bölündü ve destek gerektirmez. {num(s.prints['layer_mm'], 1)} mm katmanla {grams} filaman gider. "
        f"Tek yazıcının süresi yaklaşık {number(t['minutes'] / 60, 0)} saattir."
    )


def print_note(s: Source) -> Block:
    todo = sum(d["status"] == "olc" for g in s.prints["groups"] for d in g["dims"])
    open_ = f"{todo} ürün ölçüsü belgede bulunamadı, varsayılan değerle çizildi: basmadan önce ürün kumpasla ölçülmelidir. " if todo else ""
    return note(f"STL, 3MF ve DXF dosyaları platformun Baskı parçaları sayfasından indirilir ve listedeki ürünlere göre üretilir. {open_}Dosyalar dilimleyicide ve montaj denetiminde sınandı, hiçbiri basılıp denenmedi.", "warning", "Dosyalar")


def screw_table(s: Source) -> Block:
    rows = [[q["size"].replace(" x ", "x"), str(q["qty"]), str(q["nuts"]) if q["nuts"] else "—"] for q in s.prints["screws"]]
    return table(["Cıvata", "Adet", "Somun"], rows, "lrr", caption="Baskı parçalarının cıvataları. Sigma profilin köşe, plaka ve güverte cıvataları (M5x8) ayrıdır.")


def mass_table(s: Source) -> Block:
    rows = [[m["item"], num(m["kg"], 1), m.get("note", "")] for m in s.spec["mass_budget"]]
    return table(["Bölüm", "kg", "Dayanak"], rows, "lrl", widths=[30, 8, 62])


def torque_table(s: Source) -> Block:
    return table(["Zemin", "Toplam kuvvet", "Teker başına tork", "Kullanım"], torque_rows(s), "lrrl")


def joint_table(s: Source) -> Block:
    t = s.torques
    big, mid = (s.product("servo_buyuk") or {}).get("props", {}), (s.product("servo_orta") or {}).get("props", {})
    b, m = big.get("stall_kgcm"), mid.get("stall_kgcm")
    need = {"j1": (t["yaw"], m, 1), "j2": (t["shoulder"], b, 2), "j3": (t["elbow"], b, 1), "j4": (t["wrist"], m, 1)}
    rows = []
    for j in s.spec["arm"]["joints"]:
        want, have, count = need.get(j["id"], (None, None, 1))
        rows.append([j["name"], f"{j['min']}° - {j['max']}°", f"{num(want)} kg·cm" if want else "—", f"{num(have * count)} kg·cm" if have else "—", f"{num(have * count / want, 1)} kat" if want and have else "—"])
    return table(["Eklem", "Aralık", "Gereken tork", "Servo torku", "Pay"], rows, "lrrrr", caption="Gereken tork, kol yatayda tam açık ve 150 g yük varken hesaplandı. Servo torku ürünün yayımlanan değeridir, omuzda iki servonun toplamıdır.")


def build(s: Source) -> list[Block | None]:
    g, z, ch = s.spec["geometry"], s.sizing, s.spec["geometry"]["chassis"]
    a, b, c = outer(s)
    budget = s.spec["mass_budget"]
    d = g["suspension"]
    return [
        h("Tasarım özeti"),
        p("Rover, gövdesini altı tekerin ortalamasında taşıyan rocker-bogie süspansiyonla kurulur. Bütün yükü 20 x 20 mm sigma profilden bir iskelet taşır, baskı parçalar yalnız bağlantı ve kapak görevi görür."),
        facts([
            ("Dış ölçü", f"{a * 1000:.0f} x {b * 1000:.0f} x {c * 1000:.0f} mm, kol katlı"),
            ("Dingil aralığı ve iz", f"2 x {g['wheel_x']['front'] * 1000:.0f} mm, {g['track'] * 1000:.0f} mm"),
            ("Teker", f"Ø{s.spec['wheel']['radius'] * 2000:.0f} x {s.spec['wheel']['width'] * 1000:.0f} mm, PETG jant ve TPU lastik"),
            ("Gövde altı boşluk", f"{g['body']['bottom'] * 1000:.0f} mm"),
            ("Kütle", f"{num(z['mass_kg'], 1)} kg (hesap)"),
        ]),
        note("Ölçüler `rover_spec.json` dosyasındadır. 3B model, simülasyon, URDF, kesim listesi ve bu belge aynı dosyadan okur, biri değişince hepsi değişir.", "info", "Tek kaynak"),
        h("Görünüşler"),
        art.side_view("Kol yatay ve tam açık çizilmiştir. Yolculukta güverteye katlanır."),
        art.front_view(),
        art.top_view(),
        figure("patlatilmis.jpg", "Rover'ın parçalarına ayrılmış 3B görünümü", "Patlatılmış görünüm. Parçaların tek tek incelenmesi Rover laboratuvarı sayfasındadır."),
        h("Kütle bütçesi"),
        bars("Kütle dağılımı", [m["item"] for m in budget], [m["kg"] for m in budget], "kg", 1),
        mass_table(s),
        p(f"Toplam {num(sum(m['kg'] for m in budget), 1)} kg. Baskı parçaların kütlesi dilimleyiciden, ötekiler ürün kütlelerinden ve hacimlerden hesaplandı. Montajdan sonra tartılıp ölçü dosyası güncellenmelidir: motor torku, enerji ve kol hesapları bu değere bağlıdır."),
        h("Şasi"),
        p(f"İskelet {ch['rail'] * 1000:.0f} mm boy profili, {ch['cross'] * 1000:.0f} mm ara profil ve {ch['post'] * 1000:.0f} mm dikmeden oluşan on iki parçadır. Dış ölçüsü 500 x 336 x 162 mm'dir. Köşelerde 16 köşebent ve M5 T-somun kullanılır."),
        art.cutting(s.cutting, f"Testere payı {s.cutting['kerf_mm']} mm. Dört sigma çubuk ve üç kutu profil yeterlidir."),
        table(["Plaka", "Ölçü (mm)", "Adet"], [[q["name"], f"{q['size_mm'][0]} x {q['size_mm'][1]} x {q['thick_mm']}", str(q["count"])] for q in s.cutting["plates"]], "llr"),
        p("Plakaların lazer kesim çizimleri (DXF) platformdadır. Delikler baskı parçalarla aynı modelden gelir, elektronik kartların delikleri montajda yerinde açılır."),
        h("Süspansiyon"),
        p("Her yanda ön tekeri taşıyan rocker kolu ana milin, orta ve arka tekeri taşıyan bogie kolu rocker'ın arka ucundaki milin çevresinde döner. Altı teker de yere basar."),
        p(f"Güvertedeki {d['differential'] * 1000:.0f} mm'lik diferansiyel çubuğu iki rocker'ı bağlar. Bir yan kalkınca öteki aynı açıyla iner, gövde iki açının ortalamasında kalır. Çubuk M8 cıvatada döner, uçlarındaki M6 küresel mafsallar {d['link'] * 1000:.0f} mm'lik bağlantılarla rocker'lara iner."),
        facts([
            ("Rocker mili", f"Ø12 x {ch['shaft'] * 1000:.0f} mm çelik, iki SHF12 tutucuyla mil plakalarına bağlı, yerden {g['rocker_pivot']['z'] * 1000:.0f} mm"),
            ("Bogie mili", f"Ø12 x 90 mm, yerden {g['bogie_pivot']['z'] * 1000:.0f} mm, ana milin {-g['bogie_pivot']['x'] * 1000:.0f} mm arkasında"),
            ("Kollar", "20 x 20 x 1,5 mm alüminyum kutu profil, PETG düğümler"),
        ]),
        h("Motor ve eğim"),
        torque_table(s),
        p(f"Seçilen motorun durma torku 34 kg·cm, üreticinin sürekli yük sınırı 10 kg·cm'dir. 20° eğimde teker başına {num(z['torque_per_wheel_kgcm'], 1)} kg·cm gerekir: motor bunu {num(z['stall_margin'], 1)} kat payla verebilir ama sürekli taşıyamaz. Bu yüzden **{s.safe_slope}° üstündeki eğim yalnız kısa süreli çıkılır**."),
        note("Basamak aşma sınırı kanıtlanmadı. Gazebo'daki rover pürüzsüz tekerle 6 cm basamağı aştı, 8 ve 10 cm'yi aşamadı. 12 cm bir tasarım hedefidir. Navigasyon 6 cm üstünü engel sayar. Gerçek sınır kılavuzun 14. adımında ölçülür.", "warning", "Basamak"),
        h("Robotik kol"),
        joint_table(s),
        art.reach("Kolun yan düzlemde ulaştığı noktalar, eklem sınırları içinde. Turuncu çizgi numune alma duruşudur."),
        p("Tutucu 0 - 70 mm açılır. Numune, rover merkezinden yaklaşık 56 cm ileride alınır. Matkap tutucunun yanındadır, delme sırasında rover hedefe birkaç santimetre daha yaklaşır."),
        h("Numune sistemi"),
        p(f"Karusel altı tüpü {g['carousel']['tube_radius'] * 1000:.0f} mm yarıçapta taşır ve 60° adımlarla döner. Tüplerin dış çapı {g['carousel']['tube']['outer'] * 1000:.0f} mm, iç çapı {g['carousel']['tube']['inner'] * 1000:.0f} mm, boyu {g['carousel']['tube']['height'] * 1000:.0f} mm'dir."),
        h("Baskı parçaları"),
        p(print_text(s)),
        print_table(s),
        print_note(s),
        screw_table(s),
        h("Açık konular"),
        bullets([
            "Kütle ve ağırlık merkezi tartımla doğrulanmadı.",
            "Süspansiyon kollarının ve baskı düğümlerin dayanımı için sonlu eleman çözümü yapılmadı. Deneme yükleri kılavuzdadır.",
            "Lastik tırnaklarının gerçek zemindeki tutuşu ölçülmedi.",
            "Rover'ın su ve toz geçirmezliği yoktur.",
        ]),
    ]

