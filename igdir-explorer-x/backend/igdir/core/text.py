"""Operatöre gösterilen metinler için küçük yardımcılar."""

import re

_DOT = re.compile(r"(?<=\d)\.(?=\d)")


def tr(text: str) -> str:
    """Metindeki ondalık noktayı Türkçe yazıma çevirir: 0.71 → 0,71"""
    return _DOT.sub(",", text)
