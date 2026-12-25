"""Sensör işleme: LiDAR, ultrasonik, stereo derinlik, teker odometrisi, GNSS satırları ve kart protokolü."""

from __future__ import annotations

import math
import random
import time

import numpy as np

from ...core import field
from ...core.sensors import LIDAR_RANGE, LIDAR_RAYS, corridor_clearance, ultrasonic
from ...core.spec import TRACK, WHEEL_RADIUS
from ...core.text import num
from ...docs import blocks as b
from ...robot import nmea, protocol
from ...robot.odometry import Odometry
from ..report import Report
from .. import scenes

ANGLES = -math.pi + np.arange(LIDAR_RAYS) * math.tau / LIDAR_RAYS


def _platform_scan(x: float, y: float, yaw: float, rng: np.random.Generator) -> np.ndarray:
    """Platformun kullandığı biçimde tarama: 240 ışın, rover'ın ortasından ölçülür."""
    r = field.ranges(x, y, ANGLES + yaw) + rng.normal(0, 0.015, LIDAR_RAYS)
    return np.clip(r, 0.0, LIDAR_RANGE)


def run(r: Report) -> None:
    rng = np.random.default_rng(2)

    r.step("LiDAR ve ultrasonik: engel uzaklığı")
    face = field.BOXES[0][0] - field.BOXES[0][2] / 2  # birinci kutunun rover'a bakan yüzü
    want = np.linspace(0.5, 2.8, 24)
    got = [corridor_clearance(_platform_scan(face - d, field.BOXES[0][1], 0.0, rng), 0.37)[0] for d in want]
    err = np.abs(np.array(got) - want)
    r.check("LiDAR, öndeki engelin uzaklığında en büyük hata", float(err.max()) * 100, "cm", most=8.0, digits=1, note="0,5 - 2,8 m arası 24 uzaklık, ölçüm gürültüsü 1,5 cm.")
    sonar = []
    for d in want[want < 2.4]:
        s = ultrasonic(_platform_scan(face - d, field.BOXES[0][1], 0.0, rng))
        sonar.append(min(s["on_sol"], s["on_sag"]) + 0.295 - d)  # sensör gövdenin önündedir
    r.check("Ultrasonik, aynı engelde en büyük hata", float(np.abs(sonar).max()) * 100, "cm", most=8.0, digits=1)

    r.step("Stereo kamera: alçak kutunun derinliği")
    _stereo(r)

    r.step("Teker odometrisi: 5 m düz yol ve yerinde bir tam tur")
    o = Odometry(WHEEL_RADIUS, TRACK)
    count = math.tau / 6533  # enkoderin bir sayımı
    at = [0.0, 0.0]
    for k in range(1000):
        at = [at[0] + 0.005 / WHEEL_RADIUS] * 2
        spun = [round(a / count) * count for a in at]
        o.update([spun[0]] * 3 + [spun[1]] * 3, 0.02)
    r.check("Teker odometrisi, 5 m yolda hata", abs(o.x - 4.995) * 1000, "mm", most=5.0, digits=2, note="Tekerlerin kaymadığı durumda hesabın kendi hatası. İlk ölçüm başlangıç sayıldığı için yol 4,995 m'dir.")
    turn, last = 0.0, 0.0
    at = [at[0]] * 2
    for k in range(1000):
        d = math.tau / 1000 * TRACK / 2 / WHEEL_RADIUS
        at = [at[0] - d, at[1] + d]
        spun = [round(a / count) * count for a in at]
        # Bir teker boşa dönse de sonuç değişmemeli
        o.update([spun[0], spun[0] * 1.4, spun[0]] + [spun[1]] * 3, 0.02)
        turn += math.remainder(o.yaw - last, math.tau)
        last = o.yaw
    r.check("Teker odometrisi, tam turda hata", abs(math.degrees(turn) - 360), "°", most=0.5, note="Sol orta teker bilerek patinaj yaptırıldı.")

    r.step("GNSS satırları")
    fix = nmea.Fix()
    lat, lon = field.SPEC["site"]["lat"], field.SPEC["site"]["lon"]
    line = _gga(lat, lon)
    read = nmea.update(fix, line)
    off = math.hypot((fix.lat or 0) - lat, (fix.lon or 0) - lon) * 111_320
    r.check("GNSS satırından okunan yerin hatası", off if read else math.inf, "m", most=0.2, digits=3)
    broken = sum(nmea.update(nmea.Fix(), line[:i] + chr((ord(line[i]) - 32) % 94 + 33) + line[i + 1 :]) for i in range(1, len(line) - 3))
    r.verify("Bozuk GNSS satırlarının hepsi reddedildi", broken == 0, f"{len(line) - 4} satır")

    r.step("Kart protokolü: 4000 çerçeve, yüzde onu bozuk")
    _protocol(r)
    r.summary = f"Engel uzaklığı {num(float(err.max()) * 100, 0)} cm içinde ölçüldü, bozuk kart mesajlarının hiçbiri işlenmedi."


