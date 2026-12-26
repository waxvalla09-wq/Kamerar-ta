"""`manifold3d` paketinin tarayıcıdaki karşılığı.

Python paketinin tarayıcı derlemesi yoktur. Aynı çekirdeğin JavaScript derlemesi (npm: manifold-3d, aynı sürüm) burada
platformun kullandığı adlarla sunulur, böylece `igdir.prints` iki ortamda da değişmeden çalışır.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from enum import Enum
from typing import Any

import js  # type: ignore[import-not-found]
import numpy as np
from pyodide.ffi import create_once_callable, to_js  # type: ignore[import-not-found]


class OpType(Enum):
    Add = "union"
    Subtract = "difference"
    Intersect = "intersection"


class JoinType(Enum):
    Square = "Square"
    Round = "Round"
    Miter = "Miter"


Error = Enum("Error", {n: n for n in (
    "NoError", "NonFiniteVertex", "NotManifold", "VertexOutOfBounds", "PropertiesWrongLength", "MissingPositionProperties", "MergeVectorsDifferentLengths",
    "MergeIndexOutOfBounds", "TransformWrongLength", "RunIndexWrongLength", "FaceIDWrongLength", "InvalidConstruction", "ResultTooLarge", "InvalidTangents", "Cancelled",
)})  # fmt: skip


def _array(values: Iterable[Any]) -> Any:
    return to_js([float(v) for v in values])


class _Kind:
    """Çekirdeğin aynı adlı sınıfı. Geometri ilk kullanılınca indirilir, bu yüzden içe aktarırken aranmaz."""

    def __init__(self) -> None:
        self.found: dict[str, Any] = {}

    def __get__(self, shape: Any, owner: type) -> Any:
        name = owner.__name__
        if name not in self.found:
            self.found[name] = getattr(js.igdirManifold, name)
        return self.found[name]


class _Shape:
    """JavaScript nesnesini taşır. Çekirdeğin belleği çöp toplayıcıya bağlı değildir, nesne silinince geri verilir."""

    __slots__ = ("js",)
    kind = _Kind()

    def __init__(self, js: Any) -> None:
        self.js = js

    def __del__(self) -> None:
        js = getattr(self, "js", None)
        if js is not None:
            js.delete()

    def __add__(self, other: Any) -> Any:
        return type(self)(self.js.add(other.js))

    def __sub__(self, other: Any) -> Any:
        return type(self)(self.js.subtract(other.js))

    def __xor__(self, other: Any) -> Any:
        return type(self)(self.js.intersect(other.js))

    @classmethod
    def batch_boolean(cls, shapes: Sequence[Any], op: OpType) -> Any:
        return cls(getattr(cls.kind, op.value)(to_js([s.js for s in shapes])))

    @classmethod
    def batch_hull(cls, shapes: Sequence[Any]) -> Any:
        return cls(cls.kind.hull(to_js([s.js for s in shapes])))

    @classmethod
    def hull_points(cls, points: Sequence[Sequence[float]]) -> Any:
        return cls(cls.kind.hull(to_js([[float(c) for c in p] for p in points])))

    def translate(self, v: Sequence[float]) -> Any:
        return type(self)(self.js.translate(_array(v)))

    def mirror(self, normal: Sequence[float]) -> Any:
        return type(self)(self.js.mirror(_array(normal)))

    def scale(self, v: Sequence[float]) -> Any:
        return type(self)(self.js.scale(_array(v)))

    def simplify(self, tolerance: float = 0) -> Any:
        return type(self)(self.js.simplify(tolerance))

    def decompose(self) -> list[Any]:
        return [type(self)(s) for s in self.js.decompose()]

    def is_empty(self) -> bool:
        return self.js.isEmpty()

    def num_vert(self) -> int:
        return self.js.numVert()


class CrossSection(_Shape):
    __slots__ = ()

    @classmethod
    def square(cls, size: Sequence[float], center: bool = False) -> CrossSection:
        return cls(cls.kind.square(_array(size), center))

    @classmethod
    def circle(cls, radius: float, quality: int = 0) -> CrossSection:
        return cls(cls.kind.circle(radius, quality))

    @classmethod
    def non_zero(cls, contours: Sequence[Sequence[Sequence[float]]]) -> CrossSection:
        return cls(cls.kind.nonZero(to_js([[[float(x), float(y)] for x, y in c] for c in contours])))

    def rotate(self, degrees: float) -> CrossSection:
        return CrossSection(self.js.rotate(degrees))

    def offset(self, delta: float, join_type: JoinType = JoinType.Round, miter_limit: float = 2.0, quality: int = 0) -> CrossSection:
        return CrossSection(self.js.offset(delta, join_type.value, miter_limit, quality))

    def extrude(self, height: float, n_divisions: int = 0, twist_degrees: float = 0.0, scale_top: Sequence[float] = (1.0, 1.0)) -> Manifold:
        return Manifold(self.js.extrude(height, n_divisions, twist_degrees, _array(scale_top)))

    def revolve(self, quality: int = 0, revolve_degrees: float = 360.0) -> Manifold:
        return Manifold(self.js.revolve(quality, revolve_degrees))

    def area(self) -> float:
        return self.js.area()

    def num_contour(self) -> int:
        return self.js.numContour()

    def bounds(self) -> tuple[float, ...]:
        b = self.js.bounds()
        return (*b.min, *b.max)

    def to_polygons(self) -> list[np.ndarray]:
        return [np.array(p, dtype=float) for p in self.js.toPolygons().to_py()]


class Mesh:
    def __init__(self, js: Any) -> None:
        self.vert_properties = np.asarray(js.vertProperties.to_py(), dtype=np.float32).reshape(-1, js.numProp)
        self.tri_verts = np.asarray(js.triVerts.to_py(), dtype=np.uint32).reshape(-1, 3)


class Manifold(_Shape):
    __slots__ = ()

    @classmethod
    def cube(cls, size: Sequence[float] = (1.0, 1.0, 1.0), center: bool = False) -> Manifold:
        return cls(cls.kind.cube(_array(size), center))

    @classmethod
    def cylinder(cls, height: float, radius_low: float, radius_high: float = -1.0, quality: int = 0, center: bool = False) -> Manifold:
        return cls(cls.kind.cylinder(height, radius_low, radius_high, quality, center))

    @classmethod
    def sphere(cls, radius: float, quality: int = 0) -> Manifold:
        return cls(cls.kind.sphere(radius, quality))

    def rotate(self, degrees: Sequence[float]) -> Manifold:
        return Manifold(self.js.rotate(_array(degrees)))

    def transform(self, m: Any) -> Manifold:
        """m: 3 x 4 satır düzeni. Çekirdek 4 x 4 sütun düzeni ister."""
        rows = [[float(v) for v in r] for r in m]
        return Manifold(self.js.transform(_array(v for c in range(4) for v in (rows[0][c], rows[1][c], rows[2][c], float(c == 3)))))

    def trim_by_plane(self, normal: Sequence[float], origin_offset: float) -> Manifold:
        return Manifold(self.js.trimByPlane(_array(normal), origin_offset))

    def refine_to_length(self, length: float) -> Manifold:
        return Manifold(self.js.refineToLength(length))

    def warp_batch(self, warp_func: Callable[[np.ndarray], np.ndarray]) -> Manifold:
        def move(verts: Any, count: int) -> None:
            verts.assign(np.ascontiguousarray(warp_func(np.asarray(verts.to_py(), dtype=float).reshape(count, 3)), dtype=float).reshape(-1))

        return Manifold(self.js.warpBatch(create_once_callable(move)))

    def volume(self) -> float:
        return self.js.volume()

    def surface_area(self) -> float:
        return self.js.surfaceArea()

    def num_tri(self) -> int:
        return self.js.numTri()

    def status(self) -> Any:
        return Error(self.js.status())

    def bounding_box(self) -> tuple[float, ...]:
        b = self.js.boundingBox()
        return (*b.min, *b.max)

    def to_mesh(self) -> Mesh:
        return Mesh(self.js.getMesh())
