"""Risk analizi."""

from __future__ import annotations

from .. import art
from ..blocks import Block, bullets, h, note, p, page, table
from ..source import Source, data


def grade(score: int) -> str:
    return "yüksek" if score >= 15 else "orta" if score >= 8 else "düşük"


def top_risks(count: int) -> list[dict]:
    """Önlemden önce puanı en yüksek riskler."""
    return sorted(data("risks")["risks"], key=lambda r: (-r["p"] * r["i"], r["no"]))[:count]


def risk_table(rows: list[dict], wide: bool = True) -> Block:
    body = [[f"R{r['no']}", r["name"], r["cause"], f"{r['p']} x {r['i']} = {r['p'] * r['i']}", r["action"], f"{r['p2']} x {r['i2']} = {r['p2'] * r['i2']}"] for r in rows]
    return table(["", "Risk", "Neden", "Önce", "Önlem", "Sonra"], body, "lllrlr", widths=[5, 19, 21, 8, 39, 8] if wide else [6, 20, 19, 11, 33, 11])


def build(s: Source) -> list[Block | None]:
    q = data("risks")
    rows = q["risks"]
    left = sorted(rows, key=lambda r: (-r["p2"] * r["i2"], r["no"]))
    count = lambda a, b, k: sum(grade(r[a] * r[b]) == k for r in rows)
    rules = [(st, x["text"]) for st in s.steps for x in st["safety"] if x["level"] == "critical"]
    return [
        h("Yöntem"),
        p("Her risk, gerçekleşme olasılığı ve etkisiyle 1 - 5 arasında puanlanır. Risk puanı ikisinin çarpımıdır: 15 ve üstü yüksek, 8 - 14 orta, 7 ve altı düşük sayılır. İkinci puan önlem alındıktan sonraki durumu gösterir."),
        note(q["note"], "info", "Puanların kaynağı"),
        table(["Düzey", "Önlemden önce", "Önlemden sonra"], [[k.capitalize(), str(count("p", "i", k)), str(count("p2", "i2", k))] for k in ("yüksek", "orta", "düşük")], "lrr"),
        h("Önlemden önce"), art.matrix(rows, title="Önlemden önceki dağılım"),
        h("Önlemden sonra"), art.matrix(rows, "Numaralar risk kaydındaki sıradır.", ("p2", "i2"), "Önlemden sonraki dağılım"),
        h("İzlenmesi gerekenler"),
        p("Önlemden sonra da puanı en yüksek kalan riskler:"),
        bullets([f"**R{r['no']} {r['name']}**, {r['p2'] * r['i2']} puan. {r['action']}" for r in left[:5]]),
        page(True), h("Risk kaydı"),
        *[b for area in dict.fromkeys(r["area"] for r in rows) for b in (h(area, 3), risk_table([r for r in rows if r["area"] == area]))],
        page(False), h("Güvenlik kuralları"),
        p("Üretim kılavuzunun yaralanma ya da yangın tehlikesi taşıyan uyarıları:"),
        table(["Adım", "Kural"], [[f"{st['no']}. {st['title']}", text] for st, text in rules], widths=[27, 73]),
    ]
