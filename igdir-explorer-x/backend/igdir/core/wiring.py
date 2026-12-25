"""Bağlantı şeması: seçilen ürünlere göre uçlar, teller ve elektrik denetimi.

Uç adları ve gerilim sınırları wiring.json'da, kaynak bağlantısıyla durur. Belgesi bulunmayan ürünün teli
çizilmez, nedeni "missing" listesinde görünür. Tel boyları 3B modelden ölçülmüş tasarım değerleridir.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from .sizing import AMPACITY, catalog
from .spec import DATA_DIR
from .text import num as tr

Selection = dict[str, dict[str, Any] | None]

#: Çok telli bakırın direnci, Ω/m (20 °C)
OHM_M = {12: 0.0052, 14: 0.0083, 18: 0.021, 24: 0.084}
#: Her tele uç sıyırma ve pabuç için eklenen pay, m
END_ALLOWANCE = 0.05
CABLE_ITEM = {12: "kablo_ana", 14: "kablo_silikon", 18: "kablo_motor", 24: "kablo_sinyal"}
USED = ("belge", "yonga", "standart", "edilgen", "fis")


@lru_cache(maxsize=1)
def data() -> dict[str, Any]:
    return json.loads((DATA_DIR / "wiring.json").read_text("utf-8"))


@dataclass(slots=True)
class Device:
    id: str
    name: str
    item: str
    option: dict[str, Any]
    where: str
    level: str
    note: str
    source: dict[str, str] | None
    pins: dict[str, dict[str, Any]]
    raw: dict[str, Any]
    why: str = ""  # tellerin neden çizilmediği


@dataclass(slots=True)
class Wire:
    code: str
    group: str
    a: tuple[str, str]
    b: tuple[str, str]
    awg: int | None = None
    color: str | None = None
    length: float = 0.0
    kart: bool = False
    own: bool = False
    cable: str = ""
    note: str = ""
    kind: str = "signal"
    amps: float | None = None
    limit: float | None = None


@dataclass
class Plan:
    devices: dict[str, Device]
    wires: list[Wire]
    missing: list[dict[str, Any]]
    ports: dict[str, Any] = field(default_factory=dict)
    cut: set[tuple[str, str]] = field(default_factory=set)  # çizilmeyen tellerin uçları

    def pin(self, end: tuple[str, str]) -> dict[str, Any]:
        return self.devices[end[0]].pins[end[1]]


# ---------------------------------------------------------------- uçların çözülmesi


def _context(axle: dict[str, Any] | None = None) -> dict[str, Any]:
    p = data()["pinmap"]
    ctx = {"trig": p["trig"], "echo0": p["echo"][0], "echo1": p["echo"][1]} | {f"{s}_{k}": g for s in ("sol", "sag") for k, g in p[s].items()}
    if axle:
        ctx |= {k: axle[k] for k in ("pwm", "ina", "inb", "cs", "enc_a", "enc_b", "fuse")} | {"ax": axle["id"]}
        ctx |= {f"{s}{i}": axle[s][i] for s in ("sol", "sag") for i in range(3)}
    return ctx


def fill(text: str, ctx: dict[str, Any]) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: str(ctx[m[1]]), text)


def esp_pins(side: str) -> dict[str, str]:
    """Kontrol kartının kullanılan GPIO'ları ve görevleri."""
    p = data()["pinmap"]
    out: dict[str, str] = {}
    for ax in p["axles"]:
        for key, use in (("cs", "CS"), ("pwm", "PWM"), ("ina", "INA"), ("inb", "INB"), ("enc_a", "ENK A"), ("enc_b", "ENK B")):
            out[str(ax[key])] = f"{use} {ax['name'].split()[0].lower()}"
    pair = "ön" if side == "sol" else "arka"
    out[str(p["trig"])] = f"TRIG {pair}"
    for gpio, hand in zip(p["echo"], ("sol", "sağ"), strict=True):
        out[str(gpio)] = f"ECHO {pair} {hand}"
    names = {"estop": "ACİL bilgi", "gnss": "GNSS RX", "sda": "SDA", "scl": "SCL", "rf_rx": "TELSİZ RX", "rf_tx": "TELSİZ TX"}
    for key, gpio in p[side].items():
        out[str(gpio)] = names[key]
    return out


def _device(id: str, d: dict[str, Any], sel: Selection) -> Device | None:
    t = data()["templates"]
    if d.get("tpl") == "servo":
        s = t["servo"][d["item"]]
        # Mikro servo kendi 3 telli fişiyle karta takılır, ötekilerin besleme telleri klemensten gelir
        pins = {"F": {"t": "fis", "l": "3'lü fiş"}} if d["item"] == "servo_kucuk" else {"+": {"t": "pi", "v": s["v"], "a": s["a"], "l": "+ kırmızı"}, "-": {"t": "g", "l": "- kahverengi"}, "S": {"t": "si", "max": 6, "vih": None, "l": "S turuncu"}}
        d = {"docs": s["docs"], "source": s["source"], "note": "Tel renkleri yaygın servo düzenidir. Enerji vermeden önce etiketinden doğrulayın.", "pins": pins} | d
    elif d.get("tpl"):
        d = t[d["tpl"]] | d
    if side := d.get("esp"):
        d = t["esp"] | d
        d["pins"] = d["pins"] | {gpio: t["gpio"] | {"l": f"{gpio} · {use}"} for gpio, use in esp_pins(side).items()}
    pick = sel.get(d["item"])
    if not pick or (need := d.get("needs")) and not sel.get(need):
        return None
    option = pick["option"]
    if (when := d.get("when")) and any((sel.get(i) or {}).get("option", {}).get("id") not in ids for i, ids in when.items()):
        return None
    if v := d.get("variants", {}).get(option["id"]):
        d = d | v
    docs = d["docs"]
    level = docs if isinstance(docs, str) else docs.get(option["id"], "disi")
    why = d.get("missing", "")
    if level not in USED:
        why = d.get("else", data()["levels"][level]["text"]) if level == "disi" else data()["levels"][level]["text"]
    return Device(id, d["name"], d["item"], option, d.get("where", ""), level, d.get("note", ""), d.get("source") if level in USED else None, d["pins"], d, why)


