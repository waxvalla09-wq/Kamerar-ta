"""Kılavuz metni katalogla, parça listesiyle, bağlantı planıyla ve ölçülerle uyuşmalı."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import pytest

from igdir.core import energy, wiring
from igdir.core.guide import guide, marks
from igdir.core.sizing import catalog, tier_selection
from igdir.core.spec import DATA_DIR, SPEC

ROOT = Path(__file__).resolve().parents[2]
TITLES = [
    "Şasi tasarımı", "Altı tekerlekli hareket sistemi", "Rocker-bogie", "Motor montajı", "Elektronik kontrol kutusu", "Güç sistemi", "Kamera montajı", "LiDAR ve sensör montajı",
    "Robotik kol", "Numune toplama mekanizması", "Kablo yönetimi", "Yazılım yükleme", "Kalibrasyon", "İlk hareket testi", "Otonom navigasyon testi", "Tam görev testi",
]
STEPS = guide()["steps"]
PARTS = {p["id"] for p in json.loads((DATA_DIR / "parts.json").read_text("utf-8"))["parts"]}
PLANS = {t: wiring.build(tier_selection(t)) for t in ("ekonomik", "orta", "gelismis")}


def text(step: dict) -> str:
    return json.dumps(step, ensure_ascii=False)


def test_steps_follow_the_requested_order():
    assert [s["title"] for s in STEPS] == TITLES
    assert [s["no"] for s in STEPS] == list(range(1, 17))
    assert {s["group"] for s in STEPS} == {g["id"] for g in guide()["groups"]}


@pytest.mark.parametrize("step", STEPS, ids=lambda s: s["id"])
def test_step_is_complete(step):
    """İstenen her başlık her adımda dolu: araç, elektrik, yazılım, test, hata ve güvenlik."""
    assert step["goal"] and step["summary"] and step["view"]
    assert step["tools"] and set(step["tools"]) <= guide()["tools"].keys()
    assert len(step["actions"]) >= 3 and len(step["tests"]) >= 2 and len(step["mistakes"]) >= 2 and step["safety"]
    assert step["electrical"] or step["circuits"] or step["sheets"]
    assert step["software"] or step["softwareNote"]
    for rows in (step["actions"], step["tests"]):
        assert len({r["id"] for r in rows}) == len(rows)
    assert {s["level"] for s in step["safety"]} <= {"info", "warning", "critical"}
    for d in step["docs"]:
        assert d["url"].startswith("https://")


@pytest.mark.parametrize("step", STEPS, ids=lambda s: s["id"])
def test_every_material_has_a_mounting_place(step):
    want = {i["id"] for i in catalog()["items"] if i["step"] == step["id"]}
    have = [m["item"] for m in step["mounts"]]
    assert len(have) == len(set(have)) and set(have) == want
    for m in step["mounts"]:
        assert m["where"] and m["fix"]
        assert m["part"] is None or m["part"] in PARTS
        assert "at" not in m or len(m["at"]) == 3


def test_views_only_name_real_parts():
    side = {f"{p}_{s}" for p in PARTS for s in ("sol", "sag", *(f"{a}_{b}" for a in ("sol", "sag") for b in ("on", "orta", "arka")))} | PARTS
    for s in STEPS:
        for key in ("focus", "ghost", "hide", "external"):
            assert set(s["view"].get(key, [])) <= side, (s["id"], key)


def test_schematics_and_circuits_exist():
    sheets = {x["id"]: x["step"] for p in PLANS.values() for x in p["sheets"]}
    circuits = {c["id"] for p in PLANS.values() for c in p["circuits"]}
    by = {s["id"]: s for s in STEPS}
    for s in STEPS:
        assert set(s["sheets"]) <= sheets.keys() and set(s["circuits"]) <= circuits
    for sheet, step in sheets.items():
        assert sheet in by[step]["sheets"], f"{sheet} şeması {step} adımında gösterilmiyor"
    shown = {c for s in STEPS for c in s["circuits"]}
    assert circuits <= shown, circuits - shown


def test_fuse_values_match_the_wiring_plan():
    limit = {c["id"]: c["limit"] for c in PLANS["orta"]["circuits"] if c["type"] == "sigorta"}
    guc = next(s for s in STEPS if s["id"] == "guc")
    box = next(m for m in guc["mounts"] if m["item"] == "sigorta_seti")["where"]
    assert f"F1, F2, F3 {limit['kutu.F1']} A" in box and f"F4, F5 {limit['kutu.F4']} A" in box and f"F6 {limit['kutu.F6']} A" in box
    assert limit["kutu.F1"] == limit["kutu.F2"] == limit["kutu.F3"] and limit["kutu.F4"] == limit["kutu.F5"]
    line = next(m for m in guc["mounts"] if m["item"] == "sigorta")["where"]
    assert f"({limit['sig_ana.2']} A)" in line and f"({limit['sig_pc.2']} A)" in line and f"({limit['sig_5v.2']} A)" in line and limit["sig_pc.2"] == limit["sig_sen.2"]


def test_numbers_match_the_model():
    by = {s["id"]: text(s) for s in STEPS}
    c = SPEC["geometry"]["chassis"]
    width = c["cross"] + 2 * c["profile"]
    assert f"{round(math.hypot(c['rail'], width) * 1000)} mm" in by["sasi"]
    assert f"{round(c['rail'] * 1000)} x {round(width * 1000)}" in by["sasi"]
    assert f"{round(c['shaft'] * 1000)} mm" in by["rocker"]
    assert f"{SPEC['drive']['encoder_counts']}" in by["kalibrasyon"]
    mass = energy.sizing_report()["mass_kg"]
    assert f"{mass / 6:.1f}".replace(".", ",") + " kg" in by["teker"]
    d = SPEC["drive"]
    assert f"sürekli {d['current_limit_a']:g} A" in by["guc"] and f"{d['current_peak_s']:g} saniye {d['current_peak_a']:g} A" in by["guc"]
    nuts = re.search(r"Köşelerde (\d+), taban plakasında (\d+), güvertede (\d+), panellerde (\d+), mil plakalarında (\d+), kol tabanında (\d+)", by["sasi"])
    assert nuts
    *short, arm = map(int, nuts.groups())
    why = {i["id"]: i["why"] for i in catalog()["items"]}
    # Kol tabanı uzun cıvatayla bağlanır, ötekilerin hepsi M5 x 8
    assert f"{sum(short)} adet" in why["vida_m5"] and f"{sum(short) + arm} adet" in why["t_somun"] and f"{sum(short) + arm} somunu" in by["sasi"]


@pytest.mark.skipif(not any((ROOT / "ros2_ws/src").glob("*/package.xml")), reason="ROS 2 paketleri henüz yok")
def test_named_files_exist():
    for s in STEPS:
        t = text(s)
        for path in set(re.findall(r"(?<![\w/])(?:scripts|firmware|ros2_ws/src|backend)/[\w./-]*\w", t)):
            assert (ROOT / path).exists(), f"{s['id']}: {path}"
        for pkg, launch in re.findall(r"ros2 launch (\w+) (\w+\.launch\.py)", t):
            assert (ROOT / "ros2_ws/src" / pkg / "launch" / launch).exists(), f"{s['id']}: {pkg}/{launch}"


# ---------------------------------------------------------------- uçlar


def test_guide_needs_a_session(anon):
    assert anon.get("/api/guide").status_code == 401
    assert anon.get("/api/wiring").status_code == 401


def test_progress_is_kept(client):
    body = client.get("/api/guide").json()
    assert len(body["steps"]) == 16 and body["progress"] == {} and body["notes"] == {} and body["cutting"]["sets"]
    mark = sorted(marks()["sasi"])[0]
    assert client.put("/api/guide/sasi/progress", json={"item": mark, "done": True}).json()["done"] == [mark]
    assert client.put("/api/guide/kablo/progress", json={"item": "w:M1-13", "done": True}).status_code == 200
    assert client.get("/api/guide").json()["progress"] == {"sasi": [mark], "kablo": ["w:M1-13"]}
    assert client.put("/api/guide/sasi/progress", json={"item": mark, "done": False}).json()["done"] == []


def test_unknown_rows_are_refused(client):
    assert client.put("/api/guide/yok/progress", json={"item": "a:kes", "done": True}).status_code == 404
    assert client.put("/api/guide/sasi/progress", json={"item": "a:yok", "done": True}).status_code == 404
    assert client.put("/api/guide/sasi/progress", json={"item": "w:<b>", "done": True}).status_code == 404
    assert client.put("/api/guide/yok/note", json={"note": "x"}).status_code == 404


def test_notes(client):
    client.put("/api/guide/guc/note", json={"note": "Şönt cıvatası M8 çıktı"})
    assert client.get("/api/guide").json()["notes"] == {"guc": "Şönt cıvatası M8 çıktı"}
    client.put("/api/guide/guc/note", json={"note": "  "})
    assert client.get("/api/guide").json()["notes"] == {}


def test_wiring_follows_the_material_list(client):
    assert client.get("/api/wiring").json()["tier"] == "orta"
    assert client.get("/api/wiring?tier=baska").status_code == 422
    before = client.get("/api/wiring?tier=orta").json()
    assert any(d["id"] == "motor_on_sol" for d in before["devices"]) and not before["summary"]["fail"]
    # Belgesi olmayan sürücü seçilince motorların teli çizilmez, nedeni yazar
    options = {o["id"] for o in next(i for i in catalog()["items"] if i["id"] == "motor_surucu")["options"]}
    other = next(o for o in ("bts7960", *sorted(options)) if o in options and wiring.data()["templates"]["surucu"]["docs"].get(o, "disi") not in wiring.USED)
    client.put("/api/materials/lines/motor_surucu", json={"tier": "orta", "option": other})
    after = client.get("/api/wiring?tier=orta").json()
    assert len(after["wires"]) < len(before["wires"]) and after["missing"] and all(m["reason"] for m in after["missing"])
    # Listeden çıkarılan kalemin aygıtı da kalkar
    client.put("/api/materials/lines/lidar", json={"tier": "orta", "included": False})
    assert not any(d["id"] == "lidar" for d in client.get("/api/wiring?tier=orta").json()["devices"])
