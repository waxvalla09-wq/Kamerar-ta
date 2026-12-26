"""Belge bloklarını ReportLab ile PDF dosyasına çizer. Ekrandaki karşılığı `frontend/src/doc/` klasöründedir."""

from __future__ import annotations

import base64
import html
import io
import math
import re
import time
from pathlib import Path
from typing import Any, Callable, Sequence

from PIL import Image as Picture
from reportlab.lib.colors import Color, HexColor
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, LongTable, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Preformatted, Spacer, Table, TableStyle
from reportlab.platypus.tableofcontents import TableOfContents

from ..core.text import number as num

Block = dict[str, Any]
FONTS = Path(__file__).parent / "fonts"
FIGURES = Path(__file__).resolve().parents[1] / "data" / "figures"
REG, SEMI, BOLD, MONO = "Inter", "Inter-SemiBold", "Inter-Bold", "Mono"
NBSP = "\u00a0"

#: Çizimlerde adla verilen renklerin açık (kâğıt) ve koyu (slayt) karşılığı
LIGHT = {
    "bg": "#ffffff", "ink": "#16202b", "soft": "#3d4c5a", "faint": "#667786", "line": "#dbe2e8", "edge": "#5c6d7c", "dim": "#7d8d9b", "plate": "#ffffff", "raised": "#f3f6f8", "part": "#e3e9ee", "dark": "#38485a",
    "accent": "#0d7f76", "ice": "#33617d", "amber": "#96690a", "alert": "#c0392b", "good": "#25793f", "sun": "#f6e7c3", "blush": "#f7dcd8", "mint": "#d8efe3",
    "s0": "#7a8896", "s1": "#108d80", "s2": "#d0621a", "s3": "#3f74d6", "s4": "#a07000", "s5": "#c0478a", "s6": "#7560dd",
}
DARK = {
    "bg": "#070b12", "ink": "#e8f1f7", "soft": "#a9bccb", "faint": "#7f93a5", "line": "#1d2a38", "edge": "#6f8799", "dim": "#647a8c", "plate": "#0b1119", "raised": "#111b26", "part": "#22313f", "dark": "#0c141d",
    "accent": "#3fe0cf", "ice": "#a9d8f5", "amber": "#f5b84b", "alert": "#ff6b61", "good": "#5fd39a", "sun": "#3a2f17", "blush": "#3d2220", "mint": "#15332a",
    "s0": "#8fa3b5", "s1": "#1fb5a8", "s2": "#e07a2f", "s3": "#6f9be8", "s4": "#c98b0a", "s5": "#d8609b", "s6": "#9887ef",
}
PAGE = (595.28, 841.89)
WIDE = (PAGE[1], PAGE[0])
MARGIN, HEAD, FOOT = 56, 66, 58


def fonts() -> None:
    if REG not in pdfmetrics.getRegisteredFontNames():
        for name, file in ((REG, "Inter_400Regular"), (SEMI, "Inter_600SemiBold"), (BOLD, "Inter_700Bold"), (MONO, "JetBrainsMono_400Regular")):
            pdfmetrics.registerFont(TTFont(name, str(FONTS / f"{file}.ttf")))


# ---------------------------------------------------------------- metin

_UNIT = re.compile(r"(\d) (?=(?:mV|mA|mAh|Ah|Wh|V|A|W|mm|cm|m|km|kg|g|Ω|AWG|MHz|kHz|Hz|dBm|µs|ms|sn|s|dk|TL|Nm|kg·cm|°C)(?!\w))")
_MARK = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)")


def plain(text: str) -> str:
    """İşaretleri atılmış düz metin."""
    return _MARK.sub(lambda m: m[1] or m[2] or m[3], text)


def rich(text: str, t: dict[str, str]) -> str:
    """`kod`, **kalın** ve [bağlantı](https://…) işaretlerini ReportLab biçimine çevirir. Sayı ile birim ayrılmaz."""
    out, at = [], 0
    esc = lambda s: html.escape(_UNIT.sub(rf"\1{NBSP}", s), quote=False)
    for m in _MARK.finditer(text):
        out.append(esc(text[at : m.start()]))
        at = m.end()
        if m[1]:
            out.append(f'<font name="{MONO}" size="-0.6" color="{t["ice"]}">{esc(m[1])}</font>')
        elif m[2]:
            out.append(f'<font name="{SEMI}" color="{t["ink"]}">{esc(m[2])}</font>')
        elif m[4].startswith("http"):
            out.append(f'<a href="{html.escape(m[4])}" color="{t["accent"]}">{esc(m[3])}</a>')
        else:
            out.append(esc(m[3]))
    return "".join([*out, esc(text[at:])])


def styles(t: dict[str, str], k: float = 1.0) -> dict[str, ParagraphStyle]:
    def s(name: str, font: str, size: float, lead: float, color: str, **kw: Any) -> ParagraphStyle:
        return ParagraphStyle(name, fontName=font, fontSize=size * k, leading=lead * k, textColor=HexColor(t[color]), splitLongWords=1, **kw)

    return {
        "h2": s("h2", SEMI, 15.5, 20, "ink", spaceBefore=22, spaceAfter=7, keepWithNext=1),
        "h3": s("h3", SEMI, 11, 15, "ink", spaceBefore=13, spaceAfter=4, keepWithNext=1),
        "p": s("p", REG, 9.4, 14.4, "soft", spaceAfter=7),
        "li": s("li", REG, 9.4, 14.2, "soft", leftIndent=13, spaceAfter=2.5),
        "cell": s("cell", REG, 8.4, 11.8, "soft"),
        "cellr": s("cellr", REG, 8.4, 11.8, "soft", alignment=TA_RIGHT),
        "cellc": s("cellc", REG, 8.4, 11.8, "soft", alignment=TA_CENTER),
        "first": s("first", REG, 8.4, 11.8, "ink"),
        "th": s("th", SEMI, 7.8, 10.5, "faint"),
        "thr": s("thr", SEMI, 7.8, 10.5, "faint", alignment=TA_RIGHT),
        "thc": s("thc", SEMI, 7.8, 10.5, "faint", alignment=TA_CENTER),
        "cap": s("cap", REG, 8, 11.4, "faint", spaceBefore=4, spaceAfter=10),
        "fig": s("fig", SEMI, 9.4, 13, "ink", spaceBefore=6, spaceAfter=3, keepWithNext=1),
        "code": s("code", MONO, 7.8, 11.4, "ink"),
        "nt": s("nt", SEMI, 9, 13, "ink", spaceAfter=1.5),
        "np": s("np", REG, 9, 13.2, "soft"),
        "toc1": s("toc1", REG, 10, 19, "ink"),
        "toc2": s("toc2", REG, 9, 14, "soft", leftIndent=20),
    }


