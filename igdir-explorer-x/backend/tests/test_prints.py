"""Baskı dosyaları: her parça tek ve kapalı gövde, tablaya sığar, delikleri plakalarla tutar, montajda çakışmaz."""

from __future__ import annotations

import csv
import io
import json
import math
import re
import struct
import zipfile
from functools import lru_cache
from xml.etree import ElementTree

import numpy as np
import pytest
from manifold3d import Manifold

from igdir.core.guide import guide
from igdir.core.sizing import catalog
from igdir.core.spec import SPEC
from igdir.core.text import tr
from igdir.prints import assembly, measure, model, panels, plates, registry
from igdir.prints.export import glb, mesh, stl, threemf
from igdir.prints.measure import DimError, Dims, clean, resolve
from igdir.prints.piece import STAY, flip, move, spin
from igdir.prints.rover import DECK, PLATE
from igdir.prints.shape import cyl, prism, ring

TIERS = ("ekonomik", "orta", "gelismis")
CAT = catalog()
ITEMS = {i["id"]: i for i in CAT["items"]}
STEPS = guide()["steps"]
DIMS = measure.dims()


@lru_cache(maxsize=8)
def picks(tier: str) -> dict:
    return {k: (v or {}).get("option") for k, v in CAT["tiers"][tier]["picks"].items()}


def built(tier: str) -> tuple[dict, Dims]:
    values, _ = resolve(picks(tier))
    return registry.build(values), Dims(values)


def needed(tier: str) -> dict:
    return {k: [p for p in ps if p.needed(picks(tier))] for k, (ps, _) in built(tier)[0].items()}


ALL = [(e, p.id) for e, (ps, _) in registry.build().items() for p in ps]


def piece(entry: str, id: str, tier: str = "orta"):
    return next(p for p in built(tier)[0][entry][0] if p.id == id)


def closed(tri: np.ndarray) -> bool:
    """Her kenar iki üçgende, birbirine ters yönde geçiyor mu? tri: (n, 3) nokta numaraları"""
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]]).astype(np.int64)
    key, back = e[:, 0] << 32 | e[:, 1], e[:, 1] << 32 | e[:, 0]
    return len(np.unique(key)) == len(key) and np.array_equal(np.sort(key), np.sort(back))


def volume(v: np.ndarray) -> float:
    """v: (n, 3, 3) üçgen köşeleri. Yüzler dışa bakıyorsa artıdır"""
    return float(np.einsum("ij,ij->i", v[:, 0], np.cross(v[:, 1], v[:, 2])).sum() / 6)


def weld(v: np.ndarray) -> np.ndarray:
    """Köşe listesinden nokta numaraları"""
    _, idx = np.unique(v.reshape(-1, 3), axis=0, return_inverse=True)
    return idx.reshape(-1, 3)


# ---------------------------------------------------------------- liste


def test_guide_and_registry_list_the_same_prints_in_order():
    assert [i for s in STEPS for i in s["prints"]] == [e.id for e in registry.ENTRIES]
    for s in STEPS:
        assert all(registry.BY_ID[i].step == s["id"] for i in s["prints"])


def test_ids_are_safe_file_names_and_unique():
    for e, ids in {e: [i for k, i in ALL if k == e] for e in registry.BY_ID}.items():
        assert re.fullmatch(r"[a-z0-9_]+", e) and all(re.fullmatch(r"[a-z0-9_]+", i) for i in ids)
        assert len(ids) == len(set(ids)) > 0


def test_every_piece_was_sliced_and_effort_scales_with_volume():
    assert {f"{e}/{i}" for e, i in ALL} == set(registry.slices()["pieces"])
    for e, (ps, _) in built("orta")[0].items():
        for p in ps:
            row = registry.effort(e, p)
            assert row["estimated"] is False and row["grams"] > 0 and row["minutes"] > 0, (e, p.id)
    long = next(p for p in registry.build({"batarya_boy": 190.0})["batarya_yatagi"][0])
    base = registry.effort("batarya_yatagi", piece("batarya_yatagi", long.id))
    more = registry.effort("batarya_yatagi", long)
    assert more["estimated"] and more["grams"] > base["grams"]


