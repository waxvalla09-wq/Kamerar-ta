"""Operatöre gösterilen metinler için küçük yardımcılar."""

import re

_DOT = re.compile(r"(?<=\d)\.(?=\d)")


def tr(text: str) -> str:
    """Metindeki ondalık noktayı Türkçe yazıma çevirir: 0.71 → 0,71"""
    return _DOT.sub(",", text)


def num(value: float, digits: int = 0) -> str:
    """Sayıyı Türkçe ondalık virgülüyle, verilen basamakla yazar."""
    return f"{value:.{digits}f}".replace(".", ",")


def number(value: float, digits: int = 0) -> str:
    """Binlik ayırmalı sayı: 101.603,41"""
    return f"{value:,.{digits}f}".replace(",", "\0").replace(".", ",").replace("\0", ".")
