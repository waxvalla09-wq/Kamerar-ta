"""Yazılım mimarisi."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from ...core.text import number
from ...robot import protocol
from .. import art
from ..blocks import Block, bullets, code, h, note, p, table
from ..source import Source, day

ROOT = Path(__file__).resolve().parents[4]
WHERE = {"rover": "Rover", "platform": "Platform", "her yer": "İkisi de", "geliştirme": "Geliştirme"}

PACKAGES = [
    ["igdir_base", "Motor, sensör ve batarya. Komut önceliği, teker odometrisi, tanılama."],
    ["igdir_arm", "Kol eylem sunucusu: numune al, tüpe bırak, katlan."],
    ["igdir_vision", "Kamera yayını, stereo derinlik, nesne algılama, numune taşının yeri."],
    ["igdir_merak5", "Görev düğümü: karar, sürüş, hizalanma, numune, dönüş."],
    ["igdir_bringup", "Açılış dosyaları, Nav2, SLAM ve konum ayarları."],
    ["igdir_description", "Rover'ın URDF modeli. Ölçü dosyasından üretilir."],
    ["igdir_gazebo", "Deneme alanı ve Mars benzeri dünya."],
    ["igdir_interfaces", "`CollectSample` eylemi."],
    ["igdir_core", "Python çekirdeğinin ROS paketi olarak görünen hâli."],
]

TOPICS = [
    ["/scan", "LaserScan", "Süzülmüş LiDAR taraması, 10 Hz"],
    ["/stereo/scan", "LaserScan", "LiDAR düzleminin altındaki engeller"],
    ["/odometry/filtered", "Odometry", "Teker ve IMU birleşimi"],
    ["/map", "OccupancyGrid", "SLAM ya da kayıtlı harita"],
    ["/robot/pose", "PoseStamped", "Haritadaki yer"],
    ["/battery_state", "BatteryState", "Gerilim, akım, doluluk"],
    ["/joint_states", "JointState", "Teker ve kol açıları"],
    ["/detections", "String (JSON)", "Kaya ve numune kutuları"],
    ["/merak5/decision", "String (JSON)", "Karar, puanlar ve gerekçe"],
    ["/mission/status", "String (JSON)", "Görevin durumu"],
    ["/cmd_vel", "Twist", "Operatörün sürüş komutu, önceliklidir"],
    ["/cmd_vel_auto", "Twist", "Navigasyonun sürüş komutu"],
    ["/goal_pose", "PoseStamped", "Haritada seçilen hedef"],
    ["/estop_request", "Bool", "Acil durdurma"],
]

AREAS = [
    ("backend/igdir/core", "*.py", "Karar, planlama, simülasyon, kol, enerji, görüntü"),
    ("backend/igdir/robot", "*.py", "Kart protokolü, odometri, görev akışı, sanal kart"),
    ("backend/igdir/server", "*.py", "Web sunucusu, oturum, köprü, malzeme"),
    ("backend/igdir/software", "*.py", "Modül denemeleri, betik çalıştırıcı"),
    ("backend/igdir/docs", "*.py", "Belgeler ve PDF"),
    ("ros2_ws/src", "*.py", "ROS 2 düğümleri ve açılış dosyaları"),
    ("firmware/igdir_esp32", "*.[ch]*", "ESP32-S3 yazılımı (C++)"),
    ("frontend/src", "*.ts*", "Arayüz (TypeScript, React)"),
    ("backend/tests", "*.py", "Sunucu ve çekirdek testleri"),
    ("frontend/e2e", "*.ts", "Tarayıcı testleri"),
]


def code_rows() -> list[list[str]]:
    """Klasörlerdeki satır sayısı. Kaynak bu kurulumda yoksa satır yazılmaz."""
    rows = []
    for folder, pattern, text in AREAS:
        base = ROOT / folder
        files = [f for f in base.rglob(pattern) if f.is_file() and not {"node_modules", "__pycache__", "build", "managed_components", "out", ".pio"} & set(f.relative_to(base).parts)] if base.is_dir() else []
        if files:
            lines = sum(f.read_text("utf-8", "ignore").count("\n") for f in files)
            rows.append([f"`{folder}`", text, str(len(files)), number(lines)])
    return rows


def installed(dist: str) -> str:
    try:
        return version(dist)
    except PackageNotFoundError:
        return "kurulu değil"


def deps(s: Source) -> list[list[str]]:
    seen: dict[str, dict[str, Any]] = {}
    for m in s.software["modules"]:
        for d in m["deps"]:
            seen.setdefault(d["name"], d)
    rows = [[f"`{d['name']}`", d["need"], WHERE.get(d["where"], d["where"]), installed(d["dist"]) if d["dist"] else "Ubuntu / ROS paketi"] for d in seen.values()]
    return sorted(rows, key=lambda r: (r[2], r[0]))


def message_rows() -> list[list[str]]:
    return [[str(m.id), f"`{m.name}`", "karta" if m.id < 128 else "karttan", f"{m.size} bayt" if not m.raw else "değişken", m.doc] for m in protocol.MESSAGES]


def module_state(s: Source, id: str) -> str:
    r = s.modules.get(id)
    if not r:
        return "Bu kurulumda denenmedi"
    return f"{r['passed']} / {r['total']} denetim, {day(r['ts'])}"


def build(s: Source) -> list[Block | None]:
    mods = s.software["modules"]
    layers = {q["id"]: q["name"] for q in s.software["layers"]}
    out: list[Block | None] = [
        h("Yaklaşım"),
        p("Rover'ın hesapları tek bir Python paketindedir: `igdir.core`. Simülasyon, rover'daki ROS 2 düğümleri, testler ve betikler aynı kodu çağırır. Simülasyonda denenen karar, gerçek rover'da çalışan karardır."),
        bullets([
            "Ölçüler ve sınırlar tek dosyadadır (`rover_spec.json`). 3B model, URDF, simülasyon ve kart yazılımı oradan okur.",
            "Simülasyon sunucuda çalışır, arayüz yalnız gösterir. Gerçek rover aynı mesaj biçimini doldurduğu için ekranlar iki kipte ortaktır.",
            "Çekirdek yalnız numpy ve scipy ister, ROS ve web sunucusu olmadan çalışır ve test edilir.",
            "Kart protokolünün mesaj tablosu tek yerdedir. C++ başlık dosyaları ondan üretilir.",
        ]),
        art.stack(s.software["layers"], mods),
        h("Modüller"),
        table(["Modül", "Katman", "Görevi", "Son deneme"], [[m["name"], layers[m["layer"]], m["purpose"], module_state(s, m["id"])] for m in mods], widths=[16, 12, 47, 25]),
    ]
    for m in mods:
        out += [h(m["name"], 3), bullets(m["how"])]
    out += [
        h("ROS 2 paketleri"),
        p("Rover'da Ubuntu 24.04 ve ROS 2 Jazzy çalışır. Aynı düğümler gerçek donanımla, sanal kartla ve Gazebo ile açılır, fark tek bir ayardır (`kaynak`)."),
        table(["Paket", "İçeriği"], [[f"`{a}`", b] for a, b in PACKAGES], widths=[25, 75]),
        h("Başlıca konular"),
        table(["Konu", "Tür", "İçerik"], [[f"`{a}`", b, c] for a, b, c in TOPICS], widths=[27, 23, 50]),
        h("Kart yazılımı"),
        p("İki ESP32-S3 aynı yazılımı çalıştırır, sol ve sağ kart ayrı derlenir. Karar veren çekirdek donanımdan bağımsız C++ ile yazıldı, bilgisayarda derlenip test edilir."),
        art.frame(),
        table(["Kod", "Mesaj", "Yön", "Yük", "Açıklama"], message_rows(), "rllrl", widths=[7, 16, 11, 13, 53]),
        bullets([
            "Teker hız döngüsü kartta döner. Hız komutu 0,5 saniye yenilenmezse kart kendisi durur.",
            "Kart 500 ms komut almazsa, acil durdurma basılırsa ya da batarya alt sınırın altında kalırsa tekerleri kilitler.",
            "Servo açısı ve hızı kartta da sınırlanır.",
        ]),
        h("Platform sunucusu"),
        p("FastAPI sunucusu simülasyonu 20 Hz ile yürütür ya da rosbridge üzerinden gelen konuları okur. Durum WebSocket ile, komutlar REST ile gider. Kayıtlar SQLite dosyasındadır: görevler, keşif hafızası, malzeme seçimi, kılavuz işaretleri, denetim kaydı."),
        h("Arayüz"),
        p("Arayüz React ve TypeScript ile yazıldı. 3B sahneler Three.js ile çizilir, rover modeli koddan üretilir ve GLB ya da STL olarak indirilebilir. Kamera merkezi aynı sahneyi üç kameranın gözünden çizer."),
        h("Klasörler"),
    ]
    rows = code_rows()
    out.append(table(["Klasör", "İçeriği", "Dosya", "Satır"], rows, "llrr", widths=[27, 47, 11, 15]) if rows else p("Kaynak kodu bu kurulumda bulunmuyor."))
    out += [
        h("Bağımlılıklar"),
        table(["Paket", "Ne için", "Nerede", "Bu kurulumdaki sürüm"], deps(s), widths=[31, 33, 14, 22]),
        h("Denemek"),
        p("Modüllerin sanal denemesi Yazılım merkezi sayfasından ya da uçbirimden çalışır. Birim testleri ayrıdır."),
        code("cd backend\nuv run python -m igdir.software.run        # bütün modüller\nuv run python -m igdir.software.run nav2   # tek modül\nuv run pytest                              # birim testleri"),
        note("Betik çalıştırıcı kazayla dosya silmeyi, ağa çıkmayı ve sonsuz döngüyü önler. Kötü niyetli koda karşı bir koruma değildir, yalnız kendi betiklerinizi çalıştırın.", "warning", "Betikler"),
    ]
    return out
