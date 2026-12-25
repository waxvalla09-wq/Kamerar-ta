"""MERAK-5 algoritma raporu."""

from __future__ import annotations

from typing import Any

from ...core.merak5 import CRITERIA, CRITERION_NAMES, HORIZON_WEIGHT, INFO_RADIUS, INFO_REF_M2, KIND_SIGMA, PROFILES, SAMPLE_ENERGY_WH, SAMPLE_TIME_S, SITE_SIGMA, Merak5
from ...core.mission import MissionConfig
from ...core.planner import STYLES
from ...core.text import num, tr
from .. import art
from ..blocks import Block, bullets, code, facts, h, note, p, plan, series, table
from ..source import Source, data, minutes
from .common import share
from .intro import bench_chart, bench_text

HOW = {
    "science": "Beklenen değer x yenilik. Aynı türden her numune yeniliği 0,74 ile çarpar, en az 0,35.",
    "info": f"Yol boyunca ilk kez görülecek alan, {num(INFO_RADIUS)} m yarıçapta. {num(INFO_REF_M2)} m² için puanın %63'ü.",
    "risk": "Yoldaki olay olasılığı, sınıra bölünür.",
    "energy": "Gidiş, numune ve dönüşe eklenen enerji, kalan enerjiye bölünür.",
    "time": "Gidiş, numune ve dönüşe eklenen süre, kalan süreye bölünür.",
    "memory": "Yakındaki eski ziyaretler ve başarısız denemeler puanı düşürür.",
}
GOOD = {"science", "info"}


def example_plan(q: dict[str, Any], decision: dict[str, Any] | None = None, caption: str = "") -> Block:
    """Örnek görevin haritası: tek karar ya da görevin tamamı."""
    marks = [(t["x"], t["y"], t["id"]) for t in q["targets"]] + [(*q["base"], "Üs")]
    rows = []
    if decision:
        for i, a in enumerate(decision["alternatives"]):
            rows.append(series(a["name"] + (", seçilen" if a["chosen"] else ""), a["points"], dash=not a["chosen"], color=i + 1))
    else:
        rows.append(series("İzlenen yol", q["track"], color=1))
    pts = [pt for r in rows for pt in r["points"]] + [m[:2] for m in marks]
    ext = (min(x for x, _ in pts) - 5, max(x for x, _ in pts) + 6, min(y for _, y in pts) - 5, max(y for _, y in pts) + 5)
    inside = [r for r in q["rocks"] if ext[0] < r[0] < ext[1] and ext[2] < r[1] < ext[3]]
    return plan("Karar anında rotalar" if decision else "İzlenen yol", rows, marks=marks, circles=[*inside, *[(z["x"], z["y"], z["r"]) for z in q["hazards"]]], extent=ext, caption=caption)


def score_table(d: dict[str, Any]) -> Block:
    rows = []
    for c in d["candidates"]:
        rows.append([c["id"], c["name"], *[num(c["criteria"][k]["points"], 1) for k in CRITERIA], num(c["single"], 1), num(c["horizon"], 2), num(c["score"], 1), f"elendi: {c['rejected']}" if c["rejected"] else share(c["p_best"])])
    return table(["", "Hedef", "Bilim", "Alan", "Risk", "Enerji", "Süre", "Hafıza", "Tek", "Ufuk", "Puan", "Güven"], rows, "ll" + "r" * 9 + "r")


def bench_table(s: Source) -> Block:
    rows = []
    for r in s.bench["result"]["strategies"]:
        diff = "—" if r["strategy"] == "merak5" else f"{num(r['gain'], 2)} ± {num(r['gain_ci'], 2)}"
        rows.append([r["name"], f"{num(r['value'], 2)} ± {num(r['value_ci'], 2)}", num(r["samples"], 1), f"{num(r['energy_wh'], 1)} Wh", f"{num(r['distance_m'])} m", share(r["return_rate"], 1 if r["return_rate"] < 1 else 0), diff, "—" if r["strategy"] == "merak5" else "evet" if r["significant"] else "hayır"])
    return table(["Yöntem", "Bilimsel değer", "Numune", "Enerji", "Yol", "Dönüş", "MERAK-5'in farkı", "Anlamlı"], rows, "lrrrrrrr")


