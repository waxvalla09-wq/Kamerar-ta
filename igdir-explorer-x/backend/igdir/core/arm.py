"""5 eksenli robotik kol: ileri/ters kinematik, hazır pozlar ve hareket üretimi."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .spec import SPEC

_A = SPEC["arm"]
_B = SPEC["geometry"]["arm_base"]
_C = SPEC["geometry"]["carousel"]
H, L2, L3, L4 = (_A["links"][k] for k in ("shoulder_height", "upper", "fore", "wrist"))
LO = np.array([j["min"] for j in _A["joints"]], dtype=float)
HI = np.array([j["max"] for j in _A["joints"]], dtype=float)
HOME = np.array([j["home"] for j in _A["joints"]], dtype=float)
#: Karuselde dolduruma açık tüpün ağzı
_D = math.radians(_C["drop_deg"])
DROP = (_C["x"] + _C["tube_radius"] * math.cos(_D), _C["y"] + _C["tube_radius"] * math.sin(_D), _C["z"] + 0.075)
MAX_SPEED = np.array([next(s["speed"] for s in SPEC["servos"]["joints"] if s["joint"] == f"kol_{j['id']}") for j in _A["joints"]], dtype=float)  # derece/s


class Unreachable(ValueError):
    """İstenen uç nokta kolun çalışma hacminin dışında."""


def forward(q_deg: np.ndarray | list[float]) -> dict[str, tuple[float, float, float]]:
    """Eklem açılarından (derece) omuz, dirsek, bilek ve uç konumları. Rover gövde ekseninde, metre."""
    q = np.radians(np.asarray(q_deg, dtype=float))
    a2, a3, a4 = q[1], q[1] + q[2], q[1] + q[2] + q[3]
    r = [0.0, L2 * math.cos(a2)]
    z = [H, H + L2 * math.sin(a2)]
    r.append(r[1] + L3 * math.cos(a3))
    z.append(z[1] + L3 * math.sin(a3))
    r.append(r[2] + L4 * math.cos(a4))
    z.append(z[2] + L4 * math.sin(a4))
    c, s = math.cos(q[0]), math.sin(q[0])
    pts = [(_B["x"] + ri * c, _B["y"] + ri * s, _B["z"] + zi) for ri, zi in zip(r, z)]
    return dict(zip(("shoulder", "elbow", "wrist", "tip"), pts))


def inverse(x: float, y: float, z: float, pitch_deg: float = -90.0, roll_deg: float = 0.0) -> np.ndarray:
    """Uç konumu ve takım eğiminden eklem açıları (derece). Dirsek yukarı çözümü kullanılır."""
    dx, dy = x - _B["x"], y - _B["y"]
    q1 = math.degrees(math.atan2(dy, dx))
    p = math.radians(pitch_deg)
    rw = math.hypot(dx, dy) - L4 * math.cos(p)
    zw = z - _B["z"] - H - L4 * math.sin(p)
    d = (rw * rw + zw * zw - L2 * L2 - L3 * L3) / (2 * L2 * L3)
    if not -1.0 <= d <= 1.0:
        raise Unreachable(f"Hedef kolun erişim alanı dışında (uzaklık {math.hypot(rw, zw) * 100:.0f} cm, azami {(L2 + L3) * 100:.0f} cm).")
    q3 = -math.acos(d)
    a2 = math.atan2(zw, rw) - math.atan2(L3 * math.sin(q3), L2 + L3 * math.cos(q3))
    q = np.array([q1, math.degrees(a2), math.degrees(q3), pitch_deg - math.degrees(a2) - math.degrees(q3), roll_deg])
    q[1] = (q[1] + 180) % 360 - 180
    q[3] = (q[3] + 180) % 360 - 180
    bad = [_A["joints"][i]["name"] for i in range(5) if not LO[i] - 1e-6 <= q[i] <= HI[i] + 1e-6]
    if bad:
        raise Unreachable("Eklem sınırı aşılıyor: " + ", ".join(bad))
    return q


POSES: dict[str, dict] = {
    "home": {"name": "Katlı", "q": HOME},
    "ready": {"name": "Hazır", "q": inverse(0.6, 0.11, 0.26)},
    "sample": {"name": "Numune", "q": inverse(0.6, 0.11, 0.03)},
    "inspect": {"name": "İnceleme", "q": inverse(0.58, 0.05, 0.34, -60)},
    "deposit": {"name": "Depoya bırak", "q": inverse(*DROP)},
}


@dataclass
class Arm:
    q: np.ndarray = field(default_factory=lambda: HOME.copy())
    target: np.ndarray = field(default_factory=lambda: HOME.copy())
    gripper: float = 0.0  # mm açıklık
    gripper_target: float = 0.0

    def command(self, q: np.ndarray | list[float], gripper: float | None = None) -> None:
        arr = np.asarray(q, dtype=float)
        if arr.shape != (5,) or not np.isfinite(arr).all():
            raise ValueError("Beş eklem açısı gerekli.")
        self.target = np.clip(arr, LO, HI)
        if gripper is not None:
            self.gripper_target = float(np.clip(gripper, _A["gripper"]["min_mm"], _A["gripper"]["max_mm"]))

    def step(self, dt: float) -> None:
        err = self.target - self.q
        # Eklemler aynı anda varacak şekilde ölçeklenir, uç noktada yumuşar
        need = np.abs(err) / MAX_SPEED
        t = float(need.max())
        if t > 1e-6:
            speed = np.abs(err) / max(t, 0.35)
            self.q = self.q + np.sign(err) * np.minimum(np.abs(err), speed * dt)
        ge = self.gripper_target - self.gripper
        self.gripper += math.copysign(min(abs(ge), 60 * dt), ge)

    @property
    def busy(self) -> bool:
        return bool(np.abs(self.target - self.q).max() > 0.25 or abs(self.gripper_target - self.gripper) > 0.5)

    def tip(self) -> tuple[float, float, float]:
        return forward(self.q)["tip"]
