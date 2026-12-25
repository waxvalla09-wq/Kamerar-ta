"""Üretim kılavuzu, ilerleme kaydı ve bağlantı planı uçları."""

from __future__ import annotations

import re
import time
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ...core import wiring
from ...core.guide import guide, marks
from ..db import Database
from ..deps import Db, fail, require_session
from ..materials import Materials

router = APIRouter(prefix="/api", dependencies=[Depends(require_session)], tags=["guide"])
#: Tel kodu şemadaki etikettir: G01, M1-13. "k" kart üstündeki lehim bağlantısıdır: Bk4
WIRE = re.compile(r"w:[A-Z]\d{0,2}-?k?\d{1,3}")


class MarkBody(BaseModel):
    item: str = Field(max_length=40)
    done: bool


class NoteBody(BaseModel):
    note: str = Field(max_length=4000)


def _progress(db: Database) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for r in db.all("SELECT step_id, item_id FROM guide_progress WHERE done = 1 ORDER BY updated_at"):
        out.setdefault(r["step_id"], []).append(r["item_id"])
    return out


def _step(step: str) -> set[str]:
    if step not in marks():
        raise fail(404, "unknown_step", "Kılavuzda böyle bir adım yok.")
    return marks()[step]


@router.get("/guide")
def get_guide(db: Db) -> dict[str, Any]:
    return guide() | {"progress": _progress(db), "notes": {r["step_id"]: r["note"] for r in db.all("SELECT step_id, note FROM guide_notes")}}


@router.put("/guide/{step}/progress")
def put_mark(step: str, body: MarkBody, db: Db) -> dict[str, Any]:
    if body.item not in _step(step) and not WIRE.fullmatch(body.item):
        raise fail(404, "unknown_mark", "Bu adımda böyle bir satır yok.")
    db.run("INSERT INTO guide_progress VALUES (?, ?, ?, ?) ON CONFLICT (step_id, item_id) DO UPDATE SET done = excluded.done, updated_at = excluded.updated_at", (step, body.item, int(body.done), time.time()))
    return {"step": step, "done": _progress(db).get(step, [])}


@router.put("/guide/{step}/note")
def put_note(step: str, body: NoteBody, db: Db) -> dict[str, Any]:
    _step(step)
    if body.note.strip():
        db.run("INSERT INTO guide_notes VALUES (?, ?, ?) ON CONFLICT (step_id) DO UPDATE SET note = excluded.note, updated_at = excluded.updated_at", (step, body.note, time.time()))
    else:
        db.run("DELETE FROM guide_notes WHERE step_id = ?", (step,))
    return {"step": step, "note": body.note}


@router.get("/wiring")
def get_wiring(db: Db, tier: Literal["ekonomik", "orta", "gelismis"] | None = None) -> dict[str, Any]:
    """Operatörün malzeme listesindeki ürünlere göre bağlantı planı. Belgesi olmayan ürünün teli çizilmez."""
    m = Materials(db)
    tier = tier or m.prefs()["tier"]
    return {"tier": tier} | wiring.build(m.selection(m.lines(tier, m.prices())))
