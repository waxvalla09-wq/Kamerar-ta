"""Ebyte E32-433T20D telsizinin ayarı.

Modül ayar kipindeyken (M0 = M1 = 3,3 V) 9600 8N1 ile konuşur:

    C1 C1 C1               kayıtlı ayarı okur
    C0 ADDH ADDL SPED CHAN OPTION   ayarı kalıcı yazar

SPED ve OPTION alanlarında yalnız gereken bitler değişir, öteki ayarlar fabrika değerinde kalır.
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass

import serial

FACTORY = bytes.fromhex("C000001A1744")
#: OPTION alanının son iki biti. 20 dBm'lik T20 modeli için.
POWER = {20: 0b00, 17: 0b01, 14: 0b10, 10: 0b11}
AIR = {0b000: "0,3", 0b001: "1,2", 0b010: "2,4", 0b011: "4,8", 0b100: "9,6", 0b101: "19,2"}
BASE_MHZ = 410
#: Türkiye'de lisanssız kısa mesafe bandı 433,05-434,79 MHz
LEGAL = range(24, 25)


@dataclass(frozen=True)
class Settings:
    address: int
    speed: int
    channel: int
    option: int

    @classmethod
    def parse(cls, raw: bytes) -> Settings:
        if len(raw) != 6 or raw[0] not in (0xC0, 0xC2):
            raise ValueError(f"beklenmeyen yanıt: {raw.hex(' ') or 'boş'}")
        return cls(raw[1] << 8 | raw[2], raw[3], raw[4], raw[5])

    def bytes(self) -> bytes:
        return bytes([0xC0, self.address >> 8, self.address & 255, self.speed, self.channel, self.option])

    def change(self, power: int | None = None, channel: int | None = None) -> Settings:
        option = self.option if power is None else self.option & ~0b11 | POWER[power]
        return Settings(self.address, self.speed, self.channel if channel is None else channel, option)

    @property
    def power(self) -> int:
        return next(k for k, v in POWER.items() if v == self.option & 0b11)

    def text(self) -> str:
        baud = [1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200][self.speed >> 3 & 7]
        return f"{BASE_MHZ + self.channel} MHz (kanal {self.channel}), {self.power} dBm, hava hızı {AIR.get(self.speed & 7, '19,2')} kbit/s, seri port {baud} baud, adres 0x{self.address:04X}"


class Radio:
    def __init__(self, port: str) -> None:
        self.serial = serial.Serial(port, 9600, timeout=0.6)

    def _ask(self, command: bytes) -> bytes:
        self.serial.reset_input_buffer()
        self.serial.write(command)
        return self.serial.read(6)

    def read(self) -> Settings:
        for _ in range(3):
            raw = self._ask(b"\xc1\xc1\xc1")
            if len(raw) == 6 and raw[0] in (0xC0, 0xC2):
                return Settings.parse(raw)
            time.sleep(0.3)
        raise ValueError("modül yanıt vermedi. M0 ve M1 3,3 V'ta mı, RX ile TX çapraz mı, modül 3,3 V ile besleniyor mu?")

    def write(self, s: Settings) -> None:
        self._ask(s.bytes())
        time.sleep(0.3)
        if (now := self.read()) != s:
            raise ValueError(f"yazılan ayar geri okunamadı, modülde kalan: {now.text()}")


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="e32_config.py", description="E32-433T20D telsizinin gücünü ve kanalını ayarlar. İki modüle de aynı ayar yazılır.")
    a.add_argument("--port", required=True, metavar="YOL", help="USB-seri çeviricinin portu, örneğin /dev/ttyUSB0")
    a.add_argument("--guc", type=int, choices=sorted(POWER), help="çıkış gücü, dBm")
    a.add_argument("--kanal", type=int, metavar="N", help=f"frekans = {BASE_MHZ} + N MHz")
    q = a.parse_args(argv)
    try:
        if q.kanal is not None and q.kanal not in LEGAL:
            raise ValueError(f"{BASE_MHZ + q.kanal} MHz, Türkiye'de lisanssız kullanılan 433,05-434,79 MHz bandının dışında. Kanal 24 (434 MHz) kullanın.")
        radio = Radio(q.port)
        old = radio.read()
        print("Şimdiki ayar:", old.text())
        if q.guc is None and q.kanal is None:
            return 0
        new = old.change(q.guc, q.kanal)
        if new == old:
            print("Ayar zaten böyle, bir şey yazılmadı.")
            return 0
        radio.write(new)
        print("Yeni ayar:   ", new.text())
        print("M0 ve M1'i GND'ye geri alın. Güç basamaklarının modülünüzde aynı olduğunu Ebyte E32-433T20D kılavuzundaki OPTION tablosundan doğrulayın.")
        return 0
    except serial.SerialException as e:
        print(f"Yapılamadı. {q.port} açılamadı: {e}", file=sys.stderr)
    except ValueError as e:
        print(f"Yapılamadı: {e}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
