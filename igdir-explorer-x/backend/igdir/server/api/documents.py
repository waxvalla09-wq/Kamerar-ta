"""Belge merkezi uçları: belgeler, PDF dosyaları, kapak bilgileri ve görev raporları."""

from __future__ import annotations

import threading
import unicodedata
from typing import Any

from fastapi import APIRouter, Depends, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from ...docs import library, pdf
from ...docs.source import TIER_NAMES, Source
from ..deps import Db, Rt, fail, require_session
from .missions import mission as find_mission

router = APIRouter(prefix="/api", dependencies=[Depends(require_session)], tags=["documents"])
_press = threading.Lock()  # aynı anda tek PDF hazırlanır


class Member(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=80)
    role: str = Field("", max_length=80)


class IdentityBody(BaseModel):
    """Kapaklarda ve ön tasarım raporunda görünen takım bilgileri. Yalnız bu sunucuda saklanır."""

    model_config = ConfigDict(str_strip_whitespace=True)
    team: str = Field("", max_length=120)
    school: str = Field("", max_length=160)
    advisor: str = Field("", max_length=120)
    event: str = Field("", max_length=160)
    members: list[Member] = Field([], max_length=30)


def file_name(title: str) -> str:
    """Belge başlığından dosya adı: igdir-explorer-x-on-tasarim-raporu"""
    text = unicodedata.normalize("NFKD", title.replace("ı", "i").replace("İ", "I")).encode("ascii", "ignore").decode().lower()
    return "-".join(["igdir-explorer-x", *"".join(c if c.isalnum() else " " for c in text).split()])


def _file(doc: dict[str, Any]) -> Response:
    with _press:
        data = pdf.render(doc)
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{file_name(doc["title"])}.pdf"'})


def _document(id: str, db: Db) -> dict[str, Any]:
    if id not in library.BY_ID:
        raise fail(404, "not_found", "Böyle bir belge yok.")
    return library.document(id, Source(db))


@router.get("/documents")
def catalog(db: Db) -> dict[str, Any]:
    s = Source(db)
    return {
        "groups": [{"id": g, "title": title, "items": [{"id": e.id, "title": e.title, "lead": e.lead, "file": f"{file_name(e.title)}.pdf"} for e in library.CATALOG if e.group == g]} for g, title in library.GROUPS.items()],
        "identity": s.identity,
        "tier": TIER_NAMES[s.tier],
    }


@router.put("/documents/identity")
def put_identity(body: IdentityBody, db: Db) -> dict[str, Any]:
    db.set_setting("documents", body.model_dump())
    return body.model_dump()


@router.get("/documents/figures/{name}")
def figure(name: str) -> FileResponse:
    known = {f.name: f for f in pdf.FIGURES.glob("*.jpg")}
    if name not in known:
        raise fail(404, "not_found", "Resim bulunamadı.")
    return FileResponse(known[name], headers={"Cache-Control": "private, max-age=3600"})


@router.get("/documents/{id}.pdf")
def document_pdf(id: str, db: Db) -> Response:
    return _file(_document(id, db))


@router.get("/documents/{id}")
def document(id: str, db: Db) -> dict[str, Any]:
    return pdf.on_screen(_document(id, db))


@router.get("/missions/{mission_id}/report.pdf")
def report_pdf(mission_id: str, db: Db, rt: Rt) -> Response:
    return _file(library.mission_report(find_mission(mission_id, db, rt), Source(db)))


@router.get("/missions/{mission_id}/report")
def report(mission_id: str, db: Db, rt: Rt) -> dict[str, Any]:
    return library.mission_report(find_mission(mission_id, db, rt), Source(db))