def _stereo(r: Report) -> None:
    try:
        from ...robot.depth import BINS, Calibration, Stereo, cloud, scan
    except ImportError as e:
        r.skip("Stereo derinlik", f"{e.name} paketi kurulu değil.")
        return
    f, (w, h) = scenes.FOCAL, scenes.SIZE
    k = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]])
    base = field.SPEC["geometry"]["stereo"]["baseline"]
    eyes = [Calibration(w, h, k, np.zeros(5), np.eye(3), np.hstack([k, np.array([[-f * q], [0], [0]])])) for q in (0.0, base)]
    s = Stereo(*eyes)
    rows, slow = [], []
    for box in (1.2, 1.6, 2.0, 2.4, 2.8):
        pair = scenes.eye_view(-base / 2, box), scenes.eye_view(base / 2, box)
        t0 = time.perf_counter()
        d = s.depth(*pair)
        points = cloud(d, s.f, s.c)
        m = scenes.optical_to_body(forward=0.2)
        ring = scan(points @ m[:3, :3].T + m[:3, 3])
        slow.append((time.perf_counter() - t0) * 1000)
        ahead = ring[BINS // 2 - 4 : BINS // 2 + 4]
        ahead = ahead[np.isfinite(ahead)]
        rows.append((box, float(np.median(ahead)) - 0.2 if len(ahead) else math.nan))
    err = {a: abs(a - c) * 100 for a, c in rows}
    r.check("Stereo kamera, 2 m'deki alçak kutuda hata", err[2.0], "cm", most=10.0, digits=1, note="Kutu 40 cm yüksekliğindedir, LiDAR onu göremez.")
    r.check("Stereo kamera, 2,8 m'ye kadar en büyük hata", max(err.values()) if all(map(math.isfinite, err.values())) else math.inf, "cm", most=20.0, digits=1, note="Derinlik hatası uzaklığın karesiyle büyür. Yanılma yakına doğrudur, rover erken durur.")
    r.check("Stereo derinlik hesabı", float(np.median(slow)), "ms", most=250.0, digits=0, note="Bu bilgisayarda, tek çekirdekte. Rover'da saniyede 5 kare işlenir.")
    r.add(
        b.lines("Stereo kameranın ölçtüğü uzaklık", [b.series("Gerçek", [(a, a) for a, _ in rows], color=0, dash=True), b.series("Ölçülen", rows, color=1)], "Kutunun gerçek uzaklığı (m)", "Ölçülen (m)"),
    )


def _gga(lat: float, lon: float) -> str:
    def part(v: float, width: int) -> str:
        d = int(abs(v))
        return f"{d:0{width}d}{(abs(v) - d) * 60:08.5f}"

    body = f"GPGGA,101530.00,{part(lat, 2)},N,{part(lon, 3)},E,1,09,0.9,851.0,M,20.0,M,,"
    return f"${body}*{nmea.checksum(body):02X}"


def _protocol(r: Report) -> None:
    rnd = random.Random(7)
    limits = {"u8": (0, 255), "i8": (-128, 127), "u16": (0, 65535), "i16": (-32768, 32767), "u32": (0, 2**32 - 1), "i32": (-(2**31), 2**31 - 1)}
    kinds = [m for m in protocol.MESSAGES if not m.raw]
    stream, good = bytearray(), []
    for n in range(4000):
        m = rnd.choice(kinds)
        values = {}
        for name, kind, count, _ in m.fields:
            v = [rnd.randint(*limits[kind]) if kind != "f32" else float(rnd.randint(-999, 999)) for _ in range(count)]
            values[name] = v if count > 1 else v[0]
        raw = bytearray(protocol.encode(m.name, n & 255, payload=m.pack(**values)))
        if n % 10 == 9:  # tek bit bozulur, bayt düşer ya da araya bayt girer
            i = rnd.randrange(len(raw) - 1)
            how = rnd.randrange(3)
            if how == 0:
                raw[i] ^= 1 << rnd.randrange(8)
            elif how == 1:
                del raw[i]
            else:
                raw.insert(i, rnd.randrange(1, 256))
        else:
            good.append((m.name, n & 255, values))
        stream += raw
    d = protocol.Decoder()
    t0 = time.perf_counter()
    out = []
    for i in range(0, len(stream), 97):  # seri porttan parça parça gelir
        out += d.feed(bytes(stream[i : i + 97]))
    took = time.perf_counter() - t0
    seen = [(f.name, f.seq, f.data) for f in out]
    # Bozuk çerçeve komşusunu da götürebilir (araya giren sıfır), ama hiçbir zaman yanlış veri olarak geçmemeli
    k = false = 0
    for item in seen:
        try:
            k = good.index(item, k, k + 40) + 1
        except ValueError:
            false += 1
    r.check("Bozuk olup da doğru sanılan çerçeve", false, "", most=0, digits=0, note="4000 çerçevenin 400'ünde bit, eksik bayt ya da fazla bayt hatası var. Denetim CRC-16 ile yapılır.")
    r.check("Sağlam çerçevelerden okunan", 100 * (len(seen) - false) / len(good), "%", least=99.5, digits=1)
    r.info("Protokol çözücünün hızı", len(stream) / took / (protocol.BAUD / 10), "kat", digits=0, note="Seri hattın taşıyabildiği hıza göre.")
