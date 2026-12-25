#!/usr/bin/env python3
"""Rover kartlarını dener ve kalibre eder. Komutlar: python3 scripts/robot/bench.py --help"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from igdir.robot.bench import main  # noqa: E402

sys.exit(main())
