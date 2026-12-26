"""Sistem sayfasının web sürümündeki bilgileri. Tarayıcının bildirmediği ölçümler None'dır, arayüz onları göstermez."""

from __future__ import annotations

import platform
import time
from typing import Any

from .. import __version__
from ..server.config import Settings
from ..server.db import Database
from ..server.security import AuthService

_started = time.time()
#: Sayfanın bildirdiği bilgiler: tarayıcı, çekirdek sayısı, depo (`frontend/src/web/gate.ts` doldurur)
device: dict[str, Any] = {}


def _memory_mb() -> int | None:
    """Bu işçideki Python'un ayırdığı bellek. Yardımcı işçiler dahil değildir."""
    try:
        import pyodide_js  # type: ignore[import-not-found]
    except ImportError:
        return None
    return round(pyodide_js._module.HEAPU8.length / 1e6)


def measure(settings: Settings, db: Any) -> dict[str, Any]:
    room, used = device.get("quota"), device.get("usage")
    return {
        "version": __version__, "python": f"{platform.python_version()} (WebAssembly)", "os": device.get("browser", ""), "started": _started, "uptime_s": round(time.time() - _started),
        "cpu": None, "cpu_count": device.get("cores"), "ram": None, "ram_total_gb": None, "process_mb": _memory_mb(),
        "disk_free_gb": round((room - used) / 1e9, 1) if room else None, "disk_total_gb": round(room / 1e9, 1) if room else None,
        "data_dir": "Bu tarayıcının deposu (IndexedDB)", "db_mb": round(len(db.image()) / 1e6, 1),
        "records": {t: db.one(f"SELECT COUNT(*) AS n FROM {t}")["n"] for t in ("missions", "scripts", "purchases", "guide_notes")},
    }


def checks(settings: Settings, db: Database, auth: AuthService, **request: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(id: str, level: str, title: str, text: str, fix: str | None = None) -> None:
        out.append({"id": id, "level": level, "title": title, "text": text, "fix": fix})

    if auth.initial_password() == "active":
        add("password", "warning", "İlk kurulum parolası hâlâ geçerli", "Bu parola kurulumda yazıyla verildi, başkası da görmüş olabilir.", "Aşağıdan yeni bir parola belirleyin.")
    add("google", "success", "Parolayı Google denetler", "Parola bu sitede ve bu tarayıcıda saklanmaz. Google Firebase Authentication doğrularsa şifreli sunucu paketinin anahtarı gelir, parola olmadan paket açılmaz.")
    add("https", "success", "Bağlantı şifreli", "Site yalnız HTTPS ile açılır.")
    idle, most = settings.session_idle_minutes, settings.session_max_hours
    add("session", "success", f"Oturum {idle} dakika hareketsizlikte, en geç {most} saatte kapanır", "Çıkış yapınca sunucu bellekten silinir, yeniden açmak için parola gerekir.")
    failed = db.one("SELECT COUNT(*) AS n FROM audit WHERE event = 'login_failed' AND ts > ?", (time.time() - 86400,))["n"]  # type: ignore[index]
    note = "Beş hatadan sonra bu tarayıcıda giriş kilitlenir. Çok sayıda denemeyi Google da ayrıca engeller."
    if failed:
        add("attempts", "warning" if failed >= 5 else "info", f"Son 24 saatte bu tarayıcıda {failed} hatalı giriş denemesi", note, "Denemeleri siz yapmadıysanız parolayı değiştirin." if failed >= 5 else None)
    else:
        add("attempts", "success", "Son 24 saatte bu tarayıcıda hatalı giriş yok", note)
    if device.get("persisted"):
        add("data", "info", "Kayıtlar yalnız bu tarayıcıda durur", "Hiçbir yere gönderilmez. Başka cihazda görünmez, tarayıcı verisini silerseniz kaybolur.", "Önemli kayıtlardan sonra aşağıdan yedek indirin.")
    else:
        add("data", "warning", "Tarayıcı bu sitenin kayıtlarını silebilir", "Cihazda yer azalınca tarayıcı, sık açılmayan sitelerin verisini temizler. Kayıtlar yalnız bu tarayıcıdadır.", "Önemli kayıtlardan sonra aşağıdan yedek indirin. Siteyi ana ekrana eklemek silinme olasılığını azaltır.")
    add("hardware", "success", "Gerçek motorlara komut kapalı", "Web sürümü rover'a acil durdurma dışında hareket komutu göndermez.")
    add("code", "success", "Betikler bu cihazda, kapalı bir alanda çalışır", "Ağa, bilgisayarınızdaki dosyalara ve bu sitenin kayıtlarına erişemezler.")
    order = {"critical": 0, "warning": 1, "info": 2, "success": 3}
    return sorted(out, key=lambda c: order[c["level"]])


def options(settings: Settings) -> list[dict[str, str]]:
    """Web sürümünde ayar dosyası yoktur."""
    return []
