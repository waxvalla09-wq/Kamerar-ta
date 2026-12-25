"""SQLite erişimi. Tek bağlantı, WAL kipi, iş parçacığı kilidi."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS credentials (id INTEGER PRIMARY KEY CHECK (id = 1), password_hash TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, created_at REAL NOT NULL, last_seen REAL NOT NULL, ip TEXT, agent TEXT);
CREATE TABLE IF NOT EXISTS login_failures (ip TEXT NOT NULL, ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_login_failures ON login_failures (ip, ts);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, event TEXT NOT NULL, detail TEXT, ip TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS missions (id TEXT PRIMARY KEY, created_at REAL NOT NULL, name TEXT NOT NULL, strategy TEXT NOT NULL,
  status TEXT NOT NULL, mode TEXT NOT NULL, world TEXT NOT NULL, summary TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS memory (id INTEGER PRIMARY KEY AUTOINCREMENT, world_key TEXT NOT NULL, mission_id TEXT, target TEXT NOT NULL, kind TEXT NOT NULL,
  x REAL NOT NULL, y REAL NOT NULL, value REAL NOT NULL, outcome TEXT NOT NULL, t REAL NOT NULL, created_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS benchmarks (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at REAL NOT NULL, params TEXT NOT NULL, result TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bom_lines (tier TEXT NOT NULL, item_id TEXT NOT NULL, included INTEGER, option_id TEXT, offer_id TEXT, qty INTEGER, PRIMARY KEY (tier, item_id));
CREATE TABLE IF NOT EXISTS purchases (item_id TEXT PRIMARY KEY, status TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', paid REAL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS manual_prices (key TEXT PRIMARY KEY, price REAL NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS offer_checks (id INTEGER PRIMARY KEY AUTOINCREMENT, offer_id TEXT NOT NULL, ts REAL NOT NULL, ok INTEGER NOT NULL, price REAL, currency TEXT,
  availability TEXT, title TEXT, method TEXT, error TEXT);
CREATE INDEX IF NOT EXISTS ix_offer_checks ON offer_checks (offer_id, ts);
CREATE TABLE IF NOT EXISTS photos (option_id TEXT PRIMARY KEY, file TEXT NOT NULL, seller TEXT NOT NULL, source_url TEXT NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS guide_progress (step_id TEXT NOT NULL, item_id TEXT NOT NULL, done INTEGER NOT NULL, updated_at REAL NOT NULL, PRIMARY KEY (step_id, item_id));
CREATE TABLE IF NOT EXISTS guide_notes (step_id TEXT PRIMARY KEY, note TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS scripts (id TEXT PRIMARY KEY, name TEXT NOT NULL, code TEXT NOT NULL, updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS module_tests (module_id TEXT PRIMARY KEY, ts REAL NOT NULL, ok INTEGER NOT NULL, result TEXT NOT NULL);
"""


class Database:
    def __init__(self, path: Path | str):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA foreign_keys=ON")
            self._db.executescript(SCHEMA)
        if str(path) != ":memory:":
            Path(path).chmod(0o600)

    def run(self, sql: str, args: Iterable[Any] = ()) -> int:
        with self._lock:
            return self._db.execute(sql, tuple(args)).rowcount

    def all(self, sql: str, args: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, tuple(args)).fetchall()]

    def one(self, sql: str, args: Iterable[Any] = ()) -> dict[str, Any] | None:
        with self._lock:
            r = self._db.execute(sql, tuple(args)).fetchone()
            return dict(r) if r else None

    def get_setting(self, key: str, default: Any = None) -> Any:
        r = self.one("SELECT value FROM settings WHERE key = ?", (key,))
        return json.loads(r["value"]) if r else default

    def set_setting(self, key: str, value: Any) -> None:
        self.run("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value", (key, json.dumps(value, ensure_ascii=False)))

    def audit(self, event: str, detail: str = "", ip: str | None = None) -> None:
        self.run("INSERT INTO audit (ts, event, detail, ip) VALUES (?, ?, ?, ?)", (time.time(), event, detail, ip))

    def copy_to(self, file: Path) -> None:
        """Çalışırken tutarlı kopya alır."""
        out = sqlite3.connect(file)
        try:
            with self._lock:
                self._db.backup(out)
        finally:
            out.close()

    def columns(self) -> dict[str, list[str]]:
        """Tablolar ve sütunları."""
        names = [r["name"] for r in self.all("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        return {t: [c["name"] for c in self.all(f"PRAGMA table_info({t})")] for t in names}

    def replace(self, rows: dict[str, tuple[list[str], list[Any]]]) -> None:
        """Verilen tabloların içini değiştirir. Biri olmazsa hiçbiri değişmez."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                for table, (columns, data) in rows.items():
                    self._db.execute(f"DELETE FROM {table}")
                    self._db.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})", data)
                self._db.execute("COMMIT")
            except BaseException:
                self._db.execute("ROLLBACK")
                raise

    def close(self) -> None:
        with self._lock:
            self._db.close()
