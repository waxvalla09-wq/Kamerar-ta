"""Katıyı STL, 3MF ve GLB dosyasına yazar. STL ve 3MF milimetre, GLB metredir."""

from __future__ import annotations

import io
import json
import struct
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from typing import Any
from xml.sax.saxutils import escape

import numpy as np
from manifold3d import Manifold


def mesh(body: Manifold) -> tuple[np.ndarray, np.ndarray]:
    """(noktalar, üçgenler). Üçgenlerin sırası dıştan bakınca saat yönünün tersidir."""
    m = body.to_mesh()
    return np.asarray(m.vert_properties, dtype=np.float32)[:, :3], np.asarray(m.tri_verts, dtype=np.uint32)


def stl(body: Manifold, title: str = "IGDIR-EXPLORER X") -> bytes:
    """İkili STL"""
    v, t = mesh(body)
    tri = v[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(t), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rec["n"], rec["v"] = n, tri
    # Başlık "solid" ile başlarsa bazı programlar dosyayı metin sanır
    return title.encode("ascii", "replace")[:80].ljust(80, b" ") + struct.pack("<I", len(t)) + rec.tobytes()


_TYPES = '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>'
_RELS = '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>'
#: Zip içindeki tarih sabittir, aynı ölçüler her zaman aynı dosyayı verir
_DATE = (2026, 1, 1, 0, 0, 0)


def entry(z: zipfile.ZipFile, name: str, data: bytes | str) -> None:
    info = zipfile.ZipInfo(name, _DATE)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    z.writestr(info, data)


def threemf(items: Iterable[tuple[str, Manifold, tuple[float, float]]], title: str) -> bytes:
    """3MF paketi. Her öğe: (ad, tablaya yatmış katı, tabladaki yeri)"""
    objects, build = [], []
    for i, (name, body, (x, y)) in enumerate(items, 1):
        v, t = mesh(body)
        vs = "".join(f'<vertex x="{a:.4f}" y="{b:.4f}" z="{c:.4f}"/>' for a, b, c in v.tolist())
        ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in t.tolist())
        objects.append(f'<object id="{i}" type="model" name="{escape(name, {chr(34): "&quot;"})}"><mesh><vertices>{vs}</vertices><triangles>{ts}</triangles></mesh></object>')
        build.append(f'<item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {x:.3f} {y:.3f} 0"/>')
    model = (
        '<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="tr" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
        f'<metadata name="Title">{escape(title)}</metadata><metadata name="Application">IGDIR-EXPLORER X</metadata>'
        f'<resources>{"".join(objects)}</resources><build>{"".join(build)}</build></model>'
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        entry(z, "[Content_Types].xml", _TYPES)
        entry(z, "_rels/.rels", _RELS)
        entry(z, "3D/3dmodel.model", model)
    return out.getvalue()


def glb(shapes: Mapping[str, Manifold], nodes: Sequence[tuple[str, np.ndarray, Mapping[str, Any]]]) -> bytes:
    """Montajın hafif 3B görüntüsü. nodes: (gövde, 4 x 4 dönüşüm, ek bilgi). Aynı gövdenin kopyaları tek kez yazılır.

    Yüzey normali yazılmaz: glTF'e göre okuyan program düz gölgeler, basılan parçanın yüzleri de düzdür.
    Rover eksenleri (x ileri, z yukarı, mm) kök düğümde glTF eksenlerine (y yukarı, m) çevrilir.
    """
    blob, views, accessors, meshes = bytearray(), [], [], []
    index: dict[str, int] = {}

    def put(a: np.ndarray, target: int, **info: Any) -> int:
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes, "target": target})
        blob.extend(a.tobytes())
        blob.extend(b"\0" * (-len(blob) % 4))
        accessors.append({"bufferView": len(views) - 1, **info})
        return len(accessors) - 1

    for key, body in shapes.items():
        v, t = mesh(body)
        pos = put(v, 34962, componentType=5126, count=len(v), type="VEC3", min=v.min(0).tolist(), max=v.max(0).tolist())
        index[key] = len(meshes)
        meshes.append({"name": key, "primitives": [{"attributes": {"POSITION": pos}, "indices": put(t.reshape(-1), 34963, componentType=5125, count=t.size, type="SCALAR")}]})
    rows: list[dict[str, Any]] = [{"name": key, "mesh": index[key], "matrix": np.asarray(m, dtype=float).T.reshape(-1).round(6).tolist(), "extras": dict(extras)} for key, m, extras in nodes]
    half = 0.5**0.5
    rows.append({"name": "rover", "rotation": [-half, 0, 0, half], "scale": [0.001] * 3, "children": list(range(len(nodes)))})
    doc = {
        "asset": {"version": "2.0", "generator": "IGDIR-EXPLORER X"}, "scene": 0, "scenes": [{"nodes": [len(nodes)]}], "nodes": rows,
        "meshes": meshes, "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
    }  # fmt: skip
    head = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()
    head += b" " * (-len(head) % 4)
    size = 12 + 8 + len(head) + 8 + len(blob)
    return struct.pack("<4sII", b"glTF", 2, size) + struct.pack("<I4s", len(head), b"JSON") + head + struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob)
