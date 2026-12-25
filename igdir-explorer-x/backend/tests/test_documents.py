"""Belge merkezi: bütün belgeler boş ve dolu projeyle kurulur, ekran ve PDF aynı içerikten çıkar."""

from __future__ import annotations

import re
import time

import pytest

from igdir.docs import library, pdf
from igdir.docs.draw import Draw
from igdir.docs.source import Source
from igdir.server.api.documents import file_name
from igdir.server.db import Database
from igdir.server.materials import Materials

IDS = [e.id for e in library.CATALOG]
#: Belgenin konusu gereği bu türlerde boş metin bulunabilir (ör. başlıksız tablo sütunu)
SILENT = {"src", "alt", "k", "f", "s", "a", "align"}


def texts(node, key: str = ""):
    """Belgedeki bütün metinler."""
    if isinstance(node, str):
        if key not in SILENT:
            yield node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from texts(v, k)
    elif isinstance(node, (list, tuple)):
        for v in node:
            yield from texts(v, key)


def until(cond, limit: float) -> None:
    end = time.time() + limit
    while not cond():
        assert time.time() < end, "Beklenen durum oluşmadı"
        time.sleep(0.1)


def check_text(doc: dict) -> None:
    for t in texts(doc):
        assert not re.search(r"\b(None|nan|inf|True|False|undefined|TODO)\b", t), t
        assert "{" not in t.replace("{id}", "") or "`" in t or "\n" in t, t
        assert "—" not in t or t == "—", f"Uzun çizgi: {t}"


@pytest.fixture(scope="module")
def empty(tmp_path_factory) -> Source:
    return Source(Database(tmp_path_factory.mktemp("belge") / "bos.db"))


# ---------------------------------------------------------------------- belgeler


@pytest.mark.parametrize("id", IDS)
def test_document_reads_and_prints_without_records(id, empty):
    """Yeni kurulumda ne görev ne deneme ne kapak bilgisi vardır. Belge yine de tam kurulmalı."""
    doc = library.document(id, empty)
    assert doc["title"] and doc["lead"] and doc["facts"] and doc["stamp"]
    check_text(doc)
    out = pdf.render(doc)
    assert out.startswith(b"%PDF") and out.rstrip().endswith(b"%%EOF")
    pages = len(re.findall(rb"/Type /Page\b", out))
    assert pages == len(doc["slides"]) if id == "sunum" else pages >= 3


@pytest.mark.parametrize("id", IDS)
def test_headings_are_numbered_and_figures_exist(id, empty):
    doc = library.document(id, empty)
    if doc.get("slides"):
        assert doc["slides"][0]["layout"] == "cover"
        return
    heads = [b for b in doc["blocks"] if b["type"] == "h" and b["level"] <= 2]
    assert [b["no"] for b in heads] == [str(i + 1) for i in range(len(heads))]
    for b in doc["blocks"]:
        if b["type"] == "image":
            assert (pdf.FIGURES / b["src"].rsplit("/", 1)[1]).is_file() and b["alt"]
        if b["type"] == "table":
            assert all(len(r) == len(b["head"]) for r in b["rows"]), b["head"]
            assert len(b["align"]) == len(b["head"])
        if b["type"] == "drawing":
            assert b["alt"] and b["items"] and b["view"][2] > 0


def test_no_text_spills_out_of_a_box(empty, monkeypatch):
    """Çizim kutularına sığmayan metin, kutu başlığıyla birlikte burada yakalanır."""
    spills, plain = [], Draw.block

    def block(self, *a, **k):
        spills.extend(self.spill)
        return plain(self, *a, **k)

    monkeypatch.setattr(Draw, "block", block)
    for id in IDS:
        library.document(id, empty)
    assert spills == []


def test_screen_deck_draws_the_same_charts(empty):
    doc = library.document("sunum", empty)
    screen = pdf.on_screen(doc)
    kinds = [(s["visual"] or {}).get("type") for s in screen["slides"]]
    assert set(kinds) <= {None, "image", "drawing", "table"}
    assert len(screen["slides"]) == len(doc["slides"])
    charts = [i for i, s in enumerate(doc["slides"]) if s["visual"] and s["visual"]["type"] not in ("image", "drawing", "table")]
    assert charts and all(screen["slides"][i]["visual"]["items"] for i in charts)
    # Grafiksiz belge olduğu gibi kalır
    other = library.document("risk", empty)
    assert pdf.on_screen(other) == other


def test_tier_changes_the_documents(tmp_path):
    db = Database(tmp_path / "x.db")
    found = {}
    for tier in ("ekonomik", "gelismis"):
        Materials(db).set_prefs(tier=tier)
        s = Source(db)
        assert s.tier == tier
        found[tier] = " ".join(texts(library.document("maliyet", s)["facts"]))
        for id in ("elektronik", "malzeme", "otr", "sunum"):
            doc = library.document(id, s)
            check_text(doc)
            assert pdf.render(doc).startswith(b"%PDF")
    assert found["ekonomik"] != found["gelismis"]


