"""Bağlantı şeması: her ürün çözülebilmeli, denetim hatayı yakalamalı, çizimde teller karışmamalı."""

import copy

import pytest

from igdir.core import schematic, wiring
from igdir.core.sizing import catalog, tier_selection

TIERS = ("ekonomik", "orta", "gelismis")


def _analyse(sel):
    plan = wiring.resolve(sel)
    nets, of = wiring.classify(plan)
    flow = wiring._walk(plan, of)
    cables = wiring.cable_list(plan, sel)
    return plan, {c["id"]: c for c in wiring.checks(plan, nets, of, flow, cables)}


@pytest.fixture
def broken(monkeypatch):
    """Şema verisinin değiştirilebilir kopyası."""
    copy_ = copy.deepcopy(wiring.data())
    wiring._pin_faults.cache_clear()
    monkeypatch.setattr(wiring, "data", lambda: copy_)
    yield copy_
    wiring._pin_faults.cache_clear()


@pytest.mark.parametrize("tier", TIERS)
def test_tier_has_no_electrical_fault(tier):
    out = wiring.build(tier_selection(tier))
    assert [c for c in out["checks"] if c["status"] == "fail"] == []
    assert out["summary"]["ok"] >= 9


def test_every_product_resolves():
    """Listeden hangi ürün seçilirse seçilsin tel listesi kurulabilir."""
    items = {d.get("item") or wiring.data()["templates"][d["tpl"]]["item"] for d in wiring.data()["devices"].values()}
    options = {i["id"]: i["options"] for i in catalog()["items"]}
    base = tier_selection("orta")
    for item in sorted(items):
        for option in options[item]:
            sel = base | {item: {"option": option, "qty": (base[item] or {"qty": 1})["qty"]}}
            _analyse(sel)
        _analyse(base | {item: None})


def test_documented_products_only():
    """Belgesi olmayan üründe tel çizilmez, nedeni yazılır. Çizilenin kaynağı ya da sınıfı bellidir."""
    for tier in TIERS:
        out = wiring.build(tier_selection(tier))
        level = {d["id"]: d for d in out["devices"]}
        for w in out["wires"]:
            for end, _ in (w["a"], w["b"]):
                assert level[end]["level"] in wiring.USED
        for d in out["devices"]:
            if d["level"] in ("belge", "yonga"):
                assert d["source"] and d["source"]["url"].startswith("https://"), d["id"]
            if d["level"] not in wiring.USED:
                assert d["why"]
    undrawn = {m["option"] for m in wiring.build(tier_selection("ekonomik"))["missing"]}
    assert len(undrawn) == 2


def test_pin_rules(broken):
    assert wiring._pin_faults() == ()
    assert len(wiring.esp_pins("sol")) == len(wiring.esp_pins("sag")) == 25
    broken["pinmap"]["axles"][0]["pwm"] = 19  # USB pini
    broken["pinmap"]["sag"]["scl"] = 42  # iki kez
    broken["pinmap"]["axles"][1]["cs"] = 12  # ADC2
    wiring._pin_faults.cache_clear()
    text = " ".join(wiring._pin_faults())
    assert "GPIO19 kullanılamaz" in text and "GPIO42 iki kez" in text and "GPIO12 ADC1 pini değil" in text


def _wire(spec, group, a, b):
    return next(w for g in spec["groups"] if g["id"] == group for w in g["wires"] if (w["a"], w["b"]) == (a, b))


