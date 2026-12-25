"""Denemelerin okuduğu proje dosyaları: ROS 2 ayarları, düğümler, testler."""

from __future__ import annotations

from pathlib import Path
from typing import Any

#: igdir-explorer-x klasörü. Taslak denenirken projenin geçici kopyasını gösterir
ROOT = Path(__file__).resolve().parents[3]
ROS = ROOT / "ros2_ws" / "src"
CONFIG = ROS / "igdir_bringup" / "config"


def nested(file: str, *path: str) -> dict[str, Any] | None:
    """Ayar dosyasında `path` ile inilen düğümün değerleri. Dosya yoksa None."""
    f = CONFIG / file
    if not f.exists():
        return None
    import yaml

    d = yaml.safe_load(f.read_text("utf-8"))
    for key in path:
        d = d[key]
    return d["ros__parameters"]


def params(file: str, node: str) -> dict[str, Any] | None:
    return nested(file, node)
