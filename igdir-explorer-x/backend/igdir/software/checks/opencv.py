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
    """Kare iki kat büyütülür, kutular net çizilir. Yakındakiler önce yazılır, üst üste binen yazı atlanır."""
    img = cv2.resize(image, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    h, w = img.shape[:2]
    font, size = cv2.FONT_HERSHEY_DUPLEX, 0.62
    corner = lambda d: (int(d["box"][0] * w), int(d["box"][1] * h))
    for d in found:
        x, y = corner(d)
        cv2.rectangle(img, (x, y), (x + int(d["box"][2] * w), y + int(d["box"][3] * h)), COLORS[d["kind"]], 2, cv2.LINE_AA)
    taken: list[tuple[int, int, int, int]] = []
    for d in sorted(found, key=lambda d: (d["kind"] != "numune", d["distance"] or math.inf)):
        x, y = corner(d)
        text = ("Numune " if d["kind"] == "numune" else "") + (f"{num(d['distance'], 1)} m" if d["distance"] else "")
        tw, th = cv2.getTextSize(text, font, size, 1)[0]
        box = (x - 1, max(y - th - 14, 0), x + tw + 9, y - 2)
        if not text or box[2] > w or any(box[0] < t[2] and t[0] < box[2] and box[1] < t[3] and t[1] < box[3] for t in taken):
            continue
        taken.append(box)
        area = img[box[1] : box[3], max(box[0], 0) : box[2]]
        area[:] = (area * 0.3).astype(np.uint8)
        cv2.putText(img, text, (x + 4, y - 8), font, size, COLORS[d["kind"]], 1, cv2.LINE_AA)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()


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
    r.add(b.image(_drawn(frame["image"], found), "Kaya ve numune kutuları çizilmiş örnek kamera karesi", "Algılayıcının eğitimde görmediği simülasyon karesi. Sarı kutu kaya, turkuaz kutu numune alanıdır. Kutular ve uzaklıklar bu denemede hesaplandı.", width=w, height=h))
    m = det.metrics.get("classes", {})
    if m:
        r.add(b.table(
            ["Sınıf", "Doğruluk", "Bulma oranı", "Nesne"], [["Kaya", f"%{num(m['kaya']['precision'] * 100)}", f"%{num(m['kaya']['recall'] * 100)}", m["kaya"]["objects"]], ["Numune alanı", f"%{num(m['numune']['precision'] * 100)}", f"%{num(m['numune']['recall'] * 100)}", m["numune"]["objects"]]],
            "lrrr", caption=f"Eğitimden ayrılan {det.metrics['test_frames']} karedeki ölçüm. Kareler simülasyondandır, gerçek arazide sonuç farklı olur.",
        ))
    r.summary = f"Örnek karelerde nesnelerin %{num(100 * hit / max(hit + missed, 1))} kadarı bulundu, numune taşlarının yeri {num(max(err) * 100, 1)} cm içinde ölçüldü." if seen else "Numune taşları bulunamadı."
