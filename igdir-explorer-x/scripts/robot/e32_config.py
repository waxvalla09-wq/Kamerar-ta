#!/usr/bin/env python3
"""Telsiz modülünü ayarlar. Komutlar: python3 scripts/robot/e32_config.py --help"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from igdir.robot.e32 import main  # noqa: E402

sys.exit(main())
