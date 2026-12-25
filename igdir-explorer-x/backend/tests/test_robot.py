"""Kontrol kartı haberleşmesi. Kart yazılımı bilgisayarda derlenir ve sanal seri porttan gerçek komutlarla denenir."""

from __future__ import annotations

import importlib.util
import math
import os
import pty
import random
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from igdir.core import wiring
from igdir.core.spec import SPEC, WHEEL_NAMES
from igdir.robot import bench, config, e32, link, nmea, protocol, radio, virtual
from igdir.robot.rover import Rover, attitude

ROOT = Path(__file__).resolve().parents[2]
FIRMWARE = ROOT / "firmware" / "igdir_esp32"
needs_gxx = pytest.mark.skipif(not (shutil.which("g++") or shutil.which("clang++")), reason="C++ derleyicisi yok")


# ---------------------------------------------------------------- protokol ve üretilen dosyalar


def test_firmware_headers_are_current():
    spec = importlib.util.spec_from_file_location("firmware_config", ROOT / "scripts" / "firmware_config.py")
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.stale() == [], "python3 scripts/firmware_config.py çalıştırılmalı"


def test_servo_channels_match_the_wiring():
    """Karttaki kanal numaraları, şemadaki PCA9685 tellerinin gittiği servolarla aynı olmalı."""
    device = {"taban": ["s_taban"], "omuz": ["s_omuz1", "s_omuz2"], "dirsek": ["s_dirsek"], "bilek": ["s_bilek"], "donus": ["s_roll"], "tutucu": ["s_tutucu"], "direk": ["s_pan"], "egim": ["s_tilt"], "karusel": ["s_karusel"]}
    want = {f"pca.{ch}": d for j in SPEC["servos"]["joints"] for ch, d in zip(j["channels"], device[j["id"]])}
    want |= {f"pca.{SPEC['servos']['outputs'][k]}": d for k, d in (("isik", "mos_far"), ("matkap", "mos_mat"))}
    seen = {}

    def walk(o):
        if isinstance(o, dict):
            if str(o.get("a", "")) in want:
                seen[o["a"]] = o["b"].split(".")[0]
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(wiring.data()["groups"])
    assert seen == want


def test_frames_survive_the_round_trip():
    rng = random.Random(5)
    sizes = {"u8": (0, 255), "i8": (-128, 127), "u16": (0, 65535), "i16": (-32768, 32767), "u32": (0, 2**32 - 1), "i32": (-(2**31), 2**31 - 1)}
    d = protocol.Decoder()
    for m in protocol.MESSAGES:
        if m.raw:
            continue
        fields = {}
        for name, kind, n, _ in m.fields:
            one = lambda k=kind: rng.randint(*sizes[k]) if k != "f32" else float(rng.randint(-1000, 1000))  # noqa: E731
            fields[name] = [one() for _ in range(n)] if n > 1 else one()
        noise = bytes(rng.randrange(1, 256) for _ in range(5)) + b"\0"
        (f,) = d.feed(noise + protocol.encode(m.name, 7, payload=m.pack(**fields)))
        assert (f.name, f.seq, f.data) == (m.name, 7, fields)
    assert d.errors >= 1  # araya giren gürültü sayıldı, çerçeveler bozulmadı


