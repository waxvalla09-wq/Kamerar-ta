"""Belge kataloğu: başlıklar, özetler, bölüm numaraları ve kapak bilgileri."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from ..blocks import Block
from ..source import TIER_NAMES, Source, clock, day
from . import deck, electric, engine, hazard, intro, mechanic, mission, prelim, programs, proof, stock, system
from .common import identity_rows


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    lead: str
    group: str
    build: Callable[[Source], list[Any]]
    #: Kapağa malzeme yapılandırması yazılır
    tier: bool = False


GROUPS = {"genel": "Genel", "tasarim": "Tasarım", "yontem": "Yöntem ve doğrulama", "satin": "Satın alma"}

CATALOG = [
    Entry("tanitim", "Proje tanıtım dosyası", "Projenin amacı, rover, karar yöntemi, platform ve bugünkü durum.", "genel", intro.build),
    Entry("otr", "Ön tasarım raporu", "Gereksinimler, tasarım kararları, ön sonuçlar, iş paketleri, bütçe ve riskler.", "genel", prelim.build, True),
    Entry("sunum", "Yarışma sunumu", "Jüri karşısında gösterilecek 16:9 slaytlar. Ekranda sunulur ya da PDF olarak indirilir.", "genel", deck.build, True),
    Entry("mimari", "Sistem mimarisi", "Platform, rover bilgisayarı ve kontrol kartları. Bağlantılar, komut yolu ve güvenlik katmanları.", "tasarim", system.build),
    Entry("mekanik", "Mekanik tasarım", "Ölçülü görünüşler, şasi, süspansiyon, tork hesabı, robotik kol ve baskı parçaları.", "tasarim", mechanic.build, True),
    Entry("elektronik", "Elektronik şema", "Güç dağıtımı, elektrik denetimleri, pin haritası, bağlantı şemaları ve tel listesi.", "tasarim", electric.build, True),
    Entry("yazilim", "Yazılım mimarisi", "Katmanlar, modüller, ROS 2 paketleri, kart protokolü ve bağımlılıklar.", "tasarim", programs.build),
    Entry("merak5", "MERAK-5 algoritma raporu", "Karar yönteminin formülleri, örnek bir karar, karşılaştırma sonuçları ve sınırları.", "yontem", engine.build),
    Entry("test", "Test sonuçları", "Modül denemeleri, kart yazılımı, Gazebo görevleri, algılama ölçümleri ve denenmeyenler.", "yontem", proof.build),
    Entry("risk", "Risk analizi", "Riskler, önlemler, önlemden sonra kalan risk ve güvenlik kuralları.", "yontem", hazard.build),
    Entry("malzeme", "Malzeme listesi", "Seçili yapılandırmanın ürünleri, adetleri, satıcıları ve seçenekleri.", "satin", stock.materials, True),
    Entry("maliyet", "Maliyet raporu", "Üç yapılandırmanın maliyeti, kategoriler, en pahalı kalemler ve fiyatların kaynağı.", "satin", stock.cost, True),
]
BY_ID = {e.id: e for e in CATALOG}


def numbered(blocks: list[Block | None]) -> list[Block]:
    """Boş blokları atar, ana başlıklara 1, 2, 3 ve alt başlıklara 2.1 gibi numara yazar."""
    out, a, b = [], 0, 0
    for x in blocks:
        if x is None:
            continue
        if x["type"] == "h":
            if x["level"] <= 2:
                a, b = a + 1, 0
                x = x | {"no": f"{a}"}
            else:
                b += 1
                x = x | {"no": f"{a}.{b}"}
        out.append(x)
    return out


def document(id: str, s: Source) -> dict[str, Any]:
    """Belgenin ekranda ve PDF'te kullanılan bütün içeriği."""
    e = BY_ID[id]
    rows = [*identity_rows(s), *([("Yapılandırma", TIER_NAMES[s.tier])] if e.tier else []), ("Tarih", day(s.now))]
    doc: dict[str, Any] = {"id": e.id, "title": e.title, "lead": e.lead, "cover": "hero.jpg", "stamp": f"{day(s.now)} tarihinde proje verisinden üretildi", "author": s.identity["team"], "facts": [list(r) for r in rows]}
    body = e.build(s)
    return doc | ({"slides": body, "blocks": []} if id == "sunum" else {"blocks": numbered(body)})


def mission_report(rec: dict[str, Any], s: Source) -> dict[str, Any]:
    """Bir görev kaydının raporu."""
    q = rec["summary"]
    rows = [*identity_rows(s), ("Ortam", mission.origin(rec)), ("Görev tarihi", clock(rec["created_at"])), ("Başarı puanı", f"{q['success']['total']:.0f} / 100"), ("Rapor tarihi", day(s.now))]
    return {"id": f"gorev-raporu-{rec['id']}", "title": f"Görev raporu: {q['name']}", "lead": "Görevin yolu, kararları ve gerekçeleri, numuneleri ve başarı puanı.", "cover": "hero.jpg", "stamp": f"Görev kaydı {rec['id']}", "author": s.identity["team"], "facts": [list(r) for r in rows], "blocks": numbered(mission.build(rec))}
