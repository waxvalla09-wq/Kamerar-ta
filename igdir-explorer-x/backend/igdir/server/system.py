"""Sunucunun kendi durumu: ölçümler, güvenlik denetimi, ayarlar ve veri yedeği."""

from __future__ import annotations

import os
import platform
import re
import sqlite3
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import psutil

from .. import __version__
from .config import PROJECT_ROOT, Settings
from .db import Database
from .security import AuthService

_started = time.time()
_process = psutil.Process()
#: Yedeğe girmeyen, geri yüklenince de değişmeyen tablolar
PRIVATE = ("credentials", "sessions", "login_failures", "audit")
LOCAL = ("127.0.0.1", "::1", "localhost", "testclient", "testserver")
DAY = 86400


def measure(settings: Settings, db: Database) -> dict[str, Any]:
    """Platform sunucusunun gerçek ölçümleri. Rover verisi değildir."""
    vm, disk = psutil.virtual_memory(), psutil.disk_usage(str(settings.data_dir))
    files = [settings.data_dir / f"igdir.db{s}" for s in ("", "-wal")]
    return {
        "version": __version__, "python": platform.python_version(), "os": f"{platform.system()} {platform.release()}",
        "started": _started, "uptime_s": round(time.time() - _started), "cpu": psutil.cpu_percent(interval=None), "cpu_count": psutil.cpu_count(),
        "ram": vm.percent, "ram_total_gb": round(vm.total / 1e9, 1), "process_mb": round(_process.memory_info().rss / 1e6),
        "disk_free_gb": round(disk.free / 1e9, 1), "disk_total_gb": round(disk.total / 1e9, 1),
        "data_dir": str(settings.data_dir), "db_mb": round(sum(f.stat().st_size for f in files if f.exists()) / 1e6, 1),
        "records": {t: db.one(f"SELECT COUNT(*) AS n FROM {t}")["n"] for t in ("missions", "scripts", "purchases", "guide_notes")},  # type: ignore[index]
    }


# ---------------------------------------------------------------------- güvenlik denetimi


