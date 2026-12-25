#!/usr/bin/env python3
"""ESP32 yazılımının `config.h` ve `messages.h` dosyalarını üretir.

Kaynaklar: `rover_spec.json` (ölçü ve sınırlar), `wiring.json` (pin haritası), `igdir/robot/protocol.py` (mesajlar).
Bu üç kaynaktan biri değişince betik yeniden çalıştırılır. `--check` yalnızca dosyaların güncel olduğunu denetler.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from igdir.core.spec import DATA_DIR, MASS, SPEC  # noqa: E402
from igdir.robot import protocol as p  # noqa: E402

OUT = ROOT / "firmware" / "igdir_esp32" / "components" / "igdir_core" / "include" / "igdir"
HEAD = "// Bu dosya üretilir, elle değiştirilmez: python3 scripts/firmware_config.py\n#pragma once\n#include <cstdint>\n"
TYPES = {"u8": "uint8_t", "i8": "int8_t", "u16": "uint16_t", "i16": "int16_t", "u32": "uint32_t", "i32": "int32_t", "f32": "float"}


def f(v: float) -> str:
    """C++ float sabiti."""
    s = f"{float(v):.7g}"
    return (s if "." in s or "e" in s else s + ".0") + "f"


def arr(values: list) -> str:
    return "{" + ", ".join(str(v) for v in values) + "}"


def config() -> str:
    pm = json.loads((DATA_DIR / "wiring.json").read_text(encoding="utf-8"))["pinmap"]
    d, lim, bat, sv = SPEC["drive"], SPEC["limits"], SPEC["battery"], SPEC["servos"]
    ax = pm["axles"]
    r = SPEC["wheel"]["radius"]
    no_load = d["motor_no_load_rpm"] * 2 * 3.141592653589793 / 60
    ke = (d["motor_voltage"] - d["motor_no_load_current"] * d["motor_resistance"]) / no_load

    def pins(side: str) -> str:
        s = pm[side]
        cols = [arr([a[k] for a in ax]) for k in ("cs", "pwm", "ina", "inb", "enc_a", "enc_b")]
        rest = [s.get(k, -1) for k in ("sda", "scl", "estop", "gnss", "rf_rx", "rf_tx")]
        return "{" + ", ".join([*cols, str(pm["trig"]), arr(pm["echo"]), *map(str, rest)]) + "}"

    arm = {f"kol_{j['id']}": (j["min"], j["max"], j["home"]) for j in SPEC["arm"]["joints"]}
    grip = SPEC["arm"]["gripper"]
    arm["kol_tutucu"] = (grip["min_mm"], grip["max_mm"], 0)
    arm["mast_pan"] = (SPEC["mast"]["pan"]["min"], SPEC["mast"]["pan"]["max"], 0)
    arm["mast_tilt"] = (SPEC["mast"]["tilt"]["min"], SPEC["mast"]["tilt"]["max"], 0)
    arm["karusel"] = (-180, 180, 0)
    joints = sv["joints"]
    assert len(joints) == p.JOINT_COUNT
    rows = []
    for j in joints:
        lo, hi, home = arm[j["joint"]]
        ch = [*j["channels"], -1][:2]
        claw = j.get("claw", {"len": 0, "y0": 0})
        rows.append(f'    {{"{j["id"]}", {arr(ch)}, {f(j["span_deg"])}, {f(j["center"])}, {f(j.get("ratio", 1))}, {f(lo)}, {f(hi)}, {f(home)}, {f(j["speed"])}, {f(claw["len"])}, {f(claw["y0"])}}},')
    lo, hi = sv["pulse_us"]
    return f"""{HEAD}
