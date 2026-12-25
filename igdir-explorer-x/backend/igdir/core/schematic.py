"""Şema sayfalarının yerleşimi: kutular, uçlar ve kesişmeyi azaltan tel yolları.

Birim ızgara karesidir. Aynı geometri hem sayfada (SVG) hem PDF belgesinde çizilir.
"""

from __future__ import annotations

import heapq
import math
from functools import lru_cache
from typing import Any

from .wiring import USED, Device, Plan, Wire, _context, data, fill

HEAD = 5  # kutu başlığının yüksekliği
PITCH = 2  # uçlar arası
PIN_FONT, NAME_FONT, SUB_FONT = 1.05, 1.2, 0.92
#: Yol maliyetleri: dönüş, başka teli dik kesme, aynı hattın üstünden gitme
BEND, CROSS, REUSE = 2.6, 3.4, 0.25


def text_width(text: str, size: float) -> float:
    """Inter yazı tipinde yaklaşık genişlik."""
    return size * sum(0.3 if ch in " .,'|:ilıİjtfr()-" else 0.68 if ch.isupper() or ch in "mw%+Ω" else 0.57 for ch in text)


def _label(d: Device, pin: str) -> str:
    return d.pins[pin].get("l", pin)


# ---------------------------------------------------------------- kutular


def _box(d: Device, at: tuple[int, int], left: list[str], right: list[str]) -> dict[str, Any]:
    ghost = d.level not in USED
    left, right = ([p for p in side if p in d.pins] if not ghost else [] for side in (left, right))
    wl = max((text_width(_label(d, p), PIN_FONT) for p in left), default=0)
    wr = max((text_width(_label(d, p), PIN_FONT) for p in right), default=0)
    w = max(text_width(d.name, NAME_FONT) + 2.2, text_width(d.where, SUB_FONT) + 2.2, wl + wr + (3.4 if left and right else 1.8), 9)
    w = math.ceil(w)
    n = max(len(left), len(right))
    x, y = at
    pins = [{"id": p, "side": s, "x": x if s == "l" else x + w, "y": y + HEAD + 1 + PITCH * i} for s, side in (("l", left), ("r", right)) for i, p in enumerate(side)]
    return {"id": d.id, "x": x, "y": y, "w": w, "h": HEAD + PITCH * n if n else HEAD, "ghost": ghost, "pins": pins}