def test_printed_mass_matches_the_mass_budget():
    grams = {e: sum(registry.effort(e, p)["grams"] * p.qty for p in ps) for e, ps in needed("orta").items() if e not in ("deneme", "mastar")}
    by_step = [("sasi", "guc"), ("rocker", "motor"), ("teker",), (), ("kablo",), ("kamera", "lidar"), ("kol", "numune")]
    rows = [m for m in SPEC["mass_budget"] if m["item"] not in ("Redüktörlü motorlar (6)",)]
    want = [sum(v for e, v in grams.items() if registry.BY_ID[e].step in steps) / 1000 for steps in by_step]
    assert [m.get("printed", 0) for m in rows[: len(want)]] == pytest.approx(want, abs=0.02)
    assert sum(want) == pytest.approx(sum(grams.values()) / 1000)
    # Listedeki makaralar yeter: kilogram başına bir makara, denemeler ve fire dahil
    spools = CAT["tiers"]["orta"]["picks"]
    tpu = sum(v for e, v in grams.items() if registry.BY_ID[e].material != "PETG")
    assert (sum(grams.values()) - tpu) * 1.1 < spools["filament"]["qty"] * 1000 and tpu * 1.1 < spools["filament_tpu"]["qty"] * 1000


@pytest.mark.parametrize("tier", TIERS)
def test_screw_sets_in_the_list_are_enough(tier):
    """Takımların içeriği ilandaki boy listesinden okunur. Kılavuzun izin verdiği iki boy değişimi hesaba katılır."""
    total = {s["size"]: s for s in registry.screws(picks(tier))}
    # Dökümdeki her boy, listede seçili bir kaleme bağlıdır ve o kalem gerçekten bu çaptadır
    for size, row in total.items():
        assert picks(tier)[row["item"]] and ITEMS[row["item"]]["name"].startswith(size.split(" ")[0]), size
    # Kol profillerinde M4 x 30 yerine 25, panel eklerinde M3 x 8 yerine 10 olur
    may = {("M4", 30): (25, sum(s.qty for e in registry.ENTRIES for s in registry.screws_of(e, picks(tier)) if "M4 x 25 de olur" in s.use)), ("M3", 8): (10, 76)}
    for item, dia in (("vida_m3", "M3"), ("vida_seti", "M4")):
        pick = CAT["tiers"][tier]["picks"][item]
        specs = dict(next(o for o in ITEMS[item]["options"] if o["id"] == pick["option"])["specs"])
        have = {int(a): int(b) * pick["qty"] for a, b in re.findall(r"(\d+) \((\d+)\)", specs["Boy (adet)"])}
        nuts = int(re.search(r"(\d+) somun", specs["Somun ve pul"]).group(1)) * pick["qty"]
        want = {int(k.split(" x ")[1]): v for k, v in total.items() if k.startswith(dia + " ")}
        left = {size: have.get(size, 0) - (want[size]["qty"] if size in want else 0) for size in {*have, *want}}
        for size in sorted(want):
            other, limit = may.get((dia, size), (0, 0))
            swap = min(limit, max(0, -left[size]), max(0, left.get(other, 0)))
            assert left[size] + swap >= 0, (dia, size, left)
        assert nuts >= sum(r["nuts"] for r in want.values())
    # Tek boy alınan cıvatalar
    m2 = CAT["tiers"][tier]["picks"]["vida_m2"]["qty"] * 10
    assert m2 >= total["M2 x 10"]["qty"] and total["M2,5 x 6"]["qty"] <= CAT["tiers"][tier]["picks"]["vida_m25"]["qty"]
    assert total["M8 x 60"]["qty"] == 2 == CAT["tiers"][tier]["picks"]["vida_m8"]["qty"]


def test_catalog_text_quotes_the_real_screw_count():
    m4 = [s for s in registry.screws(picks("orta")) if s["size"].startswith("M4 ")]
    assert f"{sum(s['qty'] for s in m4)} cıvata ve {sum(s['nuts'] for s in m4)} somun" in ITEMS["vida_seti"]["why"]
    # "M3 x 8 yetmezse panel eklerinde M3 x 10" önerisi: uzun vidanın ucu profile değmez
    assert panels.OUT - 10 >= panels.FACE + 1


# ---------------------------------------------------------------- katılar


@pytest.mark.parametrize("tier", TIERS)
def test_every_piece_is_one_printable_body(tier):
    bad = [(e, p.id, registry.problem(p)) for e, (ps, _) in built(tier)[0].items() for p in ps if registry.problem(p)]
    assert bad == []
    for ps in needed(tier).values():
        for p in ps:
            x0, y0, z0, x1, y1, z1 = p.printed().bounding_box()
            assert abs(z0) < 1e-3 and abs(x0 + x1) < 1e-3 and abs(y0 + y1) < 1e-3
            assert p.qty >= 1


