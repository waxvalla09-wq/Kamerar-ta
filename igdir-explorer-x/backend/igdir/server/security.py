"""Kimlik doğrulama: Argon2id parola hash'i, sunucu taraflı oturumlar ve giriş denemesi sınırlaması.

Parola hiçbir zaman düz metin saklanmaz ve arayüze gönderilmez. İlk kurulum parolası ortam değişkeninden
okunur, Argon2id ile hash'lenir ve yalnızca hash veritabanına yazılır.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Any, Literal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from .config import Settings
from .db import Database

log = logging.getLogger("igdir.auth")
COOKIE = "igdir_session"
MIN_LENGTH = 10
FREE_ATTEMPTS = 5
WINDOW_S = 15 * 60


class AuthError(Exception):
    def __init__(self, status: int, code: str, message: str, retry_after: int | None = None, attempts_left: int | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.retry_after, self.attempts_left = status, code, message, retry_after, attempts_left


@dataclass
class Session:
    token_hash: str
    created_at: float
    last_seen: float
    idle_expires: float
    expires: float

    def public(self) -> dict:
        end = min(self.idle_expires, self.expires)
        return {"expires_at": end, "absolute_expires_at": self.expires, "seconds_left": max(0, int(end - time.time()))}


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AuthService:
    def __init__(self, db: Database, settings: Settings, hasher: PasswordHasher | None = None):
        self.db, self.settings = db, settings
        self.hasher = hasher or PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2)
        self._initial: tuple[str, bool] | None = None
        self._bootstrap()

    # ------------------------------------------------------------------ parola

    def _bootstrap(self) -> None:
        env_hash = self.settings.admin_password_hash
        if env_hash:
            if not env_hash.get_secret_value().startswith("$argon2id$"):
                raise RuntimeError("IGDIR_ADMIN_PASSWORD_HASH geçerli bir Argon2id hash değil.")
            log.info("Parola hash'i ortam değişkeninden okunuyor.")
            return
        stored = self.db.one("SELECT password_hash FROM credentials WHERE id = 1")
        initial = self.settings.admin_password
        if stored:
            if initial:
                log.info("Kayıtlı parola hash'i kullanılıyor. IGDIR_ADMIN_PASSWORD yok sayıldı, .env dosyasından silebilirsiniz.")
            return
        if initial:
            self._store(initial.get_secret_value())
            log.info("İlk kurulum parolası Argon2id ile hash'lendi. IGDIR_ADMIN_PASSWORD satırını artık silebilirsiniz.")
        else:
            log.warning("Parola tanımlı değil. Giriş kapalı. IGDIR_ADMIN_PASSWORD ayarlayın.")

    def _store(self, password: str) -> None:
        self.db.run(
            "INSERT INTO credentials (id, password_hash, updated_at) VALUES (1, ?, ?) ON CONFLICT (id) DO UPDATE SET password_hash = excluded.password_hash, updated_at = excluded.updated_at",
            (self.hasher.hash(password), time.time()),
        )

    def _hash(self) -> str | None:
        if self.settings.admin_password_hash:
            return self.settings.admin_password_hash.get_secret_value()
        row = self.db.one("SELECT password_hash FROM credentials WHERE id = 1")
        return row["password_hash"] if row else None

    @property
    def configured(self) -> bool:
        return self._hash() is not None

    def _matches(self, password: str) -> bool:
        stored = self._hash()
        if not stored:
            return False
        try:
            return self.hasher.verify(stored, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def initial_password(self) -> Literal["absent", "active", "unused"]:
        """`.env` dosyasındaki kurulum parolası hâlâ geçerli mi? Argon2 yavaş olduğu için sonuç, parola değişene dek saklanır."""
        initial, stored = self.settings.admin_password, self._hash()
        if not initial or not stored:
            return "absent"
        if self._initial is None or self._initial[0] != stored:
            self._initial = stored, self._matches(initial.get_secret_value())
        return "active" if self._initial[1] else "unused"

    def _wait(self, ip: str) -> int:
        """Beş hatalı denemeden sonra bekleme süresi her hatada ikiye katlanır (en çok 15 dk)."""
        now = time.time()
        self.db.run("DELETE FROM login_failures WHERE ts < ?", (now - WINDOW_S,))
        row = self.db.one("SELECT COUNT(*) AS n, MAX(ts) AS last FROM login_failures WHERE ip = ?", (ip,))
        n = row["n"] if row else 0
        if n < FREE_ATTEMPTS:
            return 0
        lock = min(30 * 2 ** (n - FREE_ATTEMPTS), WINDOW_S)
        return max(0, int(row["last"] + lock - now + 0.999))  # type: ignore[index]

    def login(self, password: str, ip: str, agent: str = "") -> tuple[str, Session]:
        if not self.configured:
            raise AuthError(503, "not_configured", "Sunucuda parola tanımlı değil. README dosyasındaki kurulum adımını uygulayın.")
        wait = self._wait(ip)
        if wait:
            raise AuthError(429, "locked", f"Çok fazla hatalı deneme. {wait} saniye sonra yeniden deneyin.", wait)
        if not self._matches(password):
            self.db.run("INSERT INTO login_failures (ip, ts) VALUES (?, ?)", (ip, time.time()))
            self.db.audit("login_failed", "", ip)
            wait = self._wait(ip)
            if wait:
                raise AuthError(429, "locked", f"Parola hatalı. Giriş {wait} saniye kilitlendi.", wait)
            left = FREE_ATTEMPTS - self.db.one("SELECT COUNT(*) AS n FROM login_failures WHERE ip = ?", (ip,))["n"]  # type: ignore[index]
            raise AuthError(401, "bad_password", f"Parola hatalı. Kilitlenmeden önce {left} deneme hakkı kaldı.", attempts_left=left)
        self.db.run("DELETE FROM login_failures WHERE ip = ?", (ip,))
        self.db.audit("login_ok", "", ip)
        stored = self._hash()
        if stored and not self.settings.admin_password_hash and self.hasher.check_needs_rehash(stored):
            self._store(password)
        return self._new_session(ip, agent)

    def change_password(self, current: str, new: str, keep_token: str | None = None, ip: str | None = None) -> None:
        if self.settings.admin_password_hash:
            raise AuthError(409, "managed_by_env", "Parola IGDIR_ADMIN_PASSWORD_HASH ile yönetiliyor. Buradan değiştirilemez.")
        if not self._matches(current):
            raise AuthError(400, "bad_password", "Mevcut parola hatalı.")
        if len(new) < MIN_LENGTH:
            raise AuthError(400, "weak_password", f"Yeni parola en az {MIN_LENGTH} karakter olmalı.")
        if new == current:
            raise AuthError(400, "same_password", "Yeni parola eskisiyle aynı olamaz.")
        self._store(new)
        self.db.run("DELETE FROM sessions WHERE token_hash != ?", (_digest(keep_token) if keep_token else "",))
        self.db.audit("password_changed", "", ip)

    def reset_password(self, new: str) -> None:
        """Komut satırından sıfırlama. Bütün oturumları kapatır."""
        if not new:
            raise ValueError("Parola boş olamaz.")
        self._store(new)
        self.db.run("DELETE FROM sessions")
        self.db.run("DELETE FROM login_failures")
        self.db.audit("password_reset_cli")

    # ------------------------------------------------------------------ oturum

    def _session(self, row: dict) -> Session:
        return Session(
            row["token_hash"], row["created_at"], row["last_seen"],
            row["last_seen"] + self.settings.session_idle_minutes * 60,
            row["created_at"] + self.settings.session_max_hours * 3600,
        )

    def _new_session(self, ip: str, agent: str) -> tuple[str, Session]:
        now = time.time()
        self.db.run("DELETE FROM sessions WHERE last_seen < ? OR created_at < ?", (now - self.settings.session_idle_minutes * 60, now - self.settings.session_max_hours * 3600))
        token = secrets.token_urlsafe(32)
        row = {"token_hash": _digest(token), "created_at": now, "last_seen": now}
        self.db.run("INSERT INTO sessions (token_hash, created_at, last_seen, ip, agent) VALUES (?, ?, ?, ?, ?)", (row["token_hash"], now, now, ip, agent[:200]))
        return token, self._session(row)

    def validate(self, token: str | None, touch: bool = False) -> Session | None:
        """Geçerli oturumu döndürür. touch yalnızca kullanıcı etkinliğinde verilir; telemetri oturumu uzatmaz."""
        if not token:
            return None
        row = self.db.one("SELECT * FROM sessions WHERE token_hash = ?", (_digest(token),))
        if not row:
            return None
        s = self._session(row)
        now = time.time()
        if now > min(s.idle_expires, s.expires):
            self.db.run("DELETE FROM sessions WHERE token_hash = ?", (s.token_hash,))
            return None
        if touch:
            self.db.run("UPDATE sessions SET last_seen = ? WHERE token_hash = ?", (now, s.token_hash))
            row["last_seen"] = now
            s = self._session(row)
        return s

    def logout(self, token: str | None, ip: str | None = None) -> None:
        if token and self.db.run("DELETE FROM sessions WHERE token_hash = ?", (_digest(token),)):
            self.db.audit("logout", "", ip)

    def sessions(self, current: Session) -> list[dict[str, Any]]:
        """Açık oturumlar, en son kullanılan başta. `id` belirteçten türetilir, belirtecin yerine kullanılamaz."""
        rows = [(r, self._session(r)) for r in self.db.all("SELECT * FROM sessions ORDER BY last_seen DESC")]
        return [
            {"id": _digest(s.token_hash)[:16], "created_at": s.created_at, "last_seen": s.last_seen, "ip": r["ip"], "agent": r["agent"], "current": s.token_hash == current.token_hash}
            for r, s in rows if time.time() < min(s.idle_expires, s.expires)
        ]

    def close_sessions(self, current: Session, id: str | None = None, ip: str | None = None) -> int:
        """Bu oturum dışındakileri ya da yalnız `id` ile verileni kapatır. Kapananların ekranı en geç 3 saniyede girişe döner."""
        hashes = [r["token_hash"] for r in self.db.all("SELECT token_hash FROM sessions") if r["token_hash"] != current.token_hash and (id is None or _digest(r["token_hash"])[:16] == id)]
        for h in hashes:
            self.db.run("DELETE FROM sessions WHERE token_hash = ?", (h,))
        if hashes:
            self.db.audit("session_closed", f"{len(hashes)} oturum", ip)
        return len(hashes)