def _data_boxes(plan: Plan) -> list[dict[str, Any]]:
    """Bilgisayar sayfası: besleme solda, doğrudan bağlı aygıtlar ortada, çoklayıcıdakiler sağda."""
    dev = plan.devices
    if "pi" not in dev or dev["pi"].level not in USED:
        return []
    cables = [w for w in plan.wires if w.group == "P"]
    out: list[dict[str, Any]] = []
    ports = [w.a[1] for w in sorted((w for w in cables if w.a[0] == "pi"), key=lambda w: w.b[0] == "hub")]
    feed = [p for p in ("2", "4", "6", "14", "DC+", "DC-") if p in dev["pi"].pins]
    out.append(_box(dev["pi"], (32, 2), feed, ports))
    if "dc5a" in dev:
        out.append(_box(dev["dc5a"], (0, 2), ["VIN", "GND"], ["VOUT", "GND2"]))
    else:
        out.append(_box(dev["sig_pc"], (0, 2), ["1"], ["2"]))
    x, y = out[0]["x"] + out[0]["w"] + 16, 0
    for w in (c for c in cables if c.a[0] == "pi" and c.b[0] != "hub"):
        box = _box(dev[w.b[0]], (x, y), [w.b[1]], [])
        out.append(box)
        y += box["h"] + 2
    if "hub" in dev:
        used = [w.a[1] for w in cables if w.a[0] == "hub"]
        hub = _box(dev["hub"], (x, y + 1), ["PC", *(p for p in ("5V", "GND") if p in dev["hub"].pins)], used)
        out.append(hub)
        x2, y2 = x + max(b["w"] for b in out[2:]) + 14, max(0, y + 1 - 6 * (len(used) - 1) // 2)
        for w in (c for c in cables if c.a[0] == "hub"):
            box = _box(dev[w.b[0]], (x2, y2), [w.b[1]], [])
            out.append(box)
            y2 += box["h"] + 2
    return out


# ---------------------------------------------------------------- yol bulma

DIRS = ((1, 0), (0, 1), (-1, 0), (0, -1))


class _Grid:
    def __init__(self, x0: int, y0: int, x1: int, y1: int) -> None:
        self.x0, self.y0, self.w, self.h = x0, y0, x1 - x0 + 1, y1 - y0 + 1
        size = self.w * self.h
        self.solid = bytearray(size)
        self.keep = [0] * size  # uç çıkışları: yalnız kendi hattı geçer
        self.hor, self.ver = [0] * size, [0] * size
        self.near = bytearray(size)
        self.past = [0.0] * size  # önceki turlarda çakışan hücrelerin ek maliyeti

    def at(self, x: int, y: int) -> int:
        return (y - self.y0) * self.w + x - self.x0

    def xy(self, i: int) -> tuple[int, int]:
        return i % self.w + self.x0, i // self.w + self.y0

    def fill(self, x0: int, y0: int, x1: int, y1: int, what: bytearray) -> None:
        for y in range(max(y0, self.y0), min(y1, self.y0 + self.h - 1) + 1):
            for x in range(max(x0, self.x0), min(x1, self.x0 + self.w - 1) + 1):
                what[self.at(x, y)] = 1

    def draw(self, paths: dict[str, tuple[int, list[int]]]) -> None:
        """Döşenmiş telleri işler. Aynı şeritte iki farklı hat varsa hücre -1 olur."""
        self.hor, self.ver = [0] * len(self.hor), [0] * len(self.ver)
        for net, cells in paths.values():
            for a, b in zip(cells, cells[1:], strict=False):
                lane = self.hor if abs(a - b) == 1 else self.ver
                for c in (a, b):
                    lane[c] = net if lane[c] in (0, net) else -1

    def clash(self, net: int, cells: list[int]) -> list[int]:
        """Telin başka bir hatla üst üste bindiği ya da onun üstünde döndüğü hücreler."""
        out = []
        for i, c in enumerate(cells):
            steps = [abs(cells[k + 1] - cells[k]) == 1 for k in (i - 1, i) if 0 <= k < len(cells) - 1]
            h, v = any(steps), not all(steps)
            other_h, other_v = self.hor[c] not in (0, net), self.ver[c] not in (0, net)
            if h and other_h or v and other_v or other_h and other_v:
                out.append(c)
        return out

    def route(self, net: int, start: int, first: int, goal: int, last: int, toll: float) -> list[int] | None:
        """start hücresinden first yönünde çıkıp goal hücresine last yönünde varan en ucuz yol. Çakışmanın bedeli toll."""
        w, hor, ver, solid, keep, near, past = self.w, self.hor, self.ver, self.solid, self.keep, self.near, self.past
        step = (1, w, -1, -w)
        size = len(solid)
        gx, gy = goal % w, goal // w
        best = {start * 4 + first: 0.0}
        prev: dict[int, int] = {}
        done: set[int] = set()
        heap = [(0.0, start * 4 + first)]
        while heap:
            _, state = heapq.heappop(heap)
            if state in done:
                continue
            done.add(state)
            cell, d = divmod(state, 4)
            g = best[state]
            if cell == goal and d == last:
                out = [cell]
                while state in prev:
                    state = prev[state]
                    out.append(state // 4)
                return out[::-1]
            h, v = hor[cell], ver[cell]
            foreign = h != 0 and h != net or v != 0 and v != net
            for nd in (d, (d + 1) % 4, (d + 3) % 4):
                nxt = cell + step[nd]
                if nxt < 0 or nxt >= size or solid[nxt] or keep[nxt] not in (0, net) or nd % 2 == 0 and nxt // w != cell // w:
                    continue
                own, other = (hor, ver) if nd % 2 == 0 else (ver, hor)
                a, b, c = own[cell], own[nxt], other[nxt]
                if a == net and b == net:
                    cost = REUSE
                else:
                    cost = 1.0 + 0.5 * near[nxt] + past[nxt]
                if b != 0 and b != net or a != 0 and a != net:
                    cost += toll
                if c != 0 and c != net:
                    cost += CROSS
                if nd != d:
                    cost += BEND + (toll if foreign else 0.0)
                ng = g + cost
                key = nxt * 4 + nd
                if ng < best.get(key, 1e18):
                    best[key] = ng
                    prev[key] = state
                    heapq.heappush(heap, (ng + 0.8 * (abs(nxt % w - gx) + abs(nxt // w - gy)), key))
        return None


def _simplify(points: list[tuple[int, int]]) -> list[list[int]]:
    out = [points[0]]
    for a, b, c in zip(points, points[1:], points[2:], strict=False):
        if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
            out.append(b)
    out.append(points[-1])
    return [list(p) for p in out]


def _span(box: dict[str, Any]) -> tuple[int, int, int, int]:
    return box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"]


@lru_cache(maxsize=96)
def _route_all(boxes: tuple[tuple[int, int, int, int], ...], flags: tuple[tuple[int, int, int, int], ...], wires: tuple[tuple[str, int, int, int, str, int, int, str], ...], stubs: tuple[tuple[int, int, int], ...]) -> dict[str, list[list[int]]]:
    """Telleri sırayla döşer. Çakışanlar, geçilen hücreler pahalanarak yeniden çizilir (uzlaşmalı yol bulma)."""
    xs = [v for b in (*boxes, *flags) for v in (b[0], b[2])]
    ys = [v for b in (*boxes, *flags) for v in (b[1], b[3])]
    grid = _Grid(min(xs) - 3, min(ys) - 3, max(xs) + 3, max(ys) + 3)
    for b in boxes:
        grid.fill(*b, grid.solid)
        grid.fill(b[0] - 1, b[1] - 1, b[2] + 1, b[3] + 1, grid.near)
    for b in flags:
        grid.fill(*b, grid.solid)
    for x, y, net in stubs:
        grid.keep[grid.at(x, y)] = net
        grid.solid[grid.at(x, y)] = 0
    jobs = []
    for code, net, ax, ay, sa, bx, by, sb in wires:
        a, b = grid.at(ax + (1 if sa == "r" else -1), ay), grid.at(bx + (1 if sb == "r" else -1), by)
        jobs.append((code, net, a, 0 if sa == "r" else 2, b, 2 if sb == "r" else 0, abs(ax - bx) + 2 * abs(ay - by)))
    jobs.sort(key=lambda j: j[6])
    paths: dict[str, tuple[int, list[int]]] = {}
    todo = jobs
    for turn in range(1, 25):
        # İlk iki turda her tel, sonra yalnız çakışanlar sökülüp yeniden çizilir
        for code, net, a, da, b, db, _ in todo if turn % 2 else reversed(todo):
            paths.pop(code, None)
            grid.draw(paths)
            if path := grid.route(net, a, da, b, db, 4.0 * turn):
                paths[code] = (net, path)
        grid.draw(paths)
        hits = {code: grid.clash(net, cells) for code, (net, cells) in paths.items()}
        for cells in hits.values():
            for c in cells:
                grid.past[c] += 1.5
        if turn >= 2:
            todo = [j for j in jobs if hits.get(j[0])]
            if not todo:
                break
    ends = {w[0]: ((w[2], w[3]), (w[5], w[6])) for w in wires}
    return {code: _simplify([ends[code][0], *(grid.xy(c) for c in cells), ends[code][1]]) for code, (_, cells) in paths.items()}


def _dots(lines: list[tuple[int, str, list[list[int]]]]) -> list[dict[str, Any]]:
    """Aynı hattın üç ya da dört koldan birleştiği yerler."""
    arms: dict[tuple[int, int, int], set[tuple[int, int]]] = {}
    kind: dict[int, str] = {}
    for net, k, pts in lines:
        kind[net] = k
        for (ax, ay), (bx, by) in zip(pts, pts[1:], strict=False):
            sx, sy = (bx > ax) - (bx < ax), (by > ay) - (by < ay)
            x, y = ax, ay
            while (x, y) != (bx, by):
                arms.setdefault((net, x, y), set()).add((sx, sy))
                x, y = x + sx, y + sy
                arms.setdefault((net, x, y), set()).add((-sx, -sy))
    return [{"x": x, "y": y, "kind": kind[n]} for (n, x, y), a in arms.items() if len(a) >= 3]


def crossings(lines: list[tuple[int, list[list[int]]]]) -> tuple[int, int]:
    """Farklı hatların dik kesişme ve üst üste binme sayısı (denetim için)."""
    hor: dict[tuple[int, int], int] = {}
    ver: dict[tuple[int, int], int] = {}
    over = 0
    for net, pts in lines:
        for (ax, ay), (bx, by) in zip(pts, pts[1:], strict=False):
            lane = hor if ay == by else ver
            for t in range(abs(bx - ax) + abs(by - ay)):
                x, y = ax + ((bx > ax) - (bx < ax)) * t, ay + ((by > ay) - (by < ay)) * t
                x2, y2 = x + (bx > ax) - (bx < ax), y + (by > ay) - (by < ay)
                key = (min(x, x2), min(y, y2))
                over += lane.get(key, net) != net
                lane[key] = net
    points_h: dict[tuple[int, int], set[int]] = {}
    points_v: dict[tuple[int, int], set[int]] = {}
    for (x, y), n in hor.items():
        points_h.setdefault((x, y), set()).add(n)
        points_h.setdefault((x + 1, y), set()).add(n)
    for (x, y), n in ver.items():
        points_v.setdefault((x, y), set()).add(n)
        points_v.setdefault((x, y + 1), set()).add(n)
    cross = sum(1 for p, a in points_h.items() if any(m != n for n in a for m in points_v.get(p, ())))
    return cross, over


def _tags(lines: list[tuple[str, int, list[list[int]]]], busy: set[tuple[int, int]]) -> dict[str, list[float]]:
    """Tel numarasının yazılacağı yer: en uzun boş yatay parça. busy: üstünde başka yazı bulunan hücreler."""
    lanes: dict[tuple[int, int], int] = {}
    for _, net, pts in lines:
        for (ax, ay), (bx, by) in zip(pts, pts[1:], strict=False):
            if ax == bx:
                for y in range(min(ay, by), max(ay, by) + 1):
                    lanes[(ax, y)] = net
    out: dict[str, list[float]] = {}
    for code, net, pts in lines:
        size = math.ceil(text_width(code, 0.8)) + 1
        best = None
        for (ax, ay), (bx, by) in zip(pts, pts[1:], strict=False):
            if ay != by or abs(bx - ax) < size:
                continue
            lo, hi = min(ax, bx), max(ax, bx)
            for x in range(lo, hi - size + 1):
                span = [(c, ay) for c in range(x, x + size + 1)]
                if any(c in busy for c in span):
                    continue
                score = sum(3 for c in span if lanes.get(c, net) != net) + sum(1 for c in span if (c[0], ay - 1) in lanes) + 0.02 * abs(x + size / 2 - (lo + hi) / 2) - 0.03 * (hi - lo)
                if best is None or score < best[0]:
                    best = (score, x, ay, span)
        if best and best[0] < 6:
            out[code] = [best[1] + size / 2, best[2]]
            busy.update(best[3])
    return out


# ---------------------------------------------------------------- sayfalar


def _sheet(plan: Plan, spec: dict[str, Any], ctx: dict[str, Any], suffix: str) -> dict[str, Any] | None:
    dev = plan.devices
    if spec.get("auto") == "veri":
        boxes = _data_boxes(plan)
    else:
        boxes = []
        for key, b in spec["boxes"].items():
            id = fill(key, ctx)
            if id in dev:
                boxes.append(_box(dev[id], tuple(b["at"]), [fill(p, ctx) for p in b["l"]], [fill(p, ctx) for p in b["r"]]))
    seats = {(b["id"], p["id"]): p for b in boxes for p in b["pins"]}
    if not boxes:
        return None

    # Aynı uca değen teller tek hattır
    up: dict[Any, Any] = {}

    def find(x: Any) -> Any:
        up.setdefault(x, x)
        while up[x] != x:
            x = up[x]
        return x

    for w in plan.wires:
        up[find(w.a)] = find(w.b)
    ids: dict[Any, int] = {}
    number = lambda end: ids.setdefault(find(end), len(ids) + 1)  # noqa: E731

    symbol = lambda w: spec.get("gnd") != "tel" and plan.pin(w.a)["t"] == "g" and plan.pin(w.b)["t"] == "g"  # noqa: E731
    inside, grounds = [], set()
    outside: dict[tuple[str, str], list[tuple[Wire, tuple[str, str]]]] = {}
    for w in plan.wires:
        here = [e for e in (w.a, w.b) if e in seats]
        if not here:
            continue
        if symbol(w):
            grounds.update(here)
        elif len(here) == 2:
            inside.append(w)
        else:
            outside.setdefault(here[0], []).append((w, w.b if here[0] == w.a else w.a))
    drawn = {e for w in inside for e in (w.a, w.b)}
    flags = []
    for end, links in outside.items():
        p = seats[end]
        p["off"] = [{"wire": w.code, "device": far[0], "pin": far[1], "text": f"{dev[far[0]].name} {_label(dev[far[0]], far[1])}"} for w, far in links]
        if end in drawn or end in grounds:
            continue
        w, far = links[0]
        text = f"{dev[far[0]].name} · {_label(dev[far[0]], far[1])}" + (f" +{len(links) - 1}" if len(links) > 1 else "")
        out = 1 if p["side"] == "r" else -1
        flags.append({"x": p["x"] + 2 * out, "y": p["y"], "side": p["side"], "text": text, "kind": w.kind, "wire": w.code, "from": p["x"], "w": math.ceil(text_width(text, 0.95)) + 1})
    marks = [{"x": seats[e]["x"], "y": seats[e]["y"], "side": seats[e]["side"]} for e in sorted(grounds)]

    # Yazı ve toprak işaretlerinin kapladığı yer tellere kapalıdır
    shut = []
    for f in flags:
        x0, x1 = (f["x"] - f["w"], f["from"] - 1) if f["side"] == "l" else (f["from"] + 1, f["x"] + f["w"])
        shut.append((x0, f["y"], x1, f["y"]))
    for m in marks:
        x = m["x"] + (-1 if m["side"] == "l" else 1)
        shut.append((x, m["y"], x, m["y"] + 1))
    stubs = tuple((p["x"] + (1 if p["side"] == "r" else -1), p["y"], number(e)) for e, p in seats.items() if e in drawn)
    jobs = tuple((w.code, number(w.a), seats[w.a]["x"], seats[w.a]["y"], seats[w.a]["side"], seats[w.b]["x"], seats[w.b]["y"], seats[w.b]["side"]) for w in inside)
    lines = _route_all(tuple(_span(b) for b in boxes), tuple(shut), jobs, stubs) if jobs else {}
    under = {(x, y) for x0, y0, x1, _ in shut for x in range(x0, x1 + 1) for y in (y0, y0 + 1)}
    tags = _tags([(w.code, number(w.a), lines[w.code]) for w in inside if w.code in lines], under)
    wires = [{"id": w.code, "kind": w.kind, "kart": w.kart, "points": lines[w.code], "tag": tags.get(w.code)} for w in inside if w.code in lines]
    dots = _dots([(number(w.a), w.kind, lines[w.code]) for w in inside if w.code in lines])

    xs = [v for b in boxes for v in (b["x"], b["x"] + b["w"])] + [f["x"] + (f["w"] if f["side"] == "r" else -f["w"]) for f in flags] + [p[0] for w in wires for p in w["points"]] + [m["x"] + (2 if m["side"] == "r" else -2) for m in marks]
    ys = [v for b in boxes for v in (b["y"], b["y"] + b["h"])] + [p[1] for w in wires for p in w["points"]] + [m["y"] + 1 for m in marks]
    x0, y0 = min(xs) - 1, min(ys) - 1
    names = {b["id"] for b in boxes}
    return {
        "id": spec["id"] + suffix, "name": spec["name"], "lead": spec["lead"], "step": spec["step"], "undrawn": [w.code for w in inside if w.code not in lines],
        "view": [x0, y0, max(xs) + 1 - x0, max(ys) + 1 - y0], "boxes": boxes, "wires": wires, "flags": flags, "grounds": marks, "dots": dots,
        "missing": [m for m in plan.missing if m["device"] in names and any(c for c in m["wires"])],
    }


def sheets(plan: Plan) -> list[dict[str, Any]]:
    out = []
    for spec in data()["sheets"]:
        if spec.get("per"):
            for ax in data()["pinmap"]["axles"]:
                s = _sheet(plan, spec, _context(ax), f"-{ax['id']}")
                if s:
                    s["name"] = f"{spec['name']}, {ax['name'].lower()}"
                    out.append(s)
        elif s := _sheet(plan, spec, _context(), ""):
            out.append(s)
    # Sayfa dışına giden uç, karşı ucun çizildiği sayfaya bağlanır
    home: dict[tuple[str, str], str] = {}
    for s in out:
        shown = {e for w in s["wires"] for e in [w["id"]]}
        for w in plan.wires:
            if w.code in shown:
                home.setdefault((w.code, ""), s["id"])
    for s in out:
        for b in s["boxes"]:
            for p in b["pins"]:
                for o in p.get("off", []):
                    o["sheet"] = home.get((o["wire"], ""))
        for f in s["flags"]:
            f["sheet"] = home.get((f["wire"], ""))
    return out
