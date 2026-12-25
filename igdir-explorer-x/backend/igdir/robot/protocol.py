"""Rover bilgisayarı ile iki ESP32 kartı arasındaki ikili haberleşme.

Çerçeve:  COBS( tür u8 | sıra u8 | yük | CRC-16 ) 0x00

Sıfır baytı yalnızca çerçeve sonunda bulunur. Kart açılırken ya da kablo takılırken gelen bozuk baytlar bu
sayede ilk sıfırda atılır. CRC tutmayan çerçeve işlenmez.

Mesaj tablosu tek yerde, burada tanımlıdır. ESP32 yazılımının `messages.h` dosyası bu tablodan üretilir
(`scripts/firmware_config.py`), iki taraf birbirinden ayrı düşemez.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from enum import IntEnum, IntFlag
from typing import Any, Iterator

VERSION = 1
BAUD = 921_600
#: Bir çerçevedeki en büyük yük
MAX_PAYLOAD = 120

_CODES = {"u8": "B", "i8": "b", "u16": "H", "i16": "h", "u32": "I", "i32": "i", "f32": "f"}


@dataclass(frozen=True)
class Message:
    name: str
    id: int
    fields: tuple[tuple[str, str, int, str], ...] = ()  # (ad, tür, adet, açıklama)
    raw: bool = False  # yük alanlara ayrılmaz: metin ya da bayt dizisi
    doc: str = ""

    @property
    def format(self) -> str:
        return "<" + "".join((str(n) if n > 1 else "") + _CODES[t] for _, t, n, _ in self.fields)

    @property
    def size(self) -> int:
        return struct.calcsize(self.format)

    def pack(self, **values: Any) -> bytes:
        flat: list[Any] = []
        for name, _, n, _ in self.fields:
            v = values.pop(name)
            flat.extend(v) if n > 1 else flat.append(v)
        if values:
            raise TypeError(f"{self.name}: bilinmeyen alan {', '.join(values)}")
        return struct.pack(self.format, *flat)

    def unpack(self, payload: bytes) -> dict[str, Any]:
        if len(payload) != self.size:
            raise ValueError(f"{self.name}: {self.size} bayt beklenirken {len(payload)} geldi")
        flat = struct.unpack(self.format, payload)
        out: dict[str, Any] = {}
        k = 0
        for name, _, n, _ in self.fields:
            out[name] = flat[k] if n == 1 else list(flat[k : k + n])
            k += n
        return out


def _m(name: str, id: int, doc: str, *fields: tuple, raw: bool = False) -> Message:
    return Message(name, id, tuple((f[0], f[1], f[2] if len(f) > 3 else 1, f[-1]) for f in fields), raw, doc)


JOINT_COUNT = 9

MESSAGES: tuple[Message, ...] = (
    # Bilgisayardan karta
    _m("HELLO_REQ", 0x01, "Kart kendini tanıtsın, I2C hattını tarasın."),
    _m("DRIVE", 0x02, "Üç tekerin hedef hızı. En geç 0,5 saniyede bir yenilenmelidir.",
       ("speed", "i16", 3, "ön, orta, arka; mrad/s, rover ileri giderken artı"), ("battery_mv", "u16", "bilinen batarya gerilimi, 0 bilinmiyor")),
    _m("JOINT", 0x03, "Tek eklemi sürer.", ("joint", "u8", "eklem sırası"), ("pos", "i16", "0,01 derece, tutucuda 0,01 mm"), ("speed", "u16", "0,01 birim/s, 0 varsayılan")),
    _m("JOINTS", 0x04, "Seçilen eklemleri aynı anda varacak hızlarla sürer.", ("mask", "u16", "eklem bitleri"), ("pos", "i16", JOINT_COUNT, "JOINT ile aynı birim")),
    _m("RELEASE", 0x05, "Eklemlerin servo sinyalini keser, servolar boşa çıkar.", ("mask", "u16", "eklem bitleri")),
    _m("OUTPUT", 0x06, "Işık ya da matkap gücü.", ("channel", "u8", "PCA9685 kanalı"), ("percent", "u8", "0-100")),
    _m("ESTOP", 0x07, "Yazılım acil durdurması.", ("active", "u8", "1 durdur, 0 serbest bırak")),
    _m("SET", 0x08, "Kalıcı ayar yazar.", ("key", "u8", "Key"), ("index", "u8", "eklem ya da teker sırası, gerekmiyorsa 0"), ("value", "f32", "yeni değer")),
    _m("GET", 0x09, "Kalıcı ayarları ister."),
    _m("RADIO_TX", 0x0A, "Telsize gönderilecek baytlar (sağ kart).", raw=True),
    # Karttan bilgisayara
    _m("HELLO", 0x81, "Kart kimliği.", ("proto", "u8", "protokol sürümü"), ("side", "u8", "0 sol, 1 sağ"), ("firmware", "u16", "yazılım sürümü x100"),
       ("uptime_ms", "u32", "açılıştan beri"), ("reset", "u8", "esp_reset_reason"), ("devices", "u8", "Device bitleri"), ("i2c", "u8", 6, "hatta görülen adresler, 0 boş")),
    _m("STATE", 0x82, "Motor durumu, 50 Hz.", ("t_ms", "u32", "kart saati"), ("count", "i32", 3, "enkoder sayımı"), ("speed", "i16", 3, "mrad/s"), ("current", "i16", 3, "mA"),
       ("duty", "i8", 3, "yüzde"), ("flags", "u16", "Flag bitleri")),
    _m("IMU", 0x83, "BNO055, 50 Hz (sağ kart).", ("t_ms", "u32", "kart saati"), ("quat", "i16", 4, "w x y z, 1/16384"), ("gyro", "i16", 3, "1/16 derece/s"), ("accel", "i16", 3, "yerçekimsiz, 1/100 m/s2"),
       ("calib", "u8", "sistem, jiroskop, ivme, pusula; ikişer bit"), ("temp", "i8", "derece")),
    _m("POWER", 0x84, "INA226, 10 Hz (sağ kart).", ("mv", "u16", "batarya gerilimi"), ("ma", "i32", "toplam akım, boşalma artı"), ("mwh", "u32", "açılıştan beri çekilen enerji")),
    _m("RANGE", 0x85, "Ultrasonik, 10 Hz.", ("mm", "u16", 2, "sol, sağ; 0 yankı yok")),
    _m("SERVO", 0x86, "Eklem konumları, 20 Hz (sol kart). Servolar konum bildirmez, bunlar gönderilen komuttur.", ("pos", "i16", JOINT_COUNT, "0,01 derece / 0,01 mm"),
       ("active", "u16", "sinyal verilen eklemler"), ("moving", "u16", "hareket eden eklemler"), ("light", "u8", "yüzde"), ("drill", "u8", "yüzde")),
    _m("GNSS", 0x87, "Alıcıdan gelen bir NMEA satırı (sol kart).", raw=True),
    _m("RADIO_RX", 0x88, "Telsizden gelen baytlar (sağ kart).", raw=True),
    _m("ACK", 0x89, "Komutun sonucu.", ("cmd", "u8", "mesaj türü"), ("seq", "u8", "komutun sırası"), ("code", "u8", "Result")),
    _m("LOG", 0x8A, "Karttan metin.", raw=True),
    _m("SETTINGS", 0x8B, "Kalıcı ayarlar.", ("volt_scale", "f32", "gerilim çarpanı"), ("amp_scale", "f32", "akım çarpanı"), ("zero", "f32", JOINT_COUNT, "eklem sıfır düzeltmesi"),
       ("invert", "u16", "ters dönen servolar"), ("wheels", "u8", "yönü çevrilen motorlar (bit 0-2) ve enkoderler (bit 3-5)"), ("imu_saved", "u8", "IMU kalibrasyonu kayıtlı mı")),
)
BY_NAME = {m.name: m for m in MESSAGES}
BY_ID = {m.id: m for m in MESSAGES}


class Side(IntEnum):
    SOL = 0
    SAG = 1

    @property
    def label(self) -> str:
        return ("sol", "sağ")[self]


class Flag(IntFlag):
    ESTOP = 1  # yazılım durdurması ya da basılmış düğmeden kalan kilit
    BUTTON = 2  # acil durdurma düğmesi şu an basılı (sol kart)
    TIMEOUT = 4  # bilgisayardan komut gelmiyor
    LIMITED = 8  # akım sınırı devrede
    STALL_FRONT = 16  # teker zorlandığı hâlde dönmüyor, motoru kesildi
    STALL_MIDDLE = 32
    STALL_REAR = 64
    LOW_BATTERY = 128  # gerilim alt sınırın altında, motorlar kesildi
    RADIO_STOP = 256  # durdurma telsizden geldi
    NO_CURRENT = 512  # gerilim uygulanıyor ama akım yok: motor hattı enerjisiz ya da motor, enkoder, ölçüm kablosu kopuk
    ENCODER = 1024  # enkoder gerilimin tersine sayıyor: motorun iki ucu ya da A ile B yer değiştirmiş


class Device(IntFlag):
    SERVO_DRIVER = 1
    IMU = 2
    POWER_METER = 4
    GNSS = 8
    RADIO = 16


class Result(IntEnum):
    OK = 0
    UNKNOWN = 1
    BAD_LENGTH = 2
    LIMIT = 3
    ESTOP = 4
    WRONG_SIDE = 5
    NO_DEVICE = 6
    BAD_VALUE = 7

    @property
    def text(self) -> str:
        return (
            "tamam", "kart bu komutu tanımıyor", "komutun boyu yanlış, kartın yazılımı eski olabilir", "istenen konum eklem sınırının dışında",
            "acil durdurma etkin", "bu işi öteki kart yapar", "gereken aygıt kartta bulunamadı", "değer kabul edilmedi",
        )[self]


class Key(IntEnum):
    VOLT_SCALE = 0
    AMP_SCALE = 1
    ZERO = 2  # index: eklem
    INVERT = 3  # index: eklem, value 0/1
    FACTORY = 4  # bütün ayarları siler
    WHEEL = 5  # index: 0-2 motor yönü, 3-5 enkoder yönü (ön, orta, arka), value 0/1


#: Telsizden gelen metin satırları. Üs istasyonu düz metin yollar, bozuk satır yok sayılır.
RADIO_STOP = b"IGDIR DUR\n"


def crc16(data: bytes) -> int:
    """CRC-16/CCITT-FALSE."""
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = (crc << 1 ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


def cobs_encode(data: bytes) -> bytes:
    out = bytearray()
    for block in _blocks(data):
        out.append(len(block) + 1)
        out += block
    return bytes(out)


def _blocks(data: bytes) -> Iterator[bytes]:
    for part in data.split(b"\0"):
        while len(part) >= 254:
            yield part[:254]
            part = part[254:]
        yield part


def cobs_decode(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    while i < len(data):
        n = data[i]
        if n == 0 or i + n > len(data):
            raise ValueError("COBS bozuk")
        out += data[i + 1 : i + n]
        i += n
        if n < 255 and i < len(data):
            out.append(0)
    return bytes(out)


def encode(name: str, seq: int = 0, payload: bytes | None = None, **values: Any) -> bytes:
    m = BY_NAME[name]
    body = payload if payload is not None else b"" if m.raw else m.pack(**values)
    if len(body) > MAX_PAYLOAD:
        raise ValueError(f"{name}: yük {MAX_PAYLOAD} baytı aşıyor")
    head = bytes((m.id, seq & 0xFF)) + body
    return cobs_encode(head + struct.pack("<H", crc16(head))) + b"\0"


@dataclass
class Frame:
    name: str
    seq: int
    data: dict[str, Any]
    payload: bytes


class Decoder:
    """Bayt akışından çerçeveleri ayırır. Bozuk olanları sayar ve atlar."""

    def __init__(self) -> None:
        self._buf = bytearray()
        self.errors = 0

    def feed(self, data: bytes) -> list[Frame]:
        out: list[Frame] = []
        self._buf += data
        while (end := self._buf.find(0)) >= 0:
            chunk = bytes(self._buf[:end])
            del self._buf[: end + 1]
            if not chunk:
                continue
            try:
                out.append(self._parse(chunk))
            except (ValueError, KeyError):
                self.errors += 1
        if len(self._buf) > 512:  # sıfır gelmeyen akış: yanlış hız ya da başka aygıt
            self._buf.clear()
            self.errors += 1
        return out

    @staticmethod
    def _parse(chunk: bytes) -> Frame:
        raw = cobs_decode(chunk)
        if len(raw) < 4 or crc16(raw[:-2]) != struct.unpack("<H", raw[-2:])[0]:
            raise ValueError("CRC tutmadı")
        m = BY_ID[raw[0]]
        payload = raw[2:-2]
        return Frame(m.name, raw[1], {} if m.raw else m.unpack(payload), payload)
