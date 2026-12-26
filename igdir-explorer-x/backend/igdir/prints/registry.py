"""Baskı listesi: hangi parça hangi adımda, nasıl basılır, hangi cıvatayla bağlanır.

Kimlikler data/guide.json içindeki baskı satırlarıyla aynıdır. Adet, ölçü ve kütle katının kendisinden okunur.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from manifold3d import Error

from ..core.spec import DATA_DIR
from . import arm, coupons, fittings, mast, panels, sampling, suspension, wheel
from .measure import Dims
from .piece import Piece, When, having, wanted

#: Tablanın kenarı ve en büyük baskı yüksekliği, mm
BED = 220.0
#: Filaman yoğunluğu, g/cm³
DENSITY = {"PETG": 1.27, "TPU 95A": 1.21}


@dataclass(frozen=True)
class Screw:
    size: str
    #: Rover'ın tamamı için adet
    qty: int
    use: str
    nut: bool = True
    when: When | None = None


@dataclass(frozen=True)
class Entry:
    id: str
    name: str
    step: str
    build: Callable[[Dims], list[Piece]]
    walls: int = 4
    infill: int = 30
    material: str = "PETG"
    brim: int = 0
    note: str = ""
    screws: tuple[Screw, ...] = ()
    #: Parça kimliğine göre ayrı baskı ayarı: (duvar, doluluk)
    special: Mapping[str, tuple[int, int]] = field(default_factory=dict)

    def print_setting(self, piece: str) -> tuple[int, int]:
        return self.special.get(piece, (self.walls, self.infill))


SOLID = (6, 100)
_HUB, _ECO = ("gobek", "+", ("pololu-hub-6",)), ("gobek", "-", ("pololu-hub-6",))
_CARD, _DEPTH = ("kamera_stereo", "-", mast.DEPTH), ("kamera_stereo", "+", mast.DEPTH)
_DRILL, _LIDAR, _GNSS, _FRONT, _ARM_CAM = (having(i) for i in ("matkap_motoru", "lidar", "gnss", "kamera_on", "kamera_kol"))


def _of(build: Callable[[Dims], dict[str, list[Piece]]], key: str) -> Callable[[Dims], list[Piece]]:
    return lambda d: build(d)[key]


ENTRIES: tuple[Entry, ...] = (
    Entry(
        "deneme", "Deneme parçaları", "sasi", coupons.coupons, 4, 30,
        note="Önce bunları basın. Sıkı ya da bol gelen yuvanın payını ölçü tablosunda düzeltin, dosyalar yeniden üretilir.",
    ),
    Entry(
        "panel_yan", "Yan gövde panelleri", "sasi", panels.side_panel, 4, 15,
        note="Her yan üç parçadır, içeriden lamalarla birleşir. Dış yüz tablaya gelir.",
        screws=(Screw("M5 x 8", 8, "Panel, profildeki T-somuna", False), Screw("M3 x 8", 56, "Ekler, kapak çerçevesi, kapak ve uç paneller")),
    ),
    Entry(
        "panel_uc", "Ön ve arka panel", "sasi", panels.end_panels, 4, 15, brim=4,
        note="Yarımlar kulağın olduğu uç üstünde dik basılır. Tablaya iyi tutunması için 4 mm kenarlık (brim) açın.",
        screws=(Screw("M5 x 8", 4, "Panelin üst dudağı, profildeki T-somuna", False), Screw("M3 x 8", 20, "Orta lamalar ve sensör halkaları")),
    ),
    Entry(
        "jant", "Jant çemberi ve göbek diski", "teker", _of(wheel.wheels, "jant"), 3, 30, special={"gobek": (4, 40), "gobek_pololu": (4, 40)},
        note="Göbek yuvasını önce deneme parçasıyla sınayın.",
        screws=(Screw("M3 x 12", 36, "Göbek diski janta"), Screw("M4 x 12", 6, "Diskin ortasından kaplinin ucuna", False, _ECO), Screw("M3 x 8", 36, "Göbek diski Pololu göbeğe", False, _HUB)),
    ),
    Entry(
        "lastik", "Tırnaklı lastik", "teker", _of(wheel.wheels, "lastik"), 2, 10, "TPU 95A",
        note="26 tırnak, 7,5 mm yükseklik. Yavaş basın, geri çekmeyi azaltın. Janta gerilerek geçer, yapıştırıcı gerekmez.",
    ),
    Entry(
        "mastar", "Delme mastarı ve merkezleme burcu", "rocker", suspension.jig, 4, 40,
        note="M4 deliklerini düğümler takılmadan önce bununla açın. Düğümün geçmesi profilin içinde kaldığı için delik dışarıdan görünmez.",
    ),
    Entry(
        "rocker_kok", "Rocker kök düğümü", "rocker", _of(suspension.rocker_nodes, "rocker_kok"), 5, 40,
        note="Sol ve sağ aynı parçadır, çevrilmez. ÖN yazısı öne giden kolun üstündedir: solda dışarı, sağda gövdeye bakar.",
        screws=(Screw("M4 x 30", 8, "Kol profilleri. M4 x 25 de olur"), Screw("M6 x 40", 4, "Rocker rulmanları"), Screw("M6 x 40", 2, "Bağlantı çubuğunun üst mafsalı")),
    ),
    Entry(
        "rocker_dirsek", "Rocker dirsek düğümü", "rocker", _of(suspension.rocker_nodes, "rocker_dirsek"), 5, 40,
        note="Ön kolun iki parçasını birleştirir.", screws=(Screw("M4 x 30", 8, "Kol profilleri. M4 x 25 de olur"),),
    ),
    Entry(
        "rocker_arka", "Rocker arka düğümü", "rocker", _of(suspension.rocker_nodes, "rocker_arka"), 5, 40,
        note="Bogie milinin iki rulmanını taşır.",
        screws=(Screw("M4 x 30", 4, "Kol profilleri. M4 x 25 de olur"), Screw("M6 x 40", 4, "Bogie rulmanları")),
    ),
    Entry(
        "bogie_dugum", "Bogie düğümü", "rocker", suspension.bogie_node, 5, 40,
        note="Mil tutucunun oturduğu yüz dışa bakar.",
        screws=(Screw("M4 x 30", 8, "Kol profilleri. M4 x 25 de olur"), Screw("M5 x 20", 4, "Mil tutucular")),
    ),
    Entry(
        "diferansiyel_gobek", "Diferansiyel göbeği", "rocker", suspension.differential, 5, 40, special={"ara_burc": SOLID},
        note="Çubuğu göbeğin iki yarısı sıkar. İki 608ZZ rulman göbeğin alt ve üst yüzüne oturur.",
        screws=(Screw("M8 x 60", 1, "Göbek mili, güverteye"), Screw("M4 x 30", 2, "Göbeğin iki yarısı"), Screw("M4 x 30", 2, "Çubuğun uç parçaları"), Screw("M6 x 40", 2, "Bağlantı çubuğunun alt mafsalı")),
    ),
    Entry(
        "motor_yuvasi_on", "Motor yuvası, rocker ucu", "motor", _of(suspension.pods, "motor_yuvasi_on"), 5, 40,
        note="Mil ekseni tablaya dik basılır, böylece katmanlar mile dik olur.",
        screws=(Screw("M3 x 6", 12, "Yüz diski motora. Dişliye en çok 3 mm girer", False), Screw("M3 x 10", 8, "Yüz diski yuvaya"), Screw("M4 x 30", 4, "Kol profili. M4 x 25 de olur")),
    ),
    Entry(
        "motor_yuvasi_bogie", "Motor yuvası, bogie ucu", "motor", _of(suspension.pods, "motor_yuvasi_bogie"), 5, 40,
        note="Kol yuvası rocker ucundakinden farklı düzlemdedir, iki parçayı karıştırmayın.",
        screws=(Screw("M3 x 6", 24, "Yüz diski motora. Dişliye en çok 3 mm girer", False), Screw("M3 x 10", 16, "Yüz diski yuvaya"), Screw("M4 x 30", 8, "Kol profili. M4 x 25 de olur")),
    ),
    Entry(
        "batarya_yatagi", "Batarya yatağı", "guc", fittings.battery_tray, 3, 20,
        note="Bataryanın boyuna ve enine göre üretilir. Kayış yarıkları taban plakasının çizimindekilerle aynı yerdedir.",
        screws=(Screw("M4 x 12", 4, "Taban plakasına"),),
    ),
    Entry(
        "direk_flansi", "Direk flanşı", "kamera", mast.mast_flange, 4, 30,
        note="Boru 14 mm yukarıda durur, kablo altındaki tünelden arkaya çıkar.",
        screws=(Screw("M4 x 16", 6, "Güverteye"), Screw("M3 x 16", 2, "Boruyu sıkan bilezik")),
    ),
    Entry(
        "kamera_basligi", "Kamera başlığı ve çatalı", "kamera", mast.pan_tilt, 4, 30, special={"mil": SOLID, "pul": SOLID, "ara_burc": SOLID},
        note="İki mikro servo taşır. Dönüş 1:2 dişlidir: servonun 180 derecesi kamerayı 360 derece döndürür.",
        screws=(
            Screw("M3 x 16", 2, "Boruyu sıkan bilezik"), Screw("M3 x 8", 3, "Dönüş mili tablaya"), Screw("M4 x 30", 1, "Tutma pulu"),
            Screw("M3 x 10", 4, "Çatal göbeğe"), Screw("M4 x 20", 1, "Eğim ekseni, sağ kulak"),
            Screw("M3 x 12", 4, "Ön yüz ve güneşlik. Plastiğe kendisi diş açar", False, _CARD), Screw("M3 x 8", 4, "Kart çubukları. Plastiğe kendisi diş açar", False, _CARD),
            Screw("M3 x 6", 2, "Derinlik kamerası taşıyıcıya", False, _DEPTH), Screw("M2 x 10", 4, "İki servonun kulakları"),
        ),
    ),
    Entry(
        "on_kamera_yuvasi", "Ön kamera yuvası", "kamera", mast.front_camera, 4, 30,
        note="Kamera 8 derece aşağı bakar.", screws=(Screw("M3 x 12", 2, "Ayak ön panele", when=_FRONT), Screw("M3 x 12", 2, "Kutu ayağa", when=_FRONT)),
    ),
    Entry(
        "lidar_ayagi", "LiDAR kulesi", "lidar", mast.lidar, 4, 30,
        note="Yüksekliği LiDAR'ın tarama düzlemine göre hesaplanır. Üst yüzü tablada, ters basılır.",
        screws=(Screw("M4 x 12", 4, "Güverteye", when=_LIDAR), Screw("M2,5 x 6", 4, "LiDAR'ın altına. En çok 4 mm girer", False, _LIDAR)),
    ),
    Entry(
        "gnss_kaidesi", "GNSS kaidesi ve kapağı", "lidar", mast.gnss, 4, 30,
        note="Alıcı kartı kaidenin içinde, 72 mm çapında metal disk üstünde, seramik anten diskin ortasında durur.",
        screws=(Screw("M3 x 10", 4, "Kaide güverteye", when=_GNSS), Screw("M3 x 10", 4, "Kapak. Plastiğe kendisi diş açar", False, _GNSS)),
    ),
    Entry(
        "kol_tabani", "Kol tabanı ve omuz", "kol", arm.base, 4, 30, special={"kaplin": SOLID, "ara_burc": SOLID},
        note="Döner tabla iki 608ZZ rulmanda döner. Servo güvertenin altında asılıdır, kolun ağırlığını taşımaz.",
        screws=(
            Screw("M8 x 60", 1, "Döner tablanın mili"), Screw("M4 x 20", 4, "Yatak, güverte ve servo askısı birlikte"), Screw("M5 x 20", 2, "Yatak, ön profildeki T-somuna", False),
            Screw("M4 x 12", 8, "Servo tutucular tablaya"), Screw("M4 x 16", 8, "Omuz servolarının kulakları"), Screw("M4 x 12", 4, "Taban servosunun kulakları"), Screw("M3 x 6", 4, "Kaplin servo diskine", False),
        ),
    ),
    Entry(
        "kol_plakalari", "Üst kol", "kol", arm.upper, 4, 35,
        note="Plakalar 220 mm tablaya sığması için iki yarımdır ve ara kutuların üstünde bindirilir.",
        screws=(Screw("M4 x 16", 20, "Plakalar ara kutulara ve kafese"), Screw("M4 x 16", 4, "Dirsek servosunun kulakları"), Screw("M4 x 16", 1, "Dirseğin sağ mafsalı"), Screw("M3 x 8", 8, "Plakalar omuz servosu disklerine", False)),
    ),
    Entry(
        "dirsek_catali", "Dirsek çatalı, bilek ve takım plakası", "kol", arm.fore, 4, 30, special={"burc": SOLID},
        note="Kol kamerasının kutusu ve matkap motorunun yuvası da bu dosyalardadır.",
        screws=(
            Screw("M3 x 8", 4, "Çatal dirsek servosunun diskine", False), Screw("M3 x 16", 4, "Boruyu sıkan iki bilezik"), Screw("M3 x 12", 4, "Bilek servosunun kulakları"), Screw("M3 x 8", 4, "Bilek braketi servo diskine", False),
            Screw("M4 x 16", 1, "Bileğin sağ mafsalı"), Screw("M3 x 10", 4, "Takım plakasının iki yarım halkası"), Screw("M3 x 12", 4, "Tutucu"), Screw("M3 x 12", 2, "Kol kamerası", when=_ARM_CAM),
            Screw("M3 x 10", 2, "Matkap yuvası", when=_DRILL), Screw("M3 x 16", 1, "Matkap motorunu sıkan kulak", when=_DRILL), Screw("M2 x 10", 2, "Bilek dönüş servosunun kulakları"),
        ),
    ),
    Entry(
        "parmak_pedi", "Parmak pedi", "kol", fittings.finger_pad, 2, 20, "TPU 95A",
        note="Tutucunun parmak yüzünü ölçüp boyunu ve enini girin. Düz yüzü çift taraflı bantla ya da yapıştırıcıyla bağlanır.",
    ),
    Entry(
        "numune_tupu", "Numune tüpü ve kapağı", "numune", sampling.vial, 3, 20,
        note="Dış çap 34 mm, iç çap 31 mm, boy 44 mm. Kapağın oluğuna 26 x 2 mm O-ring takılır.",
    ),
    Entry(
        "karusel", "Karusel", "numune", sampling.carousel, 4, 30, special={"hazne": (4, 20)},
        note="1:2 dişli, servonun 180 derecesini 360 dereceye çıkarır.",
        screws=(Screw("M4 x 12", 6, "Kaide güverteye"), Screw("M4 x 16", 1, "Tutma pulu"), Screw("M2 x 10", 2, "Servonun kulakları")),
    ),
    Entry(
        "matkap_kaplini", "Matkap kaplini", "numune", sampling.drill_coupling, *SOLID,
        note="3 mm D mile geçer, Ø6-7 mm matkap ucunu tutar.", screws=(Screw("M3 x 6", 3, "Mili ve ucu sıkar. M3 setuskur da olur", when=_DRILL),),
    ),
    Entry("kelepce", "Kablo kelepçesi", "kablo", fittings.cable_clip, 4, 30, note="20 mm profile çıt diye geçer. Altı motor telini tutar."),
)  # fmt: skip

BY_ID = {e.id: e for e in ENTRIES}


@lru_cache(maxsize=6)
def _build(changes: tuple[tuple[str, float], ...]) -> dict[str, tuple[list[Piece], frozenset[str]]]:
    out = {}
    for e in ENTRIES:
        d = Dims(dict(changes))
        out[e.id] = (e.build(d), frozenset(d.used))
    return out


_lock = threading.Lock()


def build(values: Mapping[str, float] | None = None) -> dict[str, tuple[list[Piece], frozenset[str]]]:
    """Kimlik -> (parçalar, kullandığı ölçüler). Aynı ölçüler için sonuç bellekte tutulur."""
    with _lock:
        return _build(tuple(sorted((values or {}).items())))


@lru_cache(maxsize=1)
def slices() -> dict[str, Any]:
    """scripts/slice_prints.py sonuçları: dilimleyicinin sürümü ve parça başına gram, dakika, hacim"""
    return json.loads((DATA_DIR / "print_slices.json").read_text("utf-8"))


def effort(entry: str, piece: Piece) -> dict[str, Any]:
    """Tek kopyanın filamanı ve süresi. Ölçü değiştiyse dilimleme sonucu hacme göre oranlanır ve tahmin sayılır."""
    row = slices()["pieces"][f"{entry}/{piece.id}"]
    k = piece.body.volume() / 1000 / row["cm3"]
    same = abs(k - 1) < 0.002
    return {"grams": row["g"] if same else round(row["g"] * k, 1), "minutes": row["min"] if same else max(1, round(row["min"] * k)), "estimated": not same}


def problem(p: Piece) -> str | None:
    """Ölçüler değişince parça bozulabilir: basılamayacak dosya verilmez, nedeni söylenir."""
    body = p.printed()
    if body.status() != Error.NoError or body.is_empty():
        return "Bu ölçülerle geçerli bir gövde çıkmıyor."
    if len(body.decompose()) != 1:
        return "Bu ölçülerle parça birkaç ayrı gövdeye bölünüyor."
    x0, y0, z0, x1, y1, z1 = body.bounding_box()
    if max(x1 - x0, y1 - y0, z1 - z0) > BED:
        return f"Parça {BED:g} mm tablaya sığmıyor."
    return None


#: Cıvatanın malzeme listesindeki kalemi: önce boyuna, yoksa çapına bakılır
SCREW_ITEM = {"M2": "vida_m2", "M2,5": "vida_m25", "M3": "vida_m3", "M4": "vida_seti", "M5 x 8": "vida_m5", "M5 x 20": "vida_m5_uzun", "M6": "vida_m6", "M8": "vida_m8"}


def screws(options: Mapping[str, str | None]) -> list[dict[str, Any]]:
    """Baskı parçalarını bağlayan cıvataların boya göre toplamı"""
    total: dict[str, dict[str, Any]] = {}
    for e in ENTRIES:
        for s in screws_of(e, options):
            item = SCREW_ITEM.get(s.size) or SCREW_ITEM[s.size.split(" ")[0]]
            row = total.setdefault(s.size, {"size": s.size, "qty": 0, "nuts": 0, "item": item})
            row["qty"] += s.qty
            row["nuts"] += s.qty if s.nut else 0
    key = lambda r: tuple(float(v.replace(",", ".")) for v in r["size"][1:].split(" x "))  # noqa: E731
    return sorted(total.values(), key=key)


def screws_of(e: Entry, options: Mapping[str, str | None]) -> list[Screw]:
    return [s for s in e.screws if wanted(s.when, options)]
