"""Kamera karesinde kaya ve numune alanı bulan küçük sinir ağı.

Ağ `ml/train.py` ile simülasyon karelerinde eğitilir ve burada OpenCV'nin DNN modülüyle çalıştırılır.
Uzaklıklar tek kameradan, zeminin düz olduğu varsayımıyla hesaplanır: eğimli arazide sapma büyür.
"""

from __future__ import annotations

import json
import math
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

DATA = Path(__file__).resolve().parent.parent / "data"
MODEL = DATA / "vision.onnx"
METRICS = DATA / "vision_metrics.json"

#: Ağın girdisi 640x352: 640x360 karenin en üst 8 satırı (gökyüzü) kesilir
WIDTH, FULL, TOP = 640, 360, 8
HEIGHT = FULL - TOP
STRIDE = 4
KINDS = ("kaya", "numune")
LABELS = {"kaya": "Kaya", "numune": "Numune alanı"}
MEAN = np.array([0.40, 0.48, 0.60], np.float32)  # BGR
STD = 0.22
#: Bu olasılığın üstündeki bitişik hücreler tek bir numune alanı sayılır
PATCH = 0.4
#: Tek kamera uzaklığı düz zemin varsayar. 1° eğim farkı, kamera yüksekliğinin 15 katı uzakta yaklaşık %25 hata yapar; ötesi verilmez.
RELIABLE = 15
SAMPLES = DATA / "vision_samples"


@dataclass(frozen=True)
class CameraView:
    """Kameranın bakışı. Açılar derece, yukarı ve sol artı."""

    hfov: float = 96.0
    tilt: float = -8.0
    height: float = 0.40
    pan: float = 0.0
    #: Fıçı bozulması katsayısı (arayüzdeki mercek modeliyle aynı)
    k: float = 0.0
    #: Kameranın rover merkezine göre ileri konumu (m)
    forward: float = 0.0

    @property
    def focal(self) -> float:
        """Odak uzaklığı; görüntünün yarı genişliği 1 birim sayılır."""
        return 1.0 / math.tan(math.radians(self.hfov) / 2)


def undistort(x: Any, y: Any, k: float) -> tuple[Any, Any]:
    s = (1 + k * (x * x + y * y)) / (1 + k)
    return x * s, y * s


def scale_map(view: CameraView, w: int = WIDTH, h: int = FULL) -> np.ndarray:
    """Her pikselde, düz zeminde 1 metrenin kaç piksel tuttuğu. Ufkun üstünde sıfırın altına iner."""
    x = (np.arange(w, dtype=np.float32) + 0.5) / w * 2 - 1
    y = (h / 2 - np.arange(h, dtype=np.float32) - 0.5) / (w / 2)
    gx, gy = np.meshgrid(x, y)
    _, uy = undistort(gx, gy, view.k)
    t = math.radians(view.tilt)
    down = -(math.sin(t) + math.cos(t) * uy / view.focal)
    return (view.focal * w / 2 * down / max(view.height, 0.05)).astype(np.float32)