def test_pieces_rest_flat_on_the_bed():
    """Desteksiz basılabilsin diye ilk katman geniş olmalı: tablaya değen yüzey gövdenin izdüşümüne oranla küçük kalmaz"""
    for e, ps in needed("orta").items():
        for p in ps:
            first = p.printed().slice(0.1).area()
            assert first > 12, (e, p.id, first)
            x0, y0, _, x1, y1, z1 = p.printed().bounding_box()
            assert z1 / math.sqrt(first) < 9.5, (e, p.id, z1, first)


def test_mirrored_copies_are_symmetric_parts():
    """Bir dosya aynalanmış yerde de kullanılıyorsa parça gerçekten bakışımlı olmalı: basılan parça aynalanamaz"""
    for e, ps in needed("orta").items():
        for p in ps:
            if any(np.linalg.det(m[:3, :3]) < 0 for m in p.places):
                b = p.body
                x0, y0, z0, x1, y1, z1 = b.bounding_box()
                c = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
                centered = b.translate(tuple(-v for v in c))
                other = centered.mirror((0, 1, 0))
                turns = [STAY, *(spin(a, 180) for a in "xyz")]
                gap = min((other.transform(t[:3]) - centered).volume() for t in turns)
                assert gap < 0.004 * b.volume(), (e, p.id, gap)


def test_places_and_transforms():
    assert np.allclose(spin("z", 90) @ (1, 0, 0, 1), (0, 1, 0, 1))
    assert np.allclose(spin("x", 90, (0, 1, 0)) @ (0, 2, 0, 1), (0, 1, 1, 1))
    assert np.linalg.det(flip("y")[:3, :3]) == -1 and np.allclose(move(1, 2, 3)[:3, 3], (1, 2, 3))


# ---------------------------------------------------------------- ölçüler


def test_dimension_table_is_consistent():
    groups = {g["id"]: g for g in measure.table()["groups"]}
    for g in groups.values():
        assert g["item"] is None or g["item"] in ITEMS
        ids = {o["id"] for o in ITEMS[g["item"]]["options"]} if g["item"] else set()
        assert set(g["presets"]) - {"*"} <= ids and set(g.get("misfit", {})) <= ids
        for preset in g["presets"].values():
            # Değer vermeyen ön ayar, tablodaki değerlerin bu ürüne ait olduğunu söyler
            assert not preset["values"] or preset["source"]["label"]
            for key, value in preset["values"].items():
                assert DIMS[key]["group"] == g["id"] and DIMS[key]["min"] <= value <= DIMS[key]["max"]
    used = set().union(*(u for _, u in registry.build().values())) | _plate_dims()
    for id, d in DIMS.items():
        assert d["group"] in groups and d["min"] <= d["value"] <= d["max"] and d["status"] in ("kaynak", "olc", "ayar")
        # Kaynaklı ölçünün kaynağı yazılıdır, kaynağı olmayan ölçü doğrulanmış sayılmaz
        assert d["status"] != "kaynak" or (d["source"] and d["source"]["label"]), id
        assert id in used, f"{id} hiçbir parçada kullanılmıyor"


def _plate_dims() -> set[str]:
    d = Dims()
    plates.plates(d)
    assembly.everything(d)
    return d.used


def test_manual_value_wins_over_product_and_default():
    base, _ = resolve({"karbon_boru": None})
    assert "boru_dis" not in base
    group = next(g for g in measure.table()["groups"] if g["item"] == "kamera_on")
    option, preset = next(iter((k, v) for k, v in group["presets"].items() if v["values"]))
    key, value = next(iter(preset["values"].items()))
    values, rows = resolve({"kamera_on": option})
    row = next(d for g in rows for d in g["dims"] if d["id"] == key)
    assert row["value"] == value and row["status"] == ("kaynak" if preset["verified"] else "olc")
    assert values.get(key, DIMS[key]["value"]) == value
    mine = DIMS[key]["max"]
    values, rows = resolve({"kamera_on": option}, {key: mine})
    row = next(d for g in rows for d in g["dims"] if d["id"] == key)
    assert values[key] == mine and row["status"] == "elle" and row["start"] == value


def test_unknown_product_never_counts_as_verified():
    """Ölçüsü bulunamayan üründe tabloda duran değer başka ürünündür: 'kaynakta bulundu' yazamaz"""
    seen = 0
    for g in measure.table()["groups"]:
        if not g["item"] or not g["presets"] or "*" in g["presets"]:
            continue
        for o in ITEMS[g["item"]]["options"]:
            if o["id"] in g["presets"]:
                continue
            row = next(r for r in resolve({g["item"]: o["id"]})[1] if r["id"] == g["id"])
            assert row["unknown"] and all(d["status"] != "kaynak" for d in row["dims"])
            seen += 1
    assert seen > 5


