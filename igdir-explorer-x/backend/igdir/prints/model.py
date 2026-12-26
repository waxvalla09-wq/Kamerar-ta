"""3B modelin okuduğu dosyalar: basılan parçaların ve kesilen plakaların hafif geometrisi, cıvata başları, ürünlerin yerleri.

Laboratuvar, dijital ikiz, kılavuz ve ROS modeli aynı dosyayı kullanır, böylece ekrandaki şekil basılacak şekildir.
Orta kademenin ürünleriyle ve başlangıç ölçüleriyle üretilir. Parça tasarımı ya da ölçü değişince yenilenir:

    python -m igdir.prints.model
    node scripts/meshes.mjs          ROS ağları, geliştirme sunucusu açıkken
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
from manifold3d import Manifold

from ..core.sizing import catalog
from ..core.spec import DATA_DIR
from . import arm as A
from . import bought, measure, registry
from . import fittings as F
from . import mast as M
from . import panels as W
from . import plates as L
from . import sampling as K
from . import suspension as U
from . import wheel as T
from .assembly import frame_of
from .export import mesh
from .measure import Dims
from .mech import camera_screws, camera_size
from .piece import Piece, Place
from .rover import BASE_TOP, BOGIE, BOGIE_Y, CY, DECK, DIFF_ARM, DIFF_BAR, DIFF_X, FRONT, HIGH, HORN, KNEE, LOW, MIDDLE, PIVOT, PLATE, PROFILE, REAR, ROCKER_Y, TRIM, WHEEL_Y, along, angle, unit
from .shape import box, spots, text

OUT = DATA_DIR.parents[2] / "frontend/src/three/rover"
#: Yakından ve uzaktan bakılan modeldeki şekil hatası (mm). Uzak görünümde ince duvar bozuluyorsa bir sonraki küçük değer kullanılır.
NEAR, FAR = 0.2, (2.0, 1.4, 1.0, 0.7, 0.5)
#: Gövdenin ya da başka parçaların içinde kalanlar uzak görünümde çizilmez
INNER = {
    "panel_yan/cerceve", "panel_yan/ek_uzun", "panel_yan/ek_kisa", "panel_uc/on_lama", "panel_uc/arka_lama", "diferansiyel_gobek/ara_burc", "diferansiyel_gobek/alt_disk",
    "kamera_basligi/mil", "kamera_basligi/pul", "kamera_basligi/kart_cubugu", "kamera_basligi/ara_burc", "kol_tabani/kaplin", "kol_tabani/ara_burc", "kol_tabani/aski", "karusel/pinyon", "batarya_yatagi/yatak",
}  # fmt: skip


def options() -> dict[str, str | None]:
    return {k: v["option"] for k, v in catalog()["tiers"]["orta"]["picks"].items() if v}


class Pack:
    """Noktalar parça kutusunun içinde 16 bit tam sayıdır, üçgenler de 16 bittir"""

    def __init__(self) -> None:
        self.blob = bytearray()
        self.rows: dict[str, dict[str, Any]] = {}

    def add(self, key: str, body: Manifold, at: Iterable[tuple[str, Place | None]]) -> None:
        x = body.bounding_box()
        lo, size = np.array(x[:3]), np.maximum(np.array(x[3:]) - x[:3], 1e-6)
        levels = []
        near = body.simplify(NEAR)
        for part in [near] if key in INNER else [near, _far(body)]:
            v, t = mesh(part)
            if len(v) >= 65536:
                raise ValueError(f"{key}: çok ayrıntılı")
            # Sadeleşen ağın noktaları kutudan kıl payı taşabilir
            q = np.clip(np.round((v - lo) / size * 65535), 0, 65535).astype("<u2")
            levels.append([self._put(q), len(v), self._put(t.astype("<u2")), len(t)])
        rows = [{"frame": f} | ({"m": [round(float(c), 5) for c in m[:3].reshape(-1)]} if m is not None and not np.allclose(m, np.eye(4)) else {}) for f, m in at]
        self.rows[key] = {"lo": [round(float(c), 4) for c in lo], "size": [round(float(c), 4) for c in size], "levels": levels, "at": rows}

    def _put(self, a: np.ndarray) -> int:
        at = len(self.blob)
        self.blob += a.tobytes()
        self.blob += b"\0" * (-len(self.blob) % 4)
        return at


def bolts(d: Dims) -> dict[str, list[list[float]]]:
    """Görünen cıvata başları: oturduğu nokta, yönü (±1, ±2, ±3: x, y, z) ve M ölçüsü. Yalnız görünüş içindir, adetler kayıtlardadır."""
    out: dict[str, list[list[float]]] = {}

    def add(group: str, size: int, axis: int, points: Iterable[tuple[float, float, float]]) -> None:
        out.setdefault(group, []).extend([*(round(c, 2) for c in p), axis, size] for p in points)

    half = U.plug(d) / 2
    add("guverte", 5, 3, [(*p, DECK) for p in L.DECK_BOLTS])
    add("sasi", 5, -3, [(*p, BASE_TOP - PLATE) for p in L.BASE_BOLTS])
    add("batarya", 4, 3, [(F.BATTERY_X + x, y, BASE_TOP + F.FLOOR) for x, y in F.tray_ears(d)])
    skin = [*W.FRONT_TABS, *W.REAR_TABS, *W._frame_screws(), *W.TOP_STRIP, *W.LOW_STRIP, *W._strip(*W.STRIP_Z, 4), *W._hatch_screws()]
    r = max(TRIM["hub"], d.motor_mil_kacik + sum(U._pod_radius(d)[1:]) + 3)
    legs = {
        "rocker": (ROCKER_Y, [(PIVOT, KNEE, TRIM["pivot"], TRIM["knee"]), (KNEE, FRONT, TRIM["knee"], r), (PIVOT, BOGIE, TRIM["pivot"], TRIM["rear"])]),
        "bogie": (BOGIE_Y, [(BOGIE, MIDDLE, TRIM["bogie"], r), (BOGIE, REAR, TRIM["bogie"], r)]),
    }
    hubs = {"front": (FRONT, KNEE), "middle": (MIDDLE, BOGIE), "rear": (REAR, BOGIE)}
    e = d.motor_mil_kacik
    face = [*spots(U._pod_radius(d)[1] + U.RIM, 4, 45, (e, 0)), *(p for p in spots(d.motor_delik_cap / 2, 6, 30, (e, 0)) if math.hypot(*p) > d.motor_burc_cap / 2 + 3)]
    for s, k in ((1, "+"), (-1, "-")):
        inner = s * (CY - PROFILE / 2 - PLATE)
        add("sasi", 5, -2 * s, [(x, inner, z) for x in (-20, 20) for z in (LOW, HIGH)])
        add("panel" + k, 5, 2 * s, [(x, s * (W.FACE + 3.05), z) for x, z in W.BOLTS])
        add("panel" + k, 3, 2 * s, [(x, s * W.OUT, z) for x, z in skin])
        for name, (y, struts) in legs.items():
            for a, b, ta, tb in struts:
                u, long = unit(a, b), math.dist(a, b)
                ends = [along(a, u, t) for q in U.BOLTS for t in (ta + q, long - tb - q)]
                add(name + k, 4, 2 * s, [(x, s * (y + d.kutu_dis / 2), z) for x, z in ends])
        for name, hub in hubs.items():
            m = U._pod_places([hub])[0 if s > 0 else 1]
            add(f"motor_{name}{k}", 3, 2 * s, [tuple((m @ (x, U.FACE_OUT, z, 1))[:3]) for x, z in face])
        add("diferansiyel", 4, 3, [(DIFF_X, s * 17.5, DECK + U.BAR_Z + 12.4), (DIFF_X, s * 170, DECK + U.BAR_Z + d.kutu_dis / 2)])
        add("diferansiyel", 6, 3, [(DIFF_X, s * DIFF_ARM, DECK + U.BAR_Z + half)])
        add("sonar_on", 3, 1, [(279.5 + 2.4, s * W.FRONT_SONAR[0] + q * 17.5, W.FRONT_SONAR[1]) for q in (-1, 1)])
        add("sonar_arka", 3, -1, [(-279.5 - 2.4, s * W.REAR_SONAR[0], W.REAR_SONAR[1] + q * 17.5) for q in (-1, 1)])
        add("on_panel", 5, 1, [(253.5, s * 100, HIGH)])
        add("arka_panel", 5, -1, [(-253.5, s * 100, HIGH)])
        add("teker" + k, 3, 2 * s, [(FRONT[0] + x, s * (WHEEL_Y + T.DISC_OUT), FRONT[1] + z) for x, z in spots(T.SCREW_R, 6)])
    add("on_panel", 3, 1, [(279.5, y, z) for y, z in W._end_strip_screws(True) if z < 350])
    add("arka_panel", 3, -1, [(-279.5, y, z) for y, z in W._end_strip_screws(False)])

    mx, my = M.MAST
    add("direk", 4, 3, [(mx + x, my + y, DECK + 6) for x, y in spots(M.FLANGE_R, 6, M.FLANGE_TURN)])
    # Sıkma bilezikleri: kulağın ortası bilezikten 4,6 mm dışarıda, cıvata başı yarığın bir yanındadır
    ri = d.boru_dis / 2 + d.bosluk_boru
    low = M.TUBE_TOP - M.COLLAR
    add("direk", 3, -2, [(mx - ri - 10.6, my - 6.8, DECK + z) for z in (33.5, 42.5)] + [(mx - ri - 10, my - 6.8, low + z) for z in (5.5, 14.5)])
    add("direk", 4, 3, [(mx, my, M.HUB_SEAT + 3)])
    add("catal", 3, 3, [(mx + x, my + y, M.YOKE_HI - 2.4) for x, y in spots(17.4, 4, 45)])
    add("catal", 4, -2, [(mx, my - M.EAR_OUT, M.TILT)])
    _, x1, y, z = M.BOX
    add("bas", 3, 1, [(mx + x1 + M.FACE_T + (2.4 if b > 0 else 0), my + a * (y - 5), M.TILT + b * (z - 5)) for a in (-1, 1) for b in (-1, 1)])
    add("lidar", 4, 3, [(M.LIDAR[0] + a * M.LIDAR_BOLTS[0], M.LIDAR[1] + b * M.LIDAR_BOLTS[1], DECK + 5) for a in (-1, 1) for b in (-1, 1)])
    add("gnss", 3, 3, [(M.GNSS[0] + x, M.GNSS[1] + y, DECK + M.DISC_LO + M.DISC_T + 2.4) for x, y in M.GNSS_CAP])

    bx, by, _ = A.BASE
    sh = DECK + A.SH
    add("kol_taban", 4, 3, [(bx + x, by + y, DECK + 6) for x, y in A.M4_AT])
    add("kol_taban", 5, 3, [(bx + x, by + y, DECK + 12) for x, y in A.M5_AT])
    for s in (1, -1):
        add("kol_ust", 4, 2 * s, [(bx + x, by + s * A.P_OUT, sh + z) for x, z in (*A.NEAR_BOLTS, *A.LAP_BOLTS, *A.CAGE_BOLTS)])
    add("kol_ust", 4, -2, [(bx + A.UPPER, by - A.R_CHEEK[0] - 10.3, sh)])
    left = A.elbow_face(d) + d.ds_kol + 5
    add("kol_on", 3, 2, [(bx + A.UPPER + x, by + left, sh + z) for x, z in spots(10, 4, 45)])
    add("kol_on", 4, -2, [(bx + A.UPPER + A.FORE, by + A.wrist_floor(d) - 16.05, sh)])
    add("kol_on", 3, 3, [(bx + A.UPPER + x, by + ri + 10, sh + 6.8) for x in (107.5, 117, 219, 229)])
    wx = bx + A.UPPER + A.FORE
    add("bilek", 3, 2, [(wx + x, by + 18.5 + d.std_kol + 5, sh + z) for x, z in spots(7.5, 4, 45)])
    add("kol_kamera", 3, 1, [(wx + A.TOOL_HI + 5, by + s * camera_screws(d.kol_kart_en), sh + A.CAM_Z) for s in (-1, 1)])
    add("matkap", 3, 1, [(wx + A.TOOL_HI + 4, by + A.DRILL[0] + s * 11, sh + A.DRILL[1]) for s in (-1, 1)])
    add("karusel", 4, 3, [*((K.AT[0] + x, K.AT[1] + y, DECK + K.BASE_T) for x, y in K.base_bolts()), (*K.AT, DECK + K.POST_TOP + 3)])
    return out


def places(d: Dims) -> dict[str, Any]:
    """Satın alınan ürünlerin montajdaki yerleri ve ölçüleri (mm). bought.py ile aynı sabitlerden okunur."""
    half = U.plug(d) / 2
    servo = lambda k: {q: getattr(d, f"{k}_{q}") for q in ("boy", "en", "yuk", "mil", "kulak", "delik_boy", "delik_en", "kol")}  # noqa: E731
    _, h_on, dep_on = camera_size(d.on_kart_en, d.on_kart_boy, d.on_derin)
    return {
        "node": half, "tube": d.kutu_dis, "bearing_ear": d.rulman_delik / 2, "clamp_ear": d.tutucu_delik / 2, "bogie_shaft": bought.BOGIE_SHAFT,
        "pod": {"off": d.motor_mil_kacik, "face": U.FACE_OUT - U.FACE_T, "out": U.FACE_OUT, "cap": d.motor_cap, "boss": d.motor_burc_cap, "shaft": d.motor_mil_boy, "trim": max(TRIM["hub"], d.motor_mil_kacik + sum(U._pod_radius(d)[1:]) + 3)},
        "hub": {"af": d.kaplin_af, "long": d.kaplin_boy, "from": U.FACE_OUT + 3.8, "disc": T.DISC_OUT},
        "differential": {"axis": U.BAR_Z, "washer": U.WASHER, "under": U.UNDER, "bar": DIFF_BAR, "eye_y": ROCKER_Y - half - 4.6, "eye_z": U.BAR_Z - half - 4.6},
        "battery": {"x": F.BATTERY_X, "z": BASE_TOP + F.FLOOR, "boy": d.batarya_boy, "en": d.batarya_en, "straps": F.strap_x(d)},
        "cable": {"r": d.kablo_demet / 2, "in": d.kutu_dis / 2 + 1.9 + d.kablo_demet / 2 + 0.3},
        "clips": {"rocker": [105, 185, 90, 100], "bogie": [95, 95]},
        "mast": {"r": d.boru_dis / 2, "lo": M.FOOT, "hi": M.TUBE_TOP - DECK, "seat": M.PLATE_HI - M.PAN, "center": M.CENTER, "ear": M.EAR_OUT, "window": M.PLATE_LO - 11 - DECK},
        "head": {"face": M.BOX[1] + M.FACE_T, "back": M.BOX[0], "lens": d.direk_mercek_cap / 2, "gap": d.direk_mercek_aralik / 2, "card": [d.direk_kart_en, d.direk_kart_boy]},
        "lidar": {"top": M.LIDAR[2] - d.lidar_tarama - DECK, "scan": d.lidar_tarama},
        "gnss": {"lo": M.DISC_LO, "t": M.DISC_T},
        "front": {"x": M.SEAT[0], "z": M.SEAT[1], "deep": dep_on, "high": h_on, "lens": d.on_mercek_cap / 2},
        "lamp": {"y": W.LAMP[0], "z": W.LAMP[1], "en": d.far_en, "boy": d.far_boy},
        "sonar": {"front": W.FRONT_SONAR, "rear": W.REAR_SONAR, "r": d.sonar_cap / 2},
        "arm": {"plate": A.P_OUT, "elbow": A.elbow_face(d), "tube": [A.TUBE_LO, A.TUBE_HI], "wrist": 18.5, "u": A.U_LO, "tool": A.TOOL_HI, "camera": A.CAM_Z, "camera_front": A.TOOL_HI + camera_size(d.kol_kart_en, d.kol_kart_boy, d.kol_derin)[2], "camera_lens": d.kol_mercek_cap / 2, "jam": A.JAM, "table": A.TABLE_HI, "servo": A.COUPLER[0] - d.std_kol, "bearings": [0, d.r608_en + A.SPREAD]},
        "carousel": {"servo": K.SERVO[0], "floor": K.FLOOR, "seat": K.SEAT},
        "servo": {"ds": servo("ds"), "std": servo("std"), "mikro": {q: getattr(d, f"mikro_{q}") for q in ("boy", "en", "mil", "alt", "kulak", "delik", "kol")}},
        "drill": {"en": d.n20_en, "boy": d.n20_boy, "bit": d.matkap_uc / 2},
    }  # fmt: skip


def _title() -> dict[str, Any]:
    """Yan panele oyulan yazının çevre çizgileri, kendi ortasına göre. Model yazıyı bundan boyalı gösterir."""
    s = text(W.NAME, W.NAME_SIZE, stroke=W.NAME_STROKE)
    x0, y0, x1, y1 = s.bounds()
    return {"at": W.NAME_AT, "box": [round(v, 2) for v in (x0, y0, x1, y1)], "loops": [[round(float(c), 2) for p in loop for c in p] for loop in s.simplify(0.03).to_polygons()]}


def build() -> tuple[dict[str, Any], bytes]:
    picked = options()
    values, _ = measure.resolve(picked)
    d = Dims(values)
    pack = Pack()
    for entry, (pieces, _) in registry.build(values).items():
        if entry in ("deneme", "mastar"):
            continue
        for p in pieces:
            if p.needed(picked):
                pack.add(f"{entry}/{p.id}", _plain(entry, p), _where(p))
    for which, key, side in (("taban", "taban", 1), ("guverte", "guverte", 1), ("mil", "mil_sol", 1), ("mil", "mil_sag", -1), ("gnss", "gnss", 1)):
        pack.add(f"plaka/{key}", L.solid(d, which, side), [("govde", None)])
    turn = {k: round(-angle(unit(hub, toward)), 4) for k, (hub, toward) in (("front", (FRONT, KNEE)), ("middle", (MIDDLE, BOGIE)), ("rear", (REAR, BOGIE)))}
    return {"pieces": pack.rows, "bolts": bolts(d), "places": places(d), "turn": turn, "title": _title()}, bytes(pack.blob)


def _far(body: Manifold) -> Manifold:
    for tol in FAR:
        s = body.simplify(tol)
        if abs(s.volume() / body.volume() - 1) < 0.13:
            break
    return s


def _plain(entry: str, p: Piece) -> Manifold:
    """0,2 mm derin yazı modelde ayrıca boyanır, oyuğu doldurulur"""
    if entry != "panel_yan" or not p.id.endswith("_arka"):
        return p.body
    s = 1 if p.id.startswith("sol") else -1
    x, z = W.NAME_AT
    return p.body + box(x - 74.5, x + 74.5, *sorted((s * (W.OUT - 0.4), s * W.OUT)), z - 7, z + 9.5)


def _where(p: Piece) -> list[tuple[str, Place | None]]:
    if p.loose:
        return [("", None)]
    return [(frame_of(p.link, b, i), m) for i, (b, m) in enumerate(zip(p.placed(), p.places, strict=True))]


def write(folder: Path = OUT) -> None:
    head, blob = build()
    (folder / "printed.json").write_text(json.dumps(head, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")
    (folder / "printed.bin").write_bytes(blob)


if __name__ == "__main__":
    write()
    for f in ("printed.json", "printed.bin"):
        print(f, f"{(OUT / f).stat().st_size / 1024:.0f} KB")