def _ports(dev: dict[str, Device]) -> tuple[list[tuple[tuple[str, str], tuple[str, str], str]], dict[str, Any]]:
    """USB ve CSI kablolarını girişlere dağıtır. Yüksek hızlı aygıtlar bilgisayara, ötekiler çoklayıcıya gider."""
    pi, hub = dev.get("pi"), dev.get("hub")
    cables: list[tuple[tuple[str, str], tuple[str, str], str]] = []
    info: dict[str, Any] = {"usb": [], "csi": [], "left": []}
    if not pi or pi.level not in USED:
        return cables, info

    def cable(d: Device, kind: str) -> str:
        c = d.raw.get("cable", "")
        return c if isinstance(c, str) else c.get(d.option["id"], c.get(kind, ""))

    def iface(id: str) -> str:
        return dev[id].option.get("props", {}).get("iface", "usb")

    own = [("pi", p) for p in pi.raw["usb"]]
    side: list[tuple[str, str]] = []
    if hub:
        cables.append((own.pop(0), ("hub", "PC"), cable(hub, "usb")))
        side = [("hub", p) for p in hub.raw["usb"]]
    cams = [c for c in ("kam_stereo", "kam_on", "kam_kol") if c in dev and iface(c) == "usb"]
    small = [d for d in ("lidar", "esp_sol", "esp_sag") if d in dev]
    fast = [*cams[:2], *(["wifi"] if "wifi" in dev else []), *cams[2:]]
    queue = [(d, own, side) for d in fast] + [(d, side, own) for d in small] if hub else [(d, own, side) for d in [*cams[:1], *small, *cams[1:], *(["wifi"] if "wifi" in dev else [])]]
    for d, first, second in queue:
        port = first.pop(0) if first else second.pop(0) if second else None
        if port is None:
            info["left"].append(dev[d].name)
        else:
            cables.append((port, (d, "USB"), cable(dev[d], "usb")))
    slots = [("pi", p) for p in pi.raw["csi"]]
    for c in ("kam_on", "kam_stereo"):
        if c in dev and iface(c) == "csi":
            lanes = ["SOL", "SAG"] if dev[c].option["props"].get("csi") == 2 else ["CSI"]
            for lane in lanes:
                if slots:
                    cables.append((slots.pop(0), (c, lane), cable(dev[c], "csi")))
                else:
                    info["left"].append(dev[c].name)
    info["usb"] = [f"{dev[a[0]].name} {dev[a[0]].pins[a[1]].get('l', a[1])}: {dev[b[0]].name}" for a, b, _ in cables]
    return cables, info


def resolve(sel: Selection) -> Plan:
    """Seçimdeki ürünlerin uçlarını ve aralarındaki telleri çıkarır."""
    spec = data()
    dev: dict[str, Device] = {}
    used: dict[str, int] = {}
    for id, d in spec["devices"].items():
        item = _device(id, d, sel)
        if item is None:
            continue
        # Paketteki adet: iki kanallı sürücü tek karttır, bu yüzden adet aynen sayılır
        used[item.item] = used.get(item.item, 0) + 1
        if d.get("tpl") in ("sonar", "mosfet", "shifter") and used[item.item] > sel[item.item]["qty"]:
            continue
        dev[id] = item

    wires: list[Wire] = []
    lost: dict[tuple[str, str], list[str]] = {}
    cut: set[tuple[str, str]] = set()
    computer = (sel.get("ana_bilgisayar") or {}).get("option", {}).get("id")

    def add(code: str, group: str, w: dict[str, Any], ctx: dict[str, Any]) -> None:
        a, b = (tuple(fill(w[k], ctx).split(".", 1)) for k in ("a", "b"))
        if a[0] not in dev or b[0] not in dev or w.get("only", computer) != computer:
            return
        for end in (a, b):
            d = dev[end[0]]
            if d.level not in USED or end[1] not in d.pins:
                if d.level in USED and not d.raw.get("missing"):
                    raise KeyError(f"{end[0]}.{end[1]} ucu tanımlı değil ({code})")
                lost.setdefault((d.id, d.why), []).append(code)
                cut.update((a, b))
                return
        wires.append(Wire(code, group, a, b, w.get("awg"), w.get("c"), w.get("l", 0.0), w.get("kart", False), w.get("own", False), w.get("cable", ""), w.get("n", "")))

    for g in spec["groups"]:
        runs = [(f"{g['id']}{i + 1}-", _context(ax)) for i, ax in enumerate(spec["pinmap"]["axles"])] if g.get("per") else [(g["id"], _context())]
        for prefix, ctx in runs:
            n = k = 0
            for w in g["wires"]:
                # Kart üstündeki lehim bağlantısı ayrı sayılır: etiket yalnız gerçek tele yapıştırılır
                if w.get("kart"):
                    k += 1
                    code = f"{prefix}k{k}"
                else:
                    n += 1
                    code = f"{prefix}{n:02d}"
                add(code, g["id"], w, ctx)
    cables, ports = _ports(dev)
    for i, (a, b, text) in enumerate(cables):
        if dev[b[0]].level in USED and dev[a[0]].level in USED:
            wires.append(Wire(f"P{i + 1:02d}", "P", a, b, cable=text))
    missing = [{"device": d, "name": dev[d].name, "option": dev[d].option["name"], "reason": why, "wires": codes} for (d, why), codes in lost.items()]
    return Plan(dev, wires, missing, ports, cut)


