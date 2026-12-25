"""Tezgâh komutları: kartları okuma, tek tek deneme ve kalibrasyon.

    python3 scripts/robot/bench.py durum
    python3 scripts/robot/bench.py motor sol_on 0.1 --sure 3 --bosta
    python3 scripts/robot/bench.py --sanal olc

ROS çalışmadan, doğrudan kartlarla konuşur. Rover hizmeti açıksa portlar doludur; önce hizmet durdurulur.
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from collections.abc import Callable
from typing import Any

from ..core.spec import SPEC, WHEEL_NAMES, WHEEL_RADIUS
from . import config as cfg
from . import link as ln
from . import protocol as p
from .rover import COUNTS, JOINT_INDEX, JOINTS, RANGES, Rover, attitude

RESET = {1: "enerji verildi", 3: "yazılım yeniden başlattı", 4: "yazılım hatası (panic)", 5: "kesme bekçisi", 6: "döngü takıldı (bekçi)", 7: "bekçi", 9: "gerilim düştü (brownout)"}
I2C = {p.Side.SOL: {0x40: "servo sürücü"}, p.Side.SAG: {0x28: "IMU", 0x29: "IMU (ADR ucu 3,3 V'ta)", 0x40: "akım ölçer"}}
FLAGS = {
    p.Flag.ESTOP: "durdurma kilitli",
    p.Flag.BUTTON: "acil durdurma düğmesi basılı",
    p.Flag.LIMITED: "akım sınırı devrede",
    p.Flag.STALL_FRONT: "ön teker sıkıştı",
    p.Flag.STALL_MIDDLE: "orta teker sıkıştı",
    p.Flag.STALL_REAR: "arka teker sıkıştı",
    p.Flag.LOW_BATTERY: "batarya boş",
    p.Flag.RADIO_STOP: "telsizden durduruldu",
    p.Flag.NO_CURRENT: "motor akımı yok: motor hattı enerjisiz ya da motor, enkoder veya akım ölçüm kablosu kopuk",
    p.Flag.ENCODER: "enkoder motorun tersine sayıyor: motorun iki ucu ya da enkoderin A ile B teli yer değiştirmiş",
}
WHEEL_TEXT = dict(zip(WHEEL_NAMES, ("sol ön", "sol orta", "sol arka", "sağ ön", "sağ orta", "sağ arka")))
RANGE_TEXT = {"on_sol": "ön sol", "on_sag": "ön sağ", "arka_sol": "arka sol", "arka_sag": "arka sağ"}


class Stop(Exception):
    """Komut yapılamadı. Metni kullanıcıya gösterilir, çıkış kodu 1 olur."""


def tr(v: float, digits: int = 2) -> str:
    return f"{v:.{digits}f}".replace(".", ",")


def number(text: str) -> float:
    """Ondalık ayırıcı olarak nokta da virgül de kabul edilir."""
    return float(text.replace(",", "."))


def signed(v: float) -> str:
    return tr(round(v, 1) + 0.0, 1) if v < 0.05 else "+" + tr(v, 1)


def flag_text(f: p.Flag) -> list[str]:
    return [t for k, t in FLAGS.items() if f & k]


def check(r: p.Result, what: str) -> None:
    if r != p.Result.OK:
        raise Stop(f"{what}: {r.text}")


# ---------------------------------------------------------------- okuma


def durum(links: list[ln.Link], notes: list[str], a: argparse.Namespace) -> int:
    problems = list(notes)
    seen: dict[p.Side, str] = {}
    for link in links:
        h = link.hello()
        if h is None or link.side is None:
            problems.append(f"{link.port}: kart susuyor")
            continue
        side = link.side
        if side in seen:
            problems.append(f"{link.port} ve {seen[side]} aynı yazılımı taşıyor ({side.label}). Birine öteki tarafın yazılımını yükleyin.")
        seen[side] = link.port
        print(f"{side.label.upper()} kart   {link.port}   yazılım {tr(h['firmware'] / 100)}   {h['uptime_ms'] / 1000:.0f} saniyedir açık   son açılış: {RESET.get(h['reset'], h['reset'])}")
        names = I2C[side]
        found = [x for x in h["i2c"] if x]
        print("  I²C       " + (", ".join(f"0x{x:02X} {names.get(x, 'tanınmayan aygıt')}" for x in found) or "aygıt yok"))
        for addr, name in names.items():
            if addr != 0x29 and addr not in found and not (addr == 0x28 and 0x29 in found):
                problems.append(f"{side.label.capitalize()} kartta 0x{addr:02X} ({name}) görünmüyor. SDA, SCL ve 3,3 V bağlantısına bakın.")
        dev = p.Device(h["devices"])
        if side == p.Side.SOL:
            print(f"  GNSS      {'konuşuyor' if dev & p.Device.GNSS else 'veri yok'}")
            if not dev & p.Device.GNSS:
                problems.append("GNSS alıcısından veri gelmiyor. Alıcının TX ucu sol kartın 47 numaralı pinine gitmeli.")
        else:
            print(f"  Telsiz    {'karşı taraf duyuldu' if dev & p.Device.RADIO else 'henüz bir şey duyulmadı (karşı taraf konuşmadıysa normal)'}")
        s = link.get("STATE", 1.0)
        for t in flag_text(p.Flag(s["flags"])) if s else ["durum verisi gelmiyor"]:
            print(f"  Uyarı     {t}")
        if link.errors:
            print(f"  Hat       {link.errors} bozuk çerçeve atıldı")
    for side in p.Side:
        if side not in seen:
            problems.append(f"{side.label.capitalize()} kart bulunamadı.")
    if problems:
        print("\nBakılacaklar:")
        for t in problems:
            print(f"  - {t}")
        return 1
    print("\nİki kart da tamam. Hiçbir çıkış açılmadı.")
    return 0


def olc(rover: Rover, a: argparse.Namespace) -> int:
    end = time.monotonic() + a.sure
    time.sleep(min(a.sure, 1.2))
    while True:
        lines = snapshot(rover)
        if a.izle:
            print("\x1b[2J\x1b[H", end="")
        print("\n".join(lines))
        if not a.izle or time.monotonic() > end and a.sure > 2:
            return 0
        time.sleep(0.25)


def snapshot(rover: Rover) -> list[str]:
    out = []
    b = rover.battery()
    out.append("Batarya      " + (f"{tr(b['voltage'])} V   {tr(b['current'])} A   harcanan {tr(b['energy_wh'])} Wh" if b else "veri yok"))
    imu = rover.imu()
    if imu:
        roll, pitch, yaw = attitude(imu["quat"])
        out.append(f"Eğim         yunuslama {signed(pitch)}° (burun yukarı artı)   yatma {signed(roll)}°   yön {yaw % 360:.0f}°")
        out.append("IMU ayarı    " + "   ".join(f"{k} {v}/3" for k, v in imu["calib"].items()))
    else:
        out.append("IMU          veri yok")
    for k, v in rover.ranges().items():
        out.append(f"Mesafe {RANGE_TEXT[k]:<9} " + ("veri yok" if v is None else "yankı yok (engel yok ya da 20 cm'den yakın)" if math.isinf(v) else f"{tr(v)} m"))
    fix = rover.gnss()
    if fix is None:
        out.append("GNSS         veri yok")
    elif fix.lat is None:
        out.append(f"GNSS         konum yok, {fix.satellites} uydu görülüyor")
    else:
        out.append(f"GNSS         {fix.lat:.6f}, {fix.lon:.6f}   {fix.satellites} uydu".replace(".", ","))
    for name, w, raw in zip(WHEEL_NAMES, rover.wheels_now(), _counts(rover)):
        out.append(f"Teker {WHEEL_TEXT[name]:<9} " + (f"sayım {raw}   {tr(w.speed * rover.config.wheel_radius)} m/s   {tr(w.current)} A" if w else "veri yok"))
    arm = rover.arm()
    if arm:
        live = [f"{i} {tr(arm['pos'][i], 1)}" for i in arm["active"]]
        out.append("Servolar     " + ("   ".join(live) if live else "sinyal verilmiyor"))
    for side, f in rover.flags().items():
        out += [f"Uyarı        {side.label} kart: {t}" for t in flag_text(f)]
    return out


def _counts(rover: Rover) -> list[int | None]:
    out: list[int | None] = []
    for side in p.Side:
        s = rover.boards[side].get("STATE") if side in rover.boards else None
        out += s["count"] if s else [None] * 3
    return out


# ---------------------------------------------------------------- motor ve kol


def ready(rover: Rover) -> None:
    """Sürüşten önce: iki kart da konuşuyor ve durdurma kilidi yok."""
    time.sleep(0.3)
    flags = rover.flags()
    for side in p.Side:
        if side not in flags:
            raise Stop(f"{side.label.capitalize()} kart konuşmuyor. Önce `durum` komutuyla bakın.")
    if any(f & p.Flag.BUTTON for f in flags.values()):
        raise Stop("Acil durdurma düğmesi basılı. Çevirip bırakın, sonra yeniden deneyin.")
    if rover.stopped():
        raise Stop("Durdurma kilitli. Nedenini giderdikten sonra kilidi açın: bench.py serbest")


def serbest(rover: Rover, a: argparse.Namespace) -> int:
    time.sleep(0.3)
    if not rover.stopped():
        print("Durdurma kilidi zaten açık.")
        return 0
    rover.estop(False)
    print("Durdurma kilidi açıldı. Motorlar yeni bir hareket komutuna kadar durur.")
    return 0


def motor(rover: Rover, a: argparse.Namespace) -> int:
    if not a.bosta:
        raise Stop("Teker havada mı? Rover'ı sehpaya alın, sonra komuta --bosta ekleyin.")
    if not 0 < abs(a.hiz) <= 0.3:
        raise Stop("Tek motor denemesinde hız en çok 0,3 m/s olabilir.")
    ready(rover)
    i = WHEEL_NAMES.index(a.teker)
    start = _counts(rover)[i] or 0
    target = [0.0] * 6
    target[i] = a.hiz / rover.config.wheel_radius
    end = time.monotonic() + a.sure
    seen: set[str] = set()
    speeds: list[float] = []
    shown = 0.0
    while time.monotonic() < end:
        rover.wheels(target)
        time.sleep(0.05)
        w = rover.wheels_now()[i]
        if w is None:
            raise Stop("Kart susuyor, motor 0,5 saniye içinde kendiliğinden durur.")
        speeds.append(w.speed * rover.config.wheel_radius)
        seen |= set(flag_text(rover.flags().get(p.Side(i // 3), p.Flag(0))))
        if time.monotonic() - shown > 0.5:
            shown = time.monotonic()
            print(f"  {tr(speeds[-1])} m/s   {tr(w.current)} A   PWM %{w.duty * 100:.0f}")
    rover.halt()
    time.sleep(0.6)
    delta = (_counts(rover)[i] or 0) - start
    seen.discard(FLAGS[p.Flag.LIMITED])
    if seen:
        raise Stop(f"{WHEEL_TEXT[a.teker].capitalize()} teker: " + "; ".join(sorted(seen)))
    half = speeds[len(speeds) // 2 :]
    mean = sum(half) / len(half)
    print(f"{WHEEL_TEXT[a.teker].capitalize()} teker {tr(mean)} m/s ile döndü, sayım {delta:+d} ({tr(delta / COUNTS)} tur).")
    print("Teker rover'ı ileri götürecek yöne döndüyse bağlantı doğrudur." if a.hiz > 0 else "Teker geri yönde dönmüş olmalı.")
    return 0


def servo(rover: Rover, a: argparse.Namespace) -> int:
    j = JOINTS[JOINT_INDEX[a.eklem]]
    unit = "mm" if "claw" in j else "°"
    pos = (2 * j["claw"]["y0"] if "claw" in j else j["center"]) if a.konum == "orta" else number(a.konum)
    ready(rover)
    check(rover.joint(a.eklem, pos), f"{j['name']} {tr(pos, 1)}{unit}")
    print(f"{j['name']} {tr(pos, 1)}{unit} konumuna gidiyor")
    try:
        settle(rover, a.eklem)
        if a.tut:
            input("Yerinde tutuluyor. Bırakmak için Enter'a basın. ")
        else:
            time.sleep(2)
    finally:
        rover.release([a.eklem])
    print("Servo bırakıldı.")
    return 0


def settle(rover: Rover, joint: str, limit: float = 15) -> None:
    end = time.monotonic() + limit
    time.sleep(0.15)
    while time.monotonic() < end:
        arm = rover.arm()
        if rover.stopped():
            raise Stop("Durdurma devreye girdi.")
        if arm and joint not in arm["moving"]:
            return
        time.sleep(0.05)
    raise Stop("Eklem hedefe zamanında varmadı.")


def sifir(rover: Rover, a: argparse.Namespace) -> int:
    left = rover.board(p.Side.SOL)
    i = JOINT_INDEX[a.eklem]
    old = left.request("GET", "SETTINGS")["zero"][i]
    new = 0.0 if a.sil else old + number(a.derece)
    check(left.ask("SET", key=p.Key.ZERO, index=i, value=new), "Sıfır düzeltmesi")
    print(f"{JOINTS[i]['name']} sıfır düzeltmesi {tr(old, 1)}° iken {tr(new, 1)}° oldu ve karta kaydedildi.")
    return 0


def yon(rover: Rover, a: argparse.Namespace) -> int:
    value = 1.0 if a.yon == "ters" else 0.0
    if a.neyin in JOINT_INDEX:
        check(rover.board(p.Side.SOL).ask("SET", key=p.Key.INVERT, index=JOINT_INDEX[a.neyin], value=value), "Yön ayarı")
        name = JOINTS[JOINT_INDEX[a.neyin]]["name"]
    else:
        i = WHEEL_NAMES.index(a.neyin)
        check(rover.board(p.Side(i // 3)).ask("SET", key=p.Key.WHEEL, index=i % 3 + (3 if a.enkoder else 0), value=value), "Yön ayarı (teker dururken yapılır)")
        name = f"{WHEEL_TEXT[a.neyin].capitalize()} {'enkoder' if a.enkoder else 'motor'}"
    print(f"{name} yönü {'ters çevrildi' if value else 'normale döndü'} ve karta kaydedildi.")
    return 0


def matkap(rover: Rover, a: argparse.Namespace) -> int:
    if not 0 < a.yuzde <= 40:
        raise Stop("Tezgâhta matkap en çok %40 güçle çalıştırılır.")
    if not 0 < a.sure <= 10:
        raise Stop("Süre en çok 10 saniye olabilir.")
    ready(rover)
    try:
        check(rover.output("matkap", a.yuzde), "Matkap")
        end = time.monotonic() + a.sure
        while time.monotonic() < end:
            time.sleep(0.5)
            b = rover.battery()
            print(f"  toplam akım {tr(b['current'])} A" if b else "  akım ölçümü yok")
            if rover.stopped():
                raise Stop("Durdurma devreye girdi.")
    finally:
        rover.output("matkap", 0)
    print("Matkap durdu.")
    return 0


def karusel(rover: Rover, a: argparse.Namespace) -> int:
    if not 1 <= a.tup <= 6:
        raise Stop("Tüp numarası 1 ile 6 arasındadır.")
    ready(rover)
    check(rover.joint("karusel", tube_angle(a.tup)), "Karusel")
    settle(rover, "karusel")
    time.sleep(0.3)
    rover.release(["karusel"])
    print(f"{a.tup} numaralı tüp bırakma noktasında.")
    return 0


def tube_angle(tube: int) -> float:
    """k numaralı tüpü öne getiren karusel açısı."""
    angle = (tube - 1) * 60.0
    return angle - 360 if angle > 180 else angle


def isik(rover: Rover, a: argparse.Namespace) -> int:
    if not 0 <= a.yuzde <= 100:
        raise Stop("Yüzde 0 ile 100 arasında olmalı.")
    check(rover.output("isik", a.yuzde), "Işık")
    print("Işık kapandı." if a.yuzde == 0 else f"Işık %{a.yuzde}. Kapatmak için: isik 0")
    return 0


# ---------------------------------------------------------------- kalibrasyon


def kalibre(rover: Rover, a: argparse.Namespace) -> int:
    return {"gerilim": _scale, "akim": _scale, "odometri": _odometri, "donus": _donus, "imu": _imu}[a.tur](rover, a)


def _scale(rover: Rover, a: argparse.Namespace) -> int:
    if a.deger is None:
        raise Stop(f"Ölçü aletinin gösterdiği değeri yazın: kalibre {a.tur} {'12.34' if a.tur == 'gerilim' else '0.85'}")
    true = number(a.deger)
    volts = a.tur == "gerilim"
    right = rover.board(p.Side.SAG)
    end = time.monotonic() + 2
    samples = []
    while time.monotonic() < end:
        time.sleep(0.1)
        if b := rover.battery():
            samples.append(b["voltage" if volts else "current"])
    if not samples:
        raise Stop("Akım ölçerden veri gelmiyor. `durum` komutunda sağ kartta 0x40 görünmeli.")
    seen = sum(samples) / len(samples)
    unit = "V" if volts else "A"
    if abs(seen) < (1 if volts else 0.1):
        raise Stop(f"Kart {tr(seen)} {unit} okuyor, bu değerle ayar yapılamaz. Şönt ve ölçüm tellerine bakın.")
    key, name = (p.Key.VOLT_SCALE, "volt_scale") if volts else (p.Key.AMP_SCALE, "amp_scale")
    old = right.request("GET", "SETTINGS")[name]
    new = old * true / seen
    r = right.ask("SET", key=key, index=0, value=new)
    if r == p.Result.BAD_VALUE:
        raise Stop(f"Kart {tr(seen)} {unit} okurken siz {tr(true)} {unit} yazdınız. Fark ayarla kapatılamayacak kadar büyük, bağlantıya bakın.")
    check(r, "Ayar")
    print(f"Kart {tr(seen)} {unit} okuyordu, ölçü aleti {tr(true)} {unit}. Çarpan {tr(new, 4)} olarak karta kaydedildi.")
    return 0


def confirm(a: argparse.Namespace, text: str) -> None:
    print(text)
    if not a.onay and input("Başlamak için ONAY yazın: ").strip() != "ONAY":
        raise Stop("Onay verilmedi, rover sürülmedi.")


def _travel(rover: Rover) -> tuple[float, float]:
    """Sol ve sağ tekerlerin ortalama açısı (rad)."""
    w = rover.wheels_now()
    if any(x is None for x in w):
        raise Stop("Kart susuyor, sürüş kesildi.")
    return sum(x.angle for x in w[:3]) / 3, sum(x.angle for x in w[3:]) / 3  # type: ignore[union-attr]


def _drive(rover: Rover, v: float, w: float, done: Callable[[], bool], limit: float) -> None:
    end = time.monotonic() + limit
    try:
        while not done():
            if rover.stopped():
                raise Stop("Durdurma devreye girdi, ölçüm geçersiz.")
            if time.monotonic() > end:
                raise Stop("Rover beklenen sürede hedefe varmadı. Tekerler dönüyor mu?")
            rover.drive(v, w)
            time.sleep(0.02)
    finally:
        rover.halt()
        time.sleep(1.0)


def _odometri(rover: Rover, a: argparse.Namespace) -> int:
    old = rover.config.wheel_radius
    if a.olculen is not None:
        true = number(a.olculen)
        # İkinci komut, sürülen yolun 2 m sanıldığını bilir; yarıçap aynı oranda düzelir
        new = old * true / 2.0
        if abs(new / WHEEL_RADIUS - 1) > 0.15:
            raise Stop(f"Ölçülen {tr(true)} m, 2 m'den çok farklı. Rover düz mü gitti, tekerler patinaj yaptı mı? Ayar değişmedi.")
        path = cfg.update("wheel_radius", round(new, 5))
        print(f"Teker yarıçapı {tr(old * 1000, 1)} mm iken {tr(new * 1000, 1)} mm oldu: {path}")
        return 0
    ready(rover)
    confirm(a, "Rover 2 m ileri gidecek. Önünde en az 3 m boş yer olsun, başlangıcı yere işaretleyin.")
    l0, r0 = _travel(rover)

    def gone() -> float:
        l, r = _travel(rover)
        return ((l - l0) + (r - r0)) / 2 * old

    # Frenleme yolu kadar önce bırakılır, 2 m'yi en az aşar
    _drive(rover, 0.2, 0.0, lambda: gone() >= 1.98, 30)
    d = gone()
    print(f"Tekerlere göre {tr(d)} m gidildi.")
    if abs(d - 2) > 0.02:
        print("Sonucu 2 m'ye oranlayın: yazacağınız değer = ölçtüğünüz yol × 2 / " + tr(d, 3))
    print("Gerçek yolu şerit metreyle ölçüp yazın:  bench.py kalibre odometri --olculen 1.97")
    return 0


def _donus(rover: Rover, a: argparse.Namespace) -> int:
    ready(rover)
    if not rover.imu():
        raise Stop("IMU'dan veri gelmiyor, dönüş ölçülemez.")
    confirm(a, f"Rover olduğu yerde {a.tur_sayisi} tur dönecek. Çevresinde 1 m boş yer olsun.")
    yaw = [attitude(rover.imu()["quat"])[2], 0.0]  # son açı, toplam
    l0, r0 = _travel(rover)

    def turned() -> bool:
        imu = rover.imu()
        if imu is None:
            raise Stop("IMU sustu, ölçüm geçersiz.")
        now = attitude(imu["quat"])[2]
        yaw[1] += (now - yaw[0] + 180) % 360 - 180
        yaw[0] = now
        return yaw[1] >= 360 * a.tur_sayisi

    _drive(rover, 0.0, 0.5, turned, 60 + 25 * a.tur_sayisi)
    turned()
    l, r = _travel(rover)
    diff = ((r - r0) - (l - l0)) * rover.config.wheel_radius
    new = diff / math.radians(yaw[1])
    print(f"IMU {tr(yaw[1] / 360)} tur, tekerler arası yol farkı {tr(diff)} m.")
    track = SPEC["geometry"]["track"]
    if not 0.8 * track <= new <= 2.5 * track:
        raise Stop(f"Etkin iz genişliği {tr(new, 3)} m çıktı, bu olası değil. IMU'nun yönüne ve tekerlerin dönüşüne bakın. Ayar değişmedi.")
    path = cfg.update("track_effective", round(new, 4))
    print(f"Etkin iz genişliği {tr(rover.config.track_effective, 3)} m iken {tr(new, 3)} m oldu (gerçek iz {tr(track)} m): {path}")
    return 0


def _imu(rover: Rover, a: argparse.Namespace) -> int:
    """Kalibrasyon düzeyini gösterir, tamamlanınca kart kendisi kaydeder."""
    right = rover.board(p.Side.SAG)
    print("Jiroskop: hareketsiz bekletin. İvme: altı yüzüne kısa süre yatırın. Pusula: havada sekiz çizin.")
    end = time.monotonic() + a.sure
    last = None
    while time.monotonic() < end:
        time.sleep(0.2)
        imu = rover.imu()
        c = imu["calib"] if imu else None
        if c != last:
            last = c
            print("  " + ("   ".join(f"{k} {v}/3" for k, v in c.items()) if c else "veri yok"))
        if c and min(c.values()) == 3:
            time.sleep(0.5)
            saved = right.request("GET", "SETTINGS")["imu_saved"]
            print("Tamam. " + ("Değerler karta kaydedildi, sonraki açılışta yüklenir." if saved else "Kaydedilmesi için rover'ı yerinde tutun."))
            return 0
    raise Stop("Süre doldu, kalibrasyon tamamlanmadı. Daha uzun süre için --sure 300 ekleyin.")


# ---------------------------------------------------------------- giriş


def parser() -> argparse.ArgumentParser:
    a = argparse.ArgumentParser(prog="bench.py", description="Rover kartlarını dener ve kalibre eder.")
    a.add_argument("--port", action="append", metavar="YOL", help="kart portu, iki kart için iki kez yazılır (varsayılan: bütün /dev/ttyACM*)")
    a.add_argument("--sanal", action="store_true", help="gerçek kart yerine çalışan sanal karta bağlanır (scripts/robot/sanal_kart.py)")
    s = a.add_subparsers(dest="komut", required=True, metavar="KOMUT")

    def cmd(name: str, run: Callable[..., int], text: str) -> argparse.ArgumentParser:
        q = s.add_parser(name, help=text, description=text)
        q.set_defaults(run=run)
        return q

    cmd("durum", durum, "Kartları ve gördükleri aygıtları listeler. Çıkış açmaz.")
    q = cmd("olc", olc, "Her sensörün son ölçümünü yazar.")
    q.add_argument("--izle", action="store_true", help="sürekli yeniler, Ctrl+C ile çıkılır")
    q.add_argument("--sure", type=number, default=1.2, metavar="S")
    cmd("serbest", serbest, "Durdurma kilidini açar.")
    q = cmd("motor", motor, "Tek tekeri boşta döndürür.")
    q.add_argument("teker", choices=WHEEL_NAMES)
    q.add_argument("hiz", type=number, help="m/s, eksi geri")
    q.add_argument("--sure", type=number, default=3.0, metavar="S")
    q.add_argument("--bosta", action="store_true", help="tekerin havada olduğunu onaylar")
    q = cmd("servo", servo, "Tek eklemi sürer, 2 saniye sonra bırakır.")
    q.add_argument("eklem", choices=list(JOINT_INDEX))
    q.add_argument("konum", help="derece (tutucuda mm) ya da orta")
    q.add_argument("--tut", action="store_true", help="Enter'a basılana kadar bırakmaz")
    q = cmd("sifir", sifir, "Eklem sıfırını düzeltir: ölçülen açı eksi istenen açı.")
    q.add_argument("eklem", choices=list(JOINT_INDEX))
    q.add_argument("derece", nargs="?", default="0")
    q.add_argument("--sil", action="store_true", help="düzeltmeyi sıfırlar")
    q = cmd("yon", yon, "Ters dönen servonun, motorun ya da enkoderin yönünü çevirir.")
    q.add_argument("neyin", choices=[*JOINT_INDEX, *WHEEL_NAMES])
    q.add_argument("yon", choices=["ters", "duz"])
    q.add_argument("--enkoder", action="store_true", help="motorun değil enkoderin yönü")
    q = cmd("matkap", matkap, "Matkabı kısa süre çalıştırır.")
    q.add_argument("yuzde", type=int)
    q.add_argument("--sure", type=number, default=3.0, metavar="S")
    q = cmd("karusel", karusel, "Numaralı tüpü bırakma noktasına getirir.")
    q.add_argument("tup", type=int)
    q = cmd("isik", isik, "Işığı ayarlar.")
    q.add_argument("yuzde", type=int)
    q = cmd("kalibre", kalibre, "Ölçüm ayarlarını düzeltir.")
    q.add_argument("tur", choices=["gerilim", "akim", "odometri", "donus", "imu"])
    q.add_argument("deger", nargs="?", help="ölçü aletinin gösterdiği değer")
    q.add_argument("--olculen", metavar="M", help="odometri sürüşünde şerit metreyle ölçülen yol")
    q.add_argument("--tur-sayisi", type=int, default=5, metavar="N")
    q.add_argument("--sure", type=number, default=120.0, metavar="S")
    q.add_argument("--onay", action="store_true", help="sürüşten önce soru sormaz")
    return a


#: Çıkış açmayan komutlar kartlara hız komutu da göndermez
SILENT = {"durum", "olc", "sifir", "yon"}


def main(argv: list[str] | None = None) -> int:
    a = parser().parse_args(argv)
    rover: Rover | None = None
    links: list[ln.Link] = []
    try:
        conf = cfg.load()
        if a.sanal:
            from .virtual import PORTS

            a.port = PORTS
        links, notes = ln.find(a.port or conf.boards or None)
        if not links and not notes:
            raise Stop("Kart bulunamadı (/dev/ttyACM*). USB kablosunun UART yazan girişe takılı ve veri taşıyan türden olduğuna bakın.")
        if a.komut == "durum":
            return durum(links, notes, a)
        if notes and not links:
            raise Stop("\n".join(notes))
        for n in notes:
            print(n, file=sys.stderr)
        rover = Rover(links, conf, beat=a.komut not in SILENT)
        return a.run(rover, a)
    except (Stop, ln.LinkError, ValueError) as e:
        print(f"Yapılamadı. {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nDurduruldu.")
        return 130
    finally:
        if rover:
            rover.halt()
            rover.close()
        else:
            for link in links:
                link.close()


if __name__ == "__main__":
    sys.exit(main())