# ---------------------------------------------------------------- çizim kalemi


class Pen:
    """Sol üst köşeden başlayan koordinatlarla çizer."""

    def __init__(self, c: Canvas, h: float, t: dict[str, str], dark: bool = False) -> None:
        self.c, self.h, self.t, self.side = c, h, t, 0 if dark else 1

    def color(self, name: str, o: float | None = None) -> Color:
        hexa = name.split("|")[self.side if "|" in name else 0] if name.startswith("#") else self.t[name]
        v = HexColor(hexa)
        return Color(v.red, v.green, v.blue, alpha=1 if o is None else o)

    def _set(self, fill: str | None, stroke: str | None, sw: float, dash: Any, o: float | None) -> tuple[int, int]:
        c = self.c
        if fill:
            c.setFillColor(self.color(fill, o))
        if stroke:
            c.setStrokeColor(self.color(stroke, o))
            c.setLineWidth(sw)
            c.setDash([sw * 3.2, sw * 2.4] if dash is True else dash or [])
        return int(bool(stroke)), int(bool(fill))

    def rect(self, x: float, y: float, w: float, h: float, r: float = 0, fill: str | None = None, stroke: str | None = None, sw: float = 0.6, dash: Any = None, o: float | None = None) -> None:
        s, f = self._set(fill, stroke, sw, dash, o)
        if r:
            self.c.roundRect(x, self.h - y - h, w, h, min(r, w / 2, h / 2), stroke=s, fill=f)
        else:
            self.c.rect(x, self.h - y - h, w, h, stroke=s, fill=f)

    def circle(self, x: float, y: float, r: float, fill: str | None = None, stroke: str | None = None, sw: float = 0.6, dash: Any = None, o: float | None = None) -> None:
        s, f = self._set(fill, stroke, sw, dash, o)
        self.c.circle(x, self.h - y, r, stroke=s, fill=f)

    def path(self, pts: Sequence[Sequence[float]], stroke: str | None = None, sw: float = 1, dash: Any = None, fill: str | None = None, close: bool = False, o: float | None = None) -> None:
        if len(pts) < 2:
            return
        s, f = self._set(fill, stroke, sw, dash, o)
        self.c.setLineJoin(1)
        self.c.setLineCap(0 if dash else 1)
        p = self.c.beginPath()
        p.moveTo(pts[0][0], self.h - pts[0][1])
        for x, y in pts[1:]:
            p.lineTo(x, self.h - y)
        if close:
            p.close()
        self.c.drawPath(p, stroke=s, fill=f)

    def text(self, x: float, y: float, text: str, size: float, color: str = "ink", anchor: str = "start", font: str = REG, halo: str | None = None) -> None:
        c = self.c
        w = pdfmetrics.stringWidth(text, font, size)
        x -= 0 if anchor == "start" else w / 2 if anchor == "middle" else w
        if halo:
            self.rect(x - 1.5, y - size * 0.86, w + 3, size * 1.14, fill=halo)
        c.setFont(font, size)
        c.setFillColor(self.color(color))
        c.drawString(x, self.h - y, text)

    def clip(self, x: float, y: float, w: float, h: float) -> None:
        """Bundan sonra çizilenler dikdörtgenin dışına taşmaz. `unclip` ile biter."""
        self.c.saveState()
        p = self.c.beginPath()
        p.rect(x, self.h - y - h, w, h)
        self.c.clipPath(p, stroke=0)

    def unclip(self) -> None:
        self.c.restoreState()

    def head(self, tip: Sequence[float], tail: Sequence[float], size: float, color: str) -> None:
        a = math.atan2(tip[1] - tail[1], tip[0] - tail[0])
        side = [(tip[0] - size * math.cos(a + d), tip[1] - size * math.sin(a + d)) for d in (0.36, -0.36)]
        self.path([tip, *side], fill=color, close=True)


class Recorder(Pen):
    """Kâğıda çizmez, `docs/draw.py` öğelerini biriktirir. Slayttaki grafik ekranda PDF'tekiyle aynı görünür."""

    def __init__(self) -> None:
        self.items: list[Block] = []
        self.box: list[float] | None = None
        self.inside = False

    def _add(self, kind: str, **values: Any) -> None:
        r = lambda v: round(v, 2) if isinstance(v, float) else v
        self.items.append({"k": kind, **{a: r(v) for a, v in values.items() if v is not None and v is not False}, **({"c": True} if self.inside else {})})

    def rect(self, x: float, y: float, w: float, h: float, r: float = 0, fill: str | None = None, stroke: str | None = None, sw: float = 0.6, dash: Any = None, o: float | None = None) -> None:
        self._add("rect", x=x, y=y, w=w, h=h, r=r, f=fill, s=stroke, sw=sw if stroke else None, d=dash, o=o)

    def circle(self, x: float, y: float, r: float, fill: str | None = None, stroke: str | None = None, sw: float = 0.6, dash: Any = None, o: float | None = None) -> None:
        self._add("circle", x=x, y=y, r=r, f=fill, s=stroke, sw=sw if stroke else None, d=dash, o=o)

    def path(self, pts: Sequence[Sequence[float]], stroke: str | None = None, sw: float = 1, dash: Any = None, fill: str | None = None, close: bool = False, o: float | None = None) -> None:
        if len(pts) > 1:
            self._add("poly" if close else "line", p=[[round(x, 2), round(y, 2)] for x, y in pts], s=stroke, sw=sw if stroke else None, d=dash, f=fill, o=o)

    def text(self, x: float, y: float, text: str, size: float, color: str = "ink", anchor: str = "start", font: str = REG, halo: str | None = None) -> None:
        if halo:
            w = pdfmetrics.stringWidth(text, font, size)
            self.rect(x - (0 if anchor == "start" else w / 2 if anchor == "middle" else w) - 1.5, y - size * 0.86, w + 3, size * 1.14, fill=halo)
        self._add("text", x=x, y=y, t=text, z=size, f=color, a=None if anchor == "start" else anchor, b=font in (SEMI, BOLD), m=font == MONO)

    def clip(self, x: float, y: float, w: float, h: float) -> None:
        self.box, self.inside = [round(v, 2) for v in (x, y, w, h)], True

    def unclip(self) -> None:
        self.inside = False