def checks(settings: Settings, db: Database, auth: AuthService, *, https: bool, host: str, ip: str, forwarded: bool) -> list[dict[str, Any]]:
    """Çalışan sunucunun güvenlik durumu. `fix` yalnız yapılacak bir şey varsa doludur."""
    out: list[dict[str, Any]] = []

    def add(id: str, level: str, title: str, text: str, fix: str | None = None) -> None:
        out.append({"id": id, "level": level, "title": title, "text": text, "fix": fix})

    initial = auth.initial_password()
    if settings.admin_password_hash:
        add("password", "success", "Parola özeti ortam değişkeninden okunuyor", "Sunucu parolanın kendisini bilmez, yalnız Argon2id özetiyle karşılaştırır.")
    elif initial == "active":
        add("password", "warning", "İlk kurulum parolası hâlâ geçerli", "Kurulum parolası `.env` dosyasında açık yazıyla durur. Dosyayı gören herkes girebilir.", "Aşağıdan yeni bir parola belirleyin, sonra `.env` dosyasındaki `IGDIR_ADMIN_PASSWORD` satırını silin.")
    elif initial == "unused":
        add("password", "info", "Eski kurulum parolası `.env` dosyasında duruyor", "Parola değişmiş, bu satır artık kullanılmıyor.", "`.env` dosyasındaki `IGDIR_ADMIN_PASSWORD` satırını silin.")
    else:
        add("password", "success", "Parola yalnız Argon2id özeti olarak saklanıyor", "Düz yazı parola ne dosyada ne veritabanında var.")

    if https:
        if settings.cookie_secure or not forwarded:
            add("https", "success", "Bağlantı şifreli", "Oturum çerezi yalnız HTTPS üzerinden gönderilir.")
        else:
            add("https", "warning", "Oturum çerezi HTTP ile de gönderilebilir", "Sayfa HTTPS ile açılıyor ama vekil sunucu ile bu sunucu arasında HTTP var.", "`.env` dosyasında `IGDIR_COOKIE_SECURE=true` yapın.")
    elif host in LOCAL and ip in LOCAL:
        add("https", "info", "Bağlantı bu bilgisayarın içinde", "Tarayıcı ve sunucu aynı bilgisayarda olduğu için HTTP yeterlidir. Platformu ağdan açarsanız HTTPS gerekir.")
    else:
        add("https", "warning", "Bağlantı şifrelenmiyor", "Parola ve oturum çerezi ağda açık gider. Aynı ağdaki biri okuyabilir.", "README'deki HTTPS bölümünü uygulayın ve `IGDIR_COOKIE_SECURE=true` yapın.")

    idle, most = settings.session_idle_minutes, settings.session_max_hours
    long = idle > 120 or most > 48
    add("session", "warning" if long else "success", f"Oturum {idle} dakika hareketsizlikte, en geç {most} saatte kapanır", "Çerez HttpOnly ve SameSite=Strict. Veritabanında yalnız belirtecin SHA-256 özeti durur.",
        "`IGDIR_SESSION_IDLE_MINUTES` ve `IGDIR_SESSION_MAX_HOURS` değerlerini küçültün." if long else None)

    failed = db.one("SELECT COUNT(*) AS n FROM audit WHERE event = 'login_failed' AND ts > ?", (time.time() - DAY,))["n"]  # type: ignore[index]
    if failed:
        add("attempts", "warning" if failed >= 5 else "info", f"Son 24 saatte {failed} hatalı giriş denemesi", "Beş hatadan sonra adres kilitlenir, süre her hatada ikiye katlanır.", "Denemeleri siz yapmadıysanız denetim kaydındaki adreslere bakın ve parolayı değiştirin." if failed >= 5 else None)
    else:
        add("attempts", "success", "Son 24 saatte hatalı giriş yok", "Beş hatadan sonra adres kilitlenir, süre her hatada ikiye katlanır.")

    if settings.allow_hardware_commands:
        add("hardware", "info", "Gerçek motorlara komut gönderilebilir", "Hareket izni her seferinde ONAY yazılarak açılır. Çıkışta, acil durdurmada ve ekran kapanınca düşer.")
    else:
        add("hardware", "success", "Gerçek motorlara komut kapalı", "Acil durdurma dışında rover'a hareket komutu gitmez.")

    if settings.code_runner_enabled:
        add("code", "info", "Betik çalıştırıcı açık", "Betikler ayrı bir süreçte, süre ve bellek sınırıyla çalışır. Bu önlem kazaya karşıdır, kötü niyetli kodu durdurmaz.", "Platforma güvenmediğiniz kişiler de girecekse `IGDIR_CODE_RUNNER_ENABLED=false` yapın.")
    else:
        add("code", "success", "Betik çalıştırıcı kapalı", "Yazılım Merkezi'nden kod çalıştırılamaz.")

    if settings.trust_proxy and not forwarded:
        add("proxy", "warning", "Vekil sunucu bekleniyor ama istek doğrudan geldi", "Bu ayarla istemci, adresini istediği gibi bildirebilir. Giriş kilidi adrese göre çalışır.", "Vekil sunucu yoksa `IGDIR_TRUST_PROXY=false` yapın.")
    if os.name == "posix":
        files = [f for f in (PROJECT_ROOT / ".env", settings.data_dir / "igdir.db") if f.exists()]
        if open_ := [f for f in files if f.stat().st_mode & 0o077]:
            names = " ve ".join(f"`{f.name}`" for f in open_)
            add("files", "warning", f"{names} başka hesaplara da açık", "Bu bilgisayardaki öteki kullanıcılar okuyabilir.", f"`chmod 600 {' '.join(str(f) for f in open_)}`")
        elif files:
            add("files", "success", "Ayar ve veri dosyaları yalnız sunucunun hesabına açık", "Bilgisayardaki öteki kullanıcılar okuyamaz.")
    order = {"critical": 0, "warning": 1, "info": 2, "success": 3}
    return sorted(out, key=lambda c: order[c["level"]])