def test_checks_catch_faults(broken):
    sel = tier_selection("orta")

    def status(id):
        return _analyse(sel)[1][id]["status"]

    assert status("sinyal") == "ok"
    enc = _wire(broken, "M", "motor_{ax}_sol.A", "{sol0}.HV{sol1}")
    enc["b"] = "esp_sol.{enc_a}"  # 5 V'luk çıkış doğrudan 3,3 V'luk pine
    assert status("sinyal") == "fail"
    enc["b"] = "{sol0}.HV{sol1}"

    feed = _wire(broken, "M", "kutu.{fuse}", "surucu_{ax}.VIN")
    feed["awg"] = 24  # 15 A sigortanın ardında ince tel
    assert status("kablo_koruma") == "fail"
    feed["awg"] = 14

    vcc = _wire(broken, "S", "kart_sol.3V3", "pca.VCC")
    vcc["a"] = "kl6b.+"  # kontrol gerilimi yerine servo hattı
    assert status("besleme") == "fail"
    vcc["a"] = "kart_sol.3V3"

    gnd = _wire(broken, "B", "dc5b.GND2", "kl5.-")
    gnd["b"] = "kl5.+"
    assert status("kisa_devre") == "fail"
    gnd["b"] = "kl5.-"

    group = next(g for g in broken["groups"] if g["id"] == "G")
    minus = _wire(broken, "G", "batarya.-", "kutu.-")
    group["wires"].remove(minus)
    assert status("toprak") == "fail"
    group["wires"].append(minus)

    broken["devices"]["bno"]["address"] = broken["devices"]["ina"]["address"]
    assert status("i2c") == "fail"
    assert status("besleme") == "ok"


def test_removed_part_is_reported():
    sel = tier_selection("orta") | {"dcdc_6v": None}
    found = _analyse(sel)[1]["besleme"]
    assert found["status"] == "fail" and "Omuz servosu 1" in found["detail"]
    small = tier_selection("orta")
    small["usb_hub"] = None
    assert _analyse(small)[1]["port"]["status"] == "fail"
    short = tier_selection("orta")
    short["kablo_motor"] = short["kablo_motor"] | {"qty": 2}
    assert _analyse(short)[1]["kablo_boy"]["status"] == "warn"


def _net_of(plan):
    up = {}

    def find(x):
        up.setdefault(x, x)
        while up[x] != x:
            x = up[x]
        return x

    for w in plan.wires:
        up[find(w.a)] = find(w.b)
    return {w.code: find(w.a) for w in plan.wires}


@pytest.mark.parametrize("tier", TIERS)
def test_sheets_are_readable(tier):
    key = wiring._key(tier_selection(tier))
    built = wiring._build(key)
    net = _net_of(built["plan"])
    shown = set()
    for sheet in built["public"]["sheets"]:
        assert sheet["undrawn"] == [], sheet["id"]
        lines = [(net[w["id"]], w["points"]) for w in sheet["wires"]]
        numbers = {n: i + 1 for i, n in enumerate(dict.fromkeys(n for n, _ in lines))}
        _, over = schematic.crossings([(numbers[n], p) for n, p in lines])
        assert over == 0, f"{sheet['id']}: farklı hatlar üst üste"
        rects = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]) for b in sheet["boxes"]]
        for i, a in enumerate(rects):
            for b in rects[i + 1:]:
                assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], f"{sheet['id']}: kutular çakışıyor"
        for w in sheet["wires"]:
            for (ax, ay), (bx, by) in zip(w["points"], w["points"][1:], strict=False):
                assert ax == bx or ay == by
                for x0, y0, x1, y1 in rects:
                    inside = min(ax, bx) < x1 and max(ax, bx) > x0 and min(ay, by) < y1 and max(ay, by) > y0
                    assert not inside, f"{sheet['id']}: {w['id']} kutunun içinden geçiyor"
        for f in sheet["flags"]:
            x0, x1 = (f["x"] - f["w"], f["from"]) if f["side"] == "l" else (f["from"], f["x"] + f["w"])
            assert not any(x0 < r[2] and x1 > r[0] and r[1] < f["y"] < r[3] for r in rects), f"{sheet['id']}: {f['text']} kutuya değiyor"
        vx, vy, vw, vh = sheet["view"]
        assert all(vx <= x <= vx + vw and vy <= y <= vy + vh for w in sheet["wires"] for x, y in w["points"])
        shown |= {w["id"] for w in sheet["wires"]} | {o["wire"] for b in sheet["boxes"] for p in b["pins"] for o in p.get("off", [])}
    # Toprak telleri işaretle gösterilir, ötekilerin hepsi en az bir sayfada çizilidir
    rest = {w.code for w in built["plan"].wires if w.code not in shown and w.kind != "gnd"}
    assert rest == set()
