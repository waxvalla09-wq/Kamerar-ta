"""Numune alma hareketi: kolun geçeceği duruşlar. Simülasyonla gerçek kol aynı sırayı izler."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..core.arm import POSES, inverse
from ..core.spec import SPEC
from .rover import tube_angle

ARM_IDS = [j["id"] for j in SPEC["servos"]["joints"][:5]]
OPEN, GRIP = 55.0, 12.0  # tutucu açıklığı (mm). 25 mm taşta iki yandan 15 mm sapma payı kalır
PICK_HEIGHT = 0.01  # parmak uçlarının zeminden yüksekliği (m)
DRILL_DEPTH = 0.03  # m
#: Numunenin rover merkezine uzaklığı (m). Delmek için takım zeminin altına iner, omuz sınırı rover'ı daha yakına ister
REACH = {False: (0.49, 0.585), True: (0.40, 0.46)}
DRILL_POWER = 0.4


@dataclass(frozen=True)
class Step:
    id: str
    text: str
    joints: dict[str, float]  # eklem kimliği -> derece, tutucu için mm
    drill: float = 0.0  # 0-1
    wait: float = 0.0  # hareket bittikten sonra beklenecek süre (s)


def _at(x: float, y: float, z: float, **more: float) -> dict[str, float]:
    return dict(zip(ARM_IDS, (float(q) for q in inverse(x, y, z)))) | more


def _drill_over(x: float, y: float) -> tuple[float, float]:
    """Matkap ucunu (x, y) üzerine getiren tutucu konumu. Matkap bileğe yandan bağlıdır, uçları aynı hizadadır."""
    base, off = SPEC["geometry"]["arm_base"], SPEC["geometry"]["drill"]
    tx, ty = x, y
    for _ in range(6):
        a = math.atan2(ty - base["y"], tx - base["x"])
        # Bilek aşağı bakınca bileğin z ekseni kolun ileri yönüne döner
        tx = x - (off["z"] * math.cos(a) - off["y"] * math.sin(a))
        ty = y - (off["z"] * math.sin(a) + off["y"] * math.cos(a))
    return tx, ty


def plan(x: float, y: float, z: float, tube: int, drill: bool = True) -> list[Step]:
    """Gövde ekseninde (base_footprint) verilen noktadan numune alıp `tube` numaralı tüpe bırakır.

    Nokta kolun erişimi dışındaysa `Unreachable` verir; bu denetim kol kıpırdamadan önce yapılır.
    """
    above = _at(x, y, z + 0.2, tutucu=OPEN)
    steps = [Step("hover", "Kol numune üzerine alınıyor", above | {"karusel": tube_angle(tube)}, wait=0.5)]
    if drill:
        px, py = _drill_over(x, y)
        steps += [
            Step("spin", "Matkap zemine yaklaşıyor", _at(px, py, z + 0.03, tutucu=OPEN)),
            Step("drill", "Numune gevşetiliyor", _at(px, py, z - DRILL_DEPTH, tutucu=OPEN), DRILL_POWER, 4.0),
            Step("clear", "Matkap geri çekiliyor", _at(px, py, z + 0.08, tutucu=OPEN), DRILL_POWER),
        ]
    return steps + [
        Step("touch", "Tutucu iniyor", _at(x, y, z + PICK_HEIGHT, tutucu=OPEN), wait=0.3),
        Step("grip", "Tutucu kapanıyor", _at(x, y, z + PICK_HEIGHT, tutucu=GRIP), wait=0.6),
        Step("lift", "Numune kaldırılıyor", _at(x, y, z + 0.2, tutucu=GRIP), wait=0.2),
        Step("carry", "Numune depoya taşınıyor", dict(zip(ARM_IDS, map(float, POSES["deposit"]["q"]))) | {"tutucu": GRIP}, wait=0.4),
        Step("deposit", "Numune tüpe bırakılıyor", {"tutucu": OPEN}, wait=1.0),
        Step("home", "Kol katlanıyor", dict(zip(ARM_IDS, map(float, POSES["home"]["q"]))) | {"tutucu": 0.0, "karusel": 0.0}),
    ]


def fold() -> dict[str, float]:
    """Kolu katlı duruşa götüren hedef."""
    return dict(zip(ARM_IDS, map(float, POSES["home"]["q"]))) | {"tutucu": 0.0}
