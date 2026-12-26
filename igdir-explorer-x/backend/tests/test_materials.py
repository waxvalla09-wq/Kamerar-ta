from __future__ import annotations

import io
import json
import time
from urllib.parse import urlsplit

import httpx
import pytest
from PIL import Image

from igdir.core import sizing
from igdir.core.spec import DATA_DIR, SPEC, cutting_plan
from igdir.server import prices
from igdir.server.prices import parse_page, parse_price

CAT = sizing.catalog()
ITEMS = {i["id"]: i for i in CAT["items"]}
OFFERS = {f["id"]: f for i in CAT["items"] for o in i["options"] for f in o["offers"]}


# ---------------------------------------------------------------- katalog


def test_catalog_is_consistent():
    assert len(ITEMS) == len(CAT["items"]) and len(OFFERS) == sum(len(o["offers"]) for i in CAT["items"] for o in i["options"])
    parts = {p["id"] for p in json.loads((DATA_DIR / "parts.json").read_text("utf-8"))["parts"]}
    for item in CAT["items"]:
        assert item["where"] and item["why"] and set(item["parts"]) <= parts
        assert item["category"] in {c["id"] for c in CAT["categories"]}
    for f in OFFERS.values():
        url, home = urlsplit(f["url"]), urlsplit(CAT["sellers"][f["seller"]]["home"])
        assert url.scheme == "https" and url.path.strip("/")
        name = home.hostname.removeprefix("www.").removeprefix("market.").split(".")[0]
        assert name in url.hostname.split(".")
        assert f["price"] is None or 0.5 < f["price"] < 100_000
        assert f["stock"] in ("var", "yok", "celiskili", "bilinmiyor")


def test_every_item_offers_at_least_two_alternatives():
    few = [i["id"] for i in CAT["items"] if sum(max(1, len(o["offers"])) for o in i["options"]) < 3]
    assert few == []


@pytest.mark.parametrize("tier", ["ekonomik", "orta", "gelismis"])
def test_tiers_have_no_failing_check(tier):
    result = sizing.checks(sizing.tier_selection(tier))
    assert len(result) >= 18
    assert [c["id"] for c in result if c["status"] == "fail"] == []


# ---------------------------------------------------------------- mühendislik denetimi


def status(sel) -> dict[str, str]:
    return {c["id"]: c["status"] for c in sizing.checks(sel)}


def swap(tier: str, **options: tuple[str, int] | None):
    sel = sizing.tier_selection(tier)
    for item, pick in options.items():
        sel[item] = pick and {"option": next(o for o in ITEMS[item]["options"] if o["id"] == pick[0]), "qty": pick[1]}
    return sel


def test_cutting_plan_matches_the_listed_profiles():
    plan = cutting_plan()
    for group in plan["sets"]:
        cuts = group["cuts"]
        # Her boy, testere payıyla birlikte sığar ve hiçbir parça kaybolmaz
        for bar in group["bars"]:
            assert sum(p["length_mm"] for p in bar) + plan["kerf_mm"] * (len(bar) - 1) <= plan["bar_mm"]
        placed = sorted(p["length_mm"] for bar in group["bars"] for p in bar)
        assert placed == sorted(c["length_mm"] for c in cuts for _ in range(c["count"]))
        for tier in sizing.catalog()["tiers"].values():
            assert tier["picks"][group["item"]]["qty"] == len(group["bars"])
    arm = next(g for g in plan["sets"] if g["item"] == "profil_kol")
    listed = dict(next(o for o in ITEMS["profil_kol"]["options"] if o["id"] == "kutu-20-15")["specs"])["Kesim"]
    assert listed == ", ".join(f"{c['count']} x {c['length_mm']}" for c in arm["cuts"]) + " mm"
    frame = next(g for g in plan["sets"] if g["item"] == "profil_2020")
    note = next(o for o in ITEMS["profil_2020"]["options"] if o["id"] == "sigma-k6")["note"]
    assert " + ".join(str(c["length_mm"]) for c in frame["cuts"]) + " mm" in note
    plates = dict(next(o for o in ITEMS["levha"]["options"] if o["id"] == "levha-yerel")["specs"])
    for name, key in (("Üst güverte", "Güverte"), ("Taban plakası", "Taban"), ("Mil plakası", "Mil plakası")):
        p = next(p for p in plan["plates"] if p["name"] == name)
        assert plates[key] == f"{p['size_mm'][0]} x {p['size_mm'][1]} mm, {p['count']} adet"


