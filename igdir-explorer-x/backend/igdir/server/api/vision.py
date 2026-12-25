"""Kamera karesinde nesne algılama uçları. Kareler yalnızca bellekte işlenir, saklanmaz."""

from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Annotated, Literal

import cv2
import numpy as np
from fastapi import APIRouter, Depends, Query, Request

from ...core import vision
from ...core.spec import SPEC
from ..deps import fail, require_session

router = APIRouter(prefix="/api/vision", dependencies=[Depends(require_session)], tags=["vision"])
MAX_BYTES = 6_000_000
G = SPEC["geometry"]


@lru_cache(maxsize=1)
def detector() -> vision.Detector:
    return vision.Detector()


@router.get("/model")
def model() -> dict:
    """Ağın eğitim ve sınama bilgileri."""
    if not vision.MODEL.exists():
        raise fail(503, "no_model", "Algılayıcı dosyası bulunamadı.")
    m = detector().metrics
    return {k: v for k, v in m.items() if k != "curve"} | {"curve": m.get("curve", []), "size_kb": round(vision.MODEL.stat().st_size / 1024)}


@router.post("/detect")
async def detect(
    request: Request,
    camera: Literal["front", "mast"] = "front",
    hfov: Annotated[float, Query(ge=10, le=160)] = 96,
    tilt: Annotated[float, Query(ge=-90, le=90)] = -8,
    pan: Annotated[float, Query(ge=-360, le=360)] = 0,
    k: Annotated[float, Query(ge=0, le=0.6)] = 0,
) -> dict:
    """Gövdede JPEG, PNG ya da WebP bekler."""
    if int(request.headers.get("content-length") or 0) > MAX_BYTES:
        raise fail(413, "too_large", "Kare 6 MB sınırını aşıyor.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BYTES:
            raise fail(413, "too_large", "Kare 6 MB sınırını aşıyor.")
    c = G["front_camera"] if camera == "front" else {"x": G["mast"]["x"], "z": G["mast"]["head_z"]}
    view = vision.CameraView(hfov=hfov, tilt=tilt, height=c["z"], pan=pan if camera == "mast" else 0.0, k=k, forward=c["x"])

    def work() -> dict:
        img = cv2.imdecode(np.frombuffer(bytes(data), np.uint8), cv2.IMREAD_COLOR) if data else None
        if img is None:
            raise fail(422, "image", "Kare okunamadı. JPEG, PNG ya da WebP gönderin.")
        if max(img.shape[:2]) > 4096:
            raise fail(413, "too_large", "Kare 4096 pikselden büyük olamaz.")
        return detector().detect(img, view)

    return await asyncio.to_thread(work)
