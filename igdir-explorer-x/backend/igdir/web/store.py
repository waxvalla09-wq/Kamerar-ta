"""SQLite veritabanının web sürümündeki kaydı.

Veritabanı bellektedir. Yapılan her değişiklik tarayıcının deposuna (IndexedDB) sırayla eklenir, açılışta son kopyanın
üstüne yeniden uygulanır. Sekme habersiz kapansa da yazılmış kayıt kaybolmaz.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from typing import Any, Callable, Iterable

from ..server.db import SCHEMA, Database

#: Depodaki değişiklikler bu sayıyı ya da boyu geçince hepsinin yerine yeni bir kopya yazılır
COMPACT_AFTER, COMPACT_CHARS = 200, 3_000_000
Entry = tuple[str, list[Any]]


class WebDatabase(Database):
    """`keep` bir değişikliği, `store` veritabanının tamamını tarayıcının deposuna yazar."""

    def __init__(self, data: bytes | None = None, log: Iterable[Entry] = (), keep: Callable[[str], None] | None = None, store: Callable[[bytes], None] | None = None) -> None:
        self._lock = threading.RLock()
        self._keep, self._store = keep, store
        self.version = 0
        self._pending = self._chars = 0
        self._open(data)
        replayed = 0
        for sql, args in log:
            super().run(sql, args)
            replayed += 1
        if replayed:
            self.compact()

    def _open(self, data: bytes | None) -> None:
        self._db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        if data:
            self._db.deserialize(data)
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript(SCHEMA)

    def run(self, sql: str, args: Iterable[Any] = ()) -> int:
        args = list(args)
        n = super().run(sql, args)
        # Oturum satırı kalıcı değildir: açılışta sayfanın verdiği bilgiyle yeniden yazılır
        if n and " sessions" not in sql:
            self.version += 1
            self.changed(sql, args)
        return n

    def changed(self, sql: str, args: list[Any]) -> None:
        if self._keep:
            row = json.dumps([sql, args], ensure_ascii=False)
            self._pending, self._chars = self._pending + 1, self._chars + len(row)
            if self._pending > COMPACT_AFTER or self._chars > COMPACT_CHARS:
                self.compact()
            else:
                self._keep(row)

    def replace(self, rows: dict[str, tuple[list[str], list[Any]]]) -> None:
        super().replace(rows)
        self.version += 1
        self.compact()

    def compact(self) -> None:
        if self._store:
            self._pending = self._chars = 0
            self._store(self.image())

    def retry(self) -> None:
        """Bir değişiklik depoya yazılamadı: sonraki değişiklikte veritabanının tamamı yazılır."""
        self._pending = COMPACT_AFTER

    def image(self) -> bytes:
        """Veritabanının tamamı, bir SQLite dosyasının içeriği olarak"""
        with self._lock:
            return self._db.serialize()


class Replica(WebDatabase):
    """Yardımcı işçideki kopya. Yazdıkları asıl veritabanında yinelensin diye biriktirilir."""

    def __init__(self) -> None:
        self.writes: list[Entry] = []
        super().__init__()

    def load(self, data: bytes) -> None:
        """Asıl veritabanının yeni kopyasını alır."""
        self._db.close()
        self._open(data)

    def changed(self, sql: str, args: list[Any]) -> None:
        self.writes.append((sql, args))

    def take(self) -> list[Entry]:
        out, self.writes = self.writes, []
        return out