@pytest.mark.parametrize("bad", [{"yok": 1.0}, {"motor_cap": 5.0}, {"motor_cap": 500.0}, {"motor_cap": float("nan")}])
def test_bad_dimension_is_refused(bad):
    with pytest.raises(DimError):
        clean(bad)


@pytest.mark.parametrize("key", ["motor_cap", "batarya_boy", "boru_dis", "kablo_demet", "lidar_tarama"])
def test_limits_still_give_printable_parts(key):
    for value in (DIMS[key]["min"], DIMS[key]["max"]):
        for e, (ps, used) in registry.build({key: float(value)}).items():
            if key in used:
                assert [p.id for p in ps if registry.problem(p)] == [], (key, value, e)


def test_dimension_reaches_the_part():
    """Motor yuvasının deliği girilen çapa ve paya eşittir"""
    for cap, gap in ((37.0, 0.3), (36.4, 0.15)):
        ps, used = registry.build({"motor_cap": cap, "bosluk_motor": gap})["deneme"]
        ring_ = next(p for p in ps if p.id == "motor").printed()
        flat = ring_.slice(5)
        assert {"motor_cap", "bosluk_motor"} <= used
        hole = max(c.bounds()[2] - c.bounds()[0] for c in flat.decompose() for c in [_hole(c)])
        assert hole == pytest.approx(cap + 2 * gap, abs=0.05)


def _hole(c):
    """Kesitin iç boşluğu"""
    loops = c.to_polygons()
    outer = max(loops, key=lambda p: np.ptp(np.asarray(p)[:, 0]))
    inner = [p for p in loops if p is not outer]
    from manifold3d import CrossSection

    return CrossSection.non_zero([list(reversed([tuple(map(float, q)) for q in p])) for p in inner]) if inner else c


# ---------------------------------------------------------------- plakalar


@pytest.mark.parametrize("tier", TIERS)
def test_plate_holes_meet_the_printed_flanges(tier):
    """Güverte ve taban plakasındaki her cıvata, üstüne oturan parçanın deliğinden de geçer"""
    groups, d = built(tier)
    on = {
        "Direk flanşı, M4": ("direk_flansi", 4), "Kol tabanı, M4": ("kol_tabani", 4), "Kol tabanı, M5 (profile)": ("kol_tabani", 5), "Karusel, M4": ("karusel", 4),
        "LiDAR kulesi, M4": ("lidar_ayagi", 4), "GNSS kaidesi, M3": ("gnss_kaidesi", 3), "Batarya yatağı, M4": ("batarya_yatagi", 4),
    }  # fmt: skip
    found = set()
    for plate, top in ((plates.deck_plate(d), DECK), (plates.base_plate(d), plates.BASE_TOP)):
        for h in plate.holes:
            if h.name not in on:
                continue
            entry, m = on[h.name]
            found.add(h.name)
            fixed = Manifold.batch_boolean([b for p in groups[entry][0] if p.link == "govde" and not p.loose for b in p.placed()], _add())
            bolt = cyl(m / 2, top + 0.4, top + 2.4, h.at)
            around = ring(m / 2 + 2.2, m / 2 + 0.6, top + 0.4, top + 2.4, h.at)
            assert (bolt ^ fixed).volume() < 0.01, (h.name, h.at)
            assert (around ^ fixed).volume() > 0.5 * around.volume(), (h.name, h.at)
            assert (cyl(m / 2, top - PLATE - 1, top + 1, h.at) ^ prism(plate.flat(), top - PLATE, top)).volume() < 0.01
    assert found == set(on)


def _add():
    from manifold3d import OpType

    return OpType.Add


def test_plate_cuts_stay_inside_and_apart():
    for tier in TIERS:
        for p in plates.plates(built(tier)[1]):
            room = p.outline.shape().offset(-3)
            shapes = [h.shape() for h in p.holes]
            assert all((s - room).area() < 1e-3 for s in shapes), p.id
            for i, a in enumerate(shapes):
                assert all((a.offset(1.5) ^ b).area() < 1e-3 for b in shapes[i + 1 :]), (p.id, p.holes[i])


