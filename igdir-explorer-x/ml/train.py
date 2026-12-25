"""Kaya ve numune algılayıcısını eğitir, sınar ve ONNX dosyasına yazar.

    python ml/train.py <eğitim klasörü> <sınama klasörü> [--epochs 45]

Gerekenler: pytorch, onnx, opencv-python-headless. Sunucunun çalışması için bunlara gerek yoktur.
Eğitim ve sınama kareleri farklı arazilerden üretilir (ml/dataset.mjs).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import date
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from igdir.core import vision as V  # noqa: E402

GRID_H, GRID_W = V.HEIGHT // V.STRIDE, V.WIDTH // V.STRIDE
#: Ufka yakın, bundan ince görünen numune alanı ne ödül ne ceza alır (piksel)
MIN_PATCH = 7


# ---------------------------------------------------------------- ağ


def conv(a: int, b: int, k: int = 3, s: int = 1, g: int = 1) -> nn.Sequential:
    return nn.Sequential(nn.Conv2d(a, b, k, s, k // 2, groups=g, bias=False), nn.BatchNorm2d(b), nn.ReLU(inplace=True))


class Block(nn.Module):
    def __init__(self, c: int) -> None:
        super().__init__()
        self.f = nn.Sequential(conv(c, c, 3, g=c), conv(c, c * 2, 1), nn.Conv2d(c * 2, c, 1, bias=False), nn.BatchNorm2d(c))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return F.relu(x + self.f(x))


class Net(nn.Module):
    """Dört ölçekli küçük evrişimli ağ: kaya merkezleri, numune alanı bölgesi ve kaya kutusunun kenarları."""

    def __init__(self) -> None:
        super().__init__()
        self.s2 = nn.Sequential(conv(4, 16, 3, 2), conv(16, 16, 3, g=16))
        self.s4 = nn.Sequential(conv(16, 28, 3, 2), Block(28))
        self.s8 = nn.Sequential(conv(28, 48, 3, 2), Block(48), Block(48))
        self.s16 = nn.Sequential(conv(48, 72, 3, 2), Block(72), Block(72), Block(72))
        self.s32 = nn.Sequential(conv(72, 96, 3, 2), Block(96), Block(96))
        self.l32, self.l16, self.l8, self.l4 = conv(96, 40, 1), conv(72, 40, 1), conv(48, 40, 1), conv(28, 40, 1)
        self.m16, self.m8 = Block(40), Block(40)
        self.head = nn.Sequential(conv(40, 40, 3, g=40), conv(40, 40, 1), conv(40, 40, 3, g=40), conv(40, 40, 1))
        self.heat, self.size = nn.Conv2d(40, 2, 1), nn.Conv2d(40, 4, 1)
        nn.init.constant_(self.heat.bias, -4.0)
        nn.init.constant_(self.size.bias, 0.7)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        a = self.s4(self.s2(x))
        b = self.s8(a)
        c = self.s16(b)
        up = lambda t: F.interpolate(t, scale_factor=2.0, mode="nearest")  # noqa: E731
        y = self.m16(self.l16(c) + up(self.l32(self.s32(c))))
        y = self.m8(self.l8(b) + up(y))
        y = self.head(self.l4(a) + up(y))
        return torch.sigmoid(self.heat(y)), self.size(y)


# ---------------------------------------------------------------- veri


def lens_k(hfov: float) -> float:
    t = min(max((hfov - 40) / 70, 0), 1)
    return 0.2 * t * t * (3 - 2 * t)


def load(folder: Path) -> list[dict]:
    items = []
    for f in sorted(folder.glob("*.json")):
        d = json.loads(f.read_text())
        view = V.CameraView(d["hfov"], d["pitch"], 0.40 if d["camera"] == "front" else 0.95, 0.0, lens_k(d["hfov"]))
        boxes = [[V.KINDS.index(t["kind"]), t["box"][0] * 640, t["box"][1] * 360, (t["box"][0] + t["box"][2]) * 640, (t["box"][1] + t["box"][3]) * 360, t["conf"], t["distance"] or 0] for t in d["truth"] if t["kind"] in V.KINDS]
        items.append({"img": cv2.imread(str(f.with_suffix(".jpg"))), "scale": V.scale_map(view), "boxes": np.array(boxes, np.float32).reshape(-1, 7), "view": view, "night": d["night"], "name": f.stem})
    return items


def augment(it: dict, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    img, scale, boxes = it["img"], it["scale"], it["boxes"].copy()
    if rng.random() < 0.75:  # yakınlaştırarak kırpma
        z = rng.uniform(1.0, 1.7) if rng.random() < 0.8 else rng.uniform(0.75, 1.0)
        w, h = 640 / z, 360 / z
        x0, y0 = rng.uniform(min(0, 640 - w), max(0, 640 - w)), rng.uniform(min(0, 360 - h), max(0, 360 - h))
        m = np.array([[z, 0, -x0 * z], [0, z, -y0 * z]], np.float32)
        img = cv2.warpAffine(img, m, (640, 360), flags=cv2.INTER_LINEAR if z > 1 else cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        scale = cv2.warpAffine(scale, m, (640, 360), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) * z
        full = (boxes[:, 3] - boxes[:, 1]) * (boxes[:, 4] - boxes[:, 2]) * z * z
        boxes[:, [1, 3]] = np.clip((boxes[:, [1, 3]] - x0) * z, 0, 640)
        boxes[:, [2, 4]] = np.clip((boxes[:, [2, 4]] - y0) * z, 0, 360)
        left = (boxes[:, 3] - boxes[:, 1]) * (boxes[:, 4] - boxes[:, 2])
        boxes[left < 0.3 * full, 5] = 0.0  # kenarda kalan parça yok sayılır
        boxes = boxes[left > 12]
    if rng.random() < 0.5:
        img, scale = img[:, ::-1], scale[:, ::-1]
        boxes[:, [1, 3]] = 640 - boxes[:, [3, 1]]
    f = img.astype(np.float32) / 255
    f = np.clip(f, 0, 1) ** rng.uniform(0.7, 1.4)
    f = (f - 0.5) * rng.uniform(0.7, 1.35) + 0.5 + rng.uniform(-0.1, 0.1)
    f = f * (1 + rng.uniform(-0.08, 0.08, 3).astype(np.float32))
    if rng.random() < 0.1:
        f = f * 0.4 + f.mean(2, keepdims=True) * 0.6
    if rng.random() < 0.25:
        f = cv2.GaussianBlur(f, (3, 3), rng.uniform(0.3, 1.0))
    if rng.random() < 0.4:
        f = f + rng.normal(0, rng.uniform(0.005, 0.035), f.shape).astype(np.float32)
    return np.clip(f * 255, 0, 255).astype(np.uint8), np.ascontiguousarray(scale), boxes


def targets(boxes: np.ndarray) -> tuple[np.ndarray, ...]:
    heat, keep = np.zeros((2, GRID_H, GRID_W), np.float32), np.ones((2, GRID_H, GRID_W), np.float32)
    size, weight = np.zeros((4, GRID_H, GRID_W), np.float32), np.zeros((GRID_H, GRID_W), np.float32)
    gx, gy = np.meshgrid(np.arange(GRID_W), np.arange(GRID_H))
    for c, x0, y0, x1, y1, conf, _ in sorted(boxes.tolist(), key=lambda b: -(b[3] - b[1]) * (b[4] - b[2])):
        c, y0, y1 = int(c), y0 - V.TOP, y1 - V.TOP
        cx, cy, w, h = (x0 + x1) / 2 / V.STRIDE, (y0 + y1) / 2 / V.STRIDE, (x1 - x0) / V.STRIDE, (y1 - y0) / V.STRIDE
        if cy < 0:
            continue
        if c == 1:  # leke: elipsin içi doğru, kenar kuşağı belirsiz
            q = ((gx + 0.5 - cx) / max(w / 2, 0.6)) ** 2 + ((gy + 0.5 - cy) / max(h / 2, 0.6)) ** 2
            core = q <= 0.6
            keep[1][q < 1.45] = 0
            if conf >= 0.45 and y1 - y0 >= MIN_PATCH and core.any():
                heat[1][core] = 1
                keep[1][core] = min(max((60 / core.sum()) ** 0.5, 0.25), 2.0)
            continue
        if conf < 0.45:  # sınırda: ne doğru ne yanlış sayılır
            keep[c, max(int(cy - h / 2), 0) : int(cy + h / 2) + 2, max(int(cx - w / 2), 0) : int(cx + w / 2) + 2] = 0
            continue
        i, j = min(int(cx), GRID_W - 1), min(int(cy), GRID_H - 1)
        sx, sy = max(w * 0.11, 0.65), max(h * 0.11, 0.65)
        g = np.exp(-((gx - i) ** 2 / (2 * sx * sx) + (gy - j) ** 2 / (2 * sy * sy)))
        heat[c] = np.maximum(heat[c], g)
        sel = g > 0.5
        px, py = (gx[sel] + 0.5) * V.STRIDE, (gy[sel] + 0.5) * V.STRIDE
        size[:, sel] = np.log(np.maximum(np.stack([px - x0, py - y0, x1 - px, y1 - py]), 0.8) / V.STRIDE)
        weight[sel] = g[sel] * (1.0 if sel.sum() < 4 else 4 / sel.sum())
    return heat, keep, size, weight


class Frames(torch.utils.data.Dataset):
    def __init__(self, items: list[dict]) -> None:
        self.items = items

    def __len__(self) -> int:
        return len(self.items)

    def __getitem__(self, i: int):
        rng = np.random.default_rng(torch.randint(0, 2**31, (1,)).item())
        img, scale, boxes = augment(self.items[i], rng)
        return tuple(torch.from_numpy(np.ascontiguousarray(a)) for a in (V.tensor(img, scale), *targets(boxes)))


def loss_fn(heat, size, t_heat, keep, t_size, weight):  # type: ignore[no-untyped-def]
    prob = heat.clamp(1e-4, 1 - 1e-4)
    p, t = prob[:, 0], t_heat[:, 0]
    pos = (t > 0.999).float()
    lp = -pos * (1 - p) ** 2 * torch.log(p)
    ln = -(1 - pos) * (1 - t) ** 4 * p**2 * torch.log(1 - p) * keep[:, 0]
    hm = (lp.sum() + ln.sum()) / pos.sum().clamp(min=1)
    p, t, k = prob[:, 1], t_heat[:, 1], keep[:, 1]
    hm = hm - ((t * (1 - p) * torch.log(p) * 1.5 + (1 - t) * p * torch.log(1 - p)) * k).sum() / (t * k).sum().clamp(min=60)
    a, b = torch.exp(size.clamp(-4, 5)), torch.exp(t_size)
    iw, ih = torch.minimum(a[:, 0], b[:, 0]) + torch.minimum(a[:, 2], b[:, 2]), torch.minimum(a[:, 1], b[:, 1]) + torch.minimum(a[:, 3], b[:, 3])
    inter = iw * ih
    union = (a[:, 0] + a[:, 2]) * (a[:, 1] + a[:, 3]) + (b[:, 0] + b[:, 2]) * (b[:, 1] + b[:, 3]) - inter
    iou = -torch.log((inter + 0.05) / (union + 0.05))
    l1 = (size - t_size).abs().mean(1)
    return hm, ((iou + 0.3 * l1) * weight).sum() / weight.sum().clamp(min=1)


# ---------------------------------------------------------------- ölçüm


def iou(a: np.ndarray, b: np.ndarray) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - w * h)


def counted(g: np.ndarray) -> bool:
    return bool(g[5] >= 0.5 and (g[0] == 0 or g[4] - g[2] >= MIN_PATCH))


def evaluate(items: list[dict], found: list[list[tuple[int, float, np.ndarray]]]) -> dict:
    """IoU 0,3 ve üstü doğru sayılır. Küçük ya da puslu nesneler (güven < 0,5) ne ödül ne ceza alır.

    Eşik, sınama arazilerinin yarısında seçilip öteki yarısında ölçülür; iki yarının sonucu birleştirilir.
    """
    world = [it["name"].split("-")[0] for it in items]
    half = {w: i % 2 for i, w in enumerate(sorted(set(world)))}
    rows, objects = [], []
    for it, det, w in zip(items, found, world):
        used, gt = set(), it["boxes"]
        objects += [(int(g[0]), half[w], g[6]) for g in gt if counted(g)]
        for c, p, b in sorted(det, key=lambda q: -q[1]):
            best, at = 0.3, -1
            for i, g in enumerate(gt):
                if int(g[0]) == c and i not in used and (s := iou(b, g[1:5])) > best:
                    best, at = s, i
            if at >= 0:
                used.add(at)
                if counted(gt[at]):
                    rows.append((c, p, half[w], best, float(gt[at][6]), b, it))
            else:
                rows.append((c, p, half[w], 0.0, 0.0, b, it))
    grid = np.round(np.arange(0.2, 0.86, 0.05), 2)

    def score(c: int, t: float, halves: tuple[int, ...]) -> tuple[float, float, float]:
        sel = [r for r in rows if r[0] == c and r[1] >= t and r[2] in halves]
        tp = sum(r[3] > 0 for r in sel)
        pr, rc = tp / max(len(sel), 1), tp / max(sum(o[0] == c and o[1] in halves for o in objects), 1)
        return pr, rc, 2 * pr * rc / max(pr + rc, 1e-6)

    out: dict = {"classes": {}}
    good = []
    for c, name in enumerate(V.KINDS):
        pick = lambda halves: float(max(grid, key=lambda t: score(c, t, halves)[2]))  # noqa: B023, E731
        limit = {1: pick((0,)), 0: pick((1,))}
        sel = [r for r in rows if r[0] == c and r[1] >= limit[r[2]]]
        hit = [r for r in sel if r[3] > 0]
        n, near = (int(sum(o[0] == c and o[2] <= far for o in objects)) for far in (np.inf, 5))
        out["classes"][name] = {
            "threshold": pick((0, 1)),
            "precision": round(len(hit) / max(len(sel), 1), 4),
            "recall": round(len(hit) / max(n, 1), 4),
            "objects": n,
            "near": {"recall": round(sum(r[4] <= 5 for r in hit) / max(near, 1), 4), "objects": near},
            "iou": round(float(np.mean([r[3] for r in hit] or [0])), 3),
            "curve": [[float(t), *(round(v, 4) for v in score(c, t, (0, 1))[:2])] for t in grid],
        }
        good += hit
    err = []
    for c, _, _, _, dist, b, it in good:
        if dist > 12:
            continue
        x0, y0, x1, y1 = b / [640, 360, 640, 360]
        d = {"box": [x0, y0, x1 - x0, y1 - y0], "kind": V.KINDS[c], "threat": False, "distance": None, "bearing": None}
        v = it["view"]
        V.Detector._range(d, V.CameraView(v.hfov, v.tilt, v.height, 0, v.k, 0.306 if v.height < 0.5 else 0.19), 640 / 360)
        if d["distance"]:
            err.append((dist, abs(d["distance"] - dist) / dist))
    # Tek kameralı uzaklık düz zemin varsayar. Engebeli arazide hata uzaklıkla büyür.
    stats = lambda e: {"median": round(float(np.median(e)), 3), "p90": round(float(np.quantile(e, 0.9)), 3), "n": len(e)} if len(e) else None  # noqa: E731
    out["distance_error"] = {"all": stats([e for _, e in err]), "near": stats([e for d, e in err if d <= 4])}
    return out


def predict(net: Net, items: list[dict]) -> list:
    net.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(items), 16):
            x = torch.from_numpy(np.stack([V.tensor(it["img"], it["scale"]) for it in items[i : i + 16]]))
            heat, size = net(x)
            out += [[(c, p, np.clip(b + [0, V.TOP, 0, V.TOP], 0, [640, 360, 640, 360])) for c, p, b in V.decode(h, s, (0.2, 0.2))] for h, s in zip(heat.numpy(), size.numpy())]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("train", type=Path)
    ap.add_argument("test", type=Path)
    ap.add_argument("--epochs", type=int, default=45)
    ap.add_argument("--batch", type=int, default=12)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--bf16", action="store_true", help="AVX512/AMX destekli işlemcide hızlandırır")
    ap.add_argument("--resume", type=Path, help="Eğitim yapmadan bu ağırlıkları dışa aktarır ve ölçer (.pt)")
    ap.add_argument("--out", type=Path, default=V.MODEL)
    a = ap.parse_args()
    torch.manual_seed(5)
    cv2.setNumThreads(1)
    train, test = load(a.train), load(a.test)
    net = Net().to(memory_format=torch.channels_last)
    params = sum(p.numel() for p in net.parameters())
    print(f"eğitim {len(train)} kare, sınama {len(test)} kare, {params} parametre", flush=True)
    if a.resume:
        net.load_state_dict(torch.load(a.resume, weights_only=True))
    else:
        fit(net, train, test, a)
    export(net, train, test, params, a.out)


def fit(net: Net, train: list[dict], test: list[dict], a: argparse.Namespace) -> None:
    """Ağırlıkların üstel ortalaması son model olur."""
    dl = torch.utils.data.DataLoader(Frames(train), a.batch, shuffle=True, drop_last=True, num_workers=a.workers, persistent_workers=a.workers > 0)
    opt = torch.optim.AdamW(net.parameters(), 2.5e-3, weight_decay=1e-3)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 4e-3, total_steps=len(dl) * a.epochs, pct_start=0.15)
    ema = {k: v.detach().clone() for k, v in net.state_dict().items()}
    steps = 0
    for e in range(a.epochs):
        net.train()
        t0, tot = time.time(), np.zeros(2)
        for x, *t in dl:
            with torch.autocast("cpu", torch.bfloat16, enabled=a.bf16):
                heat, size = net(x.to(memory_format=torch.channels_last))
            hm, bx = loss_fn(heat.float(), size.float(), *t)
            opt.zero_grad(set_to_none=True)
            (hm + bx).backward()
            nn.utils.clip_grad_norm_(net.parameters(), 5)
            opt.step()
            sched.step()
            steps += 1
            d = min(0.998, (1 + steps) / (10 + steps))
            for k, v in net.state_dict().items():
                ema[k] = ema[k] * d + v * (1 - d) if v.dtype.is_floating_point else v.clone()
            tot += [hm.item(), bx.item()]
        line = f"{e + 1:3d} ısı {tot[0] / len(dl):.3f} kutu {tot[1] / len(dl):.3f} {time.time() - t0:.0f} sn"
        if (e + 1) % 5 == 0 or e + 1 == a.epochs:
            raw = {k: v.clone() for k, v in net.state_dict().items()}
            net.load_state_dict(ema)
            m = evaluate(test, predict(net, test))
            line += " | " + " | ".join(f"{k} kesinlik {v['precision']:.2f} duyarlılık {v['recall']:.2f} yakın {v['near']['recall']:.2f} eşik {v['threshold']:.2f}" for k, v in m["classes"].items())
            torch.save(ema, a.out.with_suffix(".pt"))
            if e + 1 < a.epochs:
                net.load_state_dict(raw)
        print(line, flush=True)


def export(net: Net, train: list[dict], test: list[dict], params: int, out: Path) -> None:
    net.eval()
    torch.onnx.export(net, (torch.zeros(1, 4, V.HEIGHT, V.WIDTH),), str(out), input_names=["image"], output_names=["heat", "size"], opset_version=17, dynamo=False)
    m = evaluate(test, predict(net, test))
    m |= {"train_frames": len(train), "test_frames": len(test), "train_worlds": len({i["name"].split("-")[0] for i in train}), "test_worlds": len({i["name"].split("-")[0] for i in test}), "parameters": params, "trained_at": date.today().isoformat(), "source": "simülasyon"}
    out.with_name("vision_metrics.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(json.dumps(m, ensure_ascii=False))


if __name__ == "__main__":
    main()
