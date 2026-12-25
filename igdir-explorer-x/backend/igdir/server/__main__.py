"""Platform sunucusunu başlatır.

    python -m igdir.server                          yalnız bu bilgisayardan açılır: http://127.0.0.1:8000
    python -m igdir.server --adres 0.0.0.0          aynı ağdaki bilgisayarlardan da açılır
    python -m igdir.server --sertifika s.pem --anahtar a.pem   HTTPS ile
"""

from __future__ import annotations

import argparse
import errno
import socket
import sys
from pathlib import Path

import psutil
import uvicorn


def own_addresses() -> list[str]:
    """Bu bilgisayarın ağdaki IPv4 adresleri."""
    up = {name for name, s in psutil.net_if_stats().items() if s.isup}
    return [a.address for name, all_ in psutil.net_if_addrs().items() if name in up for a in all_ if a.family == socket.AF_INET and not a.address.startswith(("127.", "169.254."))]


def listen(host: str, port: int) -> socket.socket:
    s = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM)
    if sys.platform != "win32":  # Windows'ta bu seçenek dolu kapıyı paylaştırır
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((host, port))
    except OSError as e:
        s.close()
        if e.errno == errno.EADDRINUSE:
            sys.exit(f"{port} numaralı kapıyı başka bir program kullanıyor. Platform zaten açık olabilir. Başka bir kapı için: --kapi {port + 1}")
        sys.exit(f"{host}:{port} dinlenemedi: {e.strerror}")
    return s


class Server(uvicorn.Server):
    """Sayfa gerçekten açılabilir olunca adresi yazar."""

    lines: list[str] = []

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self.started:
            print("\n".join(self.lines), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m igdir.server", description="İĞDIR-EXPLORER X sunucusu")
    ap.add_argument("--adres", default="127.0.0.1", help="dinlenecek adres (varsayılan: %(default)s, ağa açmak için 0.0.0.0)")
    ap.add_argument("--kapi", type=int, default=8000, help="kapı (varsayılan: %(default)s)")
    ap.add_argument("--sertifika", type=Path, help="HTTPS sertifikası (PEM)")
    ap.add_argument("--anahtar", type=Path, help="sertifikanın anahtarı (PEM)")
    args = ap.parse_args()
    if bool(args.sertifika) != bool(args.anahtar):
        ap.error("--sertifika ve --anahtar birlikte verilir")
    for f in (args.sertifika, args.anahtar):
        if f and not f.is_file():
            ap.error(f"dosya bulunamadı: {f}")

    everywhere = args.adres in ("0.0.0.0", "::")
    scheme = "https" if args.sertifika else "http"
    hosts = ["localhost", *own_addresses()] if everywhere else [args.adres]
    lines = [f"Platform hazır: {scheme}://{hosts[0]}:{args.kapi}"]
    lines += [f"Aynı ağdan      : {scheme}://{h}:{args.kapi}" for h in hosts[1:]]
    if scheme == "http" and args.adres not in ("127.0.0.1", "::1", "localhost"):
        lines.append("Uyarı: bağlantı şifrelenmiyor, parola ağda açık gider. README'deki HTTPS bölümüne bakın.")
    if Path("/.dockerenv").exists():  # kapsayıcının kendi adresleri dışarıdan açılmaz
        lines = ["Platform hazır."]

    sock = listen(args.adres, args.kapi)
    # Vekil sunucunun başlıkları uvicorn'da kapalıdır, uygulama bunları yalnız IGDIR_TRUST_PROXY açıkken okur
    config = uvicorn.Config(
        "igdir.server.main:app", log_level="warning", access_log=False, proxy_headers=False, server_header=False, timeout_graceful_shutdown=5,
        ssl_certfile=args.sertifika, ssl_keyfile=args.anahtar,
    )
    server = Server(config)
    server.lines = lines
    server.run(sockets=[sock])
    if not server.started:
        sys.exit(1)


if __name__ == "__main__":
    main()