def test_joint_ranges_fit_the_chosen_servos():
    span = {j["id"]: j["max"] - j["min"] for j in SPEC["arm"]["joints"]}
    assert span["j1"] <= 270 and all(span[j] <= 180 for j in ("j2", "j3", "j4", "j5"))


def test_wheel_torque_matches_hand_calculation():
    # 20,9 kg, 20 derece, direnç katsayısı 0,15, teker yarıçapı 0,1 m, altı teker
    force = 20.9 * 9.81 * (0.15 * 0.9396926 + 0.3420201)
    assert sizing.wheel_torque_kgcm(20) == pytest.approx(force * 0.1 / 6 / 0.0980665, rel=1e-3)
    assert sizing.wheel_torque_kgcm(sizing.slope_for_torque(10)) == pytest.approx(10, rel=1e-3)


def test_checks_catch_bad_choices():
    assert status(swap("orta", motor=("dfrobot-100", 6)))["motor_tork"] == "fail"
    assert status(swap("orta", motor=("dfrobot-100", 6)))["enkoder"] == "fail"
    assert status(swap("orta", motor_surucu=("vnh5019-shield", 2)))["surucu_kanal"] == "fail"
    csi = status(swap("orta", kamera_stereo=("imx219-83-stereo", 1), kamera_kablosu=("fpc-500", 2), kamera_on=("imx219-160", 1)))
    assert csi["csi"] == "fail" and csi["direk_kablo"] == "fail"
    # 20 A sigorta tırmanışın 19 A akımına çok yakın kalır
    assert status(swap("orta", sigorta=("sigorta-su", 1)))["sigorta"] == "warn"
    assert status(swap("orta", sigorta=None))["sigorta"] == "fail"
    assert status(swap("orta", acil_stop=None))["acil"] == "fail"
    assert status(swap("orta", mikrodenetleyici=("xiao-esp32s3", 2)))["pin"] == "fail"
    assert status(swap("orta", servo_buyuk=("ds5160-180", 2)))["omuz"] == "fail"
    assert status(swap("orta", teker=("teker-88", 3)))["teker"] == "fail"


def test_unverified_value_is_reported_as_unknown():
    s = status(swap("orta", motor=("jgb37-60", 6)))
    assert s["motor_tork"] == "unknown" and s["surucu_akim"] == "unknown"


# ---------------------------------------------------------------- fiyat okuma


@pytest.mark.parametrize("raw,value", [("1.234,56 TL", 1234.56), ("1,234.56", 1234.56), ("1234.5", 1234.5), ("12.374,37", 12374.37), ("₺ 6.120", 6120), ("499,90", 499.9), (326.02, 326.02), ("6120", 6120), ("1.234.567,8", 1234567.8), ("fiyat yok", None), ("0", None), (None, None)])
def test_parse_price(raw, value):
    assert parse_price(raw) == value


def test_parse_page_reads_json_ld():
    html = """<title>x</title><script type="application/ld+json">{"@graph": [{"@type": "BreadcrumbList"}, {"@type": "Product", "name": "RPLIDAR  C1", "image": ["/img/a.jpg"],
      "offers": {"@type": "Offer", "price": "4595.00", "priceCurrency": "TRY", "availability": "https://schema.org/OutOfStock"}}]}</script>"""
    assert parse_page(html, "https://www.ornek.com/urun") == {"price": 4595.0, "currency": "TRY", "stock": "yok", "title": "RPLIDAR C1", "image": "https://www.ornek.com/img/a.jpg", "method": "yapısal veri"}


