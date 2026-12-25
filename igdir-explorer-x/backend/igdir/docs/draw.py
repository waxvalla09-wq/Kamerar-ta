"""Belgelerdeki teknik çizimler: kutu, çizgi, daire ve yazıdan oluşan basit bir çizim dili.

Renkler ad olarak saklanır (ink, soft, faint, line, accent …). Ekran koyu, PDF açık karşılığını kullanır.
"#111111|#222222" biçiminde iki renk verilirse ilki koyu, ikincisi açık zeminde kullanılır.
Ekranda `frontend/src/doc/Drawing.tsx`, PDF'te `igdir/docs/pdf.py` çizer. y ekseni aşağı doğrudur.
"""

from __future__ import annotations

import math
from typing import Any, Iterable, Sequence

from ..core.schematic import text_width

P2 = tuple[float, float]


def _r(v: float) -> float:
    return round(float(v), 3)


class Draw:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self.spill: list[str] = []  # kutusuna sığmayan yazılar, testler boş olduğunu denetler

    def _add(self, kind: str, **values: Any) -> None:
        self.items.append({"k": kind, **{k: _r(v) if isinstance(v, float) else v for k, v in values.items() if v is not None and v is not False}})

    def rect(self, x: float, y: float, w: float, h: float, fill: str | None = None, stroke: str | None = "edge", sw: float = 1, r: float = 0, dash: bool = False, o: float | None = None) -> None:
        self._add("rect", x=_r(x), y=_r(y), w=_r(w), h=_r(h), r=r, f=fill, s=stroke, sw=sw, d=dash, o=o)

    def circle(self, x: float, y: float, r: float, fill: str | None = None, stroke: str | None = "edge", sw: float = 1, dash: bool = False, o: float | None = None) -> None:
        self._add("circle", x=_r(x), y=_r(y), r=_r(r), f=fill, s=stroke, sw=sw, d=dash, o=o)

    def line(self, *points: P2, stroke: str = "edge", sw: float = 1, dash: bool = False, arrow: str = "", o: float | None = None) -> None:
        """`arrow`: "e" sonda, "b" başta ve sonda ok ucu."""
        self._add("line", p=[[_r(x), _r(y)] for x, y in points], s=stroke, sw=sw, d=dash, a=arrow or None, o=o)

    def poly(self, points: Iterable[P2], fill: str | None = None, stroke: str | None = "edge", sw: float = 1, o: float | None = None) -> None:
        self._add("poly", p=[[_r(x), _r(y)] for x, y in points], f=fill, s=stroke, sw=sw, o=o)

    def text(self, x: float, y: float, text: str, size: float = 12, color: str = "ink", anchor: str = "start", bold: bool = False, mono: bool = False) -> None:
        """`y` yazının taban çizgisidir. `anchor`: start, middle, end"""
        self._add("text", x=_r(x), y=_r(y), t=text, z=size, f=color, a=None if anchor == "start" else anchor, b=bold, m=mono)

    def lines(self, x: float, y: float, text: str, width: float, size: float = 11, color: str = "soft", anchor: str = "start", step: float | None = None, bold: bool = False) -> float:
        """Metni verilen genişliğe böler, son satırın altındaki y değerini döndürür."""
        rows, row = [], ""
        for word in text.split():
            if row and text_width(f"{row} {word}", size) > width:
                rows.append(row)
                row = word
            else:
                row = f"{row} {word}".strip()
        for r in [*rows, row]:
            self.text(x, y, r, size, color, anchor, bold)
            y += step or size * 1.36
        return y

    def limb(self, a: P2, b: P2, width: float, fill: str = "part", stroke: str = "edge", sw: float = 1) -> None:
        """İki nokta arasında yuvarlak uçlu kol."""
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        r = width / 2
        pts = [(b[0] + r * math.cos(ang + t), b[1] + r * math.sin(ang + t)) for t in [math.radians(d) for d in range(-90, 91, 15)]]
        pts += [(a[0] + r * math.cos(ang + t), a[1] + r * math.sin(ang + t)) for t in [math.radians(d) for d in range(90, 271, 15)]]
        self.poly(pts, fill, stroke, sw)

    def dim(self, a: P2, b: P2, text: str, off: float, size: float = 11, side: str = "") -> None:
        """Ölçü çizgisi. `off`: ölçülen kenardan uzaklığı. Yatay ölçüde aşağı, dikeyde sağa artı."""
        if abs(a[1] - b[1]) < abs(a[0] - b[0]) or side == "h":
            y = max(a[1], b[1]) + off if off > 0 else min(a[1], b[1]) + off
            for x, y0 in (a, b):
                self.line((x, y0 + math.copysign(4, off)), (x, y + math.copysign(4, off)), stroke="dim", sw=0.6)
            self.line((a[0], y), (b[0], y), stroke="dim", sw=0.8, arrow="b")
            self.text((a[0] + b[0]) / 2, y - 4, text, size, "soft", "middle")
        else:
            x = max(a[0], b[0]) + off if off > 0 else min(a[0], b[0]) + off
            for x0, y in (a, b):
                self.line((x0 + math.copysign(4, off), y), (x + math.copysign(4, off), y), stroke="dim", sw=0.6)
            self.line((x, a[1]), (x, b[1]), stroke="dim", sw=0.8, arrow="b")
            self.text(x + 6, (a[1] + b[1]) / 2 + size * 0.36, text, size, "soft")

    def block(self, w: float, h: float, title: str = "", caption: str = "", alt: str = "", x: float = 0, y: float = 0, min_px: int = 0, max_px: int = 0) -> dict[str, Any]:
        """`min_px`: ekranda bundan dar çizilmez, yana kayar. `max_px`: bundan geniş çizilmez."""
        return {"type": "drawing", "title": title, "caption": caption, "alt": alt or title, "view": [_r(x), _r(y), _r(w), _r(h)], "items": self.items, "min_px": min_px, "max_px": max_px}


