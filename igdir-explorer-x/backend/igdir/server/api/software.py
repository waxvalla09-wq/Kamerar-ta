"""Yazılım Merkezi uçları: modüller, denemeler, kaynak dosyalar ve betikler."""

from __future__ import annotations

import ast
import json
import platform
import secrets
import time
import tomllib
from dataclasses import asdict
from functools import lru_cache
from importlib import metadata
from typing import Annotated, Any, AsyncIterator, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from ...software.checks import CHECKS
from ...software.sdk import MAX_TIME, reference
from ..config import PROJECT_ROOT
from ..deps import Conf, Db, Rt, client_ip, fail, require_session
from ..software import MAX_SCRIPTS, SoftwareLab, catalog, editable, modules, sources

router = APIRouter(prefix="/api", dependencies=[Depends(require_session)], tags=["software"])
MAX_CODE = 200_000
MAX_SAVED = 200
Code = Annotated[str, Field(max_length=MAX_CODE)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
EXAMPLES = PROJECT_ROOT / "backend" / "igdir" / "software" / "examples"


class TestBody(BaseModel):
    modules: list[str] = Field(default_factory=list, max_length=20)


class DraftFile(BaseModel):
    path: str = Field(max_length=200)
    code: Code


class DraftBody(BaseModel):
    files: list[DraftFile] = Field(min_length=1, max_length=8)


class ScriptBody(BaseModel):
    name: Name
    code: Code


class RunBody(BaseModel):
    code: Code
    pace: Literal[0, 1, 5, 20] = 5


def lab(request: Request) -> SoftwareLab:
    return request.app.state.software


Lab = Annotated[SoftwareLab, Depends(lab)]


def allowed(conf: Conf) -> None:
    if not conf.code_runner_enabled:
        raise fail(403, "code_runner_off", "Kod çalıştırma sunucu ayarlarında kapalı (IGDIR_CODE_RUNNER_ENABLED).")


def _module(id: str) -> dict[str, Any]:
    if id not in CHECKS:
        raise fail(404, "unknown_module", "Böyle bir modül yok.")
    return modules()[id]


def stream(events: AsyncIterator[dict[str, Any]]) -> StreamingResponse:
    """Her satırı bir JSON olan yanıt. Sıkıştırma olayları biriktirir, bu yüzden kapalıdır."""

    async def body() -> AsyncIterator[str]:
        try:
            async for e in events:
                yield json.dumps(e, ensure_ascii=False) + "\n"
        finally:
            await events.aclose()  # type: ignore[attr-defined]

    return StreamingResponse(body(), media_type="application/x-ndjson", headers={"Content-Encoding": "identity", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------------- modüller


@lru_cache(maxsize=1)
def _wanted() -> dict[str, str]:
    """Paket adı -> pyproject.toml'da istenen sürüm."""
    from packaging.requirements import Requirement

    file = PROJECT_ROOT / "backend" / "pyproject.toml"
    if not file.exists():
        return {}
    project = tomllib.loads(file.read_text("utf-8"))["project"]
    rows = [Requirement(t) for t in [*project["dependencies"], *(t for extra in project["optional-dependencies"].values() for t in extra)]]
    return {q.name: str(q.specifier) for q in rows}


def _version(dist: str) -> str | None:
    try:
        return metadata.version(dist)
    except metadata.PackageNotFoundError:
        return None


@router.get("/software")
def software(conf: Conf) -> dict[str, Any]:
    """Modüllerin tanımı ve bu bilgisayardaki sürümler."""
    data = catalog()
    rows = [
        m | {
            "deps": [d | {"wanted": _wanted().get(d["dist"], ""), "version": _version(d["dist"])} if d["dist"] else d for d in m["deps"]],
            "files": [f | {"editable": editable(f["path"]), "missing": not (PROJECT_ROOT / f["path"]).is_file()} for f in m["files"]],
        }
        for m in data["modules"]
    ]
    return {
        "layers": data["layers"], "modules": rows, "order": list(CHECKS), "runner": conf.code_runner_enabled,
        "machine": {"python": platform.python_version(), "system": f"{platform.system()} {platform.machine()}"},
    }


@router.get("/software/state")
def state(lab: Lab) -> dict[str, Any]:
    """Süren deneme, sıra ve son sonuçların özeti."""
    return lab.state()


@router.post("/software/test")
async def test(body: TestBody, lab: Lab, db: Db) -> dict[str, Any]:
    """Denemeleri sıraya koyar. Liste boşsa bütün modüller denenir."""
    ids = body.modules or list(CHECKS)
    for id in ids:
        _module(id)
    lab.enqueue(ids)
    return lab.state()


@router.post("/software/cancel")
async def cancel(lab: Lab) -> dict[str, Any]:
    lab.cancel()
    return lab.state()


@router.get("/software/source")
def source(path: str) -> dict[str, Any]:
    """Modülün listelediği kaynak dosya."""
    if path not in sources():
        raise fail(404, "unknown_file", "Bu dosya listede yok.")
    file = PROJECT_ROOT / path
    if not file.is_file():
        raise fail(404, "missing_file", "Dosya bu kurulumda bulunmuyor.")
    text = file.read_text("utf-8")
    return {"path": path, "code": text, "lines": text.count("\n") + (not text.endswith("\n")), "editable": editable(path), "changed": file.stat().st_mtime}


@router.get("/software/{id}/result")
def result(id: str, lab: Lab) -> dict[str, Any]:
    _module(id)
    if (r := lab.result(id)) is None:
        raise fail(404, "no_result", "Bu modül henüz denenmedi.")
    return r


@router.post("/software/{id}/draft", dependencies=[Depends(allowed)])
def draft(id: str, body: DraftBody, request: Request, lab: Lab, db: Db) -> StreamingResponse:
    """Taslak dosyalarla deneme. Projenin dosyaları değişmez."""
    _module(id)
    for f in body.files:
        if not editable(f.path):
            raise fail(422, "not_editable", f"{f.path} burada denenemez.")
    db.audit("draft_test", f"{id}: {', '.join(f.path for f in body.files)}"[:300], client_ip(request))
    return stream(lab.draft(id, {f.path: f.code for f in body.files}))


# ---------------------------------------------------------------------- betikler


@lru_cache(maxsize=1)
def examples() -> list[dict[str, str]]:
    out = []
    for f in sorted(EXAMPLES.glob("*.py")):
        text = f.read_text("utf-8")
        title, _, about = (ast.get_docstring(ast.parse(text)) or f.stem).partition("\n")
        out.append({"id": f.stem, "name": title.strip(), "text": " ".join(about.split()), "code": text})
    return out


def _saved(db: Db, id: str) -> dict[str, Any]:
    if not (r := db.one("SELECT id, name, code, updated_at FROM scripts WHERE id = ?", (id,))):
        raise fail(404, "unknown_script", "Betik bulunamadı.")
    return r


@router.get("/scripts")
def scripts(db: Db, conf: Conf) -> dict[str, Any]:
    return {
        "scripts": db.all("SELECT id, name, updated_at FROM scripts ORDER BY updated_at DESC"), "examples": examples(), "reference": reference(),
        "limits": {"compute_s": conf.code_runner_timeout_s, "simulated_s": MAX_TIME, "at_once": MAX_SCRIPTS}, "runner": conf.code_runner_enabled,
    }


@router.post("/scripts/run", dependencies=[Depends(allowed)])
def run(body: RunBody, request: Request, lab: Lab, rt: Rt, db: Db) -> StreamingResponse:
    """Betiği simülasyondaki arazinin ayrı bir kopyasında çalıştırır. Bağlantı kapanınca betik durur."""
    if lab.scripts >= MAX_SCRIPTS:
        raise fail(409, "busy", f"Aynı anda en çok {MAX_SCRIPTS} betik çalışabilir. Birini durdurun.")
    db.audit("script_run", f"{len(body.code.splitlines())} satır", client_ip(request))
    return stream(lab.script(body.code, asdict(rt.sim.world.params), body.pace))


@router.get("/scripts/{id}")
def script(id: str, db: Db) -> dict[str, Any]:
    return _saved(db, id)


@router.post("/scripts")
def create(body: ScriptBody, db: Db) -> dict[str, Any]:
    if db.one("SELECT COUNT(*) AS n FROM scripts")["n"] >= MAX_SAVED:  # type: ignore[index]
        raise fail(409, "full", f"En çok {MAX_SAVED} betik saklanır. Kullanmadıklarınızı silin.")
    id = secrets.token_hex(5)
    db.run("INSERT INTO scripts (id, name, code, updated_at) VALUES (?, ?, ?, ?)", (id, body.name, body.code, time.time()))
    return _saved(db, id)


@router.put("/scripts/{id}")
def save(id: str, body: ScriptBody, db: Db) -> dict[str, Any]:
    _saved(db, id)
    db.run("UPDATE scripts SET name = ?, code = ?, updated_at = ? WHERE id = ?", (body.name, body.code, time.time(), id))
    return _saved(db, id)


@router.delete("/scripts/{id}")
def delete(id: str, db: Db) -> dict[str, bool]:
    _saved(db, id)
    db.run("DELETE FROM scripts WHERE id = ?", (id,))
    return {"ok": True}
