"""Üretim kılavuzu metni. Adımlar guide.json'da, ölçüler rover_spec.json'da, teller wiring.json'da durur."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from .spec import DATA_DIR, cutting_plan


@lru_cache(maxsize=1)
def guide() -> dict[str, Any]:
    return json.loads((DATA_DIR / "guide.json").read_text("utf-8")) | {"cutting": cutting_plan()}


@lru_cache(maxsize=1)
def marks() -> dict[str, set[str]]:
    """Adım başına işaretlenebilen satırlar. "a:" yapılacak iş, "t:" testtir."""
    return {s["id"]: {f"a:{x['id']}" for x in s["actions"]} | {f"t:{x['id']}" for x in s["tests"]} for s in guide()["steps"]}