# ---------------------------------------------------------------- hatlar


class _Sets:
    def __init__(self) -> None:
        self.up: dict[Any, Any] = {}

    def find(self, x: Any) -> Any:
        self.up.setdefault(x, x)
        while self.up[x] != x:
            self.up[x] = self.up[self.up[x]]
            x = self.up[x]
        return x

    def join(self, a: Any, b: Any) -> None:
        self.up[self.find(a)] = self.find(b)


def _nets(plan: Plan) -> dict[Any, set[tuple[str, str]]]:
    """Elektriksel olarak aynı gerilimdeki uçlar: teller ve içinden akım geçen parçalar birleştirilir."""
    s = _Sets()
    for w in plan.wires:
        s.join(w.a, w.b)
    for d in plan.devices.values():
        for a, b in d.raw.get("thru", []):
            if a in d.pins and b in d.pins:
                s.join((d.id, a), (d.id, b))
    out: dict[Any, set[tuple[str, str]]] = {}
    for end in list(s.up):
        out.setdefault(s.find(end), set()).add(end)
    return out


def _supply_kind(volts: list[float]) -> str:
    v = max(volts)
    return "12v" if v > 8 else "6v" if v > 5.5 else "5v" if v > 4 else "3v3"


def classify(plan: Plan) -> tuple[dict[Any, set[tuple[str, str]]], dict[tuple[str, str], tuple[str, list[float] | None]]]:
    """Her uç için hat türü ve hattın gerilim aralığı."""
    nets = _nets(plan)
    of: dict[tuple[str, str], tuple[str, list[float] | None]] = {}
    for ends in nets.values():
        pins = [plan.pin(e) for e in ends]
        src = [p["v"] for p in pins if p["t"] == "po"]
        types = {p["t"] for p in pins}
        volts = [min(v[0] for v in src), max(v[1] for v in src)] if src else None
        if volts:
            kind = _supply_kind(volts)
        elif "fis" in types:
            kind = "fis"
        elif "g" in types:
            kind = "gnd"
        elif "m" in types:
            kind = "motor"
        elif any(e[1] in ("SDA", "SCL") for e in ends):
            kind = "i2c"
        elif any(e[1] in ("RXD", "TXD", "RX", "TX") for e in ends):
            kind = "uart"
        else:
            kind = "signal"
        for e in ends:
            of[e] = (kind, volts)
    for w in plan.wires:
        w.kind = of[w.a][0]
    return nets, of


# ---------------------------------------------------------------- akım ve koruma


@dataclass(slots=True)
class _Flow:
    """Bir uçtan yüke doğru: toplam akım ve belgesi olmayan yükler."""

    amps: float = 0.0
    unknown: list[str] = field(default_factory=list)


