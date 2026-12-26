"""Baskı parçaları: liste, ölçüler, STL/3MF/DXF dosyaları ve montaj denetimi."""

from __future__ import annotations

import asyncio
from typing import Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ...prints import plates, registry
from ...prints.measure import DimError
from ..deps import Db, fail, require_session
from ..prints import Prints

router = APIRouter(prefix="/api/prints", dependencies=[Depends(require_session)], tags=["prints"])
MIME = {"stl": "model/stl", "3mf": "model/3mf", "zip": "application/zip", "dxf": "image/vnd.dxf", "glb": "model/gltf-binary"}


class DimsBody(BaseModel):
    #: Boş bırakılan ölçü başlangıç değerine döner
    values: dict[str, float | None] = Field(max_length=200)


def _file(data: bytes, name: str) -> Response:
    ext = name.rsplit(".", 1)[1]
    return Response(data, media_type=MIME[ext], headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("")
async def get_state(db: Db) -> dict[str, Any]:
    return await asyncio.to_thread(lambda: Prints(db).state())


@router.put("/dims")
async def put_dims(body: DimsBody, db: Db) -> dict[str, Any]:
    p = Prints(db)
    try:
        p.save(body.values)
    except DimError as e:
        raise fail(422, "bad_dim", str(e)) from None
    return await asyncio.to_thread(p.state)


@router.post("/check")
async def check(db: Db) -> dict[str, Any]:
    return await asyncio.to_thread(lambda: Prints(db).check())


@router.get("/montaj.glb")
async def scene(db: Db) -> Response:
    return _file(await asyncio.to_thread(lambda: Prints(db).scene()), "montaj.glb")


@router.get("/plaka/{plate}.dxf")
async def plate(plate: str, db: Db) -> Response:
    p = await asyncio.to_thread(lambda: Prints(db).plate(plate))
    if p is None:
        raise fail(404, "unknown_plate", "Böyle bir plaka yok.")
    return _file(plates.dxf(p), f"{p.id}-{p.qty}adet-{plates.PLATE:g}mm.dxf")


@router.get("/tumu.zip")
async def everything(db: Db) -> Response:
    return _file(await asyncio.to_thread(lambda: Prints(db).archive()), "igdir-explorer-x-baski.zip")


@router.get("/{entry}.zip")
async def one_entry(entry: str, db: Db) -> Response:
    if entry not in registry.BY_ID:
        raise fail(404, "unknown_print", "Baskı listesinde böyle bir kalem yok.")
    return _file(await asyncio.to_thread(lambda: Prints(db).archive(entry)), f"{entry}.zip")


@router.get("/{entry}/{piece}.{ext}")
async def one_piece(entry: str, piece: str, ext: Literal["stl", "3mf"], db: Db) -> Response:
    p = Prints(db)
    found = await asyncio.to_thread(p.find, entry, piece)
    if found is None:
        raise fail(404, "unknown_print", "Baskı listesinde böyle bir parça yok.")
    if (why := registry.problem(found[1])) is not None:
        raise fail(409, "broken_print", why)
    return _file(await asyncio.to_thread(p.file, *found, ext), p.file_name(*found, ext))
