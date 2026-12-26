"""Katıyı STL ve 3MF dosyasına yazar. Birim milimetredir."""

from __future__ import annotations

import io
import struct
import zipfile
from collections.abc import Iterable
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