def tensor(bgr: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """640x360 BGR kare ve ölçek haritasından ağın 4 kanallı girdisi."""
    img = (bgr[TOP:].astype(np.float32) / 255 - MEAN) / STD
    s = np.log2(np.maximum(scale[TOP:], 4) / 64) / 4
    return np.concatenate([img, s[..., None]], axis=2).transpose(2, 0, 1)


def decode(heat: np.ndarray, size: np.ndarray, thresholds: tuple[float, float] = (0.35, 0.5), limit: int = 60) -> list[tuple[int, float, np.ndarray]]:
    """Ağın çıktısını (sınıf, güven, x0 y0 x1 y1 piksel) kutularına çevirir.

    Kaya ısı haritasındaki tepedir. Numune alanı ise sınırı belirsiz bir zemin lekesi olduğu için bölge olarak bulunur.
    """
    h = heat[0]
    peak = (h >= cv2.dilate(h, np.ones((3, 3), np.uint8))) & (h > thresholds[0])
    found: list[tuple[int, float, np.ndarray]] = []
    for j, i in zip(*np.nonzero(peak)):
        l, t, r, b = np.exp(size[:, j, i]) * STRIDE
        cx, cy = (i + 0.5) * STRIDE, (j + 0.5) * STRIDE
        found.append((0, float(h[j, i]), np.array([cx - l, cy - t, cx + r, cy + b])))
    n, label, stats, _ = cv2.connectedComponentsWithStats((heat[1] > PATCH).astype(np.uint8), connectivity=8)
    for q in range(1, n):
        x, y, w, hh, area = stats[q]
        conf = float(heat[1][label == q].mean())
        if area >= 4 and conf > thresholds[1]:
            found.append((1, conf, np.array([x, y, x + w, y + hh], float) * STRIDE))
    found.sort(key=lambda f: -f[1])
    keep: list[tuple[int, float, np.ndarray]] = []
    for f in found:
        if all(f[0] != k[0] or _overlap(f[2], k[2]) < 0.45 for k in keep):
            keep.append(f)
        if len(keep) >= limit:
            break
    return keep


def _overlap(a: np.ndarray, b: np.ndarray) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    small = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return max(inter / union, 0.6 * inter / small)


def ground_point(view: CameraView, u: float, v: float, aspect: float) -> tuple[float, float] | None:
    """Görüntü konumunun (0..1) düz zemindeki karşılığı: rover ekseninde ileri ve sola uzaklık (m)."""
    x, y = undistort(u * 2 - 1, (1 - v * 2) / aspect, view.k)
    t = math.radians(view.tilt)
    f = view.focal
    down = -(math.sin(t) + math.cos(t) * y / f)
    if down < 0.008:
        return None
    s = view.height / down
    ahead, left = s * (math.cos(t) - math.sin(t) * y / f), -s * x / f
    p = math.radians(view.pan)
    return view.forward + ahead * math.cos(p) - left * math.sin(p), ahead * math.sin(p) + left * math.cos(p)


class Detector:
    def __init__(self, model: Path = MODEL) -> None:
        self.net = cv2.dnn.readNetFromONNX(str(model))
        self.lock = threading.Lock()
        self.metrics: dict[str, Any] = json.loads(METRICS.read_text("utf-8")) if METRICS.exists() else {}
        c = self.metrics.get("classes", {})
        self.thresholds = tuple(float(c.get(k, {}).get("threshold", t)) for k, t in zip(KINDS, (0.35, 0.5)))

    def run(self, bgr: np.ndarray, scale: np.ndarray) -> list[tuple[int, float, np.ndarray]]:
        """640x360 kare için piksel kutuları (kesilen üst satırlar geri eklenir)."""
        with self.lock:
            self.net.setInput(tensor(bgr, scale)[None])
            heat, size = self.net.forward(["heat", "size"])
        out = decode(heat[0], size[0], self.thresholds)
        return [(c, p, np.clip(b + [0, TOP, 0, TOP], 0, [WIDTH, FULL, WIDTH, FULL])) for c, p, b in out]

    def detect(self, image: np.ndarray, view: CameraView = CameraView(), near: bool = False) -> dict[str, Any]:
        """Kareyi işler. near: kol kamerası gibi zemine dik bakan kamerada uzaklık hesaplanmaz."""
        t0 = time.perf_counter()
        h, w = image.shape[:2]
        # 16:9 olmayan kare, oranı bozulmadan boşlukla tamamlanır
        s = min(WIDTH / w, FULL / h)
        nw, nh = round(w * s), round(h * s)
        ox, oy = (WIDTH - nw) // 2, (FULL - nh) // 2
        frame = np.full((FULL, WIDTH, 3), 118, np.uint8)
        frame[oy : oy + nh, ox : ox + nw] = cv2.resize(image, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        full = CameraView(math.degrees(2 * math.atan(math.tan(math.radians(view.hfov) / 2) * WIDTH / nw)), view.tilt, view.height, view.pan, view.k, view.forward)
        out = []
        for n, (c, conf, b) in enumerate(self.run(frame, scale_map(full))):
            x0, y0, x1, y1 = (b[0] - ox) / nw, (b[1] - oy) / nh, (b[2] - ox) / nw, (b[3] - oy) / nh
            x0, y0, x1, y1 = (float(min(max(v, 0.0), 1.0)) for v in (x0, y0, x1, y1))
            if x1 - x0 < 0.003 or y1 - y0 < 0.003:
                continue
            kind = KINDS[c]
            d: dict[str, Any] = {"id": f"cv{n}", "kind": kind, "label": LABELS[kind], "box": [x0, y0, x1 - x0, y1 - y0], "conf": round(conf, 3), "distance": None, "bearing": None, "threat": False}
            if not near:
                self._range(d, view, w / h)
            out.append(d)
        return {"detections": out, "ms": round((time.perf_counter() - t0) * 1000, 1), "method": "OpenCV DNN", "size": [w, h]}

    @staticmethod
    def _range(d: dict[str, Any], view: CameraView, aspect: float) -> None:
        x, y, w, h = d["box"]
        rock = d["kind"] == "kaya"
        p = ground_point(view, x + w / 2, y + h if rock else y + h / 2, aspect)
        if p is None or math.hypot(*p) > 60:
            return
        a, b = (ground_point(view, q, y + h if rock else y + h / 2, aspect) for q in (x, x + w))
        width = math.hypot(a[0] - b[0], a[1] - b[1]) if a and b else 0.0
        dist = math.hypot(*p)
        if rock:  # kutunun altı kayanın ön yüzüdür, merkez yarıçap kadar arkadadır
            dist += width / 2
        bearing = math.degrees(math.atan2(p[1], p[0]))
        d["bearing"] = round(bearing, 1)
        if dist <= RELIABLE * view.height:
            d["distance"] = round(dist, 2)
        tall = width * (h / aspect) / max(w, 1e-6)
        d["threat"] = bool(rock and tall > 0.1 and dist < 3.5 and abs(bearing) < 80 and abs(p[1]) < 0.45 + width / 2)


def sample_frames() -> list[dict[str, Any]]:
    """Eğitimde kullanılmayan arazilerden etiketli örnek kareler."""
    out = []
    for d in json.loads((SAMPLES / "labels.json").read_text("utf-8")):
        out.append(d | {"image": cv2.imread(str(SAMPLES / d["file"])), "view": CameraView(**d["view"])})
    return out


def compare(found: list[dict[str, Any]], truth: list[dict[str, Any]], min_conf: float = 0.5) -> tuple[int, int, int]:
    """Doğru, yanlış ve kaçırılan sayısı. Güveni düşük (küçük, puslu) gerçek nesneler ne ödül ne ceza getirir."""

    def iou(a: list[float], b: list[float]) -> float:
        w, h = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
        return w * h / (a[2] * a[3] + b[2] * b[3] - w * h) if w > 0 and h > 0 else 0.0

    used: set[int] = set()
    hit = wrong = 0
    for d in sorted(found, key=lambda q: -q["conf"]):
        scores = [(iou(d["box"], t["box"]), i) for i, t in enumerate(truth) if t["kind"] == d["kind"] and i not in used]
        best = max(scores, default=(0.0, -1))
        if best[0] > 0.25:
            used.add(best[1])
            hit += truth[best[1]]["conf"] >= min_conf
        else:
            wrong += 1
    return hit, wrong, sum(t["conf"] >= min_conf and i not in used for i, t in enumerate(truth))