def parse_dxf(data: bytes) -> tuple[dict, list[dict]]:
    """R12 dosyasını kod-değer çiftlerinden okur"""
    lines = data.decode("ascii").split("\n")
    pairs = [(int(lines[i]), lines[i + 1]) for i in range(0, len(lines) - 1, 2)]
    assert pairs[-1] == (0, "EOF")
    head = {pairs[i][1]: pairs[i + 1][1] for i in range(len(pairs) - 1) if pairs[i][0] == 9}
    start = pairs.index((2, "ENTITIES")) + 1
    out: list[dict] = []
    for code, value in pairs[start:]:
        if code == 0 and value == "ENDSEC":
            break
        if code == 0:
            out.append({"type": value})
        else:
            out[-1][code] = value
    return head, out


@pytest.mark.parametrize("which", ["taban", "guverte", "mil", "gnss"])
def test_dxf_describes_the_same_plate(which):
    p = next(q for q in plates.plates(built("orta")[1]) if q.id == which)
    head, rows = parse_dxf(plates.dxf(p))
    assert head["$ACADVER"] == "AC1009" and head["$INSUNITS"] == "4"
    assert {r[8] for r in rows} == {"KESIM"}
    areas, poly = [], None
    for r in rows:
        if r["type"] == "CIRCLE":
            areas.append(math.pi * float(r[40]) ** 2)
        elif r["type"] == "POLYLINE":
            assert r[70] == "1"  # kapalı
            poly = []
        elif r["type"] == "VERTEX":
            poly.append((float(r[10]), float(r[20]), float(r[42])))
        elif r["type"] == "SEQEND":
            a = 0.0
            for (x0, y0, bulge), (x1, y1, _) in zip(poly, [*poly[1:], poly[0]], strict=True):
                a += (x0 * y1 - x1 * y0) / 2
                if bulge:
                    t = 4 * math.atan(bulge)
                    r2 = math.hypot(x1 - x0, y1 - y0) / (2 * math.sin(t / 2))
                    a += r2 * r2 * (t - math.sin(t)) / 2
            areas.append(a)
    assert len(areas) == 1 + len(p.holes)
    assert 2 * max(areas) - sum(areas) == pytest.approx(p.area(), rel=1.5e-3)


# ---------------------------------------------------------------- montaj


@pytest.mark.parametrize("tier", TIERS)
def test_assembly_has_no_collision(tier):
    hits = assembly.check(needed(tier), built(tier)[1], assembly.standard_poses(), picks(tier))
    assert [(h.pose, h.a, h.b, h.volume, h.at) for h in hits] == []


def test_collision_check_sees_a_real_collision():
    d = built("orta")[1]
    parts = needed("orta")
    # Kolu güverteye bastıran duruş ve sınırı aşan rocker açısı
    assert assembly.check(parts, d, [assembly.Pose("Aşağı", arm=(180, -40, 0, 0, 0))], picks("orta"))
    # Aynı parçanın 4 mm kaydırılmış kopyası
    from dataclasses import replace

    p = piece("gnss_kaidesi", "kaide")
    moved = parts | {"gnss_kaidesi": [replace(p, places=(move(-4, 0, -4) @ p.places[0],)), *(q for q in parts["gnss_kaidesi"] if q.id != "kaide")]}
    hits = assembly.check(moved, d, [assembly.Pose()], picks("orta"))
    assert any({h.a, h.b} == {p.name, "Güverte"} for h in hits)


# ---------------------------------------------------------------- dosya biçimleri


def test_every_stl_is_watertight():
    """STL köşeleri numarasızdır. Dilimleyici eşit noktaları birleştirir: o zaman da her kenar tam iki üçgende olmalı"""
    bad = [(e, p.id) for e, ps in needed("orta").items() for p in ps if not closed(weld(mesh(p.printed())[0][mesh(p.printed())[1]]))]
    assert bad == []


