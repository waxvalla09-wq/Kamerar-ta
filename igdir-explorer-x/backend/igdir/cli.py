"""Yönetim komutları. Kısa yolları: python3 yonet.py parola, parola-ozeti, geri-yukle.

    python -m igdir.cli set-password      Parolayı değiştirir, bütün oturumları kapatır
    python -m igdir.cli hash-password     IGDIR_ADMIN_PASSWORD_HASH için Argon2id hash üretir
    python -m igdir.cli restore yedek.db  Sistem sayfasından indirilen yedeği geri yükler

Parola komut satırı bağımsız değişkeni olarak alınmaz: kabuk geçmişine düşmemesi için gizli sorulur.
"""

from __future__ import annotations

import argparse
import getpass
import sys
import time
from pathlib import Path

from .server.config import get_settings
from .server.db import Database
from .server.security import MIN_LENGTH, AuthService
from .server.system import restore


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
    back = sub.add_parser("restore", help="İndirilen yedeği geri yükle")
    back.add_argument("file", type=Path)
    args = ap.parse_args()

    settings = get_settings()
    db = Database(settings.data_dir / "igdir.db")
    if args.cmd == "restore":
        old = settings.data_dir / f"igdir-{time.strftime('%Y%m%d-%H%M%S')}.onceki.db"
        db.copy_to(old)
        old.chmod(0o600)
        try:
            rows = restore(db, args.file)
        except ValueError as e:
            old.unlink()
            sys.exit(str(e))
        db.audit("restore_cli", args.file.name)
        db.close()
        print(f"Yedek geri yüklendi: {rows['missions']} görev, {rows['scripts']} betik. Önceki veri: {old}")
        print("Sunucu açıksa yeniden başlatın. Parola ve oturumlar değişmedi.")
        return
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