def build(s: Source) -> list[Block | None]:
    q = data("example_mission")
    first = q["decisions"][0]
    learned = next((d for d in q["decisions"] if "yeni gözlem" in d["trigger"]), None)
    m = q["summary"]
    par = s.bench["params"]
    cfg = MissionConfig()
    best, second = first["candidates"][:2]
    return [
        h("Özet"),
        p("MERAK-5 (Mission Evaluation, Risk Assessment and Knowledge Engine), rover'ın sıradaki hedefini seçen karar motorudur. Her hedefi altı ölçütle puanlar, dönüşe enerji ya da süre bırakmayan ve risk sınırını aşan hedefi eler, sonra kalan bütçeyle hangi hedef sırasının en çok değeri toplayacağına bakar."),
        p(bench_text(s)),
        note("Rapordaki sayılar motorun gerçek çıktısıdır. Arazi, sensörler ve numune değerleri ise simülasyondan gelir: puanlar bir saha ölçümü değildir.", "info", "Sayıların kaynağı"),
        h("Problem"),
        p("Rover'ın önünde birkaç hedef vardır. Her birinin beklenen bilimsel değeri belirsizdir, oraya giden yol enerji ve süre harcar, risk taşır. Rover sınırlı enerji ve süreyle en çok değeri toplamalı ve üsse dönmelidir."),
        p("Bu, dönüş kısıtlı bir oryantiring problemidir. Farkı, değerlerin baştan bilinmemesidir: her gözlem ve her numune beklentiyi değiştirir, bu yüzden karar bir kez değil her yeni bilgide verilir."),
        h("Yöntem"),
        art.pipeline([
            ("Bilgi", "Yörünge ölçümü, öğrenilmiş mineral etkisi ve kamera gözlemi Bayes kuralıyla birleşir."),
            ("Rotalar", "Her hedefe üç tarzda yol aranır: güvenli, dengeli, hızlı. En iyi puanı veren kalır."),
            ("Kısıtlar", "Gidiş, numune ve payla dönüş bütçeye sığmıyorsa ya da risk sınırı aşılıyorsa hedef elenir."),
            ("Puan", "Altı ölçüt 0 - 1 aralığına çekilir ve ağırlıklarla toplanır."),
            ("Ufuk", "Işın araması, her adayla başlayan en iyi hedef sırasını bulur ve puana ekler."),
            ("Güven", "Değer, risk ve ağırlıklar 600 kez oynatılır. Adayın kazanma oranı kararın güvenidir."),
        ], "Bir kararın adımları"),
        h("Bilginin birleştirilmesi", 3),
        p("Hedefin bilimsel değeri ortalaması ve belirsizliği olan bir dağılımdır. Bağımsız tahminler ters varyansla ağırlanarak birleşir (m tahminin ortalaması, s belirsizliği):"),
        code("ortalama = Σ (m / s²) / Σ (1 / s²)        belirsizlik = √( 1 / Σ (1 / s²) )"),
        p(f"Bir numune alınınca aynı mineral türünün etkisi güncellenir. Türün ön belirsizliği {num(KIND_SIGMA, 2)}, aynı türdeki noktalar arasındaki değişkenlik {num(SITE_SIGMA, 2)} alınır. Böylece bir kil numunesi, henüz gidilmemiş kil hedeflerinin beklentisini de değiştirir."),
        h("Risk", 3),
        p("Haritadaki her hücrenin metre başına olay olasılığı vardır: eğim, kaya yakınlığı, kum, bilinmeyen zemin ve tehlike bölgeleri artırır. Yol boyunca toplanır:"),
        code("risk = 1 − exp( −∫ r(s) ds )"),
        table(["Rota tarzı", "Risk ağırlığı", "Enerji ağırlığı", "Süre ağırlığı"], [[x.name, num(x.risk, 2), num(x.energy, 1), num(x.time, 1)] for x in STYLES], "lrrr"),
        h("Altı ölçüt", 3),
        table(["Ölçüt", "Hesabı", *[v["name"] for v in PROFILES.values()]], [[CRITERION_NAMES[k], HOW[k], *[share(v["weights"][k]) for v in PROFILES.values()]] for k in CRITERIA], "llrrrr", widths=[15, 41, 10, 11, 12, 11], caption="Son dört sütun hazır ağırlık profilleridir. Operatör ağırlıkları kendisi de ayarlayabilir."),
        p("Ölçekler sabittir, adaylara göre değişmez. Bu yüzden farklı kararların puanları karşılaştırılabilir."),
        h("Kısıtlar", 3),
        facts([
            ("Enerji", f"gidiş + {num(SAMPLE_ENERGY_WH, 2)} Wh numune + dönüş x {num(1 + cfg.reserve, 2)}, kalan enerjiyi aşamaz"),
            ("Süre", f"gidiş + {num(SAMPLE_TIME_S)} s numune + dönüş x {num(1 + cfg.reserve, 2)}, kalan süreyi aşamaz"),
            ("Risk", f"yolun riski en çok {share(cfg.risk_max)}, dönüş yolunun riski en çok {share(1.5 * cfg.risk_max, 1)}"),
            ("Başarısızlık", "iki kez denenip alınamayan hedef bırakılır"),
        ]),
        h("Görev ufku", 3),
        p(f"Yalnız sıradaki hedefe bakmak yetmez: yakın ve orta değerli bir hedef, arkasındaki iki hedefin yolunu açıyor olabilir. Motor her adayla başlayan hedef sıralarını ışın aramasıyla dener. Sıranın değeri puana {num(HORIZON_WEIGHT, 1)} ağırlıkla eklenir:"),
        code(f"puan = {num(1 - HORIZON_WEIGHT, 1)} × tek hedef puanı + {num(HORIZON_WEIGHT, 1)} × 100 × (sıranın değeri / en iyi sıranın değeri)"),
        p("Ağırlık, karşılaştırmada kullanılmayan 24 arazide 0,22 / 0,35 / 0,50 / 0,65 değerleri denenerek seçildi. 0,50 değeri 0,22'ye göre ortalama 0,18 ± 0,13 fazla bilimsel değer topladı."),
        h("Kararlılık", 3),
        p(f"Süren hedef, yeni aday en az {num(Merak5.SWITCH_MARGIN)} puan öne geçmedikçe bırakılmaz. Eşik, puanı birbirine yakın iki hedef arasında gidip gelmeyi önler."),
        h("Örnek bir karar"),
        p(f"Aşağıdaki karar, {q['seed']} tohumlu arazide görevin ilk kararıdır. Bütçe {num(m['energy_budget'], 0)} Wh ve {num(m['time_limit'] / 60)} dakikadır."),
        example_plan(q, first, "Seçilen rota, seçenekleri ve hedefler. Daireler büyük kayalar ve tehlike bölgeleridir."),
        score_table(first),
        p(f"{best['id']} hedefi {num(best['score'], 1)} puanla, {second['id']} hedefinin {num(best['score'] - second['score'], 1)} puan önünde seçildi. Motorun yazdığı gerekçe:"),
        bullets(first["explanation"]),
        p("Karşı olgu: " + "; ".join(f"{c['name'].lower()} ağırlığı {share(c['from'])} yerine {share(c['to'])} olsaydı {c['target']} seçilirdi" for c in first["counterfactual"]) + ".") if first["counterfactual"] else None,
        h("Görev boyunca", 3),
        p(f"Aynı görevde motor {len(q['decisions'])} kez karar verdi. Yeni engel, yükselen risk, kamera gözlemi ve alınan her numune kararı yeniler." + (f" Örneğin \"{learned['trigger']}\" olayından sonra {learned['selected']} hedefinin güveni {share(learned['confidence'])} oldu." if learned and learned["confidence"] is not None else "")),
        example_plan(q, None, f"Rover {len(m['samples'])} numuneyle üsse döndü: {num(m['distance'])} m, {num(m['energy_used'], 2)} Wh, {minutes(m['elapsed'])}."),
        table(["Zaman", "Neden", "Seçim", "Puan", "Güven"], [[minutes(d["t"]), tr(d["trigger"]), d["selected"] or "üsse dönüş", num(next(c["score"] for c in d["candidates"] if c["id"] == d["selected"]), 1) if d["selected"] else "—", share(d["confidence"]) if d["confidence"] is not None else "—"] for d in q["decisions"]], "rllrr", widths=[14, 50, 14, 11, 11]),
        h("Karşılaştırma"),
        p(f"Dört yöntem aynı {par['seeds']} rastgele arazide ({par['first_seed']} - {par['first_seed'] + par['seeds'] - 1} tohumları), aynı rota planlayıcı ve aynı kısıtlarla yarıştı: {num(par['energy_budget_wh'])} Wh, {num(par['time_limit_s'] / 60)} dakika. Fark yalnız hedef seçimindedir."),
        bench_chart(s),
        bench_table(s),
        p("Farklar aynı arazideki sonuçlar eşleştirilerek hesaplandı, aralıklar %95 güven aralığıdır. Aralık sıfırı içeriyorsa fark anlamlı sayılmaz."),
        note(bench_text(s), "info", "Sonuç"),
        h("Sınırlar"),
        bullets([
            "Karşılaştırma simülasyondadır. Gerçek arazide yapılmış ölçüm yoktur.",
            "Bu bütçede ve bu arazilerde en yakın hedefe gitme yöntemi kadar değer toplar. Üstünlüğü, değerler birbirinden çok farklıyken ya da riskli bölgeler varken beklenir, ama bu ayrıca ölçülmedi.",
            "Mineral türlerinin değerleri ve risk katsayıları tasarım kabulüdür. Göreve göre yeniden belirlenmelidir.",
            "Gerçek rover'da numunenin bilimsel değerini ölçen bir aygıt yoktur. Orada kayda beklenen değer yazılır, öğrenme yalnız ziyaret sayısını kullanır.",
            "Işın araması en iyi sırayı garanti etmez, iyi bir sırayı hızlı bulur.",
        ]),
    ]
