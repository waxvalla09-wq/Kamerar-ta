"""Sunucu ayarları. Bütün değerler IGDIR_ önekli ortam değişkenlerinden veya .env dosyasından okunur."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="IGDIR_", env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    # Kimlik doğrulama
    admin_password: SecretStr | None = Field(None, description="İlk kurulum parolası. Yalnızca kayıtlı hash yokken kullanılır.")
    admin_password_hash: SecretStr | None = Field(None, description="Argon2id hash. Verilirse veritabanındaki hash yerine kullanılır.")
    session_idle_minutes: int = 30
    session_max_hours: int = 12
    cookie_secure: bool = False
    trust_proxy: bool = False

    # Depolama ve sunum
    data_dir: Path = PROJECT_ROOT / "backend" / "var"
    static_dir: Path = PROJECT_ROOT / "frontend" / "dist"

    # Gerçek donanım (ROS 2)
    rosbridge_url: str = "ws://127.0.0.1:9090"
    allow_hardware_commands: bool = False
    usb_camera_enabled: bool = True

    # Kod çalıştırıcı
    code_runner_enabled: bool = True
    code_runner_timeout_s: int = 60

    # Fiyat doğrulama
    price_check_enabled: bool = True

    @field_validator("admin_password", "admin_password_hash", mode="before")
    @classmethod
    def _blank_is_none(cls, v: object) -> object:
        return None if isinstance(v, str) and not v.strip() else v


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
