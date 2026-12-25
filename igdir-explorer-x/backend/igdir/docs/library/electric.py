"""Elektronik şema."""

from __future__ import annotations

from ...core.text import num
from .. import art
from ..blocks import Block, bullets, facts, h, note, p, page, table
from ..source import Source
from .common import product_links

CHECK = {"ok": "Uygun", "warn": "Ölçülmeli", "unknown": "Belgesiz", "fail": "Hatalı"}
LEVELS = {"belge": "Üretici belgesi", "yonga": "Yonga belgesi", "standart": "Standart işaret", "edilgen": "Edilgen parça", "fis": "Fişli bağlantı"}


def check_table(s: Source) -> Block:
    rows = []
    for c in s.wiring["checks"]:
        have = " / ".join(x for x in (c["need"], c["have"]) if x)
        rows.append([c["title"], CHECK[c["status"]], c["detail"] + (f" ({have})" if have else "")])
    return table(["Denetim", "Sonuç", "Açıklama"], rows, widths=[22, 12, 66])


def circuit_table(s: Source) -> Block:
    rows = []
    for c in s.wiring["circuits"]:
        volts = " - ".join(num(v, 1) for v in dict.fromkeys(c["volts"]))
        amps = "belgesiz" if c["unknown"] and not c["amps"] else f"{num(c['amps'], 1)} A"
        loads = list(dict.fromkeys(c["loads"]))
        rows.append([c["name"], f"{volts} V", amps, f"{num(c['limit'], 0)} A" if c["limit"] else "—", f"{c['awg']} AWG" if c["awg"] else "—", "; ".join(loads[:5]) + (f" ve {len(loads) - 5} yük daha" if len(loads) > 5 else "")])
    return table(["Devre", "Gerilim", "Akım", "Sınır", "Tel", "Yükler"], rows, "lrrrrl", widths=[21, 13, 10, 8, 9, 39])


def wire_table(s: Source) -> Block:
    names = {d["id"]: {"name": d["name"], "pins": {q["id"]: q["label"] for q in d["pins"]}} for d in s.wiring["devices"]}
    end = lambda e: f"{names[e[0]]['name']} · {names[e[0]]['pins'].get(e[1], e[1])}"
    rows = [[w["id"], end(w["a"]), end(w["b"]), "kart üstü" if w["kart"] else f"{w['awg']} AWG" if w["awg"] else w["cable"] or "—", "" if w["kart"] else w["color"], "" if w["kart"] or not w["length"] else f"{num(w['length'] * 100)} cm"] for w in s.wiring["wires"]]
    return table(["Kod", "Bir ucu", "Öbür ucu", "Tel", "Renk", "Boy"], rows, "lllllr", widths=[7, 28, 28, 22, 8, 7])