namespace igdir::cfg {{

// ---- Pinler (wiring.json, kart {pm["board"]}) ----
struct Pins {{
  int8_t cs[3], pwm[3], ina[3], inb[3], enc_a[3], enc_b[3];
  int8_t trig, echo[2];
  int8_t sda, scl, estop, gnss_rx, radio_rx, radio_tx;  // -1: bu kartta yok
}};
inline constexpr Pins PINS[2] = {{
    {pins("sol")},  // sol
    {pins("sag")},  // sağ
}};

// ---- Sürüş (rover_spec.json) ----
inline constexpr float WHEEL_RADIUS = {f(r)};                // m
inline constexpr float COUNTS_PER_REV = {f(d["encoder_counts"])};          // çıkış milinin bir turu
inline constexpr float MAX_WHEEL = {f(lim["max_speed"] / r + lim["max_yaw_rate"] * SPEC["geometry"]["track"] / 2 / r)};                   // rad/s, düz gidiş ve dönüş birlikte
inline constexpr float ACCEL = {f(lim["max_accel"] / r)};                       // rad/s2, hızlanma
inline constexpr float DECEL = {f(d["stop_decel"] / r)};                      // rad/s2, yavaşlama ve durma
inline constexpr float MOTOR_R = {f(d["motor_resistance"])};                   // ohm
inline constexpr float MOTOR_KE = {f(ke)};              // V s/rad, boşta hızdan
inline constexpr float MOTOR_KT = {f(d["motor_kt_out"])};                  // N m/A
inline constexpr float WHEEL_INERTIA = {f(MASS * r * r / 6)};             // kg m2, rover kütlesinin bir tekere düşen payı
inline constexpr float NO_LOAD_A = {f(d["motor_no_load_current"])};
inline constexpr float CURRENT_LIMIT = {f(d["current_limit_a"])};              // A, sürekli
inline constexpr float CURRENT_PEAK = {f(d["current_peak_a"])};               // A, kısa süreli
inline constexpr float CURRENT_PEAK_S = {f(d["current_peak_s"])};
inline constexpr float CS_V_PER_A = {f(d["current_sense_v_per_a"])};
inline constexpr float STALL_CUT_S = {f(d["stall_cut_s"])};                // sınırda dönmeyen motor bu süre sonunda kesilir
inline constexpr uint32_t PWM_HZ = {d["pwm_hz"]};
inline constexpr uint32_t COMMAND_TIMEOUT_MS = {round(d["command_timeout_s"] * 1000)};
inline constexpr float BATTERY_NOMINAL = {f(bat["nominal_v"])};
inline constexpr float BATTERY_CUTOFF = {f(bat["cutoff_v"])};
inline constexpr float SHUNT_OHM = {f(bat["shunt_ohm"])};

// ---- Servolar (rover_spec.json) ----
struct Joint {{
  const char* id;
  int8_t channel[2];  // ikinci kanal karşılıklı çalışan servo, -1 yok
  float span;         // servonun tam dönüşü, derece
  float center;       // servo ortadayken eklem açısı
  float ratio;        // eklem açısı / servo açısı
  float lo, hi, home;
  float speed;        // birim/s
  float claw_len, claw_y0;  // paralel kollu pençe ölçüsü (mm), öteki eklemlerde 0
}};
inline constexpr int JOINT_COUNT = {p.JOINT_COUNT};
inline constexpr Joint JOINTS[JOINT_COUNT] = {{
{chr(10).join(rows)}
}};
inline constexpr float SERVO_HZ = {f(sv["rate_hz"])};
inline constexpr float PULSE_LO = {f(lo)}, PULSE_HI = {f(hi)};  // µs
inline constexpr uint8_t CH_LIGHT = {sv["outputs"]["isik"]}, CH_DRILL = {sv["outputs"]["matkap"]};

}}  // namespace igdir::cfg
"""


def messages() -> str:
    out = [HEAD, "#include <cstddef>\n\nnamespace igdir::msg {\n"]
    out.append(f"inline constexpr uint8_t VERSION = {p.VERSION};\ninline constexpr uint32_t BAUD = {p.BAUD};\ninline constexpr size_t MAX_PAYLOAD = {p.MAX_PAYLOAD};")
    out.append(f'inline constexpr char RADIO_STOP[] = "{p.RADIO_STOP.decode().strip()}";\n')
    out.append("enum Id : uint8_t {\n" + "\n".join(f"  {m.name} = 0x{m.id:02X}," for m in p.MESSAGES) + "\n};\n")
    for e, kind in ((p.Flag, "uint16_t"), (p.Device, "uint8_t"), (p.Result, "uint8_t"), (p.Key, "uint8_t"), (p.Side, "uint8_t")):
        out.append(f"enum class {e.__name__} : {kind} {{ " + ", ".join(f"{x.name} = {x.value}" for x in e) + " };")
    out.append("\n#pragma pack(push, 1)")
    for m in p.MESSAGES:
        if m.raw or not m.fields:
            continue
        name = "".join(w.capitalize() for w in m.name.split("_"))
        out.append(f"/// {m.doc}\nstruct {name} {{")
        out += [f"  {TYPES[t]} {n}{f'[{c}]' if c > 1 else ''};  // {doc}" for n, t, c, doc in m.fields]
        out.append(f"}};\nstatic_assert(sizeof({name}) == {m.size});")
    out.append("#pragma pack(pop)\n\n}  // namespace igdir::msg\n")
    return "\n".join(out)


FILES = {"config.h": config, "messages.h": messages}


def stale() -> list[str]:
    return [n for n, make in FILES.items() if not (OUT / n).exists() or (OUT / n).read_text(encoding="utf-8") != make()]


if __name__ == "__main__":
    if "--check" in sys.argv:
        old = stale()
        print("Güncel." if not old else f"Eski kalan dosyalar: {', '.join(old)}. Çalıştırın: python3 scripts/firmware_config.py")
        sys.exit(bool(old))
    OUT.mkdir(parents=True, exist_ok=True)
    for name, make in FILES.items():
        (OUT / name).write_text(make(), encoding="utf-8")
        print("yazıldı:", (OUT / name).relative_to(ROOT))
