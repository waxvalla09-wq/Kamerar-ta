#!/usr/bin/env python3
"""İĞDIR-EXPLORER X: kurulum, başlatma ve denetim komutları.

    python3 yonet.py kur                  paketleri kurar, arayüzü derler, ilk parolayı sorar
    python3 yonet.py baslat               platformu başlatır: http://127.0.0.1:8000
    python3 yonet.py baslat --ag          aynı ağdaki bilgisayarlardan da açılır

    python3 yonet.py sahte-rover          ROS 2 kurmadan canlı kipi denemek için küçük bir rover taklidi
    python3 yonet.py dene [modül...]      yazılım modüllerini sanal simülasyonda dener
    python3 yonet.py parola               parolayı değiştirir, bütün oturumları kapatır
    python3 yonet.py parola-ozeti         IGDIR_ADMIN_PASSWORD_HASH için özet üretir
    python3 yonet.py geri-yukle yedek.db  Sistem sayfasından indirilen yedeği geri yükler

    python3 yonet.py web-yayinla          web sürümünü Firebase'de kendi projesine yayınlar, öteki projelere dokunmaz
    python3 yonet.py web-yayinla --parola sitenin giriş parolasını da değiştirir
    python3 yonet.py web-yayinla --cikis  bu bilgisayardaki Google girişini siler
    python3 yonet.py web-derle            web sürümünü yayınlamadan derler

    python3 yonet.py gelistir             kod değişince yenilenen sunucu ve arayüz: http://127.0.0.1:5173
    python3 yonet.py test [--tarayici]    birim testleri, istenirse tarayıcı testleri

Windows'ta "python3" yerine "py" yazın. Bir komutun seçenekleri: python3 yonet.py KOMUT --help
"""

import getpass
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACK, FRONT, ENV = ROOT / "backend", ROOT / "frontend", ROOT / ".env"
WINDOWS = os.name == "nt"
VENV = BACK / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
MIN_PYTHON, MIN_NODE = (3, 12), (22, 22)
ME = "py yonet.py" if WINDOWS else "python3 yonet.py"


def say(text):
    print(f"\n{text}" if WINDOWS or not sys.stdout.isatty() else f"\n\033[1m{text}\033[0m", flush=True)


def fail(text):
    sys.exit(f"\n{text}")


def run(cmd, cwd, **env):
    """Komutu çalıştırır, çıkış kodunu döndürür. Ctrl+C çocuk programa da gider, kapanması beklenir."""
    # Windows'ta metin dosyaları varsayılan olarak UTF-8 okunmaz
    p = subprocess.Popen([str(c) for c in cmd], cwd=str(cwd), env={**os.environ, "PYTHONUTF8": "1", **env})
    while True:
        try:
            return p.wait()
        except KeyboardInterrupt:
            pass


def become(cmd, cwd):
    """Komutu bu sürecin yerine çalıştırır: durdurma sinyalleri aracısız ulaşır. Windows'ta karşılığı yoktur."""
    if WINDOWS:
        return run(cmd, cwd)
    os.chdir(cwd)
    os.execve(str(cmd[0]), [str(c) for c in cmd], {**os.environ, "PYTHONUTF8": "1"})


def need(code, what):
    if code:
        fail(f"{what} (çıkış kodu {code}). Yukarıdaki iletiye bakın, sonra komutu yeniden çalıştırın.")


def version(path):
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"(\d+)\.(\d+)", out)
    return (int(m[1]), int(m[2])) if m else None


def npm():
    node, path = shutil.which("node"), shutil.which("npm")
    have = version(node) if node else None
    if not have or not path or have < MIN_NODE:
        found = f"Bu bilgisayarda {have[0]}.{have[1]} var." if have else "Bu bilgisayarda bulunamadı."
        fail(f"Arayüzü derlemek için Node.js {MIN_NODE[0]}.{MIN_NODE[1]} ya da yenisi gerekir. {found}\nhttps://nodejs.org adresinden kurup bu komutu yeniden çalıştırın.")
    return path


def ready():
    if not PYTHON.exists():
        fail(f"Platform henüz kurulmamış. Önce: {ME} kur")
    return PYTHON


# ---------------------------------------------------------------------- kurulum