# ---------------------------------------------------------------- grafikler


def ticks(lo: float, hi: float, count: int) -> tuple[list[float], int]:
    """Eksen için yuvarlak değerler ve gereken ondalık basamak."""
    span = hi - lo or abs(hi) or 1
    raw = span / max(count, 1)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(k * mag for k in (1, 2, 2.5, 5, 10) if k * mag >= raw * 0.999)
    v, out = math.ceil(lo / step - 1e-6) * step, []
    while v <= hi + step * 1e-6:
        out.append(0.0 if abs(v) < step * 1e-6 else v)
        v += step
    digits = -math.floor(math.log10(step) + 1e-9) + (1 if abs(step / mag - 2.5) < 1e-6 else 0)
    return out, min(max(digits, 0), 4)


def _tone(s: Block, i: int) -> str:
    return f"s{s['color'] if s['color'] is not None else i % 6 + 1}"


def _legend(p: Pen, items: list[tuple[str, str, bool]], w: float, k: float) -> float:
    """Grafiğin üstündeki renk açıklaması. Kapladığı yüksekliği döndürür."""
    x, y, size = 0.0, 8 * k, 7.8 * k
    for name, tone, dash in items:
        need = 20 * k + pdfmetrics.stringWidth(name, REG, size) + 14 * k
        if x and x + need > w:
            x, y = 0.0, y + 12 * k
        p.path([(x, y - 2.6 * k), (x + 14 * k, y - 2.6 * k)], tone, 1.6 * k, [3 * k, 2.4 * k] if dash else None)
        p.text(x + 18 * k, y, name, size, "soft")
        x += need
    return y + 8 * k


def _line(p: Pen, b: Block, w: float, h: float, k: float) -> None:
    rows = [(s, _tone(s, i)) for i, s in enumerate(b["series"]) if s["points"]]
    top = _legend(p, [(s["name"], c, s["dash"]) for s, c in rows], w, k) if len(rows) > 1 else 0
    pts = [q for s, _ in rows for q in s["points"]]
    if not pts:
        p.text(w / 2, h / 2, "Gösterilecek ölçüm yok.", 8 * k, "faint", "middle")
        return
    x0, x1 = min(q[0] for q in pts), max(q[0] for q in pts)
    ys = [q[1] for q in pts] + [r[0] for r in b["refs"]]
    lo, hi = min(ys), max(ys)
    pad = (hi - lo or abs(hi) or 1) * 0.08
    lo, hi = (b["floor"] if b["floor"] is not None and lo >= b["floor"] else lo - pad), hi + pad
    ty, dy = ticks(lo, hi, 4)
    size = 7.4 * k
    left = max(pdfmetrics.stringWidth(num(v, dy), REG, size) for v in ty) + 7 * k
    p.text(0, top + 7 * k, b["y"], size, "faint")
    y0, y1 = h - 24 * k, top + 15 * k
    sx = lambda v: left + (v - x0) / (x1 - x0 or 1) * (w - left - 4 * k)
    sy = lambda v: y0 - (v - lo) / (hi - lo or 1) * (y0 - y1)
    for v in ty:
        p.path([(left, sy(v)), (w - 4 * k, sy(v))], "line", 0.5 * k)
        p.text(left - 5 * k, sy(v) + 2.6 * k, num(v, dy), size, "faint", "end")
    tx, dx = ticks(x0, x1, max(2, int((w - left) / (62 * k))))
    for v in tx:
        p.text(sx(v), y0 + 11 * k, num(v, dx), size, "faint", "middle")
    p.text(w - 4 * k, h - 2 * k, b["x"], size, "faint", "end")
    for s, c in rows:
        p.path([(sx(a), sy(v)) for a, v in s["points"]], c, 1.4 * k, [3.6 * k, 3 * k] if s["dash"] else None)
    for v, text in b["refs"]:
        p.path([(left, sy(v)), (w - 4 * k, sy(v))], "soft", 0.8 * k, [3 * k, 3 * k])
        p.text(w - 6 * k, sy(v) - 4 * k, text, size, "soft", "end", halo="plate")


def _bar_rows(b: Block, k: float) -> float:
    return (14 if b["limit"] else 2) * k + len(b["names"]) * 18 * k + 2 * k


def _bar(p: Pen, b: Block, w: float, h: float, k: float) -> None:
    size = 8.2 * k
    names, values, errs = b["names"], b["values"], b["errors"] or [0.0] * len(b["names"])
    widest = max(pdfmetrics.stringWidth(n, REG, size) for n in names)
    left = min(max(widest + 9 * k, 40 * k), w * 0.46)
    top = (14 if b["limit"] else 2) * k
    peak = max([v + e for v, e in zip(values, errs)] + ([b["limit"][0]] if b["limit"] else [])) or 1
    tail = max(pdfmetrics.stringWidth(f"{num(v, b['digits'])} {b['unit']}", SEMI, size) for v in values) + 10 * k
    span = w - left - tail
    sx = lambda v: left + max(v, 0) / peak * span
    for i, name in enumerate(names):
        y = top + i * 18 * k + 3 * k
        while pdfmetrics.stringWidth(name, REG, size) > left - 8 * k:
            name = name[:-2].rstrip("…") + "…"
        p.text(left - 7 * k, y + 8.7 * k, name, size, "soft", "end")
        x = sx(values[i])
        if x > left:
            p.rect(left, y, x - left, 12 * k, 0 if x - left < 3 * k else 2.4 * k, "s1")
            p.rect(left, y, min(3 * k, x - left), 12 * k, 0, "s1")
        if errs[i]:
            a, z = sx(values[i] - errs[i]), sx(values[i] + errs[i])
            p.path([(a, y + 6 * k), (z, y + 6 * k)], "ink", 0.8 * k)
            for q in (a, z):
                p.path([(q, y + 3 * k), (q, y + 9 * k)], "ink", 0.8 * k)
        tx = sx(values[i] + errs[i]) + 5 * k
        value = num(values[i], b["digits"])
        p.text(tx, y + 8.7 * k, value, size, "ink", font=SEMI)
        p.text(tx + pdfmetrics.stringWidth(value, SEMI, size) + 2.2 * k, y + 8.7 * k, b["unit"], size, "faint")
    p.path([(left, top), (left, h - 2 * k)], "edge", 0.6 * k)
    if b["limit"]:
        x = sx(b["limit"][0])
        p.path([(x, top - 3 * k), (x, h - 2 * k)], "soft", 0.8 * k, [3 * k, 3 * k])
        p.text(x, 8 * k, b["limit"][1], 7.4 * k, "soft", "end" if x > w * 0.7 else "middle")


