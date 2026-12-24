"""Yönetim komutları.

    python -m igdir.cli set-password      Parolayı değiştirir, bütün oturumları kapatır
    python -m igdir.cli hash-password     IGDIR_ADMIN_PASSWORD_HASH için Argon2id hash üretir

Parola komut satırı bağımsız değişkeni olarak alınmaz: kabuk geçmişine düşmemesi için gizli sorulur.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from .server.config import get_settings
from .server.db import Database
from .server.security import MIN_LENGTH, AuthService


def ask() -> str:
    first = getpass.getpass("Yeni parola: ") if sys.stdin.isatty() else sys.stdin.readline().rstrip("\n")
    if len(first) < MIN_LENGTH:
        sys.exit(f"Parola en az {MIN_LENGTH} karakter olmalı.")
    if sys.stdin.isatty() and getpass.getpass("Yeni parola (tekrar): ") != first:
        sys.exit("Parolalar aynı değil.")
    return first


def main() -> None:
    ap = argparse.ArgumentParser(prog="igdir", description="İĞDIR-EXPLORER X yönetim komutları")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("set-password", help="Parolayı değiştir ve bütün oturumları kapat")
    sub.add_parser("hash-password", help="Ortam değişkeni için Argon2id hash üret")
    args = ap.parse_args()

    settings = get_settings()
    db = Database(settings.data_dir / "igdir.db")
    auth = AuthService(db, settings)
    password = ask()
    if args.cmd == "hash-password":
        print(auth.hasher.hash(password))
    elif settings.admin_password_hash:
        sys.exit("Parola IGDIR_ADMIN_PASSWORD_HASH ile yönetiliyor. Bu değeri .env dosyasından değiştirin.")
    else:
        auth.reset_password(password)
        print("Parola değiştirildi. Açık oturumların hepsi kapatıldı.")
    db.close()


if __name__ == "__main__":
    main()
