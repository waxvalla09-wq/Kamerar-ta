"""Bir kontrol kartıyla seri bağlantı.

Okuma ayrı bir iş parçacığında sürer, her mesajın son değeri zamanıyla saklanır. Komut gönderen taraf karttan
`ACK` bekler, böylece reddedilen bir komut sessizce kaybolmaz.
"""

from __future__ import annotations

import glob
import os
import threading
import time
from collections.abc import Callable, Iterable
from typing import Any

import serial

from . import protocol as p

#: Kart açılırken geçen süre dahil, tanıtım mesajı için beklenen en uzun süre (s)
HELLO_WAIT = 2.0
#: Kart bu süre boyunca hiç veri almazsa bağlantı kopmuş sayılır (s)
STUCK_S = 1.0


class LinkError(Exception):
    """Kullanıcıya olduğu gibi gösterilebilen bağlantı hatası."""


class Link:
    def __init__(self, port: str, on_frame: Callable[[Link, p.Frame], None] | None = None) -> None:
        self.port = port
        self.side: p.Side | None = None
        self.latest: dict[str, tuple[float, dict[str, Any]]] = {}
        self.text: dict[str, list[str]] = {"GNSS": [], "LOG": []}
        self.on_frame = on_frame
        self.lost: str | None = None  # bağlantı koptuysa nedeni
        self._decoder = p.Decoder()
        self._acks: dict[int, p.Result] = {}
        self._seq = 0
        self._cond = threading.Condition()
        self._write = threading.Lock()
        self._full_since: float | None = None  # gönderme tamponu ne zamandan beri dolu
        self._running = True
        try:
            # DTR ve RTS birlikte açık kalır: kartın kendiliğinden sıfırlama devresi yalnız biri açıkken çalışır
            self._serial = serial.Serial(port, p.BAUD, timeout=0.05, exclusive=True)
        except serial.SerialException as e:
            busy = "lock" in str(e).lower() or getattr(e, "errno", None) == 11
            if busy:
                raise LinkError(f"{port} başka bir program tarafından kullanılıyor. Rover hizmeti çalışıyorsa durdurun: sudo systemctl stop igdir-rover") from e
            if getattr(e, "errno", None) == 13:
                raise LinkError(f"{port} için yetki yok. Kullanıcıyı dialout grubuna ekleyip yeniden giriş yapın: sudo usermod -aG dialout $USER") from e
            raise LinkError(f"{port} açılamadı. Kablo takılı mı?") from e
        self._thread = threading.Thread(target=self._read, name=f"seri {port}", daemon=True)
        self._thread.start()

    def _read(self) -> None:
        while self._running and not self.lost:
            try:
                data = self._serial.read(self._serial.in_waiting or 1)
            except (serial.SerialException, OSError, TypeError) as e:
                if self._running:
                    self.lost = f"{self.port} bağlantısı koptu ({e})"
                break
            for f in self._decoder.feed(data):
                self._handle(f)
        with self._write:  # kopan port hemen bırakılır ki kart yeniden bağlanabilsin
            self._serial.close()
        with self._cond:
            self._cond.notify_all()

    def _handle(self, f: p.Frame) -> None:
        with self._cond:
            if f.name == "ACK":
                self._acks[f.data["seq"]] = p.Result(f.data["code"])
            elif f.name in self.text:
                lines = self.text[f.name]
                lines.append(f.payload.decode("ascii" if f.name == "GNSS" else "utf-8", "replace"))
                del lines[:-20]
            if f.name == "HELLO":
                self.side = p.Side(f.data["side"])
            self.latest[f.name] = (time.monotonic(), f.data)
            self._cond.notify_all()
        if self.on_frame:
            self.on_frame(self, f)

    @property
    def errors(self) -> int:
        """CRC tutmayan çerçeve sayısı."""
        return self._decoder.errors

    def close(self) -> None:
        self._running = False
        self._thread.join(timeout=0.5)

    # ---- gönderme

    def _put(self, data: bytes) -> None:
        """Beklemeden yazar.

        pyserial'in süreli yazması kullanılmaz: bilgisayar meşgulken sağlam bağlantıyı da kopmuş sayabiliyor. Burada
        yalnız kartın gerçekten veri almadığı, yani çekirdeğin tamponunun dolu kaldığı süreye bakılır.
        """
        if self._full_since is not None:
            data = b"\0" + data  # yarım kalan çerçeve kapanır, bu çerçeve onunla birleşip bozulmaz
        try:
            written = os.write(self._serial.fileno(), data)
        except BlockingIOError:
            written = 0
        if written == len(data):
            self._full_since = None
            return
        now = time.monotonic()
        self._full_since = since = self._full_since or now
        if now - since > STUCK_S:
            raise serial.SerialException("kart veri almıyor")
        raise LinkError(f"{self.port}: kart şu an veri almıyor")

    def send(self, name: str, payload: bytes | None = None, **fields: Any) -> int:
        """Komutu yollar ve sıra numarasını döndürür. Yanıt beklemez."""
        if self.lost:
            raise LinkError(self.lost)
        with self._write:
            self._seq = seq = (self._seq + 1) % 256
            self._acks.pop(seq, None)
            try:
                self._put(p.encode(name, seq, payload=payload, **fields))
            except (serial.SerialException, OSError) as e:
                self.lost = f"{self.port} portuna yazılamadı ({e})"
                raise LinkError(self.lost) from e
        return seq

    def ask(self, name: str, payload: bytes | None = None, timeout: float = 0.5, **fields: Any) -> p.Result:
        """Komutu yollar, kartın yanıtını bekler."""
        seq = self.send(name, payload, **fields)
        with self._cond:
            if not self._cond.wait_for(lambda: seq in self._acks or self.lost, timeout):
                raise LinkError(f"{self.port}: kart {timeout:g} saniye içinde yanıt vermedi")
            if seq not in self._acks:
                raise LinkError(self.lost or "bağlantı koptu")
            return self._acks.pop(seq)

    def request(self, ask: str, reply: str, timeout: float = 1.0) -> dict[str, Any]:
        """Sorar ve `reply` türündeki yanıtın içeriğini döndürür."""
        since = time.monotonic()
        self.send(ask)
        with self._cond:
            if not self._cond.wait_for(lambda: self.latest.get(reply, (0,))[0] >= since or self.lost, timeout):
                raise LinkError(f"{self.port}: kart yanıt vermedi")
            if self.lost:
                raise LinkError(self.lost)
            return self.latest[reply][1]

    # ---- okuma

    def get(self, name: str, max_age: float = 0.5) -> dict[str, Any] | None:
        """Mesajın son değeri. Bayatladıysa None: eski ölçüm güncelmiş gibi gösterilmez."""
        at, data = self.latest.get(name, (0.0, None))
        return data if data is not None and time.monotonic() - at <= max_age else None

    def hello(self, timeout: float = HELLO_WAIT) -> dict[str, Any] | None:
        """Kartı tanır. Yanıt gelmezse None."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                return self.request("HELLO_REQ", "HELLO", timeout=0.3)
            except LinkError:
                if self.lost:
                    raise
        return None


def candidates() -> list[str]:
    """Kart olabilecek portlar. LiDAR'ın `ttyUSB` portuna dokunulmaz, çalışan ölçümü bozulur."""
    env = os.environ.get("IGDIR_PORTS", "")
    if env:
        return [x for x in env.split(",") if x]
    return sorted(glob.glob("/dev/ttyACM*"))


def find(ports: Iterable[str] | None = None, on_frame: Callable[[Link, p.Frame], None] | None = None) -> tuple[list[Link], list[str]]:
    """Portlardaki kartları bulur. İkinci değer, açılamayan ya da yanıt vermeyen portların açıklamasıdır."""
    names = list(ports or candidates())
    links: list[Link] = []
    notes: list[str] = []

    def probe(name: str) -> None:
        try:
            link = Link(name, on_frame)
        except LinkError as e:
            notes.append(str(e))
            return
        try:
            h = link.hello()
        except LinkError as e:
            h = None
            notes.append(str(e))
        if h is None:
            notes.append(f"{name}: igdir_esp32 yazılımı yanıt vermedi. Kart programlanmamış olabilir.")
            link.close()
        elif h["proto"] != p.VERSION:
            notes.append(f"{name}: kartın haberleşme sürümü {h['proto']}, bu yazılımın {p.VERSION}. Kartı yeniden programlayın.")
            link.close()
        else:
            links.append(link)

    threads = [threading.Thread(target=probe, args=(n,)) for n in names]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    links.sort(key=lambda x: (x.side if x.side is not None else 9, x.port))
    return links, notes