def make_venv():
    uv = shutil.which("uv")
    if PYTHON.exists() and (version(PYTHON) or (0, 0)) >= MIN_PYTHON:
        pass
    elif uv:
        need(run([uv, "venv", "--clear", "--python", f">={MIN_PYTHON[0]}.{MIN_PYTHON[1]}", VENV], BACK), "Sanal ortam oluşturulamadı")
    elif sys.version_info >= MIN_PYTHON:
        if run([sys.executable, "-m", "venv", "--clear", VENV], BACK):
            fail("Sanal ortam oluşturulamadı." + ("\nUbuntu ve Debian'da önce: sudo apt install python3-venv" if sys.platform == "linux" else ""))
    else:
        have = ".".join(map(str, sys.version_info[:2]))
        fail(f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} ya da yenisi gerekir, bu {have}.\nhttps://www.python.org/downloads adresinden kurun. uv kuruluysa doğru sürümü kendisi indirir: https://docs.astral.sh/uv")
    pip = [uv, "pip", "install", "--python", PYTHON] if uv else [PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--quiet"]
    need(run([*pip, "-r", "requirements.txt", "-e", "."], BACK, PYTHONWARNINGS="ignore"), "Python paketleri kurulamadı")


def first_password():
    """`.env` dosyasını oluşturur. Parola ekrana, komut satırına ve kabuk geçmişine yazılmaz."""
    if ENV.exists():
        print(f"  {ENV.name} zaten var, değiştirilmedi.")
        return
    text = (ROOT / ".env.example").read_text("utf-8")
    password = ""
    if sys.stdin.isatty():
        print("  İlk giriş için bir parola belirleyin: en az 10 karakter. Yazdığınız görünmez.")
        while not password:
            first = getpass.getpass("  Parola: ")
            if len(first) < 10:
                print("  En az 10 karakter olmalı.")
            elif re.search(r"['\\\r\n]", first):
                print("  Kurulum parolasında tek tırnak ve ters bölü kullanmayın. Sonradan Sistem sayfasından istediğinizi seçebilirsiniz.")
            elif getpass.getpass("  Yeniden: ") != first:
                print("  İki yazım aynı değil.")
            else:
                password = first
    # Dosya baştan yalnız bu kullanıcıya açık oluşturulur
    with os.fdopen(os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(re.sub(r"(?m)^IGDIR_ADMIN_PASSWORD=.*$", lambda m: f"IGDIR_ADMIN_PASSWORD='{password}'" if password else m[0], text))
    print(f"  Ayarlar {ENV} dosyasına yazıldı." if password else f"  {ENV} oluşturuldu. IGDIR_ADMIN_PASSWORD satırına ilk parolayı yazın.")


def setup(args):
    n = npm()
    say("1/3 Python paketleri")
    make_venv()
    say("2/3 Arayüz")
    need(run([n, "ci", "--no-audit", "--no-fund"], FRONT), "Arayüz paketleri kurulamadı")
    need(run([n, "run", "build"], FRONT), "Arayüz derlenemedi")
    say("3/3 Ayar dosyası")
    first_password()
    say(f"Kurulum bitti. Başlatmak için: {ME} baslat")


# ---------------------------------------------------------------------- çalıştırma


def start(args):
    python = ready()
    if not (FRONT / "dist/index.html").exists():
        fail(f"Arayüz derlenmemiş. Önce: {ME} kur")
    if "--ag" in args:
        args = ["--adres", "0.0.0.0", *(a for a in args if a != "--ag")]
    return become([python, "-m", "igdir.server", *args], BACK)


def develop(args):
    python, n = ready(), npm()
    if not (FRONT / "node_modules").exists():
        need(run([n, "ci", "--no-audit", "--no-fund"], FRONT), "Arayüz paketleri kurulamadı")
    server = subprocess.Popen([str(python), "-m", "uvicorn", "igdir.server.main:app", "--reload", "--reload-dir", "igdir", "--log-level", "warning"], cwd=str(BACK), env={**os.environ, "PYTHONUTF8": "1"})
    try:
        return run([n, "run", "dev"], FRONT)
    finally:
        server.terminate()
        server.wait()


def web_tools():
    """Web sürümü yalnız Node.js ister, sunucunun kurulu olması gerekmez."""
    n = npm()
    if not (FRONT / "node_modules").exists():
        say("Arayüz paketleri")
        need(run([n, "ci", "--no-audit", "--no-fund"], FRONT), "Arayüz paketleri kurulamadı")
    return n


def web_build(args):
    need(run([web_tools(), "run", "build:web"], FRONT), "Web sürümü derlenemedi")


def web_publish(args):
    if not {"--giris", "--cikis"} & set(args):
        web_build([])
    else:
        web_tools()
    return run([shutil.which("node"), "web/publish.mjs", *args], FRONT)


def test(args):
    python, n = ready(), npm()
    steps = [
        ("Arka uç", [python, "-m", "pytest", "-n", "auto"], BACK),
        ("Arayüzün tipleri", [n, "run", "typecheck"], FRONT),
        ("Arayüzün birim testleri", [n, "test"], FRONT),
    ]
    if "--tarayici" in args:
        steps += [("Tarayıcı testleri", [n, "run", "e2e"], FRONT), ("Web sürümünün tarayıcı testleri", [n, "run", "e2e:web"], FRONT)]
    failed = []
    for name, cmd, cwd in steps:
        say(name)
        # Her test süreci tek çekirdek kullansın, yoksa çekirdek sayısı kadar süreç birbirini yavaşlatır
        if run(cmd, cwd, OMP_NUM_THREADS="1"):
            failed.append(name)
    if failed:
        fail("Geçmeyen: " + ", ".join(failed))
    say("Bütün testler geçti." if "--tarayici" in args else f"Birim testleri geçti. Tarayıcı testleri için: {ME} test --tarayici")


def module(*name):
    return lambda args: become([ready(), "-m", *name, *args], Path.cwd() if name[-1] == "restore" else BACK)


COMMANDS = {
    "kur": setup,
    "baslat": start,
    "gelistir": develop,
    "test": test,
    "sahte-rover": module("igdir.robot.fake"),
    "dene": module("igdir.software.run"),
    "parola": module("igdir.cli", "set-password"),
    "parola-ozeti": module("igdir.cli", "hash-password"),
    "geri-yukle": module("igdir.cli", "restore"),
    "web-derle": web_build,
    "web-yayinla": web_publish,
}


def main():
    cmd, *args = sys.argv[1:] or ["--help"]
    if cmd in ("-h", "--help", "yardim"):
        print(__doc__.strip())
        return 0
    if cmd not in COMMANDS:
        fail(f"Böyle bir komut yok: {cmd}\nKomutlar: {', '.join(COMMANDS)}")
    if args and args[0] in ("-h", "--help") and cmd in ("kur", "gelistir", "test", "web-derle", "web-yayinla"):
        print("\n".join(line for line in __doc__.splitlines() if f"yonet.py {cmd}" in line))
        return 0
    return COMMANDS[cmd](args) or 0


if __name__ == "__main__":
    sys.exit(main())