def _plan_box(b: Block) -> list[float]:
    if b["extent"]:
        return b["extent"]
    pts = [q for s in b["series"] for q in s["points"]] + b["dots"] + [m[:2] for m in b["marks"]] + [c for r in b["rects"] for c in ((r[0], r[1]), (r[0] + r[2], r[1] + r[3]))]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    return [min(xs) - 0.5, max(xs) + 0.5, min(ys) - 0.5, max(ys) + 0.5]


def _plan_items(b: Block) -> list[tuple[str, str, bool]]:
    items = [(s["name"], _tone(s, i), s["dash"]) for i, s in enumerate(b["series"]) if s["points"]]
    if b["dots"] and b["dots_name"]:
        items.append((b["dots_name"], "ice", True))
    return items if len(items) > 1 or b["dots"] else []


def _plan(p: Pen, b: Block, w: float, h: float, k: float) -> None:
    e = _plan_box(b)
    items = _plan_items(b)
    top = _legend(p, items, w, k) if items else 0
    ty, dy = ticks(e[2], e[3], 4)
    size = 7.4 * k
    left = max(pdfmetrics.stringWidth(num(v, dy), REG, size) for v in ty) + 7 * k
    s = min((w - left - 6 * k) / (e[1] - e[0]), (h - top - 20 * k) / (e[3] - e[2]))
    pw, ph = (e[1] - e[0]) * s, (e[3] - e[2]) * s
    sx, sy = lambda v: left + (v - e[0]) * s, lambda v: top + 4 * k + ph - (v - e[2]) * s
    for v in ty:
        p.path([(left, sy(v)), (left + pw, sy(v))], "line", 0.5 * k)
        p.text(left - 5 * k, sy(v) + 2.6 * k, num(v, dy), size, "faint", "end")
    tx, dx = ticks(e[0], e[1], max(2, int(pw / (56 * k))))
    for i, v in enumerate(tx):
        p.path([(sx(v), top + 4 * k), (sx(v), top + 4 * k + ph)], "line", 0.5 * k)
        p.text(sx(v), top + ph + 14 * k, num(v, dx) + (" m" if i == len(tx) - 1 else ""), size, "faint", "middle")
    p.clip(left, top + 4 * k, pw, ph)
    for x, y, rw, rh in b["rects"]:
        p.rect(sx(x), sy(y + rh), rw * s, rh * s, 0, "part", "edge", 0.6 * k)
    for x, y, r in b["circles"]:
        p.circle(sx(x), sy(y), r * s, None, "edge", 0.7 * k)
    for x, y in b["dots"]:
        p.rect(sx(x) - 0.7 * k, sy(y) - 0.7 * k, 1.4 * k, 1.4 * k, 0, "ice")
    for i, r in enumerate(b["series"]):
        if r["points"]:
            p.path([(sx(x), sy(y)) for x, y in r["points"]], _tone(r, i), 1.4 * k, [3.6 * k, 3 * k] if r["dash"] else None)
    p.unclip()
    for x, y, text in b["marks"]:
        p.circle(sx(x), sy(y), 3 * k, "ink", "plate", 1.2 * k)
        p.text(sx(x) + 6 * k, sy(y) - 5 * k, text, 8.2 * k, "ink", font=SEMI, halo="plate")


def draw_items(p: Pen, b: Block, w: float) -> None:
    """Teknik çizim: `docs/draw.py` öğeleri."""
    x0, y0, vw, _ = b["view"]
    k = w / vw
    X, Y = lambda v: (v - x0) * k, lambda v: (v - y0) * k
    for i in b["items"]:
        kind, sw, dash, o = i["k"], max(i.get("sw", 1) * k, 0.25), i.get("d"), i.get("o")
        if kind == "rect":
            p.rect(X(i["x"]), Y(i["y"]), i["w"] * k, i["h"] * k, i.get("r", 0) * k, i.get("f"), i.get("s"), sw, dash, o)
        elif kind == "circle":
            p.circle(X(i["x"]), Y(i["y"]), i["r"] * k, i.get("f"), i.get("s"), sw, dash, o)
        elif kind == "text":
            p.text(X(i["x"]), Y(i["y"]), i["t"], i["z"] * k, i["f"], i.get("a", "start"), MONO if i.get("m") else SEMI if i.get("b") else REG)
        else:
            pts = [(X(x), Y(y)) for x, y in i["p"]]
            arrow, size = i.get("a"), 6.5 * k
            if arrow and len(pts) > 1:
                tips = [(pts[-1], pts[-2])] + ([(pts[0], pts[1])] if arrow == "b" else [])
                for tip, tail in tips:
                    p.head(tip, tail, size, i["s"])
                pts = list(pts)

                def back(tip: Any, tail: Any) -> tuple[float, float]:
                    n = math.dist(tip, tail) or 1
                    q = min(size * 0.7, n * 0.45) / n
                    return tip[0] + (tail[0] - tip[0]) * q, tip[1] + (tail[1] - tip[1]) * q

                end, start = back(pts[-1], pts[-2]), back(pts[0], pts[1]) if arrow == "b" else pts[0]
                pts[-1], pts[0] = end, start
            p.path(pts, i.get("s"), sw, dash, i.get("f"), kind == "poly", o)


