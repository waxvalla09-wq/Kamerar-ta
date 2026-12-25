"""Görev raporu."""

from __future__ import annotations

from typing import Any

from ...core.merak5 import CRITERION_NAMES
from ...core.text import num, tr
from ...core.world import SAMPLE_KINDS
from ..blocks import Block, bullets, facts, h, note, p, plan, series, table
from ..source import clock, minutes
from .common import share

STATUS = {"active": "sürüyor", "paused": "duraklatıldı", "completed": "tamamlandı", "aborted": "sonlandırıldı", "failed": "başarısız"}
#: Görevin hangi ortamda yürüdüğü
WHERE = {"demo": "Simülasyon", "gazebo": "Gazebo", "sanal": "Sanal kart", "donanim": "Gerçek rover"}
LEVEL = {"info": "", "success": "", "warning": "uyarı", "critical": "kritik"}
LOG_MAX = 120


def origin(rec: dict[str, Any]) -> str:
    if rec["mode"] == "demo":
        return WHERE["demo"]
    return WHERE.get((rec["world"] or {}).get("source") or "", "Canlı bağlantı, kaynağını bildirmedi")


def _map(rec: dict[str, Any]) -> Block | None:
    s, d = rec["summary"], rec["detail"]
    track = d.get("track") or []
    home = (d.get("home") or s.get("home") or (track[0] if track else None))
    seen = {}
    for q in d.get("decisions") or []:
        for c in q["candidates"]:
            seen.setdefault(c["id"], (c["x"], c["y"]))
    for c in d.get("targets") or s.get("targets") or []:
        seen[c["id"]] = (c["x"], c["y"])
    got = {x["id"]: (x["x"], x["y"]) for x in s["samples"]}
    marks = [(*v, k) for k, v in (seen | got).items()] + ([(home[0], home[1], "Üs")] if home else [])
    if not track and not marks:
        return None
    pts = [q[:2] for q in track] + [q[:2] for q in marks]
    x0, x1, y0, y1 = min(q[0] for q in pts), max(q[0] for q in pts), min(q[1] for q in pts), max(q[1] for q in pts)
    pad = max(1.0, 0.08 * max(x1 - x0, y1 - y0))
    wide = max(0.0, 0.35 * (y1 - y0) - (x1 - x0)) / 2
    return plan("İzlenen yol", [series("Rover'ın yolu", track, color=1)] if track else [], marks=marks, extent=(x0 - pad - wide, x1 + pad + wide, y0 - pad, y1 + pad), caption="Ölçüler metredir. Harfler hedefleri gösterir.")


def _decision_rows(rows: list[dict[str, Any]]) -> list[list[str]]:
    out = []
    for q in rows:
        best = next((c for c in q["candidates"] if c["id"] == q["selected"]), None)
        out.append([minutes(q["t"]), tr(q["trigger"]), q["selected"] or "üsse dönüş", num(best["score"], 1) if best else "—", share(q["confidence"]) if q["confidence"] is not None else "—"])
    return out


def _picked(rows: list[dict[str, Any]]) -> list[Block | None]:
    """Hedefin değiştiği kararların gerekçeleri."""
    out: list[Block | None] = []
    last: Any = object()
    for q in rows:
        if q["selected"] == last:
            continue
        last = q["selected"]
        out.append(h(f"{minutes(q['t'])}: " + (f"{q['selected']} hedefi" if q["selected"] else "üsse dönüş"), 3))
        out.append(bullets([tr(x) for x in q["explanation"]]) if q["explanation"] else None)
        told = " ".join(q["explanation"])
        bad = [f"{c['id']}: {tr(c['rejected'])}" for c in q["candidates"] if c["rejected"] and f"{c['id']} elendi" not in told and f"Hedef {c['id']}:" not in told]
        out.append(p("Elenen hedefler: " + "; ".join(bad) + ".") if bad else None)
    return out