def test_parse_page_falls_back_to_meta_and_microdata():
    meta = '<meta property="og:title" content="A"><meta property="product:price:amount" content="1.299,90"><meta property="product:price:currency" content="TL"><meta property="product:availability" content="in stock">'
    r = parse_page(meta, "https://ornek.com/a")
    assert (r["price"], r["currency"], r["stock"], r["method"]) == (1299.9, "TRY", "var", "sayfa etiketi")
    micro = '<div itemscope><span itemprop="price" content="87.50">87,50</span><link itemprop="availability" href="http://schema.org/InStock"></div>'
    r = parse_page(micro, "https://ornek.com/a")
    assert (r["price"], r["stock"]) == (87.5, "var")


def test_parse_page_never_guesses():
    assert parse_page("<h1>Ürün</h1><b>1.250,00 TL</b><script type='application/ld+json'>{bozuk</script>", "https://ornek.com/a")["price"] is None


# ---------------------------------------------------------------- uçlar


def test_state_and_line_changes(client):
    s = client.get("/api/materials").json()
    assert s["tier"] == "orta" and len(s["lines"]) == len(ITEMS)
    row = lambda st, i: next(r for r in st["lines"] if r["item"] == i)  # noqa: E731
    assert row(s, "motor_surucu")["qty"] == 3
    assert row(s, "motor")["source"] == "arama"
    assert s["totals"]["by_source"]["dogrulandi"] == 0
    total = sum(r["total"] or 0 for r in s["lines"] if r["included"])
    assert s["totals"]["total"] == pytest.approx(total, abs=0.02)

    # Tek kanallı sürücüye geçince altı adet gerekir
    s = client.put("/api/materials/lines/motor_surucu", json={"tier": "orta", "option": "bts7960"}).json()
    assert row(s, "motor_surucu")["qty"] == 6 and row(s, "motor_surucu")["offer"].startswith("bts7960@")
    s = client.put("/api/materials/lines/motor_surucu", json={"tier": "orta", "included": False}).json()
    assert not row(s, "motor_surucu")["included"] and any(c["id"] == "surucu" and c["status"] == "fail" for c in s["checks"])
    assert client.get("/api/materials?tier=gelismis").json()["lines"][0]["changed"] is False
    s = client.delete("/api/materials/lines?tier=orta").json()
    assert row(s, "motor_surucu")["option"] == "vnh5019-shield" and not any(r["changed"] for r in s["lines"])
    assert client.put("/api/materials/lines/yok", json={"tier": "orta", "qty": 2}).status_code == 404
    assert client.put("/api/materials/lines/motor", json={"tier": "orta", "option": "yok"}).status_code == 422


def test_default_offer_skips_out_of_stock(client):
    s = client.get("/api/materials").json()
    for r in s["lines"]:
        stocks = [s["prices"][f["id"]] for o in ITEMS[r["item"]]["options"] if o["id"] == r["option"] for f in o["offers"]]
        if r["stock"] == "yok":
            assert all(p["stock"] == "yok" or p["value"] is None for p in stocks), r["item"]