def _walk(plan: Plan, of: dict[tuple[str, str], tuple[str, list[float] | None]]) -> dict[str, Any]:
    """Besleme hatlarını kaynaktan yüke izler. Her telde akım, öndeki koruma ve gerilim düşümü hesaplanır."""
    near: dict[tuple[str, str], list[tuple[tuple[str, str], dict[str, Any]]]] = {}

    def link(a: tuple[str, str], b: tuple[str, str], e: dict[str, Any]) -> None:
        near.setdefault(a, []).append((b, e))
        near.setdefault(b, []).append((a, e))

    for w in plan.wires:
        if of[w.a][0] in ("12v", "6v", "5v", "3v3", "motor"):
            link(w.a, w.b, {"wire": w})
    for d in plan.devices.values():
        fuses = d.raw.get("fuses", {})
        for a, b in d.raw.get("thru", []):
            if a in d.pins and b in d.pins and (d.id, a) in of and of[(d.id, a)][0] != "gnd":
                link((d.id, a), (d.id, b), {"fuse": d.raw.get("fuse") or fuses.get(b), "ohm": d.raw.get("ohm"), "dev": d.id, "out": b})
        for a, b in d.raw.get("feeds", []):
            near.setdefault((d.id, a), []).append(((d.id, b), {"dev": d.id, "out": b}))

    fuses: dict[str, dict[str, Any]] = {}
    drops: list[dict[str, Any]] = []
    conv: dict[str, _Flow] = {}
    unfused: list[Wire] = []

    def source_amps(d: Device) -> _Flow:
        """Dönüştürücünün girişinden çektiği akım, çıkışındaki yüke göre."""
        if d.id not in conv:
            out = visit((d.id, d.raw["out"]), None, d.raw.get("limit", {}).get(d.option["id"]) or plan.devices[d.id].pins[d.raw["out"]]["a"], f"{d.name} akım sınırı", 0.0, 0.0)
            conv[d.id] = out
        out = conv[d.id]
        volts = of[(d.id, d.raw["in"])][1] if (d.id, d.raw["in"]) in of else None
        lo = volts[0] if volts else 9.9
        return _Flow(out.amps * d.raw["volt"] / (d.raw["eff"] * lo), out.unknown)

    def visit(end: tuple[str, str], came: Any, limit: float | None, by: str, ohm: float, volt: float) -> _Flow:
        d, p = plan.devices[end[0]], plan.pin(end)
        flow = _Flow()
        if p["t"] == "pi":
            if d.raw.get("in") == end[1]:
                s = source_amps(d)
                flow = _Flow(s.amps, list(s.unknown))
            else:
                flow = _Flow(p.get("a") or 0.0, [] if p.get("a") else [d.name])
        elif p["t"] == "m" and d.item == "motor":
            flow = _Flow(d.option.get("props", {}).get("stall_a") or 0.0)
        elif p.get("load"):
            flow = _Flow(0.0, [d.name])
        for other, e in near.get(end, []):
            if e is came or (e.get("dev") == d.id and "wire" not in e and "fuse" not in e and p["t"] != "pi"):
                continue
            w: Wire | None = e.get("wire")
            lim, name = limit, by
            if e.get("fuse") and (lim is None or e["fuse"] < lim):
                lim, name = e["fuse"], f"{plan.devices[e['dev']].name} {plan.devices[e['dev']].pins[e['out']].get('l', '')}".strip()
            if e.get("ohm") and (v := of[end][1]):
                r = v[1] / e["ohm"]
                if lim is None or r < lim:
                    lim, name = r, f"{e['ohm']} Ω direnç"
            step = (w.length * OHM_M[w.awg]) if w and w.awg else 0.0
            sub = visit(other, e, lim, name, ohm + step, volt)
            if "feeds" in d.raw and "wire" not in e and p["t"] == "pi":
                # Sürücünün kendi akımı motorların toplamıdır, iki kez sayılmaz
                sub = _Flow(0.0, sub.unknown)
            if w:
                w.amps, w.limit = sub.amps, lim
                w_by[w.code] = name
                if lim is None:
                    unfused.append(w)
            if e.get("fuse"):
                fuses[f"{e['dev']}.{e['out']}"] = {"dev": e["dev"], "pin": e["out"], "fuse": e["fuse"], "amps": sub.amps, "unknown": list(sub.unknown)}
            flow.amps += sub.amps
            flow.unknown += sub.unknown
        return flow

    w_by: dict[str, str] = {}
    sources = [(d.id, k) for d in plan.devices.values() for k, p in d.pins.items() if p["t"] == "po" and (d.id, k) in of]
    for end in sources:
        d = plan.devices[end[0]]
        if d.raw.get("out") == end[1]:
            source_amps(d)
        else:
            # Batarya sigortaya kadar korumasızdır, kart çıkışları kendi akım sınırıyla korunur
            visit(end, None, None if d.id == "batarya" else plan.pin(end)["a"], d.name, 0.0, 0.0)

    # Gerilim düşümü: kaynaktan yüke giden yol, dönüş teli aynı sayılır
    def fall(end: tuple[str, str], came: Any, lost: float) -> None:
        p = plan.pin(end)
        volts = of[end][1]
        if p["t"] == "pi" and volts and lost:
            drops.append({"dev": end[0], "pin": end[1], "drop": 2 * lost, "volts": volts[0], "min": (p["v"] or [None])[0]})
        for other, e in near.get(end, []):
            if e is came or "wire" not in e and "fuse" not in e:
                continue
            w = e.get("wire")
            fall(other, e, lost + (min(w.amps or 0.0, w.limit or 1e9) * w.length * OHM_M[w.awg] if w and w.awg else 0.0))

    for end in sources:
        fall(end, None, 0.0)
    return {"fuses": fuses, "drops": drops, "conv": conv, "by": w_by, "unfused": unfused}


# ---------------------------------------------------------------- denetim


