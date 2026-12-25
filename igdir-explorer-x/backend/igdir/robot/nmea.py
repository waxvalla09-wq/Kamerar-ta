"""GNSS alıcısının RMC ve GGA satırları."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Fix:
    lat: float | None = None
    lon: float | None = None
    alt: float | None = None
    satellites: int = 0
    hdop: float | None = None
    quality: int = 0  # 0 konum yok, 1 GNSS, 2 düzeltmeli
    speed: float | None = None  # m/s
    course: float | None = None  # kuzeyden saat yönünde derece


def _degrees(value: str, hemisphere: str) -> float | None:
    if not value:
        return None
    dot = value.index(".") if "." in value else len(value)
    deg = float(value[: dot - 2]) + float(value[dot - 2 :]) / 60
    return -deg if hemisphere in ("S", "W") else deg


def _number(text: str) -> float | None:
    return float(text) if text else None


def checksum(body: str) -> int:
    c = 0
    for ch in body.encode("ascii", "replace"):
        c ^= ch
    return c


def update(fix: Fix, line: str) -> bool:
    """Satırı `fix` üstüne işler. Geçersiz ya da ilgisiz satırda False döner ve `fix` değişmez."""
    line = line.strip()
    if not line.startswith("$") or "*" not in line:
        return False
    body, _, end = line[1:].partition("*")
    try:
        if checksum(body) != int(end, 16):
            return False
        f = body.split(",")
        kind = f[0][2:]
        if kind == "GGA":
            fix.quality = int(f[6] or 0)
            fix.satellites = int(f[7] or 0)
            fix.hdop = _number(f[8])
            ok = fix.quality > 0
            fix.lat, fix.lon = (_degrees(f[2], f[3]), _degrees(f[4], f[5])) if ok else (None, None)
            fix.alt = _number(f[9]) if ok else None
            return True
        if kind == "RMC":
            knots = _number(f[7]) if f[2] == "A" else None
            fix.speed = knots * 0.514444 if knots is not None else None
            fix.course = _number(f[8]) if f[2] == "A" else None
            return True
    except (ValueError, IndexError):
        return False
    return False