class Art(Flowable):
    def __init__(self, paint: Callable[[Pen, float, float], None], w: float, h: float, t: dict[str, str], dark: bool = False) -> None:
        super().__init__()
        self.paint, self.width, self.height, self.t, self.dark = paint, w, h, t, dark

    def wrap(self, *_: Any) -> tuple[float, float]:
        return self.width, self.height

    def draw(self) -> None:
        self.canv.saveState()
        self.paint(Pen(self.canv, self.height, self.t, self.dark), self.width, self.height)
        self.canv.restoreState()


def art(b: Block, w: float, room: float, t: dict[str, str], dark: bool = False, k: float = 1.0, fill: bool = False) -> Art:
    """Grafik ya da teknik çizim. `room`: en çok yükseklik. `fill`: yüksekliğin hepsini kullanır (slayt)."""
    if b["type"] == "drawing":
        vw, vh = b["view"][2:]
        width = min(w, room * vw / vh, (b["max_px"] or 1e9) * 0.72 * k)
        return Art(lambda p, w, h: draw_items(p, b, w), width, width * vh / vw, t, dark)
    if b["kind"] == "bar":
        h = _bar_rows(b, k)
        if h > room:
            k *= room / h
        return Art(lambda p, w, h: _bar(p, b, w, h, k), w, min(h, room), t, dark)
    if b["kind"] == "line":
        return Art(lambda p, w, h: _line(p, b, w, h, k), w, room if fill else min(172 * k, room), t, dark)
    e = _plan_box(b)
    extra = (26 + 16 * bool(_plan_items(b))) * k
    h = min((w - 30 * k) * (e[3] - e[2]) / (e[1] - e[0]) + extra, room if fill else min(300 * k, room))
    return Art(lambda p, w, h: _plan(p, b, w, h, k), w, h, t, dark)


# ---------------------------------------------------------------- bloklar


def picture(src: str) -> ImageReader:
    if src.startswith("data:"):
        return ImageReader(io.BytesIO(base64.b64decode(src.split(",", 1)[1])))
    return ImageReader(str(FIGURES / Path(src).name))


class Photo(Flowable):
    def __init__(self, src: str, w: float, room: float) -> None:
        super().__init__()
        self.img = picture(src)
        iw, ih = self.img.getSize()
        self.width = min(w, room * iw / ih, iw * 0.75)
        self.height = self.width * ih / iw

    def wrap(self, *_: Any) -> tuple[float, float]:
        return self.width, self.height

    def draw(self) -> None:
        self.canv.drawImage(self.img, 0, 0, self.width, self.height)


def _widths(cells: list[list[str]], w: float, fixed: Sequence[float] | None, pad: float, size: float) -> list[float]:
    """Sütun genişlikleri: sığıyorsa içerik kadar, sığmıyorsa en uzun sözcükten az olmamak üzere paylaştırılır."""
    if fixed:
        return [w * f / sum(fixed) for f in fixed]
    width = lambda s, bold: pdfmetrics.stringWidth(s, SEMI if bold else REG, size)
    need, least = [], []
    for col in zip(*cells):
        texts = [(plain(c), i == 0) for i, c in enumerate(col)]
        need.append(max(width(s, b) for s, b in texts) + pad + 2)
        least.append(max((min(width(x, b), 120) for s, b in texts for x in s.split() or [""]), default=0) + pad + 2)
    if sum(need) <= w:
        extra = (w - sum(need)) / sum(need)
        return [n * (1 + extra) for n in need]
    room = max(w - sum(least), 0)
    gap = sum(n - m for n, m in zip(need, least)) or 1
    out = [m + room * (n - m) / gap for n, m in zip(need, least)]
    return [v * w / sum(out) for v in out]


def _table(b: Block, w: float, st: dict[str, ParagraphStyle], t: dict[str, str]) -> list[Flowable]:
    side = {"l": "", "r": "r", "c": "c"}
    pad = 9
    cols = _widths([b["head"], *b["rows"]], w, b["widths"], pad, 8.4)
    rows = [[Paragraph(rich(x, t), st["th" + side[a]]) for x, a in zip(b["head"], b["align"])]]
    for r in b["rows"]:
        rows.append([Paragraph(rich(x, t), st["cell" + side[a]] if j or side[a] else st["first"]) for j, (x, a) in enumerate(zip(r, b["align"]))])
    line = HexColor(t["line"])
    out = LongTable(rows, cols, repeatRows=1, hAlign="LEFT", splitByRow=1)
    # Sağa yaslı sütunun hemen ardından gelen metin sütunu biraz içeriden başlar
    tight = [("LEFTPADDING", (j, 0), (j, -1), 9) for j in range(1, len(cols)) if b["align"][j] == "l" and b["align"][j - 1] == "r"]
    out.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), pad), ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 4.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.8), ("LINEBELOW", (0, 0), (-1, 0), 0.9, HexColor(t["edge"])), ("LINEBELOW", (0, 1), (-1, -1), 0.5, line), *tight,
    ]))
    return [Spacer(1, 3), out, Paragraph(rich(b["caption"], t), st["cap"]) if b["caption"] else Spacer(1, 10)]


def _note(b: Block, w: float, st: dict[str, ParagraphStyle], t: dict[str, str]) -> Flowable:
    edge, fill = {"info": ("ice", "raised"), "success": ("good", "mint"), "warning": ("amber", "sun"), "critical": ("alert", "blush")}[b["level"]]
    body = ([Paragraph(rich(b["title"], t), st["nt"])] if b["title"] else []) + [Paragraph(rich(b["text"], t), st["np"])]
    box = Table([[body]], [w], hAlign="LEFT")
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), HexColor(t[fill])), ("BOX", (0, 0), (-1, -1), 0.6, HexColor(t[edge])), ("ROUNDEDCORNERS", [3, 3, 3, 3]),
                             ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return box