def checks(plan: Plan, nets: dict[Any, set[tuple[str, str]]], of: dict[tuple[str, str], tuple[str, list[float] | None]], flow: dict[str, Any], cables: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    dev = plan.devices

    def add(id: str, title: str, status: str, detail: str, devices: list[str] | None = None, need: str = "", have: str = "") -> None:
        out.append({"id": id, "title": title, "status": status, "detail": detail, "devices": devices or [], "need": need, "have": have})

    label = lambda e: f"{dev[e[0]].name} {dev[e[0]].pins[e[1]].get('l', e[1])}"  # noqa: E731

    # ---- besleme
    bad, dry, open_, ok = [], [], [], 0
    for id, d in dev.items():
        if d.level not in USED:
            continue
        for k, p in d.pins.items():
            if p["t"] != "pi" or not p.get("v") and p.get("nom") is None:
                continue
            volts = of.get((id, k), (None, None))[1]
            if volts is None and (id, k) in plan.cut:
                continue
            if volts is None:
                dry.append((id, k))
            elif p["v"] is None:
                open_.append((id, k))
            elif volts[0] < p["v"][0] - 1e-9 or volts[1] > p["v"][1] + 1e-9:
                bad.append((id, k, volts, p["v"]))
            else:
                ok += 1
    if bad:
        add("besleme", "Besleme gerilimi", "fail", "Bu uçlar sınırının dışında gerilim alıyor: " + ", ".join(f"{label(b)} ({tr(b[2][0], 1)}-{tr(b[2][1], 1)} V, sınır {tr(b[3][0], 1)}-{tr(b[3][1], 1)} V)" for b in bad) + ".", [b[0] for b in bad])
    elif dry:
        add("besleme", "Besleme gerilimi", "fail", "Bu uçlara besleme gelmiyor: " + ", ".join(label(e) for e in dry) + ". Hattaki bir parça listeden çıkarılmış olabilir.", [e[0] for e in dry])
    else:
        add("besleme", "Besleme gerilimi", "ok", f"{ok} besleme ucunun hepsi, üreticinin verdiği aralıkta gerilim alıyor. Batarya boşken ve doluyken ayrı ayrı bakıldı.")
    if open_:
        names = ", ".join(sorted({dev[e[0]].name for e in open_}))
        add("sinir_yok", "Gerilim sınırı belgelenmemiş", "unknown", f"{names}: 12 V'luk olarak satılıyor, üst sınırı yazan belge yok. Dolu bataryada 12,6 V alırlar. Montajdan önce ayarlı güç kaynağıyla 12,6 V'ta deneyin.", [e[0] for e in open_])
    clash = [ends for ends in nets.values() if sum(plan.pin(e)["t"] == "po" for e in ends) > 1 or any(plan.pin(e)["t"] == "po" for e in ends) and any(plan.pin(e)["t"] == "g" for e in ends)]
    add("kisa_devre", "Kısa devre ve çift besleme", "fail" if clash else "ok", "Aynı hatta iki kaynak ya da kaynakla toprak birleşiyor: " + ", ".join(label(e) for e in sorted(clash[0])[:4]) if clash else "Hiçbir besleme hattı toprağa ya da ikinci bir kaynağa değmiyor.")

    # ---- toprak
    s = _Sets()
    for w in plan.wires:
        if w.kind in ("gnd", "fis"):
            s.join(("n", w.a) if w.kind == "gnd" else ("d", w.a[0]), ("n", w.b) if w.kind == "gnd" else ("d", w.b[0]))
    for id, d in dev.items():
        for k, p in d.pins.items():
            if p["t"] == "g":
                s.join(("n", (id, k)), ("d", id))
        for a, b in d.raw.get("thru", []):
            if (id, a) in of and of[(id, a)][0] == "gnd":
                s.join(("n", (id, a)), ("n", (id, b)))
    home = s.find(("d", "batarya"))
    lone = [id for id, d in dev.items() if d.level in USED and any(p["t"] == "g" and (id, k) in of for k, p in d.pins.items()) and s.find(("d", id)) != home]
    add("toprak", "Ortak toprak", "fail" if lone else "ok", "Batarya eksisine bağlanmayan parçalar: " + ", ".join(dev[i].name for i in lone) + "." if lone else "Bütün kartların toprağı sigorta kutusunun eksi barasında birleşiyor. Ortak toprak olmadan sinyaller okunmaz.", lone)

    # ---- sigorta ve kablo
    weak, tight = [], None
    for w in plan.wires:
        if w.awg is None or w.limit is None:
            continue
        cap = AMPACITY[w.awg]
        if w.limit > cap:
            weak.append((w, cap))
        if tight is None or cap / w.limit < AMPACITY[tight.awg] / tight.limit:
            tight = w
    raw = [w for w in flow["unfused"] if w.length > 0.10 + 1e-9]
    if weak or raw:
        text = "; ".join([f"{w.code} teli {tr(c, 1)} A taşır, önündeki koruma {tr(w.limit, 0)} A" for w, c in weak] + [f"{w.code} teli sigortasız ve {tr(w.length * 100, 0)} cm" for w in raw])
        add("kablo_koruma", "Kablo koruması", "fail", f"Kısa devrede kablo sigortadan önce ısınır: {text}.", sorted({w.a[0] for w, _ in weak} | {w.a[0] for w in raw}))
    elif tight:
        add("kablo_koruma", "Kablo koruması", "ok", f"Her telin taşıma sınırı önündeki sigortadan büyük. En az pay {tight.code} telinde ({flow['by'][tight.code]}).", [], f"{tr(tight.limit, 1)} A", f"{tr(AMPACITY[tight.awg], 1)} A")
    low = [f for f in flow["fuses"].values() if f["dev"] != "sig_ana" and f["fuse"] < 1.25 * f["amps"]]
    blind = sorted({n for f in flow["fuses"].values() if f["fuse"] <= 2 for n in f["unknown"]})
    name = lambda f: dev[f["dev"]].name + (f" {f['pin']}" if len(dev[f["dev"]].raw.get("fuses", {})) else "")  # noqa: E731
    if low:
        add("sigorta_yuk", "Sigorta değerleri", "warn", "Sigorta, beklenen akımın 1,25 katından küçük: " + ", ".join(f"{name(f)} ({tr(f['amps'], 1)} A yük, {f['fuse']} A sigorta)" for f in low) + ". Yokuşta ya da kalkışta atabilir.", [f["dev"] for f in low])
    else:
        worst = max((f for f in flow["fuses"].values() if f["dev"] != "sig_ana"), key=lambda f: f["amps"] / f["fuse"], default=None)
        if worst:
            add("sigorta_yuk", "Sigorta değerleri", "ok", f"Her sigorta, beklenen akımın en az 1,25 katı. En dolu hat {name(worst)}: iki motor aynı anda kilitlenirse {tr(worst['amps'], 0)} A çeker." if worst["dev"] == "kutu" and worst["pin"] in ("F1", "F2", "F3") else f"Her sigorta, beklenen akımın en az 1,25 katı. En dolu hat {name(worst)}.", [], f"{tr(1.25 * worst['amps'], 1)} A", f"{worst['fuse']} A")
    if blind:
        add("yuk_belgesiz", "Akımı belgelenmemiş yük", "unknown", f"{', '.join(blind)}: durma akımı belgelenmemiş. İlk çalıştırmada akımı ölçün, 1,6 A'i aşarsa sigortayı değil motoru değiştirin.", [])
    over = [(d, f) for d, f in flow["conv"].items() if f.amps > (dev[d].raw.get("limit", {}).get(dev[d].option["id"]) or 1e9) + 1e-9]
    full = max(flow["conv"].items(), key=lambda kv: kv[1].amps / (dev[kv[0]].raw["limit"].get(dev[kv[0]].option["id"]) or 1e9), default=None)
    if over:
        add("donusturucu", "Dönüştürücü yükü", "warn", "; ".join(f"{dev[d].name}: beklenen en yüksek akım {tr(f.amps, 1)} A, sınır {tr(dev[d].raw['limit'][dev[d].option['id']], 0)} A" for d, f in over) + ". Tam yükte gerilim düşebilir.", [d for d, _ in over])
    elif full:
        add("donusturucu", "Dönüştürücü yükü", "ok", f"En dolu dönüştürücü {dev[full[0]].name}.", [], f"{tr(full[1].amps, 1)} A", f"{tr(dev[full[0]].raw['limit'][dev[full[0]].option['id']], 0)} A")
    if flow["drops"]:
        w = max(flow["drops"], key=lambda d: d["drop"] / d["volts"])
        # Etiketteki "3,3 V" gibi anma değerleri için %3 pay bırakılır
        short = [d for d in flow["drops"] if d["min"] and d["volts"] - d["drop"] < 0.97 * d["min"]]
        share = w["drop"] / w["volts"]
        add("dusum", "Gerilim düşümü", "fail" if short else "ok" if share <= 0.04 else "warn", ("Bu uçlarda gerilim sınırın altına iner: " + ", ".join(label((d["dev"], d["pin"])) for d in short) + "." if short else f"En uzun yol {label((w['dev'], w['pin']))}. Gidiş ve dönüş teli birlikte hesaplandı."), [d["dev"] for d in short], "%4 altı", f"%{tr(share * 100, 1)}")

    # ---- sinyaller
    wrong: list[str] = []
    n = 0
    for w in plan.wires:
        for a, b in ((w.a, w.b), (w.b, w.a)):
            p, q = plan.pin(a), plan.pin(b)
            if p["t"] not in ("so", "io", "ao") or q["t"] not in ("si", "io"):
                continue
            n += 1
            if p["hi"] > q["max"]:
                wrong.append(f"{w.code}: {label(a)} {tr(p['hi'], 1)} V verir, {label(b)} en çok {tr(q['max'], 1)} V alır")
            elif q.get("vih") and p["hi"] < q["vih"] and p["t"] != "ao":
                wrong.append(f"{w.code}: {label(a)} {tr(p['hi'], 1)} V verir, {label(b)} en az {tr(q['vih'], 1)} V ister")
    add("sinyal", "Sinyal seviyesi", "fail" if wrong else "ok", ("; ".join(wrong) + ".") if wrong else "Her giriş, bağlı olduğu çıkışın gerilimine dayanıyor ve onu yüksek seviye olarak okuyor. 5 V'luk enkoder ve ECHO hatları çeviriciden geçiyor.", [], "", f"{n} yön")
    bus: dict[str, dict[str, str]] = {}
    twin = []
    for id, d in dev.items():
        if d.raw.get("address") and d.level in USED:
            seat = bus.setdefault(d.raw["bus"], {})
            if d.raw["address"] in seat:
                twin.append(id)
            seat[d.raw["address"]] = d.name
    add("i2c", "I²C adresleri", "fail" if twin else "ok", "Aynı hatta aynı adres var." if twin else "Aynı hatta iki kez kullanılan adres yok: " + "; ".join(f"{dev[b].name if b in dev else b} hattında {', '.join(f'{n} {a}' for a, n in seat.items())}" for b, seat in bus.items()) + ".", twin)
    pins = _pin_faults()
    add("pin", "ESP32 pinleri", "fail" if pins else "ok", "; ".join(pins) if pins else "Hiçbir pin iki kez kullanılmıyor. Açılış, flash, PSRAM, USB ve seri port pinleri boş bırakıldı. Akım ölçümü ADC1 pinlerinde.", ["esp_sol", "esp_sag"], "", f"{len(esp_pins('sol'))} + {len(esp_pins('sag'))} pin")
    left = plan.ports.get("left", [])
    if plan.ports.get("usb"):
        add("port", "USB ve kamera girişleri", "fail" if left else "ok", f"Boş giriş kalmadığı için bağlanamayanlar: {', '.join(left)}. Listeye USB çoklayıcı ekleyin." if left else "Her aygıta bir giriş düşüyor.", ["pi", "hub"] if "hub" in dev else ["pi"], "", f"{len(plan.ports['usb'])} kablo")

    # ---- kablo miktarı ve belgeler
    lack = [c for c in cables if c["have"] is not None and c["need"] > c["have"] + 1e-9]
    none = [c for c in cables if c["have"] is None]
    if lack or none:
        text = [f"{c['awg']} AWG {c['color']}: {tr(c['need'], 1)} m gerekir, listede {tr(c['have'], 1)} m var" for c in lack] + [f"{c['awg']} AWG {c['color']} listede yok" for c in none]
        add("kablo_boy", "Kablo miktarı", "warn", "; ".join(text) + ".", [])
    elif cables:
        add("kablo_boy", "Kablo miktarı", "ok", "Listedeki kablolar bütün tellere yetiyor. Boylar 3B modelden alındı, kesmeden önce yerinde ölçün.", [], f"{tr(sum(c['need'] for c in cables), 0)} m", f"{tr(sum(c['have'] for c in cables), 0)} m")
    std = sorted({d.option["name"] for d in dev.values() if d.level == "standart"})
    if std:
        add("belge", "Ölçülmesi gereken uçlar", "warn", f"Bu ürünlerin üretici belgesi yok, uçları yaygın işarete göre çizildi: {', '.join(std)}. Enerji vermeden önce ölçü aletiyle doğrulayın.", [id for id, d in dev.items() if d.level == "standart"])
    if plan.missing:
        add("cizilmeyen", "Çizilmeyen bağlantılar", "unknown", "; ".join(f"{m['name']} ({m['option']}): {m['reason']}" for m in _by_product(plan.missing)), sorted({m["device"] for m in plan.missing}))
    return out


def _by_product(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aynı ürünün aynı nedeni bir kez yazılır."""
    seen: dict[tuple[str, str], dict[str, Any]] = {}
    for r in rows:
        key = (r["option"], r["reason"])
        if key in seen:
            seen[key]["wires"] = seen[key]["wires"] + r["wires"]
        else:
            seen[key] = dict(r)
    return list(seen.values())


@lru_cache(maxsize=1)
def _pin_faults() -> tuple[str, ...]:
    """Pin düzeninin kart kurallarına uygunluğu."""
    p = data()["pinmap"]
    out: list[str] = []
    for side in ("sol", "sag"):
        used = [ax[k] for ax in p["axles"] for k in ("cs", "pwm", "ina", "inb", "enc_a", "enc_b")] + [p["trig"], *p["echo"], *p[side].values()]
        out += [f"GPIO{g} iki kez kullanılıyor" for g in sorted({g for g in used if used.count(g) > 1})]
        out += [f"GPIO{g} kullanılamaz ({p['forbidden'][str(g)]})" for g in used if str(g) in p["forbidden"]]
        out += [f"GPIO{ax['cs']} ADC1 pini değil" for ax in p["axles"] if not p["adc1"][0] <= ax["cs"] <= p["adc1"][1]]
    return tuple(dict.fromkeys(out))


def circuits(plan: Plan, of: dict[tuple[str, str], tuple[str, list[float] | None]], flow: dict[str, Any]) -> list[dict[str, Any]]:
    """Her sigortanın ve dönüştürücü çıkışının gerilimi, en yüksek akımı, koruması, kablosu ve beslediği parçalar."""
    near: dict[tuple[str, str], list[tuple[tuple[str, str], Wire | None]]] = {}
    for w in plan.wires:
        near.setdefault(w.a, []).append((w.b, w))
        near.setdefault(w.b, []).append((w.a, w))
    for d in plan.devices.values():
        for a, b in [*d.raw.get("thru", []), *d.raw.get("feeds", [])]:
            near.setdefault((d.id, a), []).append(((d.id, b), None))

    def loads(start: tuple[str, str]) -> list[str]:
        """Hattın ucundaki yükler. Dönüştürücüye gelince durur, onun çıkışı ayrı satırdır.

        Uçta "as" adı varsa yük o adla sayılır: altı motorun 5 V ucu altı motor değil, altı enkoderdir.
        """
        seen, todo = {start}, [start]
        names: dict[str, set[str]] = {}
        while todo:
            end = todo.pop(0)
            d, p = plan.devices[end[0]], plan.pin(end)
            if end != start and (p["t"] in ("pi", "m") or p.get("load")) and d.id != start[0]:
                names.setdefault(p.get("as", d.name), set()).add(d.id)
            for other, _ in near.get(end, []):
                if other not in seen and plan.pin(other)["t"] != "g":
                    seen.add(other)
                    todo.append(other)
        return [n if len(ids) == 1 else f"{n} ({len(ids)})" for n, ids in names.items()]

    out = []
    for key, f in flow["fuses"].items():
        end = (f["dev"], f["pin"])
        d = plan.devices[end[0]]
        if not near.get(end):
            continue  # yuvası boş: bu seçimde hatta bir şey bağlı değil
        gauge = [w.awg for _, w in near.get(end, []) if w and w.awg]
        many = len(d.raw.get("fuses", {})) > 1
        out.append({"id": key, "name": f"{d.name} {end[1]}" if many else re.sub(r" \d+ A$", "", d.name), "type": "sigorta", "volts": of[end][1], "amps": round(f["amps"], 1), "limit": f["fuse"],
                    "awg": max(gauge, default=None), "loads": ["Bütün hatlar"] if end[0] == "sig_ana" else loads(end), "unknown": sorted(set(f["unknown"]))})
    for id, f in flow["conv"].items():
        d = plan.devices[id]
        end = (id, d.raw["out"])
        gauge = [w.awg for _, w in near.get(end, []) if w and w.awg]
        out.append({"id": f"{id}.{end[1]}", "name": f"{d.name} çıkışı", "type": "donusturucu", "volts": of[end][1], "amps": round(f.amps, 1), "limit": d.raw.get("limit", {}).get(d.option["id"]) or plan.pin(end)["a"],
                    "awg": max(gauge, default=None), "loads": loads(end), "unknown": sorted(set(f.unknown))})
    return out


# ---------------------------------------------------------------- kesim listesi


def cable_list(plan: Plan, sel: Selection) -> list[dict[str, Any]]:
    """Kesit ve renge göre toplam boy, uç payıyla. Listedeki kabloyla karşılaştırılır."""
    need: dict[tuple[int, str], dict[str, float]] = {}
    for w in plan.wires:
        if w.awg and w.length and not w.own:
            row = need.setdefault((w.awg, w.color or ""), {"need": 0.0, "count": 0})
            row["need"] += w.length + END_ALLOWANCE
            row["count"] += 1
    out = []
    for (awg, color), row in sorted(need.items()):
        pick = sel.get(CABLE_ITEM[awg])
        have: float | None = None
        if pick:
            props = pick["option"].get("props", {})
            colors = {c for g, c in need if g == awg}
            if props.get("reel"):
                # Makara tek renktir, takımda birkaç renk bir arada gelir
                reels = pick["qty"] * props.get("colors", 1)
                have = props["reel"] * max(1, reels // len(colors)) if reels >= len(colors) else 0.0
            else:
                have = pick["qty"] * pick["option"].get("units", 1) / 2
        out.append({"awg": awg, "color": color, "need": round(row["need"], 2), "count": row["count"], "have": have, "item": CABLE_ITEM[awg]})
    return out


# ---------------------------------------------------------------- toplu sonuç


def _key(sel: Selection) -> tuple[tuple[str, str, int], ...]:
    items = {d.get("item") or data()["templates"][d["tpl"]]["item"] for d in data()["devices"].values()} | set(CABLE_ITEM.values())
    return tuple(sorted((i, s["option"]["id"], s["qty"]) for i, s in sel.items() if s and i in items))


@lru_cache(maxsize=32)
def _build(key: tuple[tuple[str, str, int], ...]) -> dict[str, Any]:
    options = {i["id"]: {o["id"]: o for o in i["options"]} for i in catalog()["items"]}
    sel: Selection = {item: {"option": options[item][opt], "qty": qty} for item, opt, qty in key}
    plan = resolve(sel)
    nets, of = classify(plan)
    flow = _walk(plan, of)
    cables = cable_list(plan, sel)
    rows = checks(plan, nets, of, flow, cables)
    from .schematic import sheets  # yerleşim ayrı modülde, döngüsel içe aktarma olmasın

    return {
        "plan": plan,
        "public": {
            "devices": [{"id": d.id, "name": d.name, "item": d.item, "option": d.option["id"], "product": d.option["name"], "where": d.where, "level": d.level, "note": d.note, "source": d.source, "why": d.why,
                         "pins": [{"id": k, "label": p.get("l", k), "type": p["t"], "v": p.get("v"), "a": p.get("a")} for k, p in d.pins.items()]} for d in plan.devices.values()],
            "wires": [{"id": w.code, "a": list(w.a), "b": list(w.b), "awg": w.awg, "color": w.color, "length": w.length or None, "kind": w.kind, "kart": w.kart, "cable": w.cable, "note": w.note,
                       "amps": round(w.amps, 2) if w.amps else None, "limit": round(w.limit, 2) if w.limit else None} for w in plan.wires],
            "missing": _by_product(plan.missing), "checks": rows, "summary": {k: sum(r["status"] == k for r in rows) for k in ("ok", "warn", "fail", "unknown")},
            "cables": cables, "ports": plan.ports["usb"], "circuits": circuits(plan, of, flow), "sheets": sheets(plan),
            "pinmap": {"note": data()["pinmap"]["note"], "rows": pin_table()},
            "levels": data()["levels"], "kinds": data()["kinds"], "colors": data()["colors"],
        },
    }


def build(sel: Selection) -> dict[str, Any]:
    """Seçimin şemaları, tel listesi ve denetim sonuçları."""
    return _build(_key(sel))["public"]


def pin_table() -> list[dict[str, str]]:
    """Kontrol kartı pinlerinin iki karttaki görevi, GPIO sırasıyla."""
    left, right = esp_pins("sol"), esp_pins("sag")
    return [{"gpio": g, "sol": left.get(g, ""), "sag": right.get(g, "")} for g in sorted({*left, *right}, key=int)]
