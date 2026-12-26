#!/usr/bin/env python3
"""Baskı parçalarını PrusaSlicer ile dilimler: filaman, süre ve uyarılar data/print_slices.json dosyasına yazılır.

    backend/.venv/bin/python scripts/slice_prints.py            hepsi
    backend/.venv/bin/python scripts/slice_prints.py jant kol   yalnız adı verilen kalemler

Sonuçlar baskı ayarı kaydının yerine geçmez: süre yazıcıya göre değişir. Amaç, her dosyanın gerçek bir dilimleyicide
desteksiz ve uyarısız dilimlendiğini görmek ve gereken filamanı bilmektir.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from igdir.prints import measure, model, registry  # noqa: E402
from igdir.prints.export import stl  # noqa: E402

OUT = ROOT / "backend/igdir/data/print_slices.json"
#: 0,4 mm uçlu, 220 x 220 mm tablalı sıradan bir yazıcı. Hızlar temkinlidir
PROFILE = {
    "nozzle_diameter": "0.4", "bed_shape": "0x0,220x0,220x220,0x220", "max_print_height": "250", "layer_height": "0.2", "first_layer_height": "0.2",
    "extrusion_width": "0.45", "perimeter_extrusion_width": "0.45", "external_perimeter_extrusion_width": "0.45", "infill_extrusion_width": "0.45",
    "solid_infill_extrusion_width": "0.45", "top_infill_extrusion_width": "0.42", "first_layer_extrusion_width": "0.5", "filament_diameter": "1.75",
    "temperature": "240", "bed_temperature": "80", "top_solid_layers": "5", "bottom_solid_layers": "4", "fill_pattern": "gyroid",
    "perimeter_speed": "70", "external_perimeter_speed": "45", "small_perimeter_speed": "30", "infill_speed": "90", "solid_infill_speed": "80",
    "top_solid_infill_speed": "40", "bridge_speed": "30", "gap_fill_speed": "30", "first_layer_speed": "25", "travel_speed": "150", "gcode_flavor": "marlin2",
    "machine_max_acceleration_extruding": "1200", "machine_max_acceleration_x": "1500", "machine_max_acceleration_y": "1500", "default_acceleration": "1000",
    "skirts": "1", "support_material": "0",
}  # fmt: skip
SOFT = {"perimeter_speed": "30", "external_perimeter_speed": "25", "infill_speed": "30", "solid_infill_speed": "30", "top_solid_infill_speed": "25", "filament_type": "FLEX"}
#: Dilimleyicinin baskıyı tehlikeye atan uyarıları. "Reversing even wall" çizgi üretecinin iç notudur, baskıyı etkilemez
WARN = re.compile(r"(?i)^(?!.*Reversing even wall).*(floating|loose|collaps|stability|empty layer|error|outside|thin)")


def slice_piece(tool: str, job: tuple[registry.Entry, object]) -> tuple[str, dict]:
    entry, piece = job
    walls, infill = entry.print_setting(piece.id)
    ini = PROFILE | {"perimeters": str(walls), "fill_density": f"{infill}%", "filament_type": "PETG", "filament_density": str(registry.DENSITY[entry.material]), "brim_width": str(entry.brim)}
    if entry.material != "PETG":
        ini |= SOFT
    if infill >= 100:
        ini["fill_pattern"] = "rectilinear"
    body = piece.printed()
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "p.stl").write_bytes(stl(body))
        (d / "p.ini").write_text("".join(f"{k} = {v}\n" for k, v in ini.items()))
        r = subprocess.run([tool, "--export-gcode", "--load", str(d / "p.ini"), "--center", "110,110", "-o", str(d / "p.gcode"), str(d / "p.stl")], capture_output=True, text=True)
        log = r.stdout + r.stderr
        if not (d / "p.gcode").exists():
            raise SystemExit(f"{entry.id}/{piece.id} dilimlenemedi:\n{log[-800:]}")
        code = (d / "p.gcode").read_text(errors="ignore")
    grams = re.search(r"; (?:total )?filament used \[g\] = ([\d.]+)", code)
    time = re.search(r"; estimated printing time \(normal mode\) = (.+)", code)
    minutes = sum(int(n) * k for n, k in ((m[1], u) for u, m in ((1440, re.search(r"(\d+)d", time[1])), (60, re.search(r"(\d+)h", time[1])), (1, re.search(r"(\d+)m", time[1]))) if m))
    row = {"g": round(float(grams[1]), 1), "min": max(minutes, 1), "cm3": round(body.volume() / 1000, 3)}
    warnings = sorted({re.sub(r"^(\[[^\]]*\]\s*)+", "", line.strip()) for line in log.splitlines() if WARN.search(line)})
    return f"{entry.id}/{piece.id}", row | ({"warnings": warnings} if warnings else {})


def main() -> None:
    tool = shutil.which("prusa-slicer") or shutil.which("PrusaSlicer")
    if not tool:
        raise SystemExit("PrusaSlicer bulunamadı.")
    version = re.search(r"PrusaSlicer-[\d.]+", subprocess.run([tool, "--help"], capture_output=True, text=True).stdout)
    old = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"pieces": {}}
    built = registry.build(measure.resolve(model.options())[0])  # orta yapılandırmanın ürünleriyle
    ids = sys.argv[1:] or [e.id for e in registry.ENTRIES]
    jobs = [(e, p) for e in registry.ENTRIES if e.id in ids for p in built[e.id][0]]
    keys = [f"{e.id}/{p.id}" for e in registry.ENTRIES for p in built[e.id][0]]
    rows = dict(old["pieces"])
    with ThreadPoolExecutor(4) as pool:
        for key, row in pool.map(lambda j: slice_piece(tool, j), jobs):
            rows[key] = row
            print(f"{key:40} {row['g']:7.1f} g {row['min'] // 60:3}:{row['min'] % 60:02}", *row.get("warnings", []), flush=True)
    text = ",\n".join(f"  {json.dumps(k)}: {json.dumps(rows[k], ensure_ascii=False)}" for k in keys if k in rows)
    OUT.write_text(f'{{\n "slicer": "{version[0].replace("-", " ") if version else "PrusaSlicer"}",\n "nozzle_mm": 0.4,\n "layer_mm": 0.2,\n "pieces": {{\n{text}\n }}\n}}\n', "utf-8")


if __name__ == "__main__":
    main()
