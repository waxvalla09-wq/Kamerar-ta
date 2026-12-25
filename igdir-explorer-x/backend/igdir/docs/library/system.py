"""Sistem mimarisi."""

from __future__ import annotations

from ...core.text import num
from .. import art
from ..blocks import Block, bullets, h, note, p, table
from ..source import Source
from .common import honest

LINKS = [
    ["Tarayıcı", "Sunucu", "HTTP ve WebSocket", "Durum saniyede 20 kez, harita, rota ve komutlar"],
    ["Sunucu", "Rover bilgisayarı", "Wi-Fi, rosbridge, port 9090", "ROS 2 konuları JSON olarak"],
    ["Sunucu", "Sağ ESP32-S3", "433 MHz LoRa telsiz", "Durum özeti ve durdurma komutu. Wi-Fi'dan bağımsızdır."],
    ["Rover bilgisayarı", "İki ESP32-S3", "USB seri, 921600 baud", "Teker hızı, servo açısı, 50 Hz motor durumu"],
    ["Rover bilgisayarı", "LiDAR", "USB seri, 460800 baud", "360° tarama, 10 Hz"],
    ["Rover bilgisayarı", "Ön, direk ve kol kamerası", "USB, MJPEG", "Kareler sıkıştırılmış hâliyle"],
    ["Sol ESP32-S3", "Servo sürücü PCA9685", "I²C, 0x40", "Kol, direk ve karusel açıları"],
    ["Sağ ESP32-S3", "IMU ve akım ölçer", "I²C, 0x28 ve 0x40", "Yön, dönüş hızı, gerilim, akım"],
    ["Sol ESP32-S3", "GNSS alıcısı", "UART, NMEA", "Konum"],
    ["ESP32-S3", "Motor sürücüler", "PWM 20 kHz", "Teker başına bir kanal"],
]

SAFETY = [
    ["Acil durdurma düğmesi", "Basılınca ya da teli kopunca", "Röle motor ve servo gücünü keser, bilgisayar açık kalır", "Donanım, denenmedi"],
    ["Kart süre aşımı", "0,5 saniye komut gelmezse", "Tekerler 1 m/s² ile yavaşlayıp durur", "Birim testi"],
    ["Yazılımsal durdurma", "Ekrandan, telsizden ya da rover'dan", "Hız sıfırlanır, kilit açılana kadar hareket yok", "0,18 s, sanal kart"],
    ["Çarpışma denetçisi", "Öndeki bölgeye engel girince", "Ham sensör verisiyle durdurur, haritaya bakmaz", "0,1 - 0,2 s, Gazebo"],
    ["Operatör önceliği", "Operatör sürüş tuşuna basınca", "Otonom hedef iptal edilir", "0,26 s, Gazebo"],
    ["Bağlantı denetimi", "Platform 5 saniye susarsa", "Otonom sürüş kesilir, kendiliğinden başlamaz", "4,7 s, Gazebo"],
    ["Eğim sınırı", "Gövde 25° eğilince", "Otonom sürüş kesilir", "Birim testi"],
    ["Kilitlenen motor", "Teker 5 saniye dönemezse", "O tekerin akımı kesilir", "Birim testi"],
    ["Batarya alt sınırı", "9,9 V altında 5 saniye kalırsa", "Tekerler durdurulur", "Birim testi"],
]


