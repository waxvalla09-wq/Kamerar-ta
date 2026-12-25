"""Test sonuçları."""

from __future__ import annotations

from ...core.text import num
from ..blocks import Block, bullets, h, lines, note, p, series, table
from ..source import Source, day, minutes
from .common import share
from .engine import bench_table
from .intro import bench_chart, bench_text

STATE = {"ok": "geçti", "fail": "kaldı", "info": "", "skip": "yapılamadı"}


def trial_table(s: Source, id: str) -> Block:
    g = next(q for q in s.trials["groups"] if q["id"] == id)
    return table(["Ölçüm", "Sonuç", "Not"], g["rows"], widths=[33, 18, 49], caption=f"{g['where']}. {day(g['date'])}.")


def mission_table(s: Source) -> Block:
    rows = [[m["name"], m["samples"], minutes(m["time_s"]), f"{num(m['distance_m'], 1)} m", f"{num(m['energy_wh'], 2)} Wh", f"{m['home_cm']} cm" if m["home_cm"] is not None else "—", m["note"]] for m in s.trials["missions"]]
    return table(["Görev", "Numune", "Süre", "Yol", "Enerji", "Dönüş hatası", "Not"], rows, "lrrrrrl", widths=[17, 11, 13, 10, 10, 11, 28])


def module_rows(s: Source) -> list[list[str]]:
    out = []
    for m in s.software["modules"]:
        r = s.modules.get(m["id"])
        out.append([m["name"], f"{r['passed']} / {r['total']}" if r else "—", day(r["ts"]) if r else "—", r["summary"] if r else "Bu kurulumda çalıştırılmadı."])
    return out


def vision_table(s: Source) -> Block:
    rows = []
    for name, c in s.vision["classes"].items():
        rows.append([name.capitalize(), num(c["threshold"], 2), share(c["precision"]), share(c["recall"]), str(c["objects"]), share(c["near"]["recall"])])
    return table(["Nesne", "Güven eşiği", "Kesinlik", "Bulma", "Nesne sayısı", "Yakında bulma"], rows, "lrrrrr", caption="Kesinlik: işaretlenen kutuların doğru olanı. Bulma: gerçek nesnelerin işaretleneni. Yakın: 5 metre içi.")


def vision_chart(s: Source, name: str) -> Block:
    c = s.vision["classes"][name]
    pts = [q for q in c["curve"] if q[1] or q[2]]
    return lines(f"{name.capitalize()}: eşiğe göre kesinlik ve bulma", [series("Kesinlik", [(a, b * 100) for a, b, _ in pts], color=1), series("Bulma", [(a, r * 100) for a, _, r in pts], color=2)], "Güven eşiği", "%", floor=0)


def field_rows(s: Source) -> list[list[str]]:
    return [[f"{st['no']}. {st['title']}", t["do"], t["expect"]] for st in s.steps[-3:] for t in st["tests"]]


def build(s: Source) -> list[Block | None]:
    v, tested = s.vision, [r for r in s.modules.values()]
    out: list[Block | None] = [
        h("Özet"),
        p("Yazılım dört düzeyde denendi: birim testleri, sanal modül denemeleri, kart yazılımının bilgisayarda çalışan hâli ve Gazebo'daki rover. Karar yöntemi ayrıca 40 rastgele arazide öteki yöntemlerle karşılaştırıldı."),
        note(s.trials["note"] + " Buradaki sonuçlar yazılımın doğru çalıştığını gösterir, rover'ın sahadaki başarımını göstermez.", "warning", "Kapsam"),
        table(["Düzey", "Ne denendi", "Ortam"], [
            ["Birim testleri", "Hesaplar, protokol, sunucu, oturum, malzeme", "Geliştirme bilgisayarı"],
            ["Modül denemeleri", "Algılama, haritalama, navigasyon, kol, karar", "Sanal sensör ve sanal rover"],
            ["Kart yazılımı", "Hız döngüsü, süre aşımı, acil durdurma, çerçeveler", "Bilgisayarda derlenen C++ ve öykünücü"],
            ["Bütün sistem", "SLAM, Nav2, kol, görev, operatör araya girmesi", "Gazebo ve ROS 2 Jazzy"],
            ["Tarayıcı testleri", "Giriş, simülasyon, kamera, malzeme, kılavuz, canlı ekran", "Chromium"],
        ], widths=[20, 48, 32]),
        h("Modül denemeleri"),
        p("Bu denemeler Yazılım merkezi sayfasından istendiğinde yeniden çalışır. Tablo bu kurulumdaki son sonuçları gösterir." if tested else "Bu kurulumda modül denemesi henüz çalıştırılmadı. Yazılım merkezi sayfasındaki \"Hepsini dene\" düğmesi tabloyu doldurur."),
        table(["Modül", "Geçen", "Tarih", "Sonuç"], module_rows(s), "lrll", widths=[17, 9, 18, 56]),
    ]
    detail = [(m, s.modules[m["id"]]) for m in s.software["modules"] if m["id"] in s.modules]
    for m, r in detail:
        out += [h(m["name"], 3), table(["Denetim", "Ölçülen", "Sınır", "Sonuç"], [[c["name"], f"{c['value']} {c['unit']}".strip(), c["limit"], STATE[c["state"]]] for c in r["checks"]], "lrrl", widths=[50, 17, 20, 13])]
    out += [
        h("Kart yazılımı"), trial_table(s, "kart"),
        h("Sanal kartla ROS 2"), p("Kart yazılımının çekirdeği bilgisayarda derlenip seri hattın yerine bağlandı. Rover'daki düğümler gerçek kartla konuşuyormuş gibi çalıştı."), trial_table(s, "sanal"),
        h("Gazebo"), p("Rover'ın URDF modeli, sensörleri ve bütün ROS 2 düğümleri Gazebo'daki deneme alanında çalıştırıldı."), trial_table(s, "gazebo"),
        h("Otonom görevler", 3), mission_table(s),
        h("Karar yönteminin karşılaştırması"), bench_chart(s, "Simülasyon. İnce çizgi %95 güven aralığıdır."), bench_table(s), p(bench_text(s)),
        h("Görüntüden algılama"),
        p(f"Kaya ve numuneyi bulan ağ {v['train_frames']} simülasyon karesiyle eğitildi, eğitimde görmediği {v['test_worlds']} arazinin {v['test_frames']} karesinde ölçüldü. Yer tahmininin ortanca hatası {num(v['distance_error']['all']['median'], 2)} m, 4 metreden yakında {num(v['distance_error']['near']['median'], 2)} m'dir."),
        vision_table(s), vision_chart(s, "kaya"), vision_chart(s, "numune"),
        note("Ağ gerçek görüntüde denenmedi. Rover engelden kaçarken bu sonuca güvenmez: LiDAR, stereo ve ultrasonik kullanılır.", "info", "Sınırı"),
        h("Denenmeyenler"), bullets(s.trials["untested"]),
        h("Saha deneme planı"),
        p("Rover üretildikten sonra yapılacak denemeler ve geçme ölçütleri kılavuzun son üç adımından alınmıştır."),
        table(["Adım", "Yapılacak", "Beklenen"], field_rows(s), widths=[22, 40, 38]),
    ]
    return out
