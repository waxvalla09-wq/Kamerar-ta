"""İki kontrol kartını tek rover gibi yönetir: SI birimleri, eklem adları, ortak durdurma.

Kartlara saniyede 20 kez hedef hız gönderilir. Hedefi veren taraf (`drive` ya da `wheels`) susarsa hedef kendiliğinden
sıfıra iner; bu program da susarsa kartlar 0,5 saniye sonra motorları kendileri durdurur.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from ..core.spec import LIMITS, SPEC, TRACK, WHEEL_NAMES
from . import nmea
from . import protocol as p
from .config import Config
from .link import Link, LinkError

JOINTS: list[dict[str, Any]] = SPEC["servos"]["joints"]
JOINT_INDEX = {j["id"]: i for i, j in enumerate(JOINTS)}
OUTPUTS: dict[str, int] = SPEC["servos"]["outputs"]
COUNTS = SPEC["drive"]["encoder_counts"]
MAX_WHEEL = LIMITS["max_speed"] / SPEC["wheel"]["radius"] + LIMITS["max_yaw_rate"] * TRACK / 2 / SPEC["wheel"]["radius"]
RANGES = {p.Side.SOL: ("on_sol", "on_sag"), p.Side.SAG: ("arka_sol", "arka_sag")}
BEAT = 0.05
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


@dataclass
class Wheel:
    angle: float = 0.0  # rad, açılıştan beri
    speed: float = 0.0  # rad/s
    current: float = 0.0  # A
    duty: float = 0.0  # -1..1
    _count: int | None = None

    def update(self, count: int, fresh: bool) -> None:
        # Kart yeniden başladıysa sayım sıfırdan başlar; açı kaldığı yerden sürer
        if self._count is not None and not fresh:
            self.angle += (count - self._count) * 2 * math.pi / COUNTS
        self._count = count


class Rover:
    def __init__(self, links: Sequence[Link], config: Config, beat: bool = True) -> None:
        self.config = config
        self.boards: dict[p.Side, Link] = {}
        for link in links:
            if link.side is None or link.side in self.boards:
                raise LinkError(f"{link.port}: iki kart da kendini {link.side.label if link.side else 'tanımsız'} olarak bildiriyor. Birine öteki tarafın yazılımını yükleyin.")
            self.boards |= {link.side: link}
        self.wheels_state = [Wheel() for _ in WHEEL_NAMES]
        self.fix = nmea.Fix()
        self.fix_at = 0.0
        self.events: list[str] = []
        self.on_state: Callable[[p.Side], None] | None = None  # her STATE çerçevesinden sonra (okuma iş parçacığında)
        self._target = [0.0] * 6
        self._until = 0.0
        self._last_t = {s: -1 for s in p.Side}
        self._ignore_estop = 0.0
        self._lock = threading.Lock()
        self._running = beat
        for link in links:
            link.on_frame = self._frame
        self._thread = threading.Thread(target=self._beat, name="rover", daemon=True)
        if beat:
            self._thread.start()

    def attach(self, link: Link) -> None:
        """Kopan ya da sonradan takılan kartı bağlar. Sözlük yenisiyle değişir, süren döngüler eskisini bitirir."""
        assert link.side is not None
        old = self.boards.get(link.side)
        link.on_frame = self._frame
        self.boards = self.boards | {link.side: link}
        if old and old is not link:
            old.close()

    def missing(self) -> list[p.Side]:
        """Takılı olmayan ya da bağlantısı kopan kartlar."""
        return [s for s in p.Side if s not in self.boards or self.boards[s].lost]

    # ---- arka plan

    def _frame(self, link: Link, f: p.Frame) -> None:
        if f.name == "STATE" and link.side is not None:
            with self._lock:
                fresh = f.data["t_ms"] < self._last_t[link.side]
                self._last_t[link.side] = f.data["t_ms"]
                for k in range(3):
                    w = self.wheels_state[link.side * 3 + k]
                    w.update(f.data["count"][k], fresh)
                    w.speed = f.data["speed"][k] * 1e-3
                    w.current = f.data["current"][k] * 1e-3
                    w.duty = f.data["duty"][k] * 0.01
            if self.on_state:
                self.on_state(link.side)
        elif f.name == "GNSS" and nmea.update(self.fix, f.payload.decode("ascii", "replace")):
            self.fix_at = time.monotonic()

    def _beat(self) -> None:
        after = time.monotonic()
        while self._running:
            after += BEAT
            time.sleep(max(after - time.monotonic(), 0.001))
            self._share_estop()
            now = time.monotonic()
            with self._lock:
                target = list(self._target) if now < self._until else [0.0] * 6
            power = self.battery()
            mv = round(power["voltage"] * 1000) if power else 0
            for side, link in self.boards.items():
                try:
                    link.send("DRIVE", speed=[round(x * 1000) for x in target[side * 3 : side * 3 + 3]], battery_mv=mv)
                except LinkError:
                    pass  # `lost` alanı doldu, durum okunurken görünür

    def _share_estop(self) -> None:
        """Düğme yalnız sol karta, telsiz yalnız sağ karta bağlıdır; biri durunca öteki de kilitlenir."""
        if time.monotonic() < self._ignore_estop:
            return
        flags = self.flags()
        if any(f & p.Flag.ESTOP for f in flags.values()):
            for side, f in flags.items():
                if not f & p.Flag.ESTOP:
                    try:
                        self.boards[side].send("ESTOP", active=1)
                    except LinkError:
                        pass

    def close(self) -> None:
        self._running = False
        if self._thread.is_alive():
            self._thread.join(timeout=0.5)
        for link in self.boards.values():
            link.close()

    # ---- komutlar

    def board(self, side: p.Side) -> Link:
        if side not in self.boards:
            raise LinkError(f"{side.label.capitalize()} kart bağlı değil")
        return self.boards[side]

    def wheels(self, speeds: Sequence[float], hold: float = 0.3) -> None:
        """Altı tekerin hedef hızı (rad/s). `hold` saniye içinde yenilenmezse sıfıra iner."""
        with self._lock:
            self._target = [min(max(x, -MAX_WHEEL), MAX_WHEEL) for x in speeds]
            self._until = time.monotonic() + hold

    def drive(self, v: float, w: float, hold: float = 0.3) -> None:
        """Gövde hızı: v m/s, w rad/s. Teker sınırı aşılırsa ikisi birlikte küçülür, yay yarıçapı bozulmaz."""
        r, half = self.config.wheel_radius, self.config.track_effective / 2
        left, right = (v - w * half) / r, (v + w * half) / r
        k = min(1.0, MAX_WHEEL / max(abs(left), abs(right), 1e-9))
        self.wheels([left * k] * 3 + [right * k] * 3, hold)

    def halt(self) -> None:
        with self._lock:
            self._target = [0.0] * 6

    def estop(self, active: bool = True) -> None:
        """Durdurma iki karta birden gider. Açma, düğme basılıyken reddedilir."""
        self.halt()
        if not active:
            self._ignore_estop = time.monotonic() + 0.3  # durum çerçeveleri yetişene dek yeniden kilitlenmesin
        problems = []
        for side, link in self.boards.items():
            try:
                r = link.ask("ESTOP", active=int(active))
                if r != p.Result.OK:
                    problems.append("acil durdurma düğmesi basılı" if side == p.Side.SOL else r.text)
            except LinkError as e:
                problems.append(str(e))
        if problems:
            raise LinkError("Durdurma kaldırılamadı: " + ", ".join(problems) if not active else "; ".join(problems))

    def joint(self, id: str, pos: float, speed: float = 0.0) -> p.Result:
        return self.board(p.Side.SOL).ask("JOINT", joint=JOINT_INDEX[id], pos=round(pos * 100), speed=round(speed * 100))

    def joints(self, targets: dict[str, float]) -> p.Result:
        """Eklemler aynı anda varır. Biri sınır dışındaysa hiçbiri oynamaz."""
        pos = [0] * p.JOINT_COUNT
        mask = 0
        for id, v in targets.items():
            pos[JOINT_INDEX[id]] = round(v * 100)
            mask |= 1 << JOINT_INDEX[id]
        return self.board(p.Side.SOL).ask("JOINTS", mask=mask, pos=pos)

    def release(self, ids: Sequence[str] | None = None) -> p.Result:
        mask = sum(1 << JOINT_INDEX[i] for i in (ids or JOINT_INDEX))
        return self.board(p.Side.SOL).ask("RELEASE", mask=mask)

    def output(self, id: str, percent: int) -> p.Result:
        return self.board(p.Side.SOL).ask("OUTPUT", channel=OUTPUTS[id], percent=percent)

    # ---- durum. Bağlı olmayan ya da susan kaynak None döner

    def flags(self) -> dict[p.Side, p.Flag]:
        out = {}
        for side, link in self.boards.items():
            s = link.get("STATE")
            if s:
                out[side] = p.Flag(s["flags"])
        return out

    def stopped(self) -> bool:
        return any(f & p.Flag.ESTOP for f in self.flags().values())

    def wheels_now(self) -> list[Wheel | None]:
        """Altı tekerin son durumu; kartı konuşmayan teker None."""
        with self._lock:
            return [w if (s := p.Side(i // 3)) in self.boards and self.boards[s].get("STATE") else None for i, w in enumerate(self.wheels_state)]

    def _from(self, side: p.Side, name: str, age: float) -> dict[str, Any] | None:
        return self.boards[side].get(name, age) if side in self.boards else None

    def battery(self) -> dict[str, float] | None:
        d = self._from(p.Side.SAG, "POWER", 1.0)
        return {"voltage": d["mv"] * 1e-3, "current": d["ma"] * 1e-3, "energy_wh": d["mwh"] * 1e-3} if d else None

    def imu(self) -> dict[str, Any] | None:
        d = self._from(p.Side.SAG, "IMU", 0.3)
        if not d:
            return None
        n = math.sqrt(sum(q * q for q in d["quat"])) or 1.0
        c = d["calib"]
        return {
            "quat": [q / n for q in d["quat"]],  # w x y z
            "gyro": [math.radians(g / 16) for g in d["gyro"]],
            "accel": [a / 100 for a in d["accel"]],
            "calib": {"sistem": c >> 6, "jiroskop": c >> 4 & 3, "ivme": c >> 2 & 3, "pusula": c & 3},
            "temp": d["temp"],
        }

    def ranges(self) -> dict[str, float | None]:
        """Ultrasonik mesafeler (m). Yankı gelmediyse sonsuz, kart susuyorsa None."""
        out: dict[str, float | None] = {}
        for side, names in RANGES.items():
            d = self._from(side, "RANGE", 0.5)
            for k, name in enumerate(names):
                out[name] = (d["mm"][k] / 1000 or math.inf) if d else None
        return out

    def arm(self) -> dict[str, Any] | None:
        d = self._from(p.Side.SOL, "SERVO", 0.5)
        if not d:
            return None
        ids = list(JOINT_INDEX)
        return {
            "pos": {i: d["pos"][k] / 100 for i, k in JOINT_INDEX.items()},
            "active": [i for k, i in enumerate(ids) if d["active"] >> k & 1],
            "moving": [i for k, i in enumerate(ids) if d["moving"] >> k & 1],
            "isik": d["light"],
            "matkap": d["drill"],
        }

    def suspension(self) -> dict[str, float] | None:
        """Rocker ve bogie açıları. Gerçek rover'da bunları ölçen sensör yoktur."""
        return None

    def gnss(self) -> nmea.Fix | None:
        return self.fix if time.monotonic() - self.fix_at < 3 else None


def attitude(quat: Sequence[float]) -> tuple[float, float, float]:
    """Yatma, yunuslama (burun yukarı artı) ve yön açıları, derece."""
    w, x, y, z = quat
    roll = math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y))
    pitch = math.asin(min(max(2 * (w * y - z * x), -1.0), 1.0))
    yaw = math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
    return math.degrees(roll), -math.degrees(pitch), math.degrees(yaw)


def flag_text(f: p.Flag) -> list[str]:
    return [t for k, t in FLAGS.items() if f & k]


def tube_angle(tube: int) -> float:
    """k numaralı tüpü öne getiren karusel açısı."""
    angle = (tube - 1) * 60.0
    return angle - 360 if angle > 180 else angle
