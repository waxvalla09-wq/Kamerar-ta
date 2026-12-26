"""Ön tasarım raporu."""

from __future__ import annotations

from ...core.text import num
from .. import art
from ..blocks import Block, bullets, facts, figure, h, note, p, table
from ..source import Source, tl
from .common import honest, references, rover_facts, status_table, tier_table
from .engine import bench_table
from .hazard import risk_table, top_risks
from .intro import bench_chart, bench_text, flow_drawing, light_minutes
from .mechanic import joint_table, torque_table
from .proof import mission_table
from .stock import cost_chart
from .system import SAFETY

def needs(s: Source) -> list[list[str]]:
    """Gereksinim, tasarım değeri, dayanak ve durum."""
    lim, z = s.spec["limits"], s.sizing
    drop = next((c["have"] for c in s.wiring["checks"] if c["id"] == "dusum"), "")
    return [
        ["G1", "Altı teker engebeli zeminde yere basmalı", "rocker-bogie, 6 motor", "Gazebo'da denendi"],
        ["G2", "Yük altında düz zeminde 0,5 m/s", f"{num(lim['max_speed'], 1)} m/s", "Hesap, Gazebo"],
        ["G3", "6 cm basamak aşılmalı", "6 cm aşıldı, 8 cm aşılamadı", "Gazebo"],
        ["G4", f"{lim['max_slope_deg']}° eğim kısa süreli çıkılmalı", f"{num(z['stall_margin'], 1)} kat durma torku payı", "Hesap"],
        ["G5", "En az 1 saat çalışmalı", f"{num(z['endurance_h'], 1)} saat", "Hesap"],
        ["G6", "Haritayı kendisi çıkarmalı", "3 - 4 cm yer hatası", "Gazebo"],
        ["G7", "Engelin önünde kendiliğinden durmalı", "0,1 - 0,2 s", "Gazebo"],
        ["G8", "Hedefi kendisi seçmeli ve gerekçesini vermeli", "MERAK-5", "40 arazi, simülasyon"],
        ["G9", "Numune alıp ayrı tüplerde saklamalı", "6 tüp, 25 mm taş", "Gazebo, tutma geometrik"],
        ["G10", "Başlangıca dönmeli", "24 - 28 cm hata", "Gazebo"],
        ["G11", "Acil durdurma yazılımdan bağımsız olmalı", "düğme röleyi keser", "Tasarım, denenmedi"],
        ["G12", "Bağlantı kopunca durmalı", "elle 1 s, otonom 5 s", "Gazebo"],
        ["G13", "Kablolarda gerilim düşümü %4'ü aşmamalı", drop or "hesaplanamadı", "Hesap"],
    ]


