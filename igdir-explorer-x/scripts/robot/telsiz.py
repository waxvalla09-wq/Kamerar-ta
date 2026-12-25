#!/usr/bin/env python3
"""Yer telsizi: telemetriyi gösterir, uzaktan durdurur. python3 scripts/robot/telsiz.py --port /dev/ttyUSB0"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from igdir.robot.radio import main  # noqa: E402

sys.exit(main())