def test_file_names_are_plain_ascii():
    assert file_name("Ön tasarım raporu") == "igdir-explorer-x-on-tasarim-raporu"
    assert file_name("Görev raporu: İğdır'da ŞÖLEN / 2") == "igdir-explorer-x-gorev-raporu-igdir-da-solen-2"
    assert len({file_name(e.title) for e in library.CATALOG}) == len(library.CATALOG)


# ---------------------------------------------------------------------- uçlar


def test_library_lists_every_document(client):
    d = client.get("/api/documents").json()
    items = [i for g in d["groups"] for i in g["items"]]
    assert [i["id"] for i in items] == IDS
    assert all(i["file"].endswith(".pdf") and i["lead"] for i in items)
    assert d["identity"]["members"] == [] and d["tier"] == "Orta"


def test_document_as_page_and_pdf(client):
    page = client.get("/api/documents/risk").json()
    assert page["title"] == "Risk analizi" and page["blocks"]
    r = client.get("/api/documents/risk.pdf")
    assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"] == 'inline; filename="igdir-explorer-x-risk-analizi.pdf"'
    assert r.headers["cache-control"] == "no-store"


def test_identity_appears_on_the_cover(client):
    body = {"team": "  Deneme Takımı ", "school": "Örnek Lisesi", "advisor": "D. Kişi", "event": "Örnek Etkinlik", "members": [{"name": " A. Üye ", "role": "Mekanik"}]}
    saved = client.put("/api/documents/identity", json=body).json()
    assert saved["team"] == "Deneme Takımı" and saved["members"] == [{"name": "A. Üye", "role": "Mekanik"}]
    assert client.get("/api/documents").json()["identity"] == saved
    text = " ".join(texts(client.get("/api/documents/otr").json()))
    for part in ("Deneme Takımı", "Örnek Lisesi", "D. Kişi", "A. Üye", "Mekanik"):
        assert part in text
    # Bilgiler biçim işaretlerini ya da etiketleri bozmamalı
    odd = body | {"team": "<b>R&D</b> `x` **y", "members": [{"name": "[a](b) <i>", "role": "&amp;"}]}
    assert client.put("/api/documents/identity", json=odd).status_code == 200
    assert client.get("/api/documents/otr.pdf").content.startswith(b"%PDF")
    assert client.get("/api/documents/sunum.pdf").content.startswith(b"%PDF")


@pytest.mark.parametrize("bad", [{"team": "x" * 121}, {"members": [{"name": "  "}]}, {"members": [{"name": "a"}] * 31}, {"members": [{"name": "a", "role": "b" * 81}]}])
def test_identity_limits(client, bad):
    assert client.put("/api/documents/identity", json=bad).status_code == 422
    assert client.get("/api/documents").json()["identity"]["team"] == ""


def test_unknown_names_are_not_found(client):
    for path in ("documents/yok", "documents/yok.pdf", "documents/figures/yok.jpg", "documents/figures/..%2F..%2Frover_spec.json", "missions/yok/report", "missions/yok/report.pdf"):
        assert client.get(f"/api/{path}").status_code == 404, path


def test_documents_need_a_session(anon):
    for path in ("documents", "documents/otr", "documents/otr.pdf", "documents/figures/hero.jpg", "missions/x/report"):
        assert anon.get(f"/api/{path}").status_code == 401, path
    assert anon.put("/api/documents/identity", json={}).status_code == 401


# ---------------------------------------------------------------------- görev raporu


def test_report_of_a_running_and_a_finished_mission(client):
    client.post("/api/world", json={"seed": 7, "size": 64, "relief": 0.35, "craters": 3, "rock_density": 0.3, "sand": 0.3, "samples": 5, "hazards": 1, "gravity": "earth"})
    client.post("/api/rover/env", json={"timescale": 8})
    m = client.post("/api/missions", json={"name": "Rapor <deneme> & `1`", "energy_budget_wh": 8, "time_limit_s": 1200}).json()["id"]
    until(lambda: client.get(f"/api/missions/{m}").json()["summary"]["distance"] > 2, 30)
    running = client.get(f"/api/missions/{m}/report").json()
    assert "sürüyor" in " ".join(texts(running)).lower()
    check_text(running)
    client.post("/api/missions/current/abort")
    until(lambda: any(r["id"] == m for r in client.get("/api/missions").json()), 10)
    done = client.get(f"/api/missions/{m}/report").json()
    check_text(done)
    titles = [b["text"] for b in done["blocks"] if b["type"] == "h"]
    assert {"Özet", "Yol", "Numuneler", "Kararlar", "Başarı puanı"} <= set(titles)
    assert "simülasyon" in " ".join(texts(done)).lower()
    r = client.get(f"/api/missions/{m}/report.pdf")
    assert r.content.startswith(b"%PDF") and "gorev-raporu" in r.headers["content-disposition"]