class Title(Paragraph):
    """İçindekilere ve PDF yer imlerine giren başlık."""

    def __init__(self, b: Block, st: dict[str, ParagraphStyle], t: dict[str, str]) -> None:
        self.level, self.plain, self.no = max(b["level"] - 2, 0), plain(b["text"]), b.get("no", "")
        gap = f"{self.no}{NBSP * 3}" if self.no else ""
        super().__init__(f'<font color="{t["accent"]}">{gap}</font>' + rich(b["text"], t), st["h2" if b["level"] <= 2 else "h3"])


def _hold(out: list[Flowable], items: Sequence[Flowable]) -> None:
    """Parçaları sayfada bölünmeden ekler. Üstlerindeki başlık ve tek paragraflık giriş de onlardan ayrılmaz."""
    lead: list[Flowable] = []
    if len(out) > 1 and type(out[-1]) is Paragraph and isinstance(out[-2], Title):
        lead.insert(0, out.pop())
    while out and isinstance(out[-1], (Title, CondPageBreak)):
        lead.insert(0, out.pop())
    out.append(KeepTogether([*lead, *items]))


def _tall(f: Flowable, w: float) -> float:
    """Parçanın sayfada tutacağı yükseklik."""
    if isinstance(f, KeepTogether):
        return sum(_tall(x, w) for x in f._content)
    return 0.0 if isinstance(f, (CondPageBreak, NextPageTemplate, PageBreak)) else f.wrap(w, 9999)[1] + f.getSpaceBefore() + f.getSpaceAfter()


def _start(out: list[Flowable], table: Table, w: float) -> None:
    """Uzun tablo sayfanın dibinde tek satırla başlamaz: başlığı, girişi ve ilk üç satırı birlikte durur."""
    at = len(out)
    if at > 1 and type(out[-1]) is Paragraph and isinstance(out[-2], Title):
        at -= 1
    while at and isinstance(out[at - 1], (Title, CondPageBreak)):
        at -= 1
    table.wrap(w, 9999)
    out.insert(at, CondPageBreak(sum(_tall(f, w) for f in out[at:]) + sum(table._rowHeights[:4]) + 6))


