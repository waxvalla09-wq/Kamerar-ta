"""Görüntü işleme: nesne algılayıcı eğitimde görmediği karelerde, numune taşı bulucu yeri bilinen taşlarda ölçülür."""

from __future__ import annotations

import math

import cv2
import numpy as np

from ...core import vision
from ...core.field import STONES
from ...core.text import num
from ...docs import blocks as b
from ...robot.stones import find_stones
from ..report import Report
from .. import scenes

COLORS = {"kaya": (88, 178, 240), "numune": (207, 224, 63)}  # BGR


def _drawn(image: np.ndarray, found: list[dict]) -> bytes:
    img = image.copy()
    h, w = img.shape[:2]
    for d in found:
        x, y, bw, bh = d["box"]
        p, q = (int(x * w), int(y * h)), (int((x + bw) * w), int((y + bh) * h))
        cv2.rectangle(img, p, q, COLORS[d["kind"]], 2)
        text = d["label"] + (f" {num(d['distance'], 1)} m" if d["distance"] else "")
        text = text.replace("ı", "i").replace("ş", "s")  # OpenCV'nin yazı tipinde bu harfler yok
        cv2.putText(img, text, (p[0], max(p[1] - 5, 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (10, 14, 18), 3, cv2.LINE_AA)
        cv2.putText(img, text, (p[0], max(p[1] - 5, 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.42, COLORS[d["kind"]], 1, cv2.LINE_AA)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()


def run(r: Report) -> None:
    r.step("Nesne algılayıcı örnek karelerde çalışıyor")
    det = vision.Detector()
    frames = vision.sample_frames()
    det.detect(frames[0]["image"], frames[0]["view"])  # ilk çalıştırma ağı hazırlar, süreye katılmaz
    total, ms, best = np.zeros(3, int), [], None
    for f in frames:
        out = det.detect(f["image"], f["view"])
        ms.append(out["ms"])
        score = np.array(vision.compare(out["detections"], f["truth"]))
        total += score
        if best is None or score[0] > best[0]:
            best = score[0], f, out["detections"]
    hit, wrong, missed = (int(v) for v in total)
    r.check("Kutuların doğruluğu", 100 * hit / max(hit + wrong, 1), "%", least=70, digits=0, note=f"{len(frames)} karede {hit + wrong} kutunun {hit} tanesi gerçek nesne.")
    r.check("Bulunan nesne oranı", 100 * hit / max(hit + missed, 1), "%", least=55, digits=0, note=f"{hit + missed} belirgin nesnenin {hit} tanesi bulundu. Uzak ve küçük kayalar kaçabilir.")
    r.check("Bir kareyi işleme süresi", float(np.median(ms)), "ms", most=250, digits=0, note="Bu bilgisayarda. Rover saniyede iki kare işler.")

    r.step("Numune taşı bulucu yeri bilinen taşlarda deneniyor")
    spots = [(0.75, 0.18), (1.05, -0.22), (1.35, 0.30), (1.6, -0.05)]
    truth = [(x, y, s[4]) for (x, y), s in zip(spots, STONES)]
    size, f = (960, 540), 480.0
    img = scenes.ground_view(truth, size=size, f=f)
    got = find_stones(img, f, (size[0] / 2, size[1] / 2), scenes.optical_to_body(35.0))
    err = [min((math.dist((s.x, s.y), (x, y)) for s in got), default=math.inf) for x, y, _ in truth]
    seen = sum(e < 0.05 for e in err)
    r.check("Bulunan numune taşı", seen, f"/ {len(truth)}", least=len(truth), digits=0, note="27 mm'lik taşlar, 0,8 - 1,6 m uzakta, dört renk.")
    r.check("Taşın yerindeki en büyük hata", max(err) * 100, "cm", most=3.0, digits=1, note="Tutucunun iki yanda 15 mm payı vardır, rover yanaşırken yer yeniden ölçülür.")
    r.verify("Taş olmayan yerde taş görmedi", len(got) == seen, f"{len(got) - seen} yanlış")

    assert best
    _, frame, found = best
    h, w = frame["image"].shape[:2]
    r.add(b.image(_drawn(frame["image"], found), "Kaya ve numune kutuları çizilmiş örnek kamera karesi", "Algılayıcının eğitimde görmediği simülasyon karesi. Kutular ve uzaklıklar bu denemede hesaplandı.", width=w, height=h))
    m = det.metrics.get("classes", {})
    if m:
        r.add(b.table(
            ["Sınıf", "Doğruluk", "Bulma oranı", "Nesne"], [["Kaya", f"%{num(m['kaya']['precision'] * 100)}", f"%{num(m['kaya']['recall'] * 100)}", m["kaya"]["objects"]], ["Numune alanı", f"%{num(m['numune']['precision'] * 100)}", f"%{num(m['numune']['recall'] * 100)}", m["numune"]["objects"]]],
            "lrrr", caption=f"Eğitimden ayrılan {det.metrics['test_frames']} karedeki ölçüm. Kareler simülasyondandır, gerçek arazide sonuç farklı olur.",
        ))
    r.summary = f"Örnek karelerde nesnelerin %{num(100 * hit / max(hit + missed, 1))} kadarı bulundu, numune taşlarının yeri {num(max(err) * 100, 1)} cm içinde ölçüldü." if seen else "Numune taşları bulunamadı."
