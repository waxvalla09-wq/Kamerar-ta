"""Yazılım Merkezi: modül denemeleri, taslaklar, betik çalıştırıcı."""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from igdir.server.software import catalog, clean_env, editable, sources
from igdir.software.checks import CHECKS
from igdir.software.report import Report
from igdir.software.sdk import Rover, reference
from igdir.software.workspace import ROOT

BACKEND = ROOT / "backend"
EXAMPLES = sorted((BACKEND / "igdir" / "software" / "examples").glob("*.py"))


def script(code: str, folder: Path, compute_s: float = 20, seed: int = 2026) -> list[dict]:
    """Betiği sunucunun yaptığı gibi ayrı süreçte çalıştırır."""
    job = {"code": code, "world": {"seed": seed}, "pace": 0, "compute_s": compute_s}
    run = subprocess.run([sys.executable, "-I", str(BACKEND / "igdir/software/sandbox.py")], input=json.dumps(job).encode(), capture_output=True, cwd=folder, env=clean_env(str(folder)), timeout=90)
    return [json.loads(line) for line in run.stdout.decode().splitlines()]


def said(events: list[dict]) -> list[str]:
    return [e["text"] for e in events if e["t"] in ("print", "log")]


def error(events: list[dict]) -> dict:
    return next(e for e in events if e["t"] == "error")


# ---------------------------------------------------------------------- modüller


def test_catalog_matches_checks_and_files():
    d = catalog()
    ids = [m["id"] for m in d["modules"]]
    assert sorted(ids) == sorted(CHECKS)
    layers = {layer["id"] for layer in d["layers"]}
    for m in d["modules"]:
        assert m["layer"] in layers and m["how"] and m["test"]["limits"] and m["install"]
        for f in m["files"]:
            assert (ROOT / f["path"]).is_file(), f["path"]
        for v in m["measured"]:
            assert v["where"] and v["date"]


def test_listed_topics_exist_in_the_rover_software():
    """Ekrandaki veri akışı uydurma olmasın: her konu düğümlerde, ayar dosyalarında ya da köprüde geçer."""
    text = "".join(f.read_text("utf-8") for f in (ROOT / "ros2_ws/src").rglob("*") if f.suffix in (".py", ".yaml", ".xml") and "igdir_core" not in f.parts)
    text += (BACKEND / "igdir/server/bridge/rosbridge.py").read_text("utf-8")
    standard = {"/plan", "/map", "/odometry/filtered", "/navigate_to_pose", "/goal_pose"}  # hazır düğümlerin kendi konu adları
    for m in catalog()["modules"]:
        for t in [r["topic"] for r in [*m["inputs"], *m["outputs"]]] + m["topics"]:
            if t.startswith("/") and t not in standard:
                name = t.removesuffix("/*").lstrip("/")
                assert name in text, f"{m['id']}: {t}"


@pytest.mark.parametrize("module", ["sensor", "kol", "slam", "opencv", "nav2"])
def test_check_passes(module):
    r = Report()
    importlib.import_module(f"igdir.software.checks.{CHECKS[module]}").run(r)
    d = r.result()
    assert d["ok"], [c for c in d["checks"] if c["state"] == "fail"]
    json.dumps(d)


def test_check_notices_a_broken_module(monkeypatch):
    """Bozuk kinematikle kol denemesi kalmalı: deneme gerçekten ölçüyor."""
    from igdir.core import arm

    good = arm.forward
    monkeypatch.setattr(arm, "forward", lambda q: (p := good(q)) | {"tip": (p["tip"][0] + 0.02, *p["tip"][1:])})
    check = importlib.import_module("igdir.software.checks.arm")
    if hasattr(check, "forward"):
        monkeypatch.setattr(check, "forward", arm.forward)
    r = Report()
    check.run(r)
    assert not r.result()["ok"]