def flow(blocks: list[Block], w: float, wide: float, room: float, wide_room: float, st: dict[str, ParagraphStyle], t: dict[str, str]) -> list[Flowable]:
    out: list[Flowable] = []
    width, height = w, room
    top = 0  # yatay sayfanın ilk parçası
    for i, b in enumerate(blocks):
        kind = b["type"]
        if kind == "page":
            width, height = (wide, wide_room) if b["wide"] else (w, room)
            out += [NextPageTemplate("genis" if b["wide"] else "metin"), PageBreak()]
            top = len(out)
        elif kind == "h":
            out += [CondPageBreak(140 if b["level"] <= 2 else 80), Title(b, st, t)]
        elif kind == "p":
            out.append(Paragraph(rich(b["text"], t), st["p"]))
        elif kind == "list":
            for n, x in enumerate(b["items"], 1):
                out.append(Paragraph(rich(x, t), st["li"], bulletText=f"{n}." if b["ordered"] else "–"))
            out.append(Spacer(1, 6))
        elif kind == "facts":
            rows = [[Paragraph(rich(k, t), st["cell"]), Paragraph(rich(v, t), st["first"])] for k, v in b["rows"]]
            left = min(max(pdfmetrics.stringWidth(plain(k), REG, 8.4) for k, _ in b["rows"]) + 18, width * 0.42)
            tab = Table(rows, [left, width - left], hAlign="LEFT")
            tab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.6),
                                     ("LINEABOVE", (0, 0), (-1, 0), 0.5, HexColor(t["line"])), ("LINEBELOW", (0, 0), (-1, -1), 0.5, HexColor(t["line"]))]))
            out += [Spacer(1, 2), tab, Spacer(1, 10)]
        elif kind == "table":
            rows = _table(b, width, st, t)
            if len(b["rows"]) <= 8:
                _hold(out, rows)
            else:
                _start(out, rows[1], width)
                out += rows
        elif kind == "note":
            out += [Spacer(1, 3), _note(b, width, st, t), Spacer(1, 10)]
        elif kind == "code":
            fit = int((width - 20) / pdfmetrics.stringWidth("0", MONO, 7.8))
            box = Table([[Preformatted(b["text"], st["code"], maxLineLength=fit, newLineChars="")]], [width], hAlign="LEFT")
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), HexColor(t["raised"])), ("BOX", (0, 0), (-1, -1), 0.5, HexColor(t["line"])), ("ROUNDEDCORNERS", [3, 3, 3, 3]), ("LEFTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
            out += [Spacer(1, 2), box, Spacer(1, 10)]
        elif kind in ("chart", "drawing", "image"):
            head = [Paragraph(rich(b["title"], t), st["fig"])] if b.get("title") else []
            tail = [Paragraph(rich(b["caption"], t), st["cap"])] if b["caption"] else [Spacer(1, 12)]
            space = height - 24 * len(head) - (34 if b["caption"] else 0)
            if width == wide:  # yatay sayfada çizim, üstündeki metinden kalan yere sığar
                used = sum(_tall(f, width) for f in out[top:]) + 18
                space -= used if used < 0.5 * height else 54
            body = Photo(b["src"], width, min(space, 330)) if kind == "image" else art(b, width, space, t)
            _hold(out, [*head, Spacer(1, 2), body, *tail])
    return out


# ---------------------------------------------------------------- belge


class _Numbered(Canvas):
    """Sayfa sayısı en sonda belli olduğu için altlık, dosya kapanırken yazılır."""

    def __init__(self, *args: Any, **kw: Any) -> None:
        super().__init__(*args, **kw)
        self._pages: list[dict[str, Any]] = []

    def showPage(self) -> None:  # noqa: N802
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        for state in self._pages:
            self.__dict__.update(state)
            if paint := getattr(self, "_foot", None):
                paint(self, len(self._pages))
            super().showPage()
        super().save()


class _Doc(BaseDocTemplate):
    def afterFlowable(self, f: Flowable) -> None:  # noqa: N802
        if isinstance(f, Title):
            key = f"b{self.page}-{id(f)}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(f"{f.no} {f.plain}".strip(), key, f.level, closed=True)
            self.notify("TOCEntry", (f.level, html.escape(f"{f.no}{NBSP * 3}{f.plain}".strip(), quote=False), self.page, key))


def _fade(across: bool, strength: float, power: float) -> ImageReader:
    """Koyu zeminden saydama geçiş: soldan sağa ya da aşağıdan yukarıya."""
    n = 720
    im = Picture.new("RGBA", (n, 1) if across else (1, n))
    for i in range(n):
        im.putpixel((i, 0) if across else (0, n - 1 - i), (*bytes.fromhex(DARK["bg"][1:]), round(255 * strength * (1 - i / (n - 1)) ** power)))
    return ImageReader(im)


def _cover_art(c: Canvas, doc: Block, w: float, h: float) -> None:
    """Koyu kapak: üstte rover, altta başlık."""
    t = DARK
    p = Pen(c, h, t, True)
    p.rect(0, 0, w, h, fill="bg")
    if (FIGURES / doc["cover"]).exists():
        img = picture(doc["cover"])
        iw, ih = img.getSize()
        ih = ih * w / iw
        c.drawImage(img, 0, h - 70 - ih, w, ih)
        c.drawImage(_fade(False, 1, 1.5), 0, h - 70.5 - ih, w, ih * 0.38, mask="auto")
    p.path([(MARGIN, 52), (w - MARGIN, 52)], "edge", 0.5)
    p.text(MARGIN, 42, "İĞDIR-EXPLORER X", 9.5, "ink", font=SEMI)
    p.text(w - MARGIN, 42, "Autonomous Planetary Exploration Center", 8.5, "faint", "end")
    p.text(MARGIN, h - 40, "Beyond Navigation. Towards Autonomous Discovery.", 8.5, "faint")


def _cover(doc: Block, st: dict[str, ParagraphStyle], w: float) -> list[Flowable]:
    t = DARK
    big = ParagraphStyle("kapak", fontName=BOLD, fontSize=29, leading=34, textColor=HexColor(t["ink"]), spaceAfter=10)
    lead = ParagraphStyle("alt", fontName=REG, fontSize=11.5, leading=17.5, textColor=HexColor(t["soft"]), spaceAfter=20)
    key = ParagraphStyle("k", fontName=REG, fontSize=8.6, leading=12.5, textColor=HexColor(t["faint"]))
    val = ParagraphStyle("v", fontName=REG, fontSize=8.6, leading=12.5, textColor=HexColor(t["ink"]))
    rows = [[Paragraph(html.escape(k), key), Paragraph(rich(v, t), val)] for k, v in doc["facts"]]
    tab = Table(rows, [108, w - 108], hAlign="LEFT")
    tab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 3.4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LINEABOVE", (0, 0), (-1, -1), 0.5, HexColor(t["line"]))]))
    return [Paragraph(html.escape(doc["title"]), big), Paragraph(rich(doc["lead"], t), lead), tab]


def render(doc: Block) -> bytes:
    """Belge: kapak, içindekiler, metin."""
    fonts()
    if doc.get("slides"):
        return render_slides(doc)
    t = LIGHT
    st = styles(t)
    w, h = PAGE
    ww, wh = WIDE
    name, title = "İĞDIR-EXPLORER X", doc["title"]

    def frame(pw: float, ph: float, m: float) -> Callable[[Canvas, Any], None]:
        def paint(c: Canvas, d: Any) -> None:
            p = Pen(c, ph, t)
            p.text(m, 40, name, 7.8, "ink", font=SEMI)
            p.text(pw - m, 40, title, 7.8, "faint", "end")
            p.path([(m, 47), (pw - m, 47)], "line", 0.6)

            def foot(c: Canvas, total: int) -> None:
                q = Pen(c, ph, t)
                q.path([(m, ph - 40), (pw - m, ph - 40)], "line", 0.6)
                q.text(m, ph - 28, doc["stamp"], 7.4, "faint")
                q.text(pw - m, ph - 28, f"{c._pageNumber} / {total}", 7.8, "soft", "end")

            c._foot = foot
        return paint

    def cover(c: Canvas, d: Any) -> None:
        _cover_art(c, doc, w, h)
        c._foot = None

    buf = io.BytesIO()
    pdf = _Doc(buf, pagesize=PAGE, title=f"{title} - {name}", author=doc.get("author") or name, subject=plain(doc["lead"]), creator="İĞDIR-EXPLORER X platformu", lang="tr")
    pdf.addPageTemplates([
        PageTemplate("kapak", [Frame(MARGIN, 48, w - 2 * MARGIN, doc.get("cover_room", 330), 0, 0, 0, 0)], onPage=cover, pagesize=PAGE),
        PageTemplate("metin", [Frame(MARGIN, FOOT, w - 2 * MARGIN, h - HEAD - FOOT, 0, 0, 0, 0)], onPage=frame(w, h, MARGIN), pagesize=PAGE),
        PageTemplate("genis", [Frame(40, FOOT - 6, ww - 80, wh - HEAD - FOOT + 12, 0, 0, 0, 0)], onPage=frame(ww, wh, 40), pagesize=WIDE),
    ])
    body = w - 2 * MARGIN
    story: list[Flowable] = [NextPageTemplate("metin"), *_cover(doc, st, body), PageBreak()]
    if sum(b["type"] == "h" and b["level"] <= 2 for b in doc["blocks"]) >= 5:
        toc = TableOfContents(levelStyles=[st["toc1"], st["toc2"]], dotsMinLevel=0)
        story += [Paragraph("İçindekiler", st["h2"]), Spacer(1, 4), toc, PageBreak()]
    story += flow(doc["blocks"], body, ww - 80, h - HEAD - FOOT - 8, wh - HEAD - FOOT, st, t)
    pdf.multiBuild(story, canvasmaker=_Numbered)
    return buf.getvalue()


# ---------------------------------------------------------------- slaytlar

SLIDE = (960.0, 540.0)


def _put(c: Canvas, items: Sequence[Flowable], x: float, y: float, w: float, h: float) -> float:
    """Metin parçalarını yukarıdan aşağı dizer (y: üst kenar, sayfanın üstünden). Son satırın altını döndürür."""
    for f in items:
        _, need = f.wrap(w, h)
        f.drawOn(c, x, SLIDE[1] - y - need)
        y += need + getattr(getattr(f, "style", None), "spaceAfter", 0)
    return y


def on_screen(doc: Block) -> Block:
    """Slaytlardaki grafikleri tarayıcının çizeceği öğelere çevirir. Öteki belgeler olduğu gibi kalır."""
    if not doc.get("slides"):
        return doc
    fonts()

    def convert(v: Block | None) -> Block | None:
        if not v or v["type"] != "chart":
            return v
        a, pen = art(v, 477, 384, DARK, True, 1.7, fill=True), Recorder()
        a.paint(pen, a.width, a.height)
        return {"type": "drawing", "title": "", "caption": v["caption"], "alt": v["title"], "view": [0, 0, round(a.width, 1), round(a.height, 1)], "items": pen.items, "clip": pen.box, "min_px": 0, "max_px": 0}

    return doc | {"slides": [x | {"visual": convert(x["visual"])} for x in doc["slides"]]}


def render_slides(doc: Block) -> bytes:
    """Sunum: 16:9 koyu slaytlar. Ekrandaki sunum kipiyle aynı yerleşim (1600 x 900 birimin 0,6 katı)."""
    t = DARK
    w, h = SLIDE
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=SLIDE, lang="tr")
    c.setTitle(f"{doc['title']} - İĞDIR-EXPLORER X")
    c.setAuthor(doc.get("author") or "İĞDIR-EXPLORER X")
    s = lambda name, font, size, lead, color, **kw: ParagraphStyle(name, fontName=font, fontSize=size, leading=lead, textColor=HexColor(t[color]), **kw)
    title, text = s("t", BOLD, 30, 37, "ink"), s("x", REG, 17, 25.5, "soft", spaceAfter=16)
    point = s("p", REG, 16, 23, "soft", leftIndent=20, spaceAfter=12, bulletFontName=REG, bulletFontSize=16)
    value, unit = s("v", SEMI, 38, 46, "ink"), s("u", REG, 14, 20, "soft")
    small = s("s", REG, 10.5, 15, "faint")
    side, gap = 54.0, 34.0
    for n, sl in enumerate(doc["slides"], 1):
        p = Pen(c, h, t, True)
        p.rect(0, 0, w, h, fill="bg")
        if sl["layout"] == "cover":
            img = picture(sl["visual"]["src"])
            iw, ih = img.getSize()
            k = max(w / iw, h / ih)
            c.drawImage(img, (w - iw * k) / 2 + sl.get("shift", 0) * 0.6, (h - ih * k) / 2, iw * k, ih * k)
            c.drawImage(_fade(True, 0.95, 1.3), 0, 0, w * 0.8, h, mask="auto")
            y = _put(c, [Paragraph(html.escape(sl["title"]), s("b", BOLD, 44, 52, "ink", spaceAfter=12)), Paragraph(rich(sl["text"], t), s("l", REG, 20, 29, "ink", spaceAfter=0))], side, 170, 500, h)
            _put(c, [Paragraph(rich(x, t), s("m", REG, 13.5, 20, "soft")) for x in sl["points"]], side, max(y + 26, 430), 440, h)
        else:
            body = w - 2 * side
            top = _put(c, [Paragraph(html.escape(sl["title"]), title)], side, 42, body, h) + 24
            left = [Paragraph(rich(x, t), text) for x in ([sl["text"]] if sl["text"] else [])] + [Paragraph(rich(x, t), point, bulletText="–") for x in sl["points"]]
            v = sl["visual"]
            foot = 50 if sl["note"] else 40
            if sl["stats"]:
                step = body / len(sl["stats"])
                for i, (val, un, label) in enumerate(sl["stats"]):
                    x = side + i * step
                    p.path([(x, top), (x + step - 28, top)], "edge", 0.7)
                    _put(c, [Paragraph(f'{html.escape(val)} <font name="{REG}" size="17" color="{t["faint"]}">{html.escape(un)}</font>', value), Paragraph(rich(label, t), unit)], x, top + 12, step - 28, h)
                top += 116
            full = sl["layout"] == "full" or not left
            width = body if full or not v else body * 0.4
            x, area = (side, body) if full else (side + width + gap, body - width - gap)
            if left:
                end = _put(c, left, side, top, width, h)
                if full:
                    top = end + 8
            if v:
                room = h - top - foot - (20 if v.get("caption") else 0)
                if v["type"] == "image":
                    f = Photo(v["src"], area, room)
                    k = min(area / f.width, room / f.height)
                    f.width, f.height = f.width * k, f.height * k
                elif v["type"] in ("chart", "drawing"):
                    f = art(v, area, room, t, True, 1.7, fill=True)
                else:
                    f = Table([[Paragraph(rich(q, t), s("c", REG if i else SEMI, 15, 21, "soft" if i and j else "ink")) for j, q in enumerate(r)] for i, r in enumerate([v["head"], *v["rows"]])], _widths([v["head"], *v["rows"]], area, v["widths"], 16, 15), hAlign="LEFT")
                    f.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 12), ("LINEBELOW", (0, 0), (-1, -1), 0.6, HexColor(t["line"]))]))
                fw, fh = f.wrap(area, room)
                centred = v["type"] in ("image", "drawing")
                f.drawOn(c, x + (area - fw) / 2 if centred else x, h - top - fh - (max(room - fh, 0) / 2 if full and centred else 0))
                if v.get("caption") and v["type"] != "table":
                    _put(c, [Paragraph(rich(v["caption"], t), small)], x, top + fh + 6, area, h)
            if sl["note"]:
                _put(c, [Paragraph(rich(sl["note"], t), small)], side, h - 36, w - 220, h)
            p.text(w - side, h - 25, f"{n} / {len(doc['slides'])}", 10.5, "faint", "end")
        c.bookmarkPage(f"s{n}")
        c.addOutlineEntry(plain(sl["title"]), f"s{n}")
        c.showPage()
    c.save()
    return buf.getvalue()


def stamp(ts: float | None = None) -> str:
    return time.strftime("%d.%m.%Y", time.localtime(ts or time.time()))
