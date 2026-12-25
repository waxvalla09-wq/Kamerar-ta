"""Malzeme ve satın alma uçları."""

from __future__ import annotations

import re
import time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from ...core.sizing import catalog
from ..deps import Conf, Db, fail, require_session
from ..materials import Materials
from ..prices import PriceChecker

router = APIRouter(prefix="/api/materials", dependencies=[Depends(require_session)], tags=["materials"])
Tier = Literal["ekonomik", "orta", "gelismis"]


def materials(db: Db) -> Materials:
    return Materials(db)


def checker(request: Request) -> PriceChecker:
    return request.app.state.prices


Mat = Annotated[Materials, Depends(materials)]
Check = Annotated[PriceChecker, Depends(checker)]


class LineBody(BaseModel):
    tier: Tier
    included: bool | None = None
    option: str | None = Field(None, max_length=60)
    offer: str | None = Field(None, max_length=80)
    qty: int | None = Field(None, ge=0, le=999)


class PrefsBody(BaseModel):
    tier: Tier | None = None
    budget: float | None = Field(None, ge=0, le=1e8)
    usd_rate: float | None = Field(None, ge=0, le=10_000)


class PurchaseBody(BaseModel):
    status: Literal["bekliyor", "siparis", "geldi"]
    note: str = Field("", max_length=300)
    paid: float | None = Field(None, ge=0, le=1e8)


class PriceBody(BaseModel):
    price: float | None = Field(None, gt=0, le=1e7)


class CheckBody(BaseModel):
    tier: Tier | None = None
    #: Yalnızca listedeki ürünler, seçilen ürünlerin bütün satıcıları ya da tek kalemin bütün seçenekleri
    scope: Literal["liste", "saticilar", "kalem"] = "liste"
    item: str | None = Field(None, max_length=60)


@router.get("/catalog")
def get_catalog() -> dict[str, Any]:
    return catalog()


@router.get("")
def get_state(m: Mat, tier: Tier | None = None) -> dict[str, Any]:
    return m.state(tier)


@router.put("/lines/{item}")
def put_line(item: str, body: LineBody, m: Mat) -> dict[str, Any]:
    if item not in m.items:
        raise fail(404, "unknown_item", "Katalogda böyle bir kalem yok.")
    changes: dict[str, Any] = {}
    sent = body.model_fields_set
    if "option" in sent and body.option is not None:
        if body.option not in m.options[item]:
            raise fail(422, "unknown_option", "Bu kalemde böyle bir ürün yok.")
        changes["option_id"] = body.option
    if "offer" in sent:
        if body.offer is not None and body.offer not in m.keys:
            raise fail(422, "unknown_offer", "Katalogda böyle bir satıcı bağlantısı yok.")
        changes["offer_id"] = body.offer
    if "included" in sent:
        changes["included"] = body.included
    if "qty" in sent:
        changes["qty"] = body.qty or None
    if changes:
        m.update_line(body.tier, item, changes)
    return m.state(body.tier)


@router.delete("/lines")
def reset_lines(tier: Tier, m: Mat, item: str | None = None) -> dict[str, Any]:
    if item:
        m.db.run("DELETE FROM bom_lines WHERE tier = ? AND item_id = ?", (tier, item))
    else:
        m.db.run("DELETE FROM bom_lines WHERE tier = ?", (tier,))
    return m.state(tier)


@router.put("/prefs")
def put_prefs(body: PrefsBody, m: Mat) -> dict[str, Any]:
    changes = {k: getattr(body, k) for k in body.model_fields_set}
    if changes.get("tier", "x") is None:
        del changes["tier"]
    m.set_prefs(**{k: v or None if k != "tier" else v for k, v in changes.items()})
    return m.state()


@router.put("/purchases/{item}")
def put_purchase(item: str, body: PurchaseBody, m: Mat) -> dict[str, Any]:
    if item not in m.items:
        raise fail(404, "unknown_item", "Katalogda böyle bir kalem yok.")
    if body.status == "bekliyor" and not body.note and body.paid is None:
        m.db.run("DELETE FROM purchases WHERE item_id = ?", (item,))
    else:
        m.db.run(
            "INSERT INTO purchases (item_id, status, note, paid, updated_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT (item_id) DO UPDATE SET status = excluded.status, note = excluded.note, paid = excluded.paid, updated_at = excluded.updated_at",
            (item, body.status, body.note.strip(), body.paid, time.time()),
        )
    return m.state()


@router.put("/prices/{key:path}")
def put_price(key: str, body: PriceBody, m: Mat) -> dict[str, Any]:
    if key not in m.keys:
        raise fail(404, "unknown_offer", "Katalogda böyle bir satıcı bağlantısı yok.")
    if body.price is None:
        m.db.run("DELETE FROM manual_prices WHERE key = ?", (key,))
    else:
        m.db.run("INSERT INTO manual_prices (key, price, updated_at) VALUES (?, ?, ?) ON CONFLICT (key) DO UPDATE SET price = excluded.price, updated_at = excluded.updated_at", (key, round(body.price, 2), time.time()))
    return m.state()


@router.get("/check")
def check_status(c: Check) -> dict[str, Any]:
    return c.job | {"enabled": c.enabled}


@router.post("/check", status_code=202)
async def start_check(body: CheckBody, m: Mat, c: Check) -> dict[str, Any]:
    if not c.enabled:
        raise fail(403, "disabled", "Fiyat doğrulama kapalı. .env dosyasında IGDIR_PRICE_CHECK_ENABLED=true yapın.")
    if body.scope == "kalem":
        if body.item not in m.items:
            raise fail(404, "unknown_item", "Katalogda böyle bir kalem yok.")
        ids = [f["id"] for o in m.items[body.item]["options"] for f in o["offers"]]
    else:
        lines = [r for r in m.lines(body.tier or m.prefs()["tier"], m.prices()) if r["included"] and not r["made"]]
        ids = [r["offer"] for r in lines] if body.scope == "liste" else [f["id"] for r in lines for f in m.options[r["item"]][r["option"]]["offers"]]
    return c.start(ids) | {"enabled": True}


@router.get("/photo/{option}")
def photo(option: str, db: Db, conf: Conf) -> FileResponse:
    row = db.one("SELECT file FROM photos WHERE option_id = ?", (option,))
    if not row or not re.fullmatch(r"[0-9a-f]{24}\.webp", row["file"]) or not (path := conf.data_dir / "photos" / row["file"]).is_file():
        raise fail(404, "no_photo", "Bu ürünün fotoğrafı yok.")
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/export.csv")
def export(m: Mat, tier: Tier | None = None) -> Response:
    t = tier or m.prefs()["tier"]
    return Response(m.csv(t), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="malzeme-listesi-{t}.csv"'})