def options(settings: Settings) -> list[dict[str, str]]:
    """`.env` dosyasından okunan ayarlar. Parolanın kendisi hiçbir zaman gönderilmez."""

    def yes(v: bool) -> str:
        return "açık" if v else "kapalı"

    return [
        {"name": f"IGDIR_{name}", "value": value, "text": text}
        for name, value, text in (
            ("ADMIN_PASSWORD", "tanımlı" if settings.admin_password else "yok", "İlk kurulum parolası. Yalnız ilk açılışta okunur"),
            ("ADMIN_PASSWORD_HASH", "tanımlı" if settings.admin_password_hash else "yok", "Parolayı buradan değil dosyadan yönetmek için"),
            ("SESSION_IDLE_MINUTES", f"{settings.session_idle_minutes} dakika", "Hareketsiz kalınca oturumun kapanma süresi"),
            ("SESSION_MAX_HOURS", f"{settings.session_max_hours} saat", "Oturumun en uzun süresi"),
            ("COOKIE_SECURE", yes(settings.cookie_secure), "Çerez yalnız HTTPS ile gönderilir"),
            ("TRUST_PROXY", yes(settings.trust_proxy), "İstemci adresi vekil sunucunun başlığından okunur"),
            ("ROSBRIDGE_URL", settings.rosbridge_url, "Rover'daki köprünün adresi. Yukarıdan girilen adres bunun yerine geçer"),
            ("ALLOW_HARDWARE_COMMANDS", yes(settings.allow_hardware_commands), "Gerçek motorlara komut gönderilmesi"),
            ("USB_CAMERA_ENABLED", yes(settings.usb_camera_enabled), "Bu bilgisayara takılı kameraların kullanılması"),
            ("CODE_RUNNER_ENABLED", yes(settings.code_runner_enabled), "Yazılım Merkezi'nde betik ve taslak denemesi"),
            ("CODE_RUNNER_TIMEOUT_S", f"{settings.code_runner_timeout_s} saniye", "Bir betiğin kullanabileceği işlemci süresi"),
            ("PRICE_CHECK_ENABLED", yes(settings.price_check_enabled), "Malzeme sayfasından satıcı sayfalarının okunması"),
        )
    ]


# ---------------------------------------------------------------------- rover adresi


def rover_url(text: str) -> str:
    """Operatörün yazdığı adresi tamamlar: "192.168.1.50" -> "ws://192.168.1.50:9090" """
    text = text.strip()
    u = urlsplit(text if "://" in text else f"ws://{text}")
    try:
        port = u.port
    except ValueError:
        raise ValueError("Kapı numarası 1 ile 65535 arasında olmalı.") from None
    if u.scheme not in ("ws", "wss"):
        raise ValueError("Adres ws:// ya da wss:// ile başlamalı.")
    name = u.hostname or ""
    if not re.fullmatch(r"[0-9a-z](?:[0-9a-z.-]*[0-9a-z])?|[0-9a-f:]+", name) or u.username or u.query or u.fragment or port == 0:
        raise ValueError("Adres okunamadı. Örnek: 192.168.1.50 ya da ws://rover.local:9090")
    return f"{u.scheme}://{f'[{name}]' if ':' in name else name}:{port or (9090 if u.scheme == 'ws' else 443)}{u.path.rstrip('/')}"


# ---------------------------------------------------------------------- yedek


def backup(db: Database) -> bytes:
    """Verinin tek dosyalık kopyası. Parola özeti, oturumlar ve denetim kaydı içinde yoktur."""
    with tempfile.TemporaryDirectory(prefix="igdir-") as folder:
        file = Path(folder) / "yedek.db"
        db.copy_to(file)
        c = sqlite3.connect(file, isolation_level=None)
        try:
            for table in PRIVATE:
                c.execute(f"DELETE FROM {table}")
            c.execute("DELETE FROM sqlite_sequence WHERE name = 'audit'")
            c.execute("PRAGMA journal_mode=DELETE")
            c.execute("VACUUM")
        finally:
            c.close()
        return file.read_bytes()


def restore(db: Database, file: Path) -> dict[str, int]:
    """Yedekteki veriyi bu veritabanına alır. Parola, oturumlar ve denetim kaydı değişmez. Dönen: tablo -> satır sayısı"""
    if not file.is_file():
        raise ValueError(f"Dosya bulunamadı: {file}")
    c = sqlite3.connect(f"{file.resolve().as_uri()}?mode=ro", uri=True)
    try:
        if c.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("Yedek dosyası bozuk.")
        theirs = {r[0]: [x[1] for x in c.execute(f'PRAGMA table_info("{r[0]}")')] for r in c.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not {"missions", "settings"} <= set(theirs):
            raise ValueError("Bu dosya bir İĞDIR-EXPLORER X yedeği değil.")
        rows = {}
        for table, columns in db.columns().items():
            if table in PRIVATE or table not in theirs:
                continue
            shared = [k for k in columns if k in theirs[table]]
            rows[table] = shared, c.execute(f"SELECT {', '.join(shared)} FROM {table}").fetchall()
    except sqlite3.DatabaseError as e:
        raise ValueError(f"Yedek dosyası okunamadı: {e}") from None
    finally:
        c.close()
    try:
        db.replace(rows)
    except sqlite3.Error as e:
        raise ValueError(f"Yedekteki kayıtlar bu sürüme uymuyor: {e}") from None
    return {t: len(r) for t, (_, r) in rows.items()}
