"""Web sürümünde giriş. Parolayı Google'ın sunucusu denetler (`frontend/src/web/gate.ts`), bu işçiye hiç gelmez.

Sunucunun paketi şifrelidir ve anahtarı yalnız doğru parolayla alınır. Bu kod çalışıyorsa giriş yapılmış demektir:
burada yalnız oturumun süresi izlenir.
"""

from __future__ import annotations

import time
from typing import Any

from ..server.config import Settings
from ..server.db import Database
from ..server.security import AuthError, AuthService, Session
from .host import DEVICE


class WebAuth(AuthService):
    configured = True  # type: ignore[assignment]

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db, self.settings = db, settings
        #: Kurulumda verilen parola hiç değiştirilmedi (Google'ın kaydından anlaşılır)
        self.initial = False

    def initial_password(self) -> Any:
        return "active" if self.initial else "absent"

    def login(self, password: str, ip: str, agent: str = "") -> tuple[str, Session]:
        raise AuthError(409, "gate", "Web sürümünde giriş sayfanın kendisinde yapılır.")

    def change_password(self, *args: Any, **kw: Any) -> None:
        raise AuthError(409, "gate", "Web sürümünde parola sayfanın kendisinde değiştirilir.")

    def admit(self, agent: str, created: float | None = None, seen: float | None = None) -> str:
        """Denetimden geçen girişe oturum açar. Sayfa yenilendiyse oturum kaldığı süreden sürer. Dönen: belirteç"""
        self.db.run("DELETE FROM sessions")
        token, s = self._new_session(DEVICE, agent)
        if created:
            self.db.run("UPDATE sessions SET created_at = ?, last_seen = ? WHERE token_hash = ?", (created, seen or time.time(), s.token_hash))
        return token