def build(s: Source) -> list[Block | None]:
    w = s.wiring
    n = w["summary"]
    used = [d for d in w["devices"] if d["level"] in LEVELS]
    count = {k: sum(d["level"] == k for d in used) for k in LEVELS}
    out: list[Block | None] = [
        h("Kapsam"),
        p(f"Bu belge, malzeme listesinde seçili ürünlere göre çizilmiş bağlantı planıdır: {len(used)} parça, {len(w['wires'])} bağlantı, {len(w['sheets'])} şema sayfası. Listede ürün değişirse şema da değişir."),
        note("Belgesi bulunmayan ürünün şeması çizilmez. Uçları yaygın işarete göre çizilen parçalar aşağıda ayrıca yazılıdır ve enerji verilmeden önce ölçülmelidir.", "warning", "Belge kuralı"),
        facts([(LEVELS[k], f"{count[k]} parça. {w['levels'][k]['text']}") for k in LEVELS if count[k]]),
        h("Güç hattı"),
        art.power(w),
        p("Akım bataryadan 30 A ana sigortaya, şönte ve röleye gider. Röle motor ve servo hatlarını besler. Bilgisayar ile sensörlerin sigortası rölenin önündedir: acil durdurmada motorlar durur, bilgisayar açık kalır."),
        circuit_table(s),
        p("Akım sütunu en kötü durumdur: aynı akstaki iki motorun birlikte kilitlenmesi ya da servoların durma akımının bir bölümü. Ana sigortanın sınırı bütün motorların aynı anda kilitlenmesinden küçüktür, bu durumda sigorta atar."),
        h("Denetimler"),
        p(f"Plan her değiştiğinde {len(w['checks'])} denetim yeniden çalışır. Bugün {n['ok']} tanesi uygun, {n['warn']} tanesi ölçüm istiyor, {n['unknown']} tanesinde ürünün belgesi yok" + (f", {n['fail']} tanesi hatalı." if n["fail"] else ".")),
        check_table(s),
        h("Kontrol kartlarının pinleri"),
        p(w["pinmap"]["note"]),
        table(["GPIO", "Sol kart", "Sağ kart"], [[r["gpio"], r["sol"], r["sag"]] for r in w["pinmap"]["rows"]], "rll", widths=[12, 44, 44]),
        h("Servo kanalları"),
        table(["Kanal", "Eklem", "Servo açıklığı", "Hız"], [[", ".join(map(str, j["channels"])), j["name"], f"{j['span_deg']}°" + (f", dişli 1:{j['ratio']}" if j.get("ratio") else ""), f"{j['speed']}°/s"] for j in s.spec["servos"]["joints"]] + [["10", "Farlar", "MOSFET anahtar", ""], ["11", "Matkap", "MOSFET anahtar", ""]], "rllr"),
        h("USB ve kamera girişleri"),
        bullets(w["ports"]),
        h("Enerji vermeden önce"),
        bullets([
            "Batarya ayrıyken XT60'ın artı ve eksi ucu arasında kısa devre olmadığını ölçün.",
            "Her teli uçtan uca deneyin, komşu uçta süreklilik olmamalı.",
            "Dönüştürücülerin çıkışını yük bağlamadan 5,0 V, 6,0 V ve 7,0 V'a ayarlayın.",
            "İlk enerjiyi 12 V ve 1 A ile sınırlı kaynaktan verin, bataryayı en son bağlayın.",
            "Acil durdurmayı motor bağlı değilken deneyin.",
        ], ordered=True),
        note("LiPo batarya delinir, ezilir ya da kısa devre olursa alev alır. Kablo işi bitene kadar XT60 ayrı durmalıdır.", "critical", "Batarya"),
    ]
    if w["missing"]:
        out.append(note("Planda yeri olan ama çizilmeyen ürünler: " + ", ".join(str(m.get("name", m)) if isinstance(m, dict) else str(m) for m in w["missing"]) + ".", "warning"))
    for q in w["sheets"]:
        out += [page(True), h(f"Şema: {q['name']}"), p(q["lead"]), art.legend(w, {x["kind"] for x in q["wires"]} | {f["kind"] for f in q["flags"]})]
        if q["undrawn"]:
            out.append(p("Belgesi olmadığı için çizilmeyenler: " + ", ".join(map(str, q["undrawn"])) + "."))
        out.append(art.sheet(q, w))
    out += [
        page(True), h("Tel listesi"), p("Boylar 3B modelden hesaplandı ve hareket payı eklendi. Kesmeden önce yerinde ölçün. Etiket kodu şemadaki kodla aynıdır."), wire_table(s),
        page(False), h("Kesilecek kablo"),
        table(["Kesit", "Renk", "Parça", "Gereken", "Listede"], [[f"{c['awg']} AWG", c["color"], str(c["count"]), f"{num(c['need'], 1)} m", f"{num(c['have'], 1)} m"] for c in w["cables"]], "llrrr"),
        h("Kaynaklar"),
        p("Uç adları ve sınırlar bu belgelerden alındı. Satın alınan ürünün sürümü farklıysa kendi belgesiyle karşılaştırın."),
        bullets([f"[{label}]({url})" for url, label in product_links(s).items()]),
    ]
    return out
