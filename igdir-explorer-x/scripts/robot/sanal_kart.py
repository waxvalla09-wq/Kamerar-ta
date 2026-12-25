#!/usr/bin/env python3
"""Kart yazılımını bilgisayarda çalıştırır. Donanım yokken başka bir uçbirimde: python3 scripts/robot/bench.py --sanal durum"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from igdir.robot.virtual import DIR, build  # noqa: E402

try:
    program = build()
except RuntimeError as e:
    sys.exit(str(e))
print(f"Portlar: {DIR}/sol, {DIR}/sag, {DIR}/telsiz. Komutlar için: yardim. Kapatmak için Ctrl+C.", flush=True)
os.execv(program, [str(program), "--dizin", str(DIR), *sys.argv[1:]])