@pytest.mark.parametrize("id", ["jant/gobek", "kol_tabani/tabla", "gnss_kaidesi/kapak", "panel_yan/sol_orta", "numune_tupu/tup"])
def test_stl_and_3mf_hold_the_same_closed_solid(id):
    p = piece(*id.split("/"))
    body = p.printed()
    data = stl(body, "İĞDIR jant mm")
    assert not data.startswith(b"solid") and len(data) == 84 + 50 * struct.unpack_from("<I", data, 80)[0]
    rec = np.frombuffer(data, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), offset=84)
    v = rec["v"].astype(float)
    assert closed(weld(rec["v"]))
    assert volume(v) == pytest.approx(body.volume(), rel=1e-4)
    n = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    big = np.linalg.norm(n, axis=1) > 1e-3
    assert (np.einsum("ij,ij->i", n, rec["n"])[big] > 0).all()

    z = zipfile.ZipFile(io.BytesIO(threemf([(p.name, body, (110, 110))], p.name)))
    assert z.testzip() is None and set(z.namelist()) == {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"}
    root = ElementTree.fromstring(z.read("3D/3dmodel.model"))
    ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
    assert root.get("unit") == "millimeter"
    pts = np.array([[float(q.get(a)) for a in "xyz"] for q in root.iterfind(".//m:vertex", ns)])
    tri = np.array([[int(q.get(a)) for a in ("v1", "v2", "v3")] for q in root.iterfind(".//m:triangle", ns)])
    assert closed(tri) and volume(pts[tri]) == pytest.approx(body.volume(), rel=1e-3)
    assert root.find(".//m:item", ns).get("transform").split()[-3:] == ["110.000", "110.000", "0"]


def test_files_do_not_change_between_runs():
    p = piece("matkap_kaplini", "kaplin")
    assert stl(p.printed()) == stl(p.printed())
    assert threemf([("a", p.printed(), (0, 0))], "a") == threemf([("a", p.printed(), (0, 0))], "a")


def test_glb_scene_is_valid():
    p = piece("kelepce", "kelepce")
    data = glb({"kelepce": p.body}, [("kelepce", m, {"n": i}) for i, m in enumerate(p.places)])
    magic, version, size = struct.unpack_from("<4sII", data)
    assert (magic, version, size) == (b"glTF", 2, len(data)) and len(data) % 4 == 0
    n, kind = struct.unpack_from("<I4s", data, 12)
    doc = json.loads(data[20 : 20 + n])
    assert kind == b"JSON" and len(doc["meshes"]) == 1 and len(doc["nodes"]) == p.qty + 1
    pos, idx = (doc["accessors"][k] for k in (doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"], doc["meshes"][0]["primitives"][0]["indices"]))
    assert idx["count"] == p.body.num_tri() * 3 and np.allclose(pos["min"], p.body.bounding_box()[:3], atol=1e-3)
    assert doc["buffers"][0]["byteLength"] == struct.unpack_from("<I", data, 20 + n)[0]


# ---------------------------------------------------------------- arayüzdeki 3B model


@lru_cache(maxsize=1)
def stored() -> tuple[dict, bytes]:
    return json.loads((model.OUT / "printed.json").read_text("utf-8")), (model.OUT / "printed.bin").read_bytes()


@lru_cache(maxsize=1)
def fresh() -> tuple[dict, bytes]:
    return model.build()


def near(a, b) -> bool:
    """İç içe iki yapı, sayılarda yuvarlama payıyla aynı mı?"""
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(near(a[k], b[k]) for k in a)
    if isinstance(a, list | tuple):
        return isinstance(b, list | tuple) and len(a) == len(b) and all(near(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, int | float) and not isinstance(a, bool):
        return isinstance(b, int | float) and abs(a - b) < 0.02
    return a == b


def test_model_files_are_up_to_date():
    """Tasarım değişince `python -m igdir.prints.model` çalıştırılmalı"""
    old, new = stored()[0], fresh()[0]
    assert old["pieces"].keys() == new["pieces"].keys()
    for key in ("bolts", "places", "turn"):
        assert near(old[key], new[key]), key
    for id, row in new["pieces"].items():
        assert near(old["pieces"][id]["lo"], row["lo"]) and near(old["pieces"][id]["size"], row["size"]), id
        assert near(old["pieces"][id]["at"], row["at"]), id
    assert old["title"]["at"] == list(new["title"]["at"]) and near(old["title"]["box"], new["title"]["box"])


def test_model_shapes_are_closed_and_true_to_the_prints():
    head, blob = stored()
    picked = model.options()
    d = built("orta")[1]
    solid = {f"{e}/{p.id}": p.body for e, ps in needed("orta").items() for p in ps}
    solid |= {"plaka/taban": plates.solid(d, "taban"), "plaka/guverte": plates.solid(d, "guverte"), "plaka/mil_sol": plates.solid(d, "mil", 1), "plaka/mil_sag": plates.solid(d, "mil", -1), "plaka/gnss": plates.solid(d, "gnss")}
    assert set(head["pieces"]) == {k for k in solid if k.split("/")[0] not in ("deneme", "mastar")} and picked == model.options()
    for key, row in head["pieces"].items():
        assert len(row["levels"]) == (1 if key in model.INNER else 2)
        for level, (va, vn, ta, tn) in enumerate(row["levels"]):
            q = np.frombuffer(blob, "<u2", vn * 3, va).reshape(-1, 3)
            t = np.frombuffer(blob, "<u2", tn * 3, ta).reshape(-1, 3)
            v = np.array(row["lo"]) + q / 65535 * np.array(row["size"])
            assert t.max() < vn and closed(t), (key, level)
            want = solid[key].volume()
            assert volume(v[t]) == pytest.approx(want, rel=0.02 if level == 0 else 0.14), (key, level)


# ---------------------------------------------------------------- sunucu


def test_state_lists_everything_needed(client):
    s = client.get("/api/prints").json()
    assert [e["id"] for e in s["entries"]] == [e.id for e in registry.ENTRIES]
    on = [p for e in s["entries"] for p in e["pieces"] if p["needed"]]
    assert s["totals"]["files"] == len(on) and s["totals"]["copies"] == sum(p["qty"] for p in on)
    assert all(p["problem"] is None for p in on) and max(max(p["size"]) for p in on) <= s["bed_mm"]
    assert all(p["reason"] for e in s["entries"] for p in e["pieces"] if not p["needed"])
    assert {p["id"] for p in s["plates"]} == {"taban", "guverte", "mil", "gnss"} and s["changed"] == 0
    assert {d["status"] for g in s["groups"] for d in g["dims"]} == {"kaynak", "olc", "ayar"}
    assert s["screws"] == registry.screws(picks("orta"))


def test_manual_dimension_is_saved_and_reset(client):
    before = client.get("/api/prints").json()
    s = client.put("/api/prints/dims", json={"values": {"motor_cap": 36.6}}).json()
    row = next(d for g in s["groups"] for d in g["dims"] if d["id"] == "motor_cap")
    assert (row["value"], row["status"], s["changed"]) == (36.6, "elle", 1) and s["revision"] != before["revision"]
    assert client.get("/api/prints").json()["revision"] == s["revision"]
    back = client.put("/api/prints/dims", json={"values": {"motor_cap": None}}).json()
    assert back["revision"] == before["revision"] and back["changed"] == 0
    r = client.put("/api/prints/dims", json={"values": {"motor_cap": 900}})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "bad_dim" and "arasında olmalı" in r.json()["detail"]["message"]
    assert client.get("/api/prints").json()["changed"] == 0


def test_product_change_reaches_the_prints(client):
    assert client.put("/api/materials/prefs", json={"tier": "gelismis"}).status_code == 200
    s = client.get("/api/prints").json()
    assert s["tier"] == "gelismis"
    needed_ = {f"{e['id']}/{p['id']}": p["needed"] for e in s["entries"] for p in e["pieces"]}
    assert needed_ == {f"{e}/{p.id}": p.needed(picks("gelismis")) for e, (ps, _) in built("gelismis")[0].items() for p in ps}


def test_files_download(client):
    r = client.get("/api/prints/jant/gobek.stl")
    assert r.status_code == 200 and r.headers["content-type"] == "model/stl"
    assert r.headers["content-disposition"] == 'attachment; filename="02-jant-gobek-6adet.stl"'
    assert volume(np.frombuffer(r.content, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), offset=84)["v"].astype(float)) > 1000
    assert zipfile.ZipFile(io.BytesIO(client.get("/api/prints/jant/gobek.3mf").content)).testzip() is None
    assert client.get("/api/prints/plaka/guverte.dxf").content == plates.dxf(plates.deck_plate(built("orta")[1]))
    assert client.get("/api/prints/montaj.glb").content[:4] == b"glTF"
    for path, code in (("jant/yok.stl", "unknown_print"), ("yok/gobek.stl", "unknown_print"), ("plaka/yok.dxf", "unknown_plate"), ("yok.zip", "unknown_print")):
        r = client.get(f"/api/prints/{path}")
        assert r.status_code == 404 and r.json()["detail"]["code"] == code, path
    assert client.get("/api/prints/jant/gobek.exe").status_code in (404, 422)


def test_archive_has_every_file_and_the_unverified_dimensions(client):
    s = client.get("/api/prints").json()
    z = zipfile.ZipFile(io.BytesIO(client.get("/api/prints/tumu.zip").content))
    names = z.namelist()
    assert z.testzip() is None and len(names) == len(set(names))
    assert sum(n.endswith(".stl") for n in names) == s["totals"]["files"] and sum(n.endswith(".dxf") for n in names) == 4
    assert "adim-02-teker/02-jant-gobek-6adet.stl" in names
    rows = list(csv.reader(io.StringIO(z.read("parcalar.csv").decode("utf-8-sig")), delimiter=";"))
    assert {r[3] for r in rows[1:]} == {n.split("/")[-1] for n in names if n.endswith(".stl")}
    assert sum(int(r[4]) for r in rows[1:]) == s["totals"]["copies"]
    todo = [(d["name"], d["value"]) for g in s["groups"] for d in g["dims"] if d["status"] == "olc"]
    note = z.read("BENI-OKU.txt").decode("utf-8-sig")
    assert "gerçek bir yazıcıda basılıp denenmedi" in note
    assert todo and all(name in note for name, _ in todo)
    listed = list(csv.reader(io.StringIO(z.read("olculer.csv").decode("utf-8-sig")), delimiter=";"))[1:]
    assert len(listed) == sum(len(g["dims"]) for g in s["groups"])
    assert {r[2]: r[3] for r in listed}["Kutu profil geçme boşluğu"] == tr(f"{DIMS['bosluk_profil']['value']:g}")
    one = zipfile.ZipFile(io.BytesIO(client.get("/api/prints/karusel.zip").content)).namelist()
    assert {n.split(".")[1] for n in one} == {"stl", "csv", "txt"} and all("/" not in n for n in one)


def test_parts_follow_the_materials_list(client):
    """Listeden çıkarılan ürünün yuvası basılmaz, plakası kesilmez, cıvatası sayılmaz"""
    before = client.get("/api/prints").json()
    for item in ("matkap_motoru", "lidar", "gnss", "kamera_on", "kamera_kol", "ultrasonik"):
        assert client.put(f"/api/materials/lines/{item}", json={"tier": "orta", "included": False}).status_code == 200
    s = client.get("/api/prints").json()
    off = {f"{e['id']}/{p['id']}": p["reason"] for e in s["entries"] for p in e["pieces"] if not p["needed"]}
    gone = {
        "matkap_kaplini/kaplin", "dirsek_catali/matkap", "lidar_ayagi/ayak", "gnss_kaidesi/kaide", "gnss_kaidesi/kapak", "on_kamera_yuvasi/kutu", "on_kamera_yuvasi/ayak",
        "dirsek_catali/kamera", "panel_uc/sensor_halka", "deneme/sensor",
    }  # fmt: skip
    assert set(off) - {f"{e['id']}/{p['id']}" for e in before["entries"] for p in e["pieces"] if not p["needed"]} == gone
    assert off["lidar_ayagi/ayak"] == "Malzeme listenizde bu kalem yok: LiDAR."
    assert {p["id"] for p in s["plates"]} == {"taban", "guverte", "mil"}
    assert not {g["id"] for g in s["groups"]} & {"n20", "lidar", "gnss", "kamera_on", "kamera_kol", "sonar"}
    count = lambda state, size: next((r["qty"] for r in state["screws"] if r["size"] == size), 0)  # noqa: E731
    assert count(s, "M2,5 x 6") == 0 and count(before, "M3 x 10") - count(s, "M3 x 10") == 10
    names = zipfile.ZipFile(io.BytesIO(client.get("/api/prints/tumu.zip").content)).namelist()
    assert not [n for n in names if "lidar" in n or "gnss" in n or "matkap" in n]
    assert client.post("/api/prints/check").json()["hits"] == []


def test_broken_part_is_not_served(client, monkeypatch):
    monkeypatch.setattr(registry, "problem", lambda p: "Bu ölçülerle parça birkaç ayrı gövdeye bölünüyor.")
    r = client.get("/api/prints/jant/gobek.stl")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "broken_print"


def test_check_endpoint_reports_poses(client):
    r = client.post("/api/prints/check").json()
    assert r["hits"] == [] and len(r["poses"]) == len(assembly.standard_poses())


def test_prints_need_a_session(anon):
    for path in ("", "/tumu.zip", "/montaj.glb", "/jant/gobek.stl", "/plaka/mil.dxf"):
        assert anon.get(f"/api/prints{path}").status_code == 401
    assert anon.put("/api/prints/dims", json={"values": {}}).status_code == 401
    assert anon.post("/api/prints/check").status_code == 401


def test_core_stays_free_of_the_solid_modeller():
    """Simülasyon çekirdeği ve ROS paketleri manifold3d olmadan da çalışır"""
    import subprocess
    import sys

    code = "import sys, pkgutil, importlib, igdir.core as c\nfor m in pkgutil.iter_modules(c.__path__): importlib.import_module('igdir.core.' + m.name)\nprint('manifold3d' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"