def build(rec: dict[str, Any]) -> list[Block | None]:
    s, d = rec["summary"], rec["detail"]
    ok, real = s["success"], rec["mode"] == "live"
    decisions, log, cfg = d.get("decisions") or [], d.get("log") or [], d.get("config") or {}
    unit = "Beklenen değer" if real else "Ölçülen değer"
    lead = f"Görev {STATUS.get(s['status'], s['status'])}: {len(s['samples'])} numune, {num(s['distance'], 1)} m yol, {num(s['energy_used'], 2)} Wh, {minutes(s['elapsed'])}. " + ("Rover başlangıca döndü." if s["returned"] else "Rover başlangıca dönmedi.")
    out: list[Block | None] = [
        h("Özet"), p(lead),
        facts([
            ("Ortam", origin(rec)),
            ("Tarih", clock(rec["created_at"])),
            ("Karar yöntemi", s["strategy_name"] + (f", {s['profile']} profil" if s["strategy"] == "merak5" else "")),
            ("Bütçe", f"{num(s['energy_budget'], 1)} Wh, {num(s['time_limit'] / 60)} dakika"),
            ("Kullanılan", f"enerji %{num(100 * s['energy_used'] / s['energy_budget'])}, süre %{num(100 * s['elapsed'] / s['time_limit'])}" if s["energy_budget"] and s["time_limit"] else "—"),
            ("Bitiş nedeni", tr(s["end_reason"] or "görev sürüyor")),
        ]),
    ]
    if rec["mode"] == "demo":
        out.append(note("Bu görev simülasyonda yürüdü. Numune değerleri ve enerji simülasyonun hesabıdır, ölçüm değildir.", "info", "Simülasyon"))
    elif origin(rec) != WHERE["donanim"]:
        out.append(note(f"Görev gerçek rover'da yürümedi. Veri kaynağı: {origin(rec)}.", "info", "Kaynak"))
    out += [h("Yol"), _map(rec) or p("Bu görevin yol kaydı yok.")]
    out.append(h("Numuneler"))
    if s["samples"]:
        rows = []
        for x in s["samples"]:
            v = x.get("value") if x.get("value") is not None else x.get("expected")
            seen = {True: "taş yerinde yok", False: "doğrulanmadı", None: "—"}[x.get("confirmed")]
            rows.append([x["id"], x["name"], minutes(x["t"]), f"{num(x['x'], 1)}; {num(x['y'], 1)}", num(v, 2) if v is not None else "—", *([str(x.get("tube") or "—"), seen] if real else [])])
        # Tüp numarası ve kamera denetimi yalnız rover'ın kendi görev düğümünde vardır
        out.append(table(["Hedef", "Tür", "Zaman", "Konum (m)", unit, *(["Tüp", "Kamera denetimi"] if real else [])], rows, "llrrr" + ("rl" if real else "")))
        if real:
            out.append(p("Rover'da numunenin değerini ölçen bir aygıt yoktur. Tablodaki değer, hedefe gidilirken beklenen değerdir. Tür, operatörün hedefi eklerken verdiği türdür."))
        else:
            out.append(bullets([f"{SAMPLE_KINDS[k]['name']}: {SAMPLE_KINDS[k]['note']}" for k in dict.fromkeys(x["kind"] for x in s["samples"]) if k in SAMPLE_KINDS]))
    else:
        out.append(p("Bu görevde numune alınmadı."))
    out.append(h("Kararlar"))
    if decisions:
        out += [p(f"{s['strategy_name']} görev boyunca {len(decisions)} kez karar verdi."), table(["Zaman", "Neden", "Seçim", "Puan", "Güven"], _decision_rows(decisions), "lllrr", widths=[14, 50, 14, 11, 11]), *_picked(decisions)]
        first = decisions[0]
        if first["candidates"] and s["strategy"] == "merak5":
            keys = [k for k in CRITERION_NAMES if k in first["candidates"][0]["criteria"]]
            out += [h("İlk kararın puanları", 3), table(["", "Hedef", *[CRITERION_NAMES[k] for k in keys], "Puan"], [[c["id"], c["name"], *[num(c["criteria"][k]["points"], 1) for k in keys], num(c["score"], 1)] for c in first["candidates"]], "ll" + "r" * (len(keys) + 1))]
    else:
        out.append(p("Bu görevin karar kaydı yok."))
    out += [
        h("Başarı puanı"),
        table(["Bölüm", "Puan", "En çok", "Hesabı"], [
            ["Bilimsel kazanım", num(ok["science"], 1), "60", "Toplanan değerin, görev başında ulaşılabilir görülen değere oranı"],
            ["Üsse dönüş", num(ok["home"], 1), "20", "Döndüyse tam puan"],
            ["Güvenlik", num(ok["safety"], 1), "20", "Her olay dörtte birini götürür"],
            ["**Toplam**", f"**{num(ok['total'], 1)}**", "**100**", ""],
        ], "lrrl", widths=[22, 11, 11, 56]),
    ]
    if s["incidents"]:
        out += [h("Olaylar", 3), table(["Zaman", "Olay", "Konum (m)"], [[minutes(x["t"]), tr(x["text"]), f"{num(x['x'], 1)}; {num(x['y'], 1)}"] for x in s["incidents"]], "llr", widths=[15, 65, 20])]
    if log:
        cut = log[-LOG_MAX:]
        out += [h("Olay günlüğü"), p(f"Son {LOG_MAX} kayıt gösteriliyor, toplam {len(log)} kayıt var.") if len(log) > LOG_MAX else None, table(["Zaman", "Kaynak", "Kayıt", ""], [[minutes(x["t"]), x["source"], tr(x["text"]), LEVEL.get(x["level"], "")] for x in cut], "llll", widths=[13, 14, 64, 9])]
    if cfg:
        out += [h("Görev ayarları"), facts([
            ("Dönüş payı", share(cfg.get("reserve", 0))), ("Rota riski sınırı", share(cfg.get("risk_max", 0))), ("Ufuk ağırlığı", num(cfg.get("horizon_weight", 0), 2)),
            *([("Matkap", "kullanıldı" if d["drill"] else "kullanılmadı")] if "drill" in d else []),
        ])]
    return out