def build(s: Source) -> list[Block | None]:
    return [
        h("Genel bakış"),
        p("Sistem üç katmandan oluşur. **Platform** operatörün bilgisayarında çalışır ve tarayıcıdan kullanılır. **Rover bilgisayarı** algılama, yol bulma ve kararı yürütür. **Kontrol kartları** motorları ve sensörleri yönetir."),
        p("Karar motoru rover'ın üzerindedir. Platformla bağlantı kopsa bile rover güvenli biçimde durur, durum özeti telsizden gelmeye devam eder."),
        art.system("Kesikli oklar yedek telsiz hattıdır."),
        honest(s),
        h("Bağlantılar"),
        table(["Nereden", "Nereye", "Hat", "Ne taşır"], LINKS, widths=[19, 23, 25, 33]),
        p("Seri hattaki her çerçevede tür, sıra numarası ve CRC-16 bulunur. Bozulan çerçeve atılır, ölçüm sayılmaz. Mesaj tablosu tek dosyada tanımlıdır, kart yazılımının karşılığı ondan üretilir."),
        h("Komut yolu"),
        p("Otonom hedef MERAK-5'ten ya da operatörden gelir. Komut motora ulaşmadan önce ivme sınırından, çarpışma denetiminden ve öncelik seçiminden geçer."),
        art.drive_chain(),
        bullets([
            f"Hız en çok {num(s.spec['limits']['max_speed'], 1)} m/s, dönüş {num(s.spec['limits']['max_yaw_rate'], 1)} rad/s, ivme {num(s.spec['limits']['max_accel'], 1)} m/s².",
            "Öncelik sırası: acil durdurma, operatör, otonom sürüş.",
            "Rover skid-steer döner: bir yandaki üç teker aynı hızda, iki yan farklı hızda sürülür.",
        ]),
        h("Güç"),
        p("Acil durdurma yalnız hareket eden kısmın gücünü keser. Bilgisayar, kartlar ve sensörler röleden önce beslendiği için durdurmadan sonra da ölçüm gelir."),
        art.power(s.wiring, "Akımlar bağlantı planından hesaplanır. Ayrıntısı Elektronik şema belgesindedir."),
        h("Güvenlik katmanları"),
        p("Durdurma yolları birbirinden bağımsızdır. Biri çalışmazsa öteki devrededir."),
        table(["Katman", "Ne zaman", "Ne yapar", "Kanıt"], SAFETY, widths=[21, 25, 33, 21]),
        h("Çalışma kipleri"),
        table(["Kip", "Veri nereden gelir", "Ekranda nasıl görünür"], [
            ["Demo", "Sunucudaki simülasyon", "DEMO / SIMULATION, amber taramalı bant"],
            ["Canlı, sanal kart", "Rover yazılımı, bilgisayarda çalışan kart yazılımı", "SANAL KART, amber taramalı bant"],
            ["Canlı, Gazebo", "Rover yazılımı, Gazebo'daki rover", "GAZEBO SİMÜLASYONU, amber taramalı bant"],
            ["Canlı, donanım", "Gerçek rover", "CANLI DONANIM, turkuaz bant"],
        ], widths=[22, 43, 35]),
        p("Canlı kipte gelmeyen ölçümün yeri boş kalır, \"veri yok\" yazar. Kaynağını bildirmeyen bir rover bağlanırsa ekran bunu da yazar."),
        h("Platformun güvenliği"),
        bullets([
            "Parola sunucuda doğrulanır ve Argon2id özetiyle saklanır. Tarayıcıya gönderilen dosyalarda parola bulunmaz.",
            "Oturum 30 dakika hareketsizlikte, en geç 12 saatte biter. Beş yanlış denemeden sonra giriş süreli kilitlenir.",
            "Donanıma hareket komutu göndermek kapalı gelir. Sunucu ayarıyla açılır ve operatör her seferinde ayrıca onaylar. Acil durdurma onay istemez.",
            "Girişler, parola değişikliği ve hareket izni denetim kaydına yazılır.",
        ]),
        note("rosbridge parola istemez. Rover yalnız kendi kapalı ağında çalıştırılmalı, 9090 portu internete açılmamalıdır.", "warning", "Ağ"),
        h("Nerede ne çalışır"),
        table(["Bilgisayar", "Çalışan", "Gerekli yazılım"], [
            ["Operatörün bilgisayarı", "Platform sunucusu ve arayüz", "Python 3.11 ya da üstü, güncel bir tarayıcı"],
            ["Rover, Raspberry Pi 5", "ROS 2 düğümleri, SLAM, Nav2, MERAK-5, rosbridge", "Ubuntu Server 24.04, ROS 2 Jazzy"],
            ["Rover, iki ESP32-S3", "Teker hız döngüsü, servo, sensör okuma, süre aşımı", "Kart yazılımı (C++, PlatformIO ya da ESP-IDF)"],
        ], widths=[24, 40, 36]),
    ]
