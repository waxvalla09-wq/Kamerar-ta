"""Python çekirdeği: kurulu paketler, derlenmeyen dosya, birim testleri."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import tomllib
from importlib import metadata

from ...docs import blocks as b
from ..report import Report
from ..workspace import ROOT

#: Rover'da ve sunucuda ortak olan hesapların testleri
TESTS = ("test_core.py", "test_field.py", "test_mission.py", "test_vision_tools.py", "test_wiring.py", "test_urdf.py")


def _versions(r: Report) -> None:
    file = ROOT / "backend" / "pyproject.toml"
    if not file.exists():
        r.skip("Paket sürümleri", "pyproject.toml bu kurulumda yok.")
        return
    from packaging.requirements import Requirement

    project = tomllib.loads(file.read_text("utf-8"))["project"]
    extras = project.get("optional-dependencies", {})
    rows, bad, must = [], [], [*project["dependencies"], *extras.get("server", [])]
    for text in [*must, *extras.get("robot", [])]:
        q = Requirement(text)
        try:
            have = metadata.version(q.name)
        except metadata.PackageNotFoundError:
            have = ""
        ok = bool(have) and q.specifier.contains(have, prereleases=True)
        if not ok and text in must:
            bad.append(q.name)
        rows.append([q.name, str(q.specifier) or "herhangi", have or "kurulu değil", "" if ok else "uymuyor" if text in must else "yalnız rover'da gerekir"])
    need = project["requires-python"]
    now = ".".join(map(str, sys.version_info[:3]))
    from packaging.specifiers import SpecifierSet

    r.verify("Python sürümü uygun", SpecifierSet(need).contains(now), now, f"İstenen {need}")
    r.verify("İstenen paketler kurulu", not bad, ", ".join(bad) or f"{len(rows)} paket")
    r.add(b.table(["Paket", "İstenen", "Kurulu", ""], rows, "llll"))


def _sources(r: Report) -> None:
    n = lines = 0
    broken = []
    for folder in ("backend/igdir", "backend/tests", "ros2_ws/src", "scripts", "ml"):
        for f in sorted((ROOT / folder).rglob("*.py")):
            if "igdir_core/igdir" in f.as_posix():
                continue
            text = f.read_text("utf-8")
            n, lines = n + 1, lines + text.count("\n")
            try:
                ast.parse(text, f.name)
            except SyntaxError as e:
                broken.append(f"{f.relative_to(ROOT)}:{e.lineno}")
    r.verify("Bütün Python dosyaları derleniyor", not broken, "; ".join(broken) or f"{n} dosya", f"{lines:,} satır".replace(",", "."))


def _tests(r: Report) -> str:
    folder = ROOT / "backend" / "tests"
    files = [str(folder / t) for t in TESTS if (folder / t).exists()]
    try:
        metadata.version("pytest")
    except metadata.PackageNotFoundError:
        files = []
    if not files:
        r.skip("Birim testleri", "pytest ya da test dosyaları bu kurulumda yok (geliştirme kurulumunda vardır).")
        return "Kurulum ve kaynak dosyalar sağlam."
    try:
        metadata.version("pytest-xdist")
        spread = ["-n", str(max(1, min(3, (os.cpu_count() or 2) - 1)))]
    except metadata.PackageNotFoundError:
        spread = []
    env = os.environ | {"OMP_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    run = subprocess.run([sys.executable, "-m", "pytest", *spread, "-p", "no:cacheprovider", "--durations=6", *files], cwd=ROOT / "backend", env=env, capture_output=True, text=True, timeout=300)
    tail = run.stdout.strip().splitlines()
    count = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|error|skipped)", tail[-1] if tail else "")}
    bad = count.get("failed", 0) + count.get("error", 0)
    r.verify("Birim testleri", run.returncode == 0, f"{count.get('passed', 0)} geçti, {bad} kaldı" + (f", {count['skipped']} atlandı" if "skipped" in count else ""))
    if run.returncode:
        r.add(b.code("\n".join(line for line in tail if line.startswith(("FAILED", "ERROR", "E  ")))[-3000:] or run.stderr[-3000:], "text"))
    slow = re.findall(r"^([\d.]+)s call\s+\S*::(\S+)", run.stdout, re.M)
    if slow:
        r.add(b.bars("En uzun süren testler", [n for _, n in slow], [float(s) for s, _ in slow], "s"))
    return f"{count.get('passed', 0)} birim testi geçti." if not bad else f"{bad} birim testi kaldı."


def run(r: Report) -> None:
    r.step("Kurulu paketler denetleniyor")
    _versions(r)
    r.step("Kaynak dosyalar okunuyor")
    _sources(r)
    r.step("Birim testleri çalışıyor")
    r.summary = _tests(r)