def test_manual_price_budget_purchase_and_rate(client):
    s = client.put("/api/materials/prices/levha-yerel", json={"price": 900}).json()
    line = next(r for r in s["lines"] if r["item"] == "levha")
    assert line["source"] == "manuel" and line["total"] == 900 and "levha" not in s["totals"]["missing"]
    assert client.put("/api/materials/prices/olmayan", json={"price": 5}).status_code == 404
    before = next(r for r in s["lines"] if r["item"] == "dcdc_5v")
    assert before["total"] is None
    s = client.put("/api/materials/prefs", json={"budget": 120000, "usd_rate": 40}).json()
    line = next(r for r in s["lines"] if r["item"] == "dcdc_5v")
    assert line["source"] == "kur" and line["unit_price"] == pytest.approx(31.20 * 40 * 1.2)
    assert s["prefs"]["budget"] == 120000
    s = client.put("/api/materials/purchases/motor", json={"status": "siparis", "paid": 16000, "note": "6 adet"}).json()
    assert s["spent"] == 16000 and s["purchases"]["motor"]["status"] == "siparis"
    s = client.put("/api/materials/purchases/motor", json={"status": "bekliyor"}).json()
    assert "motor" not in s["purchases"]


def test_csv_export(client):
    r = client.get("/api/materials/export.csv?tier=orta")
    text = r.content.decode("utf-8-sig")
    assert r.headers["content-type"].startswith("text/csv") and "malzeme-listesi-orta.csv" in r.headers["content-disposition"]
    assert text.splitlines()[0].startswith("Kategori;Kalem;Ürün") and "Doğrulanamadı (arama kaydı)" in text


def test_materials_need_session(anon):
    assert anon.get("/api/materials").status_code == 401
    assert anon.post("/api/materials/check", json={}).status_code == 401


def test_price_check_end_to_end(client, monkeypatch):
    monkeypatch.setattr(prices, "GAP_S", 0)
    photo = io.BytesIO()
    Image.new("RGB", (900, 600), "teal").save(photo, "PNG")
    calls: list[httpx.Request] = []

    def shop(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /tf-luna-sensor\n")
        if req.url.path == "/resim.png":
            return httpx.Response(200, content=photo.getvalue(), headers={"content-type": "image/png"})
        if req.url.host == "www.motorobit.com":
            return httpx.Response(403)
        if req.url.host == "market.samm.com":
            return httpx.Response(302, headers={"location": "https://baska-site.example/urun"})
        body = '<meta property="og:image" content="/resim.png"><script type="application/ld+json">{"@type":"Product","name":"Sensör","offers":{"price":"555.50","priceCurrency":"TRY","availability":"InStock"}}</script>'
        return httpx.Response(200, text=body, headers={"content-type": "text/html; charset=utf-8"})

    client.app.state.prices.transport = httpx.MockTransport(shop)
    r = client.post("/api/materials/check", json={"scope": "kalem", "item": "ultrasonik"})
    assert r.status_code == 202 and r.json()["total"] == 9
    for _ in range(100):
        job = client.get("/api/materials/check").json()
        if not job["running"]:
            break
        time.sleep(0.05)
    assert not job["running"] and job["done"] == 9
    s = client.get("/api/materials").json()
    good = s["prices"]["vl53l1x@robotistan"]
    assert (good["value"], good["source"], good["stock"], good["stock_checked"]) == (555.5, "dogrulandi", "var", True)
    # robots.txt yasağı, engel ve dış yönlendirme fiyat üretmez; arama kaydı doğrulanmamış olarak kalır
    assert "izin vermiyor" in s["prices"]["tf-luna@robotistan"]["error"] and s["prices"]["tf-luna@robotistan"]["source"] == "arama"
    assert "engelledi" in s["prices"]["tf-luna@motorobit"]["error"]
    assert "başka bir siteye" in s["prices"]["tf-luna@samm"]["error"]
    assert not any(c.url.host == "baska-site.example" or c.url.path == "/tf-luna-sensor" for c in calls)
    img = client.get("/api/materials/photo/vl53l1x")
    assert img.status_code == 200 and img.headers["content-type"] == "image/webp"
    assert max(Image.open(io.BytesIO(img.content)).size) <= 640
    assert client.get("/api/materials/photo/yok").status_code == 404
    # İstekler proje ya da kullanıcı bilgisi taşımaz
    assert all("igdir" not in str(dict(c.headers)).lower() and "cookie" not in c.headers for c in calls)