def flow(d: Draw, x: float, y: float, w: float, h: float, title: str, text: str = "", tone: str = "accent", size: float = 13) -> dict[str, P2]:
    """Başlıklı kutu çizer, kenar ortalarını döndürür (l, r, t, b)."""
    d.rect(x, y, w, h, "raised", tone, 1.1, 5)
    ty = y + 11 + size * 0.8
    if not text:
        ty = y + h / 2 + size * 0.36
    d.text(x + w / 2 if not text else x + 12, ty, title, size, "ink", "middle" if not text else "start", bold=True)
    if text:
        end = d.lines(x + 12, ty + size * 1.35, text, w - 20, size * 0.85)
        if end - size * 0.85 > y + h:
            d.spill.append(title)
    return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y), "b": (x + w / 2, y + h)}


def elbow(d: Draw, a: P2, b: P2, text: str = "", stroke: str = "faint", arrow: str = "e", dash: bool = False, axis: str = "h", at: float = 0.5, size: float = 10.5) -> None:
    """İki noktayı dik dönüşlü okla bağlar. `axis`: ilk parçanın yönü."""
    if abs(a[0] - b[0]) < 0.5 or abs(a[1] - b[1]) < 0.5:
        pts: Sequence[P2] = (a, b)
    elif axis == "h":
        m = a[0] + (b[0] - a[0]) * at
        pts = (a, (m, a[1]), (m, b[1]), b)
    else:
        m = a[1] + (b[1] - a[1]) * at
        pts = (a, (a[0], m), (b[0], m), b)
    d.line(*pts, stroke=stroke, sw=1.3, dash=dash, arrow=arrow)
    if text:
        if len(pts) == 2 and abs(a[0] - b[0]) < 0.5:
            d.text(a[0] + 7, (a[1] + b[1]) / 2 + size * 0.36, text, size, "soft")
        else:
            p, q = (pts[0], pts[1]) if len(pts) == 2 else (pts[1], pts[2])
            if axis == "h" and len(pts) == 4:
                d.text(p[0] + 7, (p[1] + q[1]) / 2 + size * 0.36, text, size, "soft")
            else:
                d.text((p[0] + q[0]) / 2, p[1] - 6, text, size, "soft", "middle")
