"""Rover ayar dosyası (`rover.yaml`).

Aranan yerler sırasıyla: `IGDIR_ROVER_CONFIG`, `~/.config/igdir/rover.yaml`, paketle gelen başlangıç değerleri.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

import yaml

DEFAULTS = Path(__file__).resolve().parents[1] / "data" / "rover.yaml"


@dataclass(frozen=True)
class Config:
    path: Path
    wheel_radius: float
    track_effective: float
    lidar_yaw: float
    boards: list[str] = field(default_factory=list)
    lidar_port: str = ""
    camera_front: str = ""
    camera_front_hfov: float = 110.0
    camera_mast: str = ""
    camera_arm: str = ""


def user_path() -> Path:
    env = os.environ.get("IGDIR_ROVER_CONFIG")
    return Path(env).expanduser() if env else Path.home() / ".config" / "igdir" / "rover.yaml"


def load() -> Config:
    path = user_path()
    if not path.exists():
        path = DEFAULTS
    values: dict[str, Any] = yaml.safe_load(DEFAULTS.read_text(encoding="utf-8"))
    values |= yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    known = {f.name for f in fields(Config)} - {"path"}
    if extra := set(values) - known:
        raise ValueError(f"{path}: bilinmeyen ayar {', '.join(sorted(extra))}")
    cfg = Config(path=path, **values)
    # Yanlış yazılmış bir ayar rover'ı yanlış hızda sürer, bu yüzden okunurken denetlenir
    if not 0.05 <= cfg.wheel_radius <= 0.2:
        raise ValueError(f"{path}: wheel_radius {cfg.wheel_radius} m olamaz (0,05-0,2 arası beklenir)")
    if not 0.4 <= cfg.track_effective <= 2.0:
        raise ValueError(f"{path}: track_effective {cfg.track_effective} m olamaz (0,4-2,0 arası beklenir)")
    return cfg


def create() -> Path:
    """Kullanıcının ayar dosyası yoksa başlangıç değerleriyle oluşturur."""
    path = user_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(DEFAULTS.read_text(encoding="utf-8"), encoding="utf-8")
    return path


def update(key: str, value: float) -> Path:
    """Tek değeri değiştirir, açıklama satırları ve öteki ayarlar yerinde kalır."""
    path = create()
    text, n = re.subn(rf"(?m)^{key}:[ \t]*[^\s#]*", f"{key}: {value:g}", path.read_text(encoding="utf-8"), count=1)
    if not n:
        text = text.rstrip("\n") + f"\n{key}: {value:g}\n"
    path.write_text(text, encoding="utf-8")
    return path