def test_command_line_runs_one_module():
    run = subprocess.run([sys.executable, "-m", "igdir.software.run", "kol"], cwd=BACKEND, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr
    assert "Hepsi geçti." in run.stdout
    assert subprocess.run([sys.executable, "-m", "igdir.software.run", "yok"], cwd=BACKEND, capture_output=True, timeout=60).returncode == 2


# ---------------------------------------------------------------------- betikler


@pytest.mark.parametrize("file", EXAMPLES, ids=lambda f: f.stem)
def test_example_runs(file, tmp_path):
    events = script(file.read_text("utf-8"), tmp_path)
    end = events[-1]
    assert end["t"] == "end" and end["ok"], [e for e in events if e["t"] == "error"]
    assert end["stats"]["distance_m"] > 3 and said(events)
    assert not [e for e in events if e["t"] == "event" and e["level"] == "critical"]


def test_script_reports_the_failing_line(tmp_path):
    e = error(script("import rover\n\ndef git(x):\n    rover.goto(x, 0)\n\ngit(500)\n", tmp_path))
    assert e["line"] == 4 and e["text"]
    e = error(script("def f(:\n  pass", tmp_path))
    assert e["kind"] == "SyntaxError" and e["line"] == 1


@pytest.mark.parametrize(("code", "word"), [
    (f"open({str(BACKEND / 'var' / 'igdir.db')!r}, 'rb')", "okuyamaz"),
    (f"open({str(ROOT / '.env')!r})", "okuyamaz"),
    (f"import sqlite3; sqlite3.connect({str(BACKEND / 'var' / 'igdir.db')!r})", "veritaban"),
    (f"open({str(BACKEND / 'igdir' / 'core' / 'spec.py')!r}, 'a')", "yazabilir"),
    ("import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000')", "ağa"),
    ("import subprocess; subprocess.run(['ls'])", "çalıştıramaz"),
    ("import os; os.system('ls')", "çalıştıramaz"),
    ("import os; os.fork()", "süreç"),
])
def test_script_stays_in_its_box(code, word, tmp_path):
    assert word in error(script(code, tmp_path))["text"]


def test_script_can_use_a_temporary_file(tmp_path):
    assert said(script("open('a.txt', 'w').write('1'); print(open('a.txt').read())", tmp_path)) == ["1"]


@pytest.mark.skipif(os.name != "posix", reason="işlemci sınırı yalnız Linux ve macOS'ta var")
def test_endless_loop_is_stopped(tmp_path):
    t = time.monotonic()
    e = error(script("while True:\n    pass", tmp_path, compute_s=2))
    assert "süresi doldu" in e["text"] and e["line"] in (1, 2)
    assert time.monotonic() - t < 30


def test_reference_covers_every_command():
    names = {r["name"] for r in reference()}
    assert {"drive", "move", "turn", "goto", "scan", "sample", "mission", "candidates", "plot"} <= names
    assert names == {"home"} | {n for n in vars(Rover) if not n.startswith("_")}
    assert all(r["doc"] for r in reference())


# ---------------------------------------------------------------------- uçlar


def lines(response) -> list[dict]:
    assert response.status_code == 200, response.text
    assert "content-encoding" not in response.headers or response.headers["content-encoding"] == "identity"
    return [json.loads(line) for line in response.text.splitlines()]


def wait_idle(client, limit: float = 60) -> dict:
    end = time.monotonic() + limit
    while time.monotonic() < end:
        s = client.get("/api/software/state").json()
        if not s["running"] and not s["queue"]:
            return s
        time.sleep(0.1)
    raise AssertionError("Denemeler bitmedi.")


def test_software_needs_a_session(anon):
    for path in ("/api/software", "/api/software/state", "/api/scripts", "/api/software/source?path=backend/igdir/core/arm.py"):
        assert anon.get(path).status_code == 401
    assert anon.post("/api/scripts/run", json={"code": "print(1)"}).status_code == 401


def test_module_test_is_run_and_kept(client):
    d = client.get("/api/software").json()
    assert len(d["modules"]) == 10 and d["runner"]
    assert client.get("/api/software/kol/result").status_code == 404
    s = client.post("/api/software/test", json={"modules": ["kol", "sensor"]}).json()
    assert set(s["queue"]) | {(s["running"] or {}).get("module")} >= {"kol", "sensor"}
    s = wait_idle(client)
    assert s["results"]["kol"]["ok"] and s["results"]["sensor"]["ok"] and not s["results"]["kol"]["stale"]
    r = client.get("/api/software/kol/result").json()
    assert r["checks"] and r["blocks"] and "backend/igdir/core/arm.py" in r["used"]
    assert not any(".venv" in p for p in r["used"])
    assert client.post("/api/software/test", json={"modules": ["yok"]}).status_code == 404


def test_cancel_stops_the_running_test(client):
    client.post("/api/software/test", json={"modules": ["merak5", "python"]})
    end = time.monotonic() + 20
    while time.monotonic() < end and not (client.get("/api/software/state").json()["running"] or {}).get("step", "Başlatılıyor") != "Başlatılıyor":
        time.sleep(0.05)
    client.post("/api/software/cancel")
    s = wait_idle(client, 10)
    assert s["results"] == {}


def test_result_becomes_old_when_a_file_changes(client, tmp_path, monkeypatch):
    from igdir.server import software

    (tmp_path / "a.py").write_text("1")
    monkeypatch.setattr(software, "PROJECT_ROOT", tmp_path)
    row = {"ok": True, "summary": "", "passed": 1, "total": 1, "took_s": 1, "checks": [], "blocks": [], "used": ["a.py"]}
    client.app.state.db.run("INSERT INTO module_tests VALUES (?, ?, ?, ?)", ("kol", time.time() + 5, 1, json.dumps(row)))
    assert client.get("/api/software/state").json()["results"]["kol"]["stale"] is False
    os.utime(tmp_path / "a.py", (time.time() + 60, time.time() + 60))
    client.app.state.software._stale = (0.0, {})
    assert client.get("/api/software/state").json()["results"]["kol"]["stale"] is True


def test_draft_is_tested_without_touching_the_project(client):
    path = "backend/igdir/core/arm.py"
    file = ROOT / path
    before = file.read_text("utf-8")
    good = lines(client.post("/api/software/kol/draft", json={"files": [{"path": path, "code": before + "\n# taslak\n"}]}))
    assert good[-1]["t"] == "result" and good[-1]["result"]["ok"], good[-1]
    assert path in good[-1]["result"]["used"]
    broken = lines(client.post("/api/software/kol/draft", json={"files": [{"path": path, "code": "raise RuntimeError('bozuk taslak')\n"}]}))[-1]["result"]
    assert not broken["ok"] and "bozuk taslak" in json.dumps(broken, ensure_ascii=False)
    assert file.read_text("utf-8") == before
    assert client.get("/api/software/kol/result").status_code == 404  # taslağın sonucu modülün sonucu sayılmaz


def test_draft_cannot_read_the_password_file(client):
    code = f"open({str(ROOT / '.env')!r}).read()\n"
    d = lines(client.post("/api/software/kol/draft", json={"files": [{"path": "backend/igdir/core/arm.py", "code": code}]}))[-1]["result"]
    assert not d["ok"] and "okuyamaz" in json.dumps(d, ensure_ascii=False)


def test_only_listed_files_are_shown(client):
    r = client.get("/api/software/source", params={"path": "backend/igdir/core/arm.py"}).json()
    assert "def inverse" in r["code"] and r["editable"]
    for path in (".env", "../.env", "backend/igdir/server/security.py", "backend/var/igdir.db", "/etc/passwd"):
        assert client.get("/api/software/source", params={"path": path}).status_code == 404
    assert not editable("ml/train.py") and "ml/train.py" in sources()
    r = client.post("/api/software/kol/draft", json={"files": [{"path": "ml/train.py", "code": ""}]})
    assert r.status_code == 422


def test_scripts_are_saved_and_run(client):
    r = client.post("/api/scripts", json={"name": " Deneme ", "code": "print(1)"}).json()
    assert r["name"] == "Deneme"
    client.put(f"/api/scripts/{r['id']}", json={"name": "Yeni", "code": "print(2)"})
    d = client.get("/api/scripts").json()
    assert [s["name"] for s in d["scripts"]] == ["Yeni"] and len(d["examples"]) == len(EXAMPLES)
    assert client.get(f"/api/scripts/{r['id']}").json()["code"] == "print(2)"
    assert client.post("/api/scripts", json={"name": "  ", "code": ""}).status_code == 422
    events = lines(client.post("/api/scripts/run", json={"code": "import rover\nrover.move(1)\nprint('bitti')", "pace": 0}))
    assert "bitti" in said(events) and events[-1]["ok"]
    assert client.app.state.software.scripts == 0
    client.delete(f"/api/scripts/{r['id']}")
    assert client.get(f"/api/scripts/{r['id']}").status_code == 404


def test_script_runs_on_the_simulated_terrain(client):
    """Betiğin arazisi ekrandaki simülasyonla aynıdır ama rover'ı ayrıdır."""
    client.post("/api/world", json={"seed": 77, "size": 60})
    before = client.app.state.runtime.sim
    code = "import rover\nprint(sorted((t.id, t.x, t.y) for t in rover.targets()))\nrover.move(2)"
    events = lines(client.post("/api/scripts/run", json={"code": code, "pace": 0}))
    want = str(sorted((t.id, round(t.x, 2), round(t.y, 2)) for t in before.targets.values()))
    assert said(events)[0] == want
    assert client.app.state.runtime.sim is before and before.distance < 0.5


def test_runner_can_be_switched_off(app_factory):
    from fastapi.testclient import TestClient

    from .conftest import HEADERS, PASSWORD

    with TestClient(app_factory(code_runner_enabled=False), headers=HEADERS) as c:
        c.post("/api/auth/login", json={"password": PASSWORD})
        assert c.post("/api/scripts/run", json={"code": "print(1)"}).json()["detail"]["code"] == "code_runner_off"
        assert c.post("/api/software/kol/draft", json={"files": [{"path": "backend/igdir/core/arm.py", "code": ""}]}).status_code == 403
        assert c.get("/api/scripts").json()["runner"] is False