def build(s: Source) -> list[Block | None]:
    q, z = s.identity, s.sizing
    lo, hi = light_minutes()
    people = [[m.get("name", ""), m.get("role", "")] for m in q["members"] if m.get("name")]
    n = s.wiring["summary"]
    out: list[Block | None] = [
        h("Özet"),
        p(f"İĞDIR-EXPLORER X, Mars benzeri arazide hedeflerini kendisi seçen altı tekerlekli bir keşif aracıdır. {num(z['mass_kg'], 1)} kg kütlesinde, beş eklemli kolu ve altı numune tüpü vardır. Kararı MERAK-5 adlı motor verir: bilimsel değer, bilinmeyen alan, risk, enerji, süre ve geçmiş keşifleri birlikte tartar."),
        p(f"Tasarımın mekanik modeli, elektrik planı, yazılımı ve malzeme listesi hazırdır. Yazılım simülasyonda ve Gazebo'da çalışır. Seçili yapılandırmanın malzeme tutarı {tl(s.totals[s.tier]['total'])} olarak hesaplandı. Üretim başlamamıştır."),
        honest(s),
        h("Takım"),
    ]
    rows = [(k, q[id]) for k, id in (("Takım", "team"), ("Kurum", "school"), ("Danışman", "advisor"), ("Etkinlik", "event")) if q[id]]
    if rows:
        out.append(facts(rows))
    if people:
        out.append(table(["Üye", "Görev"], people, widths=[45, 55]))
    if not rows and not people:
        out.append(note("Takım bilgileri girilmedi. Belgeler sayfasındaki \"Kapak bilgileri\" düğmesiyle eklenir.", "warning", "Eksik"))
    out += [
        h("Problem ve amaç"),
        p(f"Mars'taki bir araca gönderilen komutun ulaşması {num(lo)} ile {num(hi)} dakika sürer. Araç bu sürede beklemek yerine kendi kararını vermelidir. Engelden kaçmak kararın yalnız bir parçasıdır: sınırlı enerjiyle hangi hedefin incelenmeye değdiğini seçmek de gerekir."),
        p("Amaç, bu seçimi yapan ve her seçimini açıklayan bir rover ile onu tasarımdan göreve kadar yöneten bir platform kurmaktır."),
        h("Gereksinimler"),
        table(["", "Gereksinim", "Tasarımdaki karşılığı", "Dayanak"], needs(s), widths=[7, 40, 30, 23]),
        h("Sistem"),
        p("Operatörün platformu, rover'ın bilgisayarı ve iki kontrol kartı ayrı katmanlardır. Üst katman sussa bile alt katman rover'ı durdurur."),
        art.system(),
        h("Mekanik tasarım"),
        figure("govde.jpg", "Rover'ın 3B modeli", "3B model."),
        facts(rover_facts(s)[:6]),
        art.side_view(),
        h("Süspansiyon ve hareket", 3),
        p("Rocker-bogie süspansiyon altı tekeri yaysız olarak yere bastırır, bir teker engele çıkınca gövde bunun yalnız altıda biri kadar yükselir. Teker başına bir enkoderli motor vardır, dönüş iki yanın hız farkıyla yapılır."),
        torque_table(s),
        p(f"Motorun sürekli yük sınırı 10 kg·cm'dir. {s.safe_slope}° üstündeki eğimler bu sınırı aştığı için yalnız kısa süreli çıkılır."),
        h("Robotik kol", 3),
        joint_table(s),
        h("Elektronik ve enerji"),
        art.power(s.wiring),
        facts([
            ("Batarya", f"{num(z['battery_wh'])} Wh, kullanılabilir {num(z['usable_wh'], 1)} Wh"),
            ("Ortalama güç", f"{num(z['avg_power_flat_w'], 1)} W, düz zeminde (hesap)"),
            ("Süre ve menzil", f"{num(z['endurance_h'], 1)} saat, {num(z['range_km'], 1)} km (hesap)"),
            ("Bağlantı planı", f"{len(s.wiring['wires'])} tel, {len(s.wiring['checks'])} denetim: {n['ok']} uygun, {n['warn']} ölçülmeli, {n['unknown']} belgesiz" + (f", {n['fail']} hatalı" if n["fail"] else "")),
        ]),
        h("Yazılım"),
        art.stack(s.software["layers"], s.software["modules"]),
        p("Rover'da ROS 2 Jazzy çalışır. Haritayı SLAM Toolbox çıkarır, yolu Nav2 sürer, kolu ve kararı projenin kendi düğümleri yürütür. Aynı karar kodu simülasyonda, Gazebo'da ve rover'da kullanılır."),
        h("Karar yöntemi"),
        p("MERAK-5 her hedefi altı ölçütle puanlar, dönüşe enerji ya da süre bırakmayanı eler ve kalan bütçeyle en iyi hedef sırasını arar. Kararın güvenini, girdileri 600 kez oynatarak hesaplar."),
        bench_chart(s, "40 rastgele arazi, simülasyon. İnce çizgi %95 güven aralığıdır."),
        bench_table(s),
        p(bench_text(s)),
        h("Görev senaryosu"),
        flow_drawing(),
        h("Güvenlik"),
        table(["Katman", "Ne zaman", "Ne yapar", "Kanıt"], SAFETY, widths=[21, 25, 33, 21]),
        h("Ön sonuçlar"),
        p("Gazebo'daki rover üç görevi tamamladı ve her seferinde başlangıca döndü. Birinde operatör görevi durdurup sürdürdü, rover kaldığı yerden devam etti."),
        mission_table(s),
        p("Şunlar henüz denenmedi:"),
        bullets(s.trials["untested"]),
        h("İş paketleri"),
        p("Üretim, kılavuzdaki 16 adımla yürür. Bir adım, testleri geçilmeden kapanmaz. Süreleri takım kendi çalışma düzenine göre yazmalıdır."),
        table(["No", "Adım", "Çıktı", "Geçme ölçütü"], [[str(st["no"]), st["title"], st["goal"], f"{len(st['tests'])} test"] for st in s.steps], "rllr", widths=[6, 27, 54, 13]),
        h("Bütçe"),
        tier_table(s),
        cost_chart(s),
        h("Riskler"),
        p("Önlemden önceki puanı en yüksek altı risk. Tam kayıt Risk analizi belgesindedir."),
        risk_table(top_risks(6), wide=False),
        h("Özgün yön"),
        bullets([
            "Kararın gerekçesi, seçenekleri, güveni ve hangi ağırlıkta değişeceği operatöre gösterilir.",
            "Karar yöntemi öteki yöntemlerle aynı arazilerde karşılaştırıldı ve üstün olmadığı durum da raporda yazılıdır.",
            "Tasarım, simülasyon, rover yazılımı, şema ve malzeme listesi tek ölçü dosyasından beslenir.",
            "Bağlantı planı seçilen ürünlerin belgelerine göre üretilir ve her değişiklikte yeniden denetlenir.",
        ]),
        h("Projenin durumu"),
        status_table(s),
        h("Kaynaklar"),
        references(s),
    ]
    return out