@needs_gxx
def test_firmware_core(tmp_path):
    """ESP32'ye yüklenen C++ çekirdeğinin kendi testleri (bellek ve tanımsız davranış denetimiyle)."""
    core = FIRMWARE / "components" / "igdir_core"
    out = tmp_path / "test_core"
    gxx = shutil.which("g++") or shutil.which("clang++")
    sources = [FIRMWARE / "native" / "test_core.cpp", *(core / "src").glob("*.cpp")]
    r = subprocess.run([str(gxx), "-std=c++20", "-O1", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", f"-I{core / 'include'}", f"-I{FIRMWARE / 'native'}", *map(str, sources), "-o", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r = subprocess.run([str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


# ---------------------------------------------------------------- sanal kart


@pytest.fixture
def board(tmp_path, monkeypatch):
    if not (shutil.which("g++") or shutil.which("clang++")):
        pytest.skip("C++ derleyicisi yok")
    monkeypatch.setenv("IGDIR_ROVER_CONFIG", str(tmp_path / "rover.yaml"))
    with virtual.Virtual(tmp_path / "kart") as v:
        yield v


@pytest.fixture
def rover(board):
    links, notes = link.find(board.ports)
    assert not notes
    r = Rover(links, config.load())
    yield r
    r.close()


def wait(ok, limit=3.0):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if ok():
            return True
        time.sleep(0.02)
    return False


def hold(rover: Rover, v: float, w: float, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        rover.drive(v, w)
        time.sleep(0.03)


def run(board, *args: str) -> int:
    return bench.main(["--port", board.ports[0], "--port", board.ports[1], *args])


def test_drive_and_silence(board, rover):
    hold(rover, 0.3, 0.0, 1.8)
    truth = board.pose()
    assert truth["v"] == pytest.approx(0.3, abs=0.03)
    wheels = rover.wheels_now()
    assert all(w and w.speed == pytest.approx(3.0, abs=0.3) for w in wheels)
    # Komut veren taraf susarsa hedef kendiliğinden sıfırlanır
    assert wait(lambda: abs(board.pose()["v"]) < 0.01, 1.5)
    travelled = sum(w.angle for w in rover.wheels_now()) / 6 * rover.config.wheel_radius
    assert travelled == pytest.approx(board.pose()["x"], abs=0.02)


def test_curvature_is_kept_at_the_wheel_limit(rover):
    rover.drive(0.5, 0.8)
    left, right = rover._target[0], rover._target[3]
    r, half = rover.config.wheel_radius, rover.config.track_effective / 2
    v, w = (left + right) / 2 * r, (right - left) * r / (2 * half)
    assert max(abs(left), abs(right)) == pytest.approx(7.48, abs=0.01)
    assert v / w == pytest.approx(0.5 / 0.8)


def test_program_dies_while_driving(board, rover):
    hold(rover, 0.3, 0.0, 1.5)
    for x in rover.boards.values():
        x.close()  # USB kablosu çekildi ya da program çöktü
    x = board.pose()["x"]
    assert wait(lambda: abs(board.pose()["v"]) < 0.01, 1.6)
    assert board.pose()["x"] - x < 0.35


def test_button_stops_both_sides(board, rover):
    hold(rover, 0.3, 0.0, 1.5)
    x = board.pose()["x"]
    board.tell("dugme 1")
    assert wait(rover.stopped)
    assert wait(lambda: all(f & protocol.Flag.ESTOP for f in rover.flags().values()))  # sağ karta bilgisayar iletir
    assert wait(lambda: abs(board.pose()["v"]) < 0.01, 1.5)
    assert board.pose()["x"] - x < 0.30
    with pytest.raises(link.LinkError, match="düğmesi basılı"):
        rover.estop(False)
    board.tell("dugme 0")
    assert wait(lambda: not any(f & protocol.Flag.BUTTON for f in rover.flags().values()))
    rover.estop(False)
    time.sleep(0.4)
    assert not rover.stopped()


def test_radio_stop_without_the_computer(board):
    ground = radio.Ground(board.radio)
    try:
        assert ground.stop(tries=3)
    finally:
        ground.close()
    links, _ = link.find(board.ports)
    r = Rover(links, config.load())
    try:
        assert wait(r.stopped)
        assert protocol.Flag.RADIO_STOP in r.flags()[protocol.Side.SAG]
        assert wait(lambda: protocol.Flag.ESTOP in r.flags()[protocol.Side.SOL])
    finally:
        r.close()


def test_sensors(board, rover):
    for t in ("egim 12", "mesafe sol 0 0.5", "mesafe sag 1 1.25", "gerilim 11.9"):
        board.tell(t)
    time.sleep(1.4)
    _, pitch, _ = attitude(rover.imu()["quat"])
    assert pitch == pytest.approx(12, abs=0.2)
    ranges = rover.ranges()
    assert ranges["on_sol"] == pytest.approx(0.5, abs=0.005)
    assert ranges["arka_sag"] == pytest.approx(1.25, abs=0.005)
    assert math.isinf(ranges["on_sag"])
    assert rover.battery()["voltage"] == pytest.approx(board.pose()["volt"], abs=0.02)
    fix = rover.gnss()
    assert fix and fix.lat == pytest.approx(SPEC["site"]["lat"], abs=1e-3) and fix.satellites == 8
    board.tell("imu 0")
    assert wait(lambda: rover.imu() is None, 1.5)  # susan sensör eski değeri göstermez


def test_arm(rover):
    assert rover.joints({"taban": 20, "omuz": 100, "dirsek": -100}) == protocol.Result.OK
    assert rover.joint("dirsek", 10) == protocol.Result.LIMIT
    assert wait(lambda: rover.arm()["moving"] == ["taban", "omuz", "dirsek"])
    assert wait(lambda: rover.arm()["moving"] == [], 4)
    pos = rover.arm()["pos"]
    assert (pos["taban"], pos["omuz"], pos["dirsek"]) == (20, 100, -100)
    rover.estop()
    assert rover.joint("taban", 0) == protocol.Result.ESTOP


def test_bench_status(board, capsys):
    time.sleep(1.2)
    assert run(board, "durum") == 0
    text = capsys.readouterr().out
    assert "SOL kart" in text and "SAĞ kart" in text and "0x28 IMU, 0x40 akım ölçer" in text
    board.tell("imu 0")
    assert run(board, "durum") == 1
    assert "0x28 (IMU) görünmüyor" in capsys.readouterr().out


def test_bench_motor(board, capsys):
    board.tell("kaldir 1")
    assert run(board, "motor", "sol_on", "0.1", "--sure", "1") == 1
    assert "--bosta" in capsys.readouterr().err
    assert run(board, "motor", "sag_orta", "0.1", "--sure", "1.2", "--bosta") == 0
    assert "Sağ orta teker 0,10 m/s ile döndü" in capsys.readouterr().out
    board.tell("ters sol 2 1")
    assert run(board, "motor", "sol_arka", "0.1", "--sure", "1", "--bosta") == 1
    assert "tersine sayıyor" in capsys.readouterr().err
    assert run(board, "yon", "sol_arka", "ters") == 0
    assert run(board, "motor", "sol_arka", "0.1", "--sure", "1.2", "--bosta") == 0


def test_bench_servo_and_zero(board, capsys):
    assert run(board, "servo", "dirsek", "20") == 1
    assert "sınırının dışında" in capsys.readouterr().err
    assert run(board, "sifir", "omuz", "+3") == 0
    assert run(board, "sifir", "omuz", "+1,5") == 0
    assert "3,0° iken 4,5°" in capsys.readouterr().out
    assert run(board, "karusel", "3") == 0


def test_bench_calibration(board, capsys):
    before = board.pose()["volt"]
    assert run(board, "kalibre", "gerilim", f"{before * 1.02:.3f}") == 0
    assert "Çarpan 1,02" in capsys.readouterr().out
    assert run(board, "kalibre", "gerilim", "25") == 1
    assert run(board, "kalibre", "odometri", "--olculen", "1.97") == 0
    assert run(board, "kalibre", "donus", "--onay", "--tur-sayisi", "1") == 0
    c = config.load()
    assert c.wheel_radius == pytest.approx(0.0985)
    assert c.track_effective == pytest.approx(0.62 * 1.45 * 0.985, rel=0.02)  # modelin gerçek değeri
    assert "# m," in c.path.read_text(encoding="utf-8")  # açıklamalar yerinde


def test_card_is_plugged_back_in(tmp_path):
    """Kablosu çıkan kart port adı aynı kalsa da yeniden bağlanabilmeli, açı kaldığı yerden sürmelidir."""
    first = virtual.Virtual(tmp_path)
    links, _ = link.find(first.ports)
    r = Rover(links, config.load())
    try:
        assert r.missing() == []
        hold(r, 0.3, 0.0, 1.0)
        first.close()
        assert wait(lambda: len(r.missing()) == 2)
        angle = r.wheels_state[0].angle
        assert angle > 1.0
        assert wait(lambda: r.wheels_now() == [None] * 6)  # eski ölçüm güncelmiş gibi kalmaz
        with virtual.Virtual(tmp_path) as second:
            again, notes = link.find(second.ports)
            assert notes == [] and len(again) == 2
            for x in again:
                r.attach(x)
            assert r.missing() == [] and wait(lambda: all(r.wheels_now()))
            assert r.wheels_now()[0].angle == pytest.approx(angle, abs=0.1)
            hold(r, 0.3, 0.0, 1.0)
            assert r.wheels_now()[0].angle > angle + 1.0
    finally:
        r.close()


def test_full_buffer_is_not_a_lost_link(monkeypatch):
    """Kart bir an veri almazsa komut atlanır, bağlantı ancak uzun sürerse kopmuş sayılır."""
    monkeypatch.setattr(link, "STUCK_S", 0.4)
    ends = pty.openpty()
    try:
        x = link.Link(os.ttyname(ends[1]))
        with pytest.raises(link.LinkError, match="şu an veri almıyor"):
            for _ in range(5000):
                x.send("DRIVE", speed=[0, 0, 0], battery_mv=0)
        assert x.lost is None
        while os.read(ends[0], 65536) and not (x._full_since is None):
            try:
                x.send("DRIVE", speed=[1, 2, 3], battery_mv=0)
            except link.LinkError:
                continue
        assert x.lost is None and x._full_since is None
        with pytest.raises(link.LinkError):
            for _ in range(5000):
                x.send("DRIVE", speed=[0, 0, 0], battery_mv=0)
        time.sleep(0.5)
        with pytest.raises(link.LinkError):
            x.send("DRIVE", speed=[0, 0, 0], battery_mv=0)
        assert x.lost and "veri almıyor" in x.lost
        assert wait(lambda: not x._serial.is_open)  # port bırakıldı
    finally:
        for f in ends:
            os.close(f)


def test_wrong_side_is_refused(board):
    links, _ = link.find([board.ports[0]])
    try:
        links[0].side = protocol.Side.SAG
        with pytest.raises(link.LinkError, match="iki kart da"):
            Rover([links[0], links[0]], config.load(), beat=False)
    finally:
        links[0].close()


# ---------------------------------------------------------------- küçük parçalar


def test_config_rejects_nonsense(tmp_path, monkeypatch):
    path = tmp_path / "rover.yaml"
    monkeypatch.setenv("IGDIR_ROVER_CONFIG", str(path))
    assert config.load().path == config.DEFAULTS
    path.write_text("lidar_yaw: 2.5\n", encoding="utf-8")
    assert config.load().lidar_yaw == 2.5 and config.load().wheel_radius == 0.1
    path.write_text("wheel_radius: 10\n", encoding="utf-8")
    with pytest.raises(ValueError, match="wheel_radius"):
        config.load()
    path.write_text("teker: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="bilinmeyen ayar"):
        config.load()


def test_nmea():
    def line(body: str) -> str:
        return f"${body}*{nmea.checksum(body):02X}"

    fix = nmea.Fix()
    assert nmea.update(fix, line("GNGGA,101500.00,3955.42200,N,04402.70000,E,1,09,0.8,850.1,M,20.0,M,,"))
    assert fix.lat == pytest.approx(39.9237) and fix.lon == pytest.approx(44.045) and fix.satellites == 9
    assert nmea.update(fix, line("GPRMC,101500.00,A,3955.42,S,04402.70,W,1.94384,90.0,251226,,,A"))
    assert fix.speed == pytest.approx(1.0, abs=1e-4)
    assert not nmea.update(fix, "$GPGGA,1,2*00")
    assert nmea.update(fix, line("GPGGA,101500.00,,,,,0,03,,,M,,M,,"))
    assert fix.lat is None and fix.satellites == 3


def test_wheel_names_follow_the_boards():
    assert [WHEEL_NAMES[s * 3 + k] for s in protocol.Side for k in range(3)] == list(WHEEL_NAMES)


def test_radio_module_settings(capsys):
    """Ayar kipindeki E32 modülünün yerine geçen sahte seri port."""
    master, slave = pty.openpty()
    stored = bytearray(e32.FACTORY)

    def module() -> None:
        while True:
            try:
                data = os.read(master, 16)
            except OSError:
                return
            if data == b"\xc1\xc1\xc1":
                os.write(master, bytes(stored))
            elif data[:1] == b"\xc0" and len(data) == 6:
                stored[:] = data
                os.write(master, data)

    threading.Thread(target=module, daemon=True).start()
    port = os.ttyname(slave)
    assert e32.main(["--port", port]) == 0
    assert "433 MHz (kanal 23), 20 dBm" in capsys.readouterr().out
    assert e32.main(["--port", port, "--guc", "10", "--kanal", "24"]) == 0
    assert bytes(stored) == bytes.fromhex("C000001A1847")
    assert e32.main(["--port", port, "--kanal", "40"]) == 1
    assert "bandının dışında" in capsys.readouterr().err
    os.close(slave)
    os.close(master)
