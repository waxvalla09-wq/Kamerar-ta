"""Tek bir baskı dosyası: rover eksenlerindeki katı, tablaya yatırma ve montajdaki yerleri."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from manifold3d import Manifold

#: 3 x 4 dönüşüm. Parçanın tanımlandığı yerden öteki kopyanın yerine götürür
Place = np.ndarray


def move(x: float = 0, y: float = 0, z: float = 0) -> Place:
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def spin(axis: str, deg: float, about: Sequence[float] = (0, 0, 0)) -> Place:
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    m = np.eye(4)
    i, j = {"x": (1, 2), "y": (2, 0), "z": (0, 1)}[axis]
    m[i, i], m[i, j], m[j, i], m[j, j] = c, -s, s, c
    return move(*about) @ m @ move(*(-v for v in about))


def flip(axis: str) -> Place:
    """Eksene dik düzlemde aynalama. Basılan parça aynalanamaz, yalnız simetrik parçaların yerini göstermekte kullanılır."""
    m = np.eye(4)
    k = "xyz".index(axis)
    m[k, k] = -1
    return m


STAY = np.eye(4)

#: Ürüne bağlılık: (katalog kalemi, işaret, ürünler). "+" yalnız o ürünlerde, "-" onların dışındaki her üründe gerekir
When = tuple[str, str, Sequence[str]]


def wanted(when: When | None, options: Mapping[str, str | None]) -> bool:
    """Seçilen ürünlerle gerekiyor mu? options: katalog kalemi -> ürün, listede yoksa None"""
    if when is None:
        return True
    item, sign, ids = when
    got = options.get(item)
    return got is not None and (got in ids) == (sign == "+")


def having(item: str) -> When:
    """Kalem listedeyse gerekir, hangi ürünü seçildiği fark etmez"""
    return (item, "-", ())


@dataclass(frozen=True)
class Piece:
    id: str
    name: str
    body: Manifold
    #: Tablaya yatırma: x, y, z ekseni çevresinde derece
    lay: tuple[float, float, float] = (0, 0, 0)
    #: Montajdaki kopyalar. Uzunluğu basılacak adedi verir
    places: Sequence[Place] = field(default_factory=lambda: (STAY,))
    #: Dosyada görünen kısa açıklama
    note: str = ""
    #: Bağlı olduğu eklem: çakışma denetimi hareketli parçaları ayırt eder
    link: str = "govde"
    #: Yalnız belli ürünlerle basılan parça
    when: When | None = None
    #: Montajda yeri olmayan yardımcı (mastar gibi)
    loose: bool = False

    @property
    def qty(self) -> int:
        return len(self.places)

    def needed(self, options: Mapping[str, str | None]) -> bool:
        return wanted(self.when, options)

    def printed(self) -> Manifold:
        """Tablaya yatırılmış, ortalanmış katı. Tabla z = 0"""
        b = self.body.rotate(self.lay)
        x0, y0, z0, x1, y1, _ = b.bounding_box()
        return b.translate((-(x0 + x1) / 2, -(y0 + y1) / 2, -z0))

    def placed(self) -> list[Manifold]:
        return [self.body.transform(p[:3]) for p in self.places]
