"""Belgelerin ve deneme sonuçlarının ortak yapı taşları.

Her blok düz bir sözlüktür. Ekranda `frontend/src/doc/Blocks.tsx`, PDF dosyasında `igdir/docs/pdf.py` çizer.
"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any, Iterable, Sequence

Block = dict[str, Any]
Points = Iterable[Sequence[float]]
FIGURES = Path(__file__).resolve().parents[1] / "data" / "figures"


def h(text: str, level: int = 2) -> Block:
    return {"type": "h", "text": text, "level": level}


def p(text: str) -> Block:
    """Paragraf. `**kalın**` ve `` `kod` `` işaretleri kullanılabilir."""
    return {"type": "p", "text": text}


def bullets(items: Iterable[str], ordered: bool = False) -> Block:
    return {"type": "list", "items": list(items), "ordered": ordered}


def facts(rows: Iterable[tuple[str, str]]) -> Block:
    """Ad ve değer çiftleri."""
    return {"type": "facts", "rows": [list(r) for r in rows]}


def table(head: Sequence[str], rows: Iterable[Sequence[Any]], align: str = "", widths: Sequence[float] | None = None, caption: str = "") -> Block:
    """`align`: her sütun için l, r ya da c. `widths`: sütunların göreli genişliği (yalnız PDF)."""
    body = [["" if c is None else str(c) for c in r] for r in rows]
    return {"type": "table", "head": list(head), "rows": body, "align": align or "l" * len(head), "widths": list(widths) if widths else None, "caption": caption}


def note(text: str, level: str = "info", title: str = "") -> Block:
    """`level`: info, success, warning, critical"""
    return {"type": "note", "text": text, "level": level, "title": title}


def code(text: str, lang: str = "") -> Block:
    return {"type": "code", "text": text.strip("\n"), "lang": lang}


def image(data: bytes, alt: str, caption: str = "", kind: str = "jpeg", width: int = 0, height: int = 0) -> Block:
    return {"type": "image", "src": f"data:image/{kind};base64,{base64.b64encode(data).decode()}", "alt": alt, "caption": caption, "width": width, "height": height}


def figure(name: str, alt: str, caption: str = "", title: str = "") -> Block | None:
    """`data/figures` klasöründeki resim. Dosya yoksa None döner."""
    from PIL import Image as Picture

    path = FIGURES / name
    if not path.exists():
        return None
    with Picture.open(path) as im:
        w, hh = im.size
    return {"type": "image", "src": f"/api/documents/figures/{name}", "alt": alt, "caption": caption, "title": title, "width": w, "height": hh}


def page(wide: bool = False) -> Block:
    """PDF'te yeni sayfa. `wide`: yatay sayfa. Ekranda çizilmez."""
    return {"type": "page", "wide": wide}


def _points(points: Points, digits: int) -> list[list[float]]:
    return [[round(float(a), digits), round(float(b), digits)] for a, b in points]


def series(name: str, points: Points, dash: bool = False, color: int | None = None, digits: int = 3) -> dict[str, Any]:
    """`color`: 1-6 arası sabit renk sırası, verilmezse serinin sırası. 0 nötr gridir."""
    return {"name": name, "points": _points(points, digits), "dash": dash, "color": color}


def lines(title: str, rows: Sequence[dict[str, Any]], x: str, y: str, refs: Iterable[tuple[float, str]] = (), floor: float | None = None, caption: str = "") -> Block:
    """Çizgi grafiği. `x` ve `y` eksen yazılarıdır. `refs`: kesikli yatay sınır çizgileri (değer, yazı)."""
    return {"type": "chart", "kind": "line", "title": title, "x": x, "y": y, "series": list(rows), "refs": [list(r) for r in refs], "floor": floor, "caption": caption}


def bars(title: str, names: Sequence[str], values: Sequence[float], unit: str = "", digits: int = 1, limit: tuple[float, str] | None = None, errors: Sequence[float] | None = None, caption: str = "") -> Block:
    """Yatay çubuklar, tek ölçü. `limit`: kesikli sınır çizgisi (değer, yazı)."""
    return {
        "type": "chart", "kind": "bar", "title": title, "names": list(names), "values": [round(float(v), 4) for v in values], "unit": unit, "digits": digits,
        "limit": list(limit) if limit else None, "errors": [round(float(e), 4) for e in errors] if errors else None, "caption": caption,
    }


def plan(title: str, rows: Sequence[dict[str, Any]] = (), rects: Points = (), dots: Points = (), marks: Iterable[tuple[float, float, str]] = (), circles: Iterable[tuple[float, float, float]] = (), extent: Sequence[float] | None = None, caption: str = "", dots_name: str = "") -> Block:
    """Kuş bakışı çizim, iki eksen aynı ölçekte (m). `rects`: x, y, genişlik, yükseklik (sol alt köşeden). `dots`: küçük noktalar."""
    return {
        "type": "chart", "kind": "plan", "title": title, "series": list(rows), "rects": [[round(float(v), 3) for v in r] for r in rects], "dots": _points(dots, 2), "dots_name": dots_name,
        "marks": [[round(float(a), 3), round(float(b), 3), t] for a, b, t in marks], "circles": [[round(float(v), 3) for v in c] for c in circles],
        "extent": [float(v) for v in extent] if extent else None, "caption": caption,
    }
