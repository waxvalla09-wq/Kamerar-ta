"""Projeye özgü teknik çizimler: ölçülü görünüşler, blok şemalar, bağlantı sayfaları ve risk matrisi.

Ölçüler `rover_spec.json` dosyasından okunur, elle yazılmış uzunluk yoktur.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..core import arm
from ..core.schematic import text_width
from ..core.spec import SPEC
from .blocks import Block
from .draw import P2, Draw, elbow, flow

G, W = SPEC["geometry"], SPEC["wheel"]
_MM = 1000.0


def mm(v: float) -> str:
    return f"{v * _MM:.0f}"


# ---------------------------------------------------------------- ölçülü görünüşler


class View:
    """Metreyle verilen noktaları çizim birimine çevirir. y yukarı doğrudur."""

    def __init__(self, d: Draw, x0: float, floor: float, k: float) -> None:
        self.d, self.x0, self.floor, self.k = d, x0, floor, k

    def p(self, x: float, z: float) -> P2:
        return self.x0 + x * self.k, self.floor - z * self.k

    def box(self, x: float, z: float, w: float, h: float, fill: str | None = "part", r: float = 0, stroke: str = "edge", sw: float = 1, dash: bool = False) -> None:
        """Sol alt köşesi (x, z) olan dikdörtgen."""
        a = self.p(x, z + h)
        self.d.rect(a[0], a[1], w * self.k, h * self.k, fill, stroke, sw, r, dash)

    def disc(self, x: float, z: float, r: float, fill: str | None = "part", sw: float = 1, stroke: str = "edge", dash: bool = False) -> None:
        a = self.p(x, z)
        self.d.circle(a[0], a[1], r * self.k, fill, stroke, sw, dash)

    def limb(self, a: P2, b: P2, width: float, fill: str = "part") -> None:
        self.d.limb(self.p(*a), self.p(*b), width * self.k, fill)

    def line(self, *pts: P2, stroke: str = "edge", sw: float = 1, dash: bool = False) -> None:
        self.d.line(*[self.p(*q) for q in pts], stroke=stroke, sw=sw, dash=dash)

    def call(self, at: P2, to: P2, text: str, end: bool = False) -> None:
        """Parçadan yazıya ince çizgi. `to` çizim birimindedir."""
        a = self.p(*at)
        self.d.line(a, to, stroke="dim", sw=0.7)
        self.d.circle(a[0], a[1], 1.6, "dim", None)
        self.d.text(to[0] + (-5 if end else 5), to[1] + 4, text, 11, "soft", "end" if end else "start")


def _arm_points(q: list[float]) -> list[P2]:
    p = arm.forward(q)
    return [(p[k][0], p[k][2]) for k in ("shoulder", "elbow", "wrist", "tip")]


def side_view(caption: str = "", dims: bool = True) -> Block:
    """Soldan görünüş, ön taraf sağda. Kol yatay açık çizilir."""
    d = Draw()
    v = View(d, 300, 470, 380)
    r, wx = W["radius"], G["wheel_x"]
    body, ch, s = G["body"], G["chassis"], G["suspension"]
    d.line((40, 470), (740, 470), stroke="edge", sw=1.2)
    # gövde
    v.box(-body["length"] / 2, body["bottom"], body["length"], body["height"], "raised", 5, sw=1.3)
    # rocker: ön kol (diz ile), arka kol, bogie
    pv, bg = (G["rocker_pivot"]["x"], G["rocker_pivot"]["z"]), (G["bogie_pivot"]["x"], G["bogie_pivot"]["z"])
    knee = (s["knee"]["x"], s["knee"]["z"])
    for x in wx.values():
        v.disc(x, r, r, "dark", 1.2)
        v.disc(x, r, r * 0.72, "raised", 0.8)
    for a, b in ((pv, knee), (knee, (wx["front"], r)), (pv, bg), ((wx["rear"], r), bg), (bg, (wx["middle"], r))):
        v.limb(a, b, 0.03)
    for q in (pv, bg, *((x, r) for x in wx.values())):
        v.disc(*q, 0.017, "plate", 1)
    # güverte üstü
    top = body["bottom"] + body["height"]
    mast = G["mast"]
    v.box(mast["x"] - 0.015, top, 0.03, mast["pan_z"] - top, "part")
    v.box(mast["x"] - 0.045, mast["head_z"] - 0.045, 0.1, 0.09, "raised", 3)
    v.disc(mast["x"] + 0.055, mast["head_z"], 0.02, "dark")
    ld = G["lidar"]
    v.box(ld["x"] - 0.012, top, 0.024, ld["z"] - 0.02 - top, "part")
    v.box(ld["x"] - 0.028, ld["z"] - 0.02, 0.056, 0.04, "dark", 3)
    cam = G["front_camera"]
    v.box(cam["x"] - 0.02, cam["z"] - 0.02, 0.04, 0.04, "dark", 2)
    v.box(G["hga"]["x"] - 0.006, top, 0.012, 0.13, "part")
    # kol: yatay açık
    pts = _arm_points([0, 0, 0, 0, 0])
    base = G["arm_base"]
    v.box(base["x"] - 0.035, base["z"], 0.07, pts[0][1] - base["z"], "part", 2)
    for a, b, w in zip(pts, pts[1:], (0.045, 0.036, 0.03)):
        v.limb(a, b, w)
    for q in pts[:3]:
        v.disc(*q, 0.022, "raised", 1)
    v.call((ld["x"], ld["z"] + 0.02), (170, 180), f"LiDAR, {mm(ld['z'])} mm", True)
    v.call((mast["x"], mast["head_z"] + 0.045), (300, 72), "Direk kamerası", True)
    v.call((cam["x"] + 0.02, cam["z"] - 0.01), (470, 340), "Ön kamera")
    v.call(((pts[1][0] + pts[2][0]) / 2, pts[1][1] - 0.018), (560, 306), "Robotik kol")
    v.call(pv, (120, 306), "Rocker mili", True)
    v.call(bg, (90, 356), "Bogie mili", True)
    if dims:
        lo, hi = wx["rear"] - r, wx["front"] + r
        d.dim(v.p(wx["rear"], 0), v.p(wx["middle"], 0), mm(-wx["rear"]), 22)
        d.dim(v.p(wx["middle"], 0), v.p(wx["front"], 0), mm(wx["front"]), 22)
        d.dim(v.p(lo, 0), v.p(hi, 0), mm(hi - lo), 48)
        d.dim(v.p(hi + 0.13, body["bottom"]), v.p(hi + 0.13, 0), mm(body["bottom"]), 16)
        d.dim(v.p(-body["length"] / 2, top), v.p(-body["length"] / 2, body["bottom"]), mm(body["height"]), -26)
        head = mast["head_z"] + 0.045
        d.dim(v.p(mast["x"] + 0.05, head), v.p(mast["x"] + 0.05, 0), mm(head), 350)
        d.dim(v.p(pts[0][0], pts[0][1]), v.p(pts[-1][0], pts[-1][1]), mm(pts[-1][0] - pts[0][0]), -34, side="h")
    return d.block(760, 545, "Yan görünüş (mm)", caption, "Rover'ın soldan görünüşü, ana ölçüler milimetre", max_px=860)


def front_view(caption: str = "") -> Block:
    d = Draw()
    v = View(d, 210, 440, 380)
    r, wd, t = W["radius"], W["width"], G["track"]
    body, mast = G["body"], G["mast"]
    d.line((30, 440), (390, 440), stroke="edge", sw=1.2)
    for y in (-t / 2, t / 2):
        v.box(y - wd / 2, 0, wd, 2 * r, "dark", 6, sw=1.2)
        a = y - math.copysign(wd / 2 + 0.03, y)
        v.limb((a, r), (a, G["rocker_pivot"]["z"]), 0.03)
    half = G["chassis"]["shaft"] / 2
    v.line((-half, G["rocker_pivot"]["z"]), (half, G["rocker_pivot"]["z"]), sw=3)
    v.box(-body["width"] / 2, body["bottom"], body["width"], body["height"], "raised", 5, sw=1.3)
    top = body["bottom"] + body["height"]
    # önden bakınca rover'ın solu sağdadır
    v.box(-mast["y"] * -1 - 0.015, top, 0.03, mast["pan_z"] - top, "part")
    v.box(mast["y"] - 0.06, mast["head_z"] - 0.045, 0.12, 0.09, "raised", 3)
    for e in (-1, 1):
        v.disc(mast["y"] + e * G["stereo"]["baseline"] / 2, mast["head_z"], 0.016, "dark")
    v.disc(0, G["front_camera"]["z"], 0.018, "dark")
    for k in ("on_sol", "on_sag"):
        _, y, z = G["ultrasonic"][k]
        v.disc(y, z, 0.014, "plate")
    b = G["arm_base"]
    v.box(b["y"] - 0.035, b["z"], 0.07, SPEC["arm"]["links"]["shoulder_height"], "part", 2)
    v.disc(b["y"], b["z"] + SPEC["arm"]["links"]["shoulder_height"], 0.03, "raised")
    d.dim(v.p(-t / 2, 0), v.p(t / 2, 0), mm(t), 22)
    d.dim(v.p(-(t + wd) / 2, 0), v.p((t + wd) / 2, 0), mm(t + wd), 48)
    d.dim(v.p((t + wd) / 2, 2 * r), v.p((t + wd) / 2, 0), mm(2 * r), 18)
    d.dim(v.p(-body["width"] / 2, 0), v.p(body["width"] / 2, 0), mm(body["width"]), 74)
    return d.block(420, 540, "Ön görünüş (mm)", caption, "Rover'ın önden görünüşü, iz genişliği ve teker ölçüsü milimetre", max_px=365)


def top_view(caption: str = "") -> Block:
    """Üstten görünüş, ön taraf sağda."""
    d = Draw()
    v = View(d, 250, 200, 380)
    r, wd, t = W["radius"], W["width"], G["track"]
    body, s = G["body"], G["suspension"]
    for y in (-t / 2, t / 2):
        for x in G["wheel_x"].values():
            v.box(x - r, y - wd / 2, 2 * r, wd, "dark", 4)
        v.box(G["wheel_x"]["rear"], y - math.copysign(wd / 2 + 0.045, y) - 0.012, G["wheel_x"]["front"] - G["wheel_x"]["rear"], 0.024, "part", 3)
    v.box(-body["length"] / 2, -body["width"] / 2, body["length"], body["width"], "raised", 5, sw=1.3)
    v.box(s["differential_x"] - 0.01, -s["differential"] / 2, 0.02, s["differential"], "part", 2)
    v.disc(s["differential_x"], 0, 0.016, "plate")
    v.disc(G["lidar"]["x"], G["lidar"]["y"], 0.028, "dark")
    v.disc(G["mast"]["x"], G["mast"]["y"], 0.026, "part")
    v.disc(G["carousel"]["x"], G["carousel"]["y"], 0.062, "plate")
    for k in range(6):
        a = math.radians(60 * k)
        v.disc(G["carousel"]["x"] + G["carousel"]["tube_radius"] * math.cos(a), G["carousel"]["y"] + G["carousel"]["tube_radius"] * math.sin(a), 0.015, "raised")
    v.disc(G["arm_base"]["x"], G["arm_base"]["y"], 0.035, "part")
    v.box(G["gnss"]["x"] - 0.02, G["gnss"]["y"] - 0.02, 0.04, 0.04, "part", 2)
    v.disc(G["hga"]["x"], G["hga"]["y"], 0.03, None)
    d.line((455, 200), (500, 200), stroke="accent", sw=1.6, arrow="e")
    d.text(478, 190, "ön", 11, "accent", "middle")
    v.call((G["arm_base"]["x"], G["arm_base"]["y"] + 0.035), (470, 40), "Kol tabanı")
    v.call((G["mast"]["x"], G["mast"]["y"] - 0.026), (470, 352), "Direk")
    v.call((G["carousel"]["x"], G["carousel"]["y"] + 0.062), (300, 22), "Numune karuseli")
    v.call((G["lidar"]["x"], G["lidar"]["y"] + 0.028), (150, 22), "LiDAR", True)
    v.call((s["differential_x"], -s["differential"] / 2 + 0.03), (260, 376), "Diferansiyel çubuğu")
    v.call((G["gnss"]["x"], G["gnss"]["y"] - 0.02), (120, 376), "GNSS", True)
    return d.block(580, 395, "Üst görünüş", caption, "Rover'ın üstten görünüşü ve güvertedeki parçalar", max_px=620)


def reach(caption: str = "") -> Block:
    """Kolun yan düzlemde ulaştığı alan, eklem sınırları içinde."""
    from .blocks import plan, series

    j = {q["id"]: q for q in SPEC["arm"]["joints"]}
    dots = {}
    for a in np.linspace(j["j2"]["min"], j["j2"]["max"], 37):
        for b in np.linspace(j["j3"]["min"], j["j3"]["max"], 32):
            pitch = -90 - a - b  # tutucu dik aşağı baksın
            if j["j4"]["min"] <= pitch <= j["j4"]["max"]:
                x, _, z = arm.forward([0, a, b, pitch, 0])["tip"]
                dots[round(x / 0.02), round(z / 0.02)] = (x, z)
    body, r = G["body"], W["radius"]
    top = body["bottom"] + body["height"]
    pose = _arm_points([float(v) for v in arm.inverse(0.62, G["arm_base"]["y"], 0.02)])
    return plan(
        "Kolun numune alırken ulaştığı alan", [series("Zemin", [(-0.5, 0), (1.1, 0)], color=0), series("Kol, numune alırken", pose, color=2)],
        rects=[(-body["length"] / 2, body["bottom"], body["length"], body["height"])], dots=dots.values(), circles=[(x, r, r) for x in G["wheel_x"].values()],
        extent=(-0.5, 1.1, -0.15, 1.1), dots_name="tutucu ucu dik aşağı bakarken", caption=caption,
    )


# ---------------------------------------------------------------- blok şemalar


def system(caption: str = "") -> Block:
    """Platform, rover bilgisayarı, kartlar ve donanım."""
    d = Draw()

    titles: list[tuple[float, str, str]] = []

    def zone(y: float, h: float, title: str, tone: str) -> None:
        d.rect(4, y, 680, h, None, tone, 1, 8, dash=True, o=0.75)
        titles.append((y + 20, title, tone))

    a, m, z, w = 16, 242, 470, 202
    zone(6, 142, "Operatör platformu: dizüstü ya da masaüstü bilgisayar", "accent")
    ui = flow(d, a, 38, w, 96, "Tarayıcı arayüzü", "React ve Three.js. Sunucuya WebSocket ile bağlıdır.")
    sv = flow(d, m, 38, w, 96, "Sunucu", "FastAPI. Oturum, simülasyon, MERAK-5 ve rover köprüsü.")
    st = flow(d, z, 38, w, 96, "Kayıt", "SQLite. Görevler, hafıza, malzeme listesi, denetim kaydı.")
    elbow(d, ui["r"], sv["l"], arrow="b")
    elbow(d, sv["r"], st["l"], arrow="b")
    zone(196, 226, "Rover bilgisayarı: Raspberry Pi 5, Ubuntu 24.04, ROS 2 Jazzy", "ice")
    br = flow(d, m, 230, w, 72, "rosbridge", "Konuları JSON olarak ağa açar.", "ice")
    al = flow(d, a, 230, w, 72, "Algı", "Kameralar, stereo derinlik, SLAM, konum.", "ice")
    ka = flow(d, z, 230, w, 72, "Karar", "MERAK-5 görev düğümü.", "ice")
    ha = flow(d, m, 334, w, 78, "Hareket", "Nav2, çarpışma denetçisi, kol eylemi, komut önceliği.", "ice")
    elbow(d, sv["b"], br["t"], "Wi-Fi, port 9090", arrow="b", size=11.5)
    elbow(d, al["b"], ha["l"], "harita, engel", axis="v", at=1.0, size=11.5)
    elbow(d, ka["b"], ha["r"], "hedef", axis="v", at=1.0, size=11.5)
    zone(470, 200, "Kontrol kartları ve donanım", "amber")
    e1 = flow(d, a, 504, w, 88, "ESP32-S3, sol", "Sol üç motor, kol servoları, GNSS, iki ultrasonik.", "amber")
    flow(d, m, 504, w, 88, "LiDAR ve kameralar", "USB ile doğrudan rover bilgisayarına bağlıdır.", "amber")
    e2 = flow(d, z, 504, w, 88, "ESP32-S3, sağ", "Sağ üç motor, IMU, akım ölçer, telsiz, iki ultrasonik.", "amber")
    elbow(d, (m + 60, 412), (e1["t"][0], 504), "", axis="v", arrow="b")
    elbow(d, (m + w - 60, 412), (e2["t"][0], 504), "", axis="v", arrow="b")
    d.text(m + w / 2, 452, "USB seri hat", 11.5, "soft", "middle")
    flow(d, a, 620, m + w - a, 36, "6 motor, 9 eklem servosu, matkap, farlar, ultrasonik, IMU, GNSS", tone="edge", size=12)
    rl = flow(d, z, 620, w, 36, "433 MHz telsiz", tone="edge", size=12)
    elbow(d, e1["b"], (e1["b"][0], 620), arrow="b")
    elbow(d, e2["b"], rl["t"], arrow="b")
    d.line((z + w, 638), (702, 638), (702, 77), (684, 77), stroke="faint", sw=1.1, dash=True, arrow="e")
    for y, title, tone in titles:  # başlıklar tellerin üstünde kalsın
        d.rect(14, y - 13, text_width(title, 12.5) + 8, 17, "bg", None)
        d.text(18, y, title, 12.5, tone, bold=True)
    return d.block(716, 676, "Sistemin parçaları", caption, "Platform, rover bilgisayarı ve kontrol kartlarının blok şeması", min_px=620, max_px=880)


def drive_chain(caption: str = "") -> Block:
    """Bir hareket komutunun hedeften motora yolu."""
    d = Draw()
    w, h, gap = 158, 74, 24
    rows = [
        [("MERAK-5", "Hedefi seçer.", "accent"), ("Nav2 planlayıcı", "Haritada yol çizer.", "ice"), ("Yol izleyici", "Hız ve dönüş üretir.", "ice"), ("Hız yumuşatıcı", "İvmeyi sınırlar.", "ice")],
        [("ESP32-S3", "Teker hız döngüsü ve süre aşımı.", "amber"), ("Donanım düğümü", "Komut önceliği, enkoder, odometri.", "ice"), ("Çarpışma denetçisi", "Ham sensörle durdurur.", "ice"), None],
    ]
    at: dict[tuple[int, int], dict[str, P2]] = {}
    for i, row in enumerate(rows):
        for k, cell in enumerate(row):
            if cell:
                at[i, k] = flow(d, 6 + k * (w + gap), 8 + i * 116, w, h, *cell)
    for k in range(3):
        elbow(d, at[0, k]["r"], at[0, k + 1]["l"])
    elbow(d, at[0, 3]["b"], at[1, 2]["r"], axis="v", at=1.0)
    elbow(d, at[1, 2]["l"], at[1, 1]["r"])
    elbow(d, at[1, 1]["l"], at[1, 0]["r"])
    op = flow(d, 6 + w + gap, 240, w, 58, "Operatör", "Her zaman önceliklidir.", "alert")
    elbow(d, op["t"], at[1, 1]["b"])
    return d.block(12 + 4 * w + 3 * gap, 306, "Hareket komutunun yolu", caption, "Hedeften motora giden komut zinciri", min_px=620, max_px=880)


def power(plan: dict[str, Any], caption: str = "") -> Block:
    """Güç ağacı: batarya, koruma ve hatlar. Akımlar bağlantı planından okunur."""
    c = {q["id"]: q for q in plan["circuits"]}

    def amp(id: str) -> str:
        q = c.get(id)
        if not q:
            return ""
        a = "akımı belgesiz" if q["unknown"] and not q["amps"] else f"{q['amps']:.1f} A".replace(".", ",")
        return a + (f" / {q['limit']:g} A".replace(".", ",") if q["limit"] else "")

    d = Draw()
    b = SPEC["battery"]
    ba = flow(d, 6, 146, 118, 72, "Batarya", f"{b['chemistry']}, {b['nominal_v']} V, {b['capacity_ah']:g} Ah".replace(".", ","), "amber")
    fu = flow(d, 144, 146, 108, 72, "Ana sigorta", "30 A", "amber")
    sh = flow(d, 272, 146, 100, 72, "Şönt", "Akım ölçümü", "amber")
    re = flow(d, 396, 60, 122, 88, "Acil röle", "Düğme keser. Tel koparsa da keser.", "alert")
    sg = flow(d, 396, 224, 122, 88, "Sinyal hattı", "Röleden önce ayrılır, hep açık kalır.", "good")
    for u, v in ((ba, fu), (fu, sh)):
        elbow(d, u["r"], v["l"])
    elbow(d, sh["r"], re["l"])
    elbow(d, sh["r"], sg["l"])
    x, w = 552, 238
    rows = [
        ("Motorlar, ön aks", "kutu.F1"), ("Motorlar, orta aks", "kutu.F2"), ("Motorlar, arka aks", "kutu.F3"), ("7 V servolar", "kutu.F4"), ("6 V servolar", "kutu.F5"), ("Matkap", "kutu.F6"),
    ]
    low = [("Bilgisayar, 5 V", "sig_pc"), ("Kartlar, 5 V", "sig_5v"), ("Sensörler, 5 V", "sig_sen")]

    def leg(y: float, name: str, id: str, frm: P2, tone: str) -> None:
        if id not in c:
            return
        d.rect(x, y, w, 28, "raised", tone, 1, 4)
        d.text(x + 10, y + 18.5, name, 11.5, "ink")
        d.text(x + w - 10, y + 18.5, amp(id), 11.5, "soft", "end")
        d.line(frm, (x - 17, frm[1]), (x - 17, y + 14), (x, y + 14), stroke="faint", sw=1.2, arrow="e")

    for i, (n, id) in enumerate(rows):
        leg(6 + i * 34, n, id, re["r"], "alert")
    for i, (n, id) in enumerate(low):
        leg(226 + i * 34, n, id, sg["r"], "good")
    d.text(x, 342, "beklenen en yüksek akım / sigorta", 11, "faint")
    return d.block(796, 350, "Güç dağıtımı", caption, "Bataryadan yüklere güç dağıtımı, sigorta ve röle", min_px=660, max_px=900)


def stack(layers: list[dict[str, Any]], modules: list[dict[str, Any]], caption: str = "") -> Block:
    """Yazılım katmanları."""
    d = Draw()
    tones = {"operator": "accent", "karar": "s6", "hareket": "s2", "algi": "s3", "taban": "ice"}
    y = 8
    for layer in layers:
        own = [m for m in modules if m["layer"] == layer["id"]]
        d.rect(8, y, 804, 66, None, "line", 1, 6)
        d.text(24, y + 38, layer["name"], 13, "ink", bold=True)
        w = (804 - 130 - 14 * len(own)) / len(own)
        for i, m in enumerate(own):
            x = 130 + i * (w + 14)
            d.rect(x, y + 10, min(w, 330), 46, "raised", tones[layer["id"]], 1.1, 5)
            d.text(x + min(w, 330) / 2, y + 37.5, m["name"], 12.5, "ink", "middle", bold=True)
        y += 76
    return d.block(820, y + 2, "Yazılım katmanları", caption, "Yazılım modüllerinin beş katmanı", max_px=860)


def frame(caption: str = "") -> Block:
    """Kart protokolünün çerçevesi."""
    d = Draw()
    x = 60.0
    for name, size, w, tone in (("Tür", "1 bayt", 90, "ice"), ("Sıra", "1 bayt", 90, "ice"), ("Yük", "0 - 120 bayt", 260, "accent"), ("CRC-16", "2 bayt", 110, "amber")):
        d.rect(x, 34, w, 44, "raised", tone, 1.1, 3)
        d.text(x + w / 2, 60, name, 13, "ink", "middle", bold=True)
        d.text(x + w / 2, 94, size, 10.5, "faint", "middle")
        x += w + 4
    d.line((58, 24), (58, 16), (x - 2, 16), (x - 2, 24), stroke="dim", sw=1)
    d.text((58 + x) / 2, 10, "COBS ile kodlanır, içinde sıfır baytı kalmaz", 10.5, "soft", "middle")
    d.rect(x + 14, 34, 70, 44, "part", "edge", 1.1, 3)
    d.text(x + 49, 60, "0x00", 13, "ink", "middle", bold=True, mono=True)
    d.text(x + 49, 94, "çerçeve sonu", 10.5, "faint", "middle")
    return d.block(x + 100, 106, "Seri hat çerçevesi", caption, "Kart protokolünün çerçeve yapısı", max_px=760)


def pipeline(steps: list[tuple[str, str]], title: str, caption: str = "", cols: int = 3, tone: str = "accent", w: float = 216, h: float = 92) -> Block:
    """Numaralı adımlar, soldan sağa ve alt satıra."""
    d = Draw()
    gap = 26
    for i, (name, text) in enumerate(steps):
        x, y = 8 + (i % cols) * (w + gap), 8 + (i // cols) * (h + 34)
        d.rect(x, y, w, h, "raised", tone, 1.1, 5)
        d.circle(x + 20, y + 21, 11, None, tone, 1.1)
        d.text(x + 20, y + 25.2, str(i + 1), 12, tone, "middle", bold=True)
        d.text(x + 40, y + 25.5, name, 13, "ink", bold=True)
        d.lines(x + 14, y + 46, text, w - 26, 11)
        if i + 1 < len(steps):
            if (i + 1) % cols:
                d.line((x + w, y + h / 2), (x + w + gap, y + h / 2), stroke="faint", sw=1.3, arrow="e")
            else:
                nx = 8 + w / 2
                d.line((x + w / 2, y + h), (x + w / 2, y + h + 17), (nx, y + h + 17), (nx, y + h + 34), stroke="faint", sw=1.3, arrow="e")
    rows = math.ceil(len(steps) / cols)
    return d.block(16 + cols * w + (cols - 1) * gap, 16 + rows * h + (rows - 1) * 34, title, caption, max_px=880, min_px=620)


def cutting(plan: dict[str, Any], caption: str = "") -> Block:
    """1 metrelik çubuklardan kesim planı."""
    d = Draw()
    y, k = 6.0, 0.78
    bar = plan["bar_mm"]
    for s in plan["sets"]:
        d.text(0, y + 12, s["title"], 12.5, "ink", bold=True)
        y += 22
        for n, cuts in enumerate(s["bars"], 1):
            d.text(0, y + 17, f"Çubuk {n}", 10.5, "faint")
            x = 60.0
            d.rect(60, y, bar * k, 25, None, "line", 1, 2)
            for c in cuts:
                w = c["length_mm"] * k
                d.rect(x, y, w, 25, "part", "edge", 0.9, 2)
                size = 10.5
                name = f"{c['name']} {c['length_mm']}"
                if text_width(name, size) > w - 8:
                    name = str(c["length_mm"])
                d.text(x + w / 2, y + 16.5, name, size, "ink", "middle")
                x += w + plan["kerf_mm"] * k
            if bar * k + 60 - x > 34:
                d.text((x + bar * k + 60) / 2, y + 16.5, f"{bar - (x - 60) / k:.0f} artan", 10, "faint", "middle")
            y += 31
        y += 12
    return d.block(60 + bar * k + 2, y, "Kesim planı (mm)", caption, "Profil çubuklarının kesim planı", max_px=860, min_px=560)


# ---------------------------------------------------------------- bağlantı şeması ve risk matrisi


def sheet(s: dict[str, Any], plan: dict[str, Any], caption: str = "") -> Block:
    """Bağlantı şemasının bir sayfası. Ekrandaki `guide/Schematic.tsx` ile aynı kurallar."""
    d = Draw()
    kinds = plan["kinds"]
    tone = lambda k: f"{kinds[k]['color']}|{kinds[k]['print']}"
    names = {q["id"]: q for q in plan["devices"]}
    for w in s["wires"]:
        d.line(*[tuple(q) for q in w["points"]], stroke=tone(w["kind"]), sw=0.2, dash=w["kart"])
    for g in s["grounds"]:
        x = g["x"] + (1 if g["side"] == "r" else -1)
        c = tone("gnd")
        d.line((g["x"], g["y"]), (x, g["y"]), (x, g["y"] + 0.5), stroke=c, sw=0.18)
        for width, at in ((1.2, 0.5), (0.76, 0.8), (0.32, 1.1)):
            d.line((x - width / 2, g["y"] + at), (x + width / 2, g["y"] + at), stroke=c, sw=0.18)
    for q in s["dots"]:
        d.circle(q["x"], q["y"], 0.3, tone(q["kind"]), None)
    for b in s["boxes"]:
        q = names[b["id"]]
        d.rect(b["x"], b["y"], b["w"], b["h"], "plate", "edge", 0.14, 0.5, b["ghost"])
        d.text(b["x"] + 0.8, b["y"] + 1.9, q["name"], 1.2, "ink", bold=True)
        d.text(b["x"] + 0.8, b["y"] + 3.4, q["where"], 0.92, "faint")
        pins = {p["id"]: p["label"] for p in q["pins"]}
        for p in b["pins"]:
            left = p["side"] == "l"
            d.circle(p["x"], p["y"], 0.22, "plate", "edge", 0.14)
            d.text(p["x"] + (0.8 if left else -0.8), p["y"] + 0.37, pins.get(p["id"], p["id"]), 1.05, "faint" if p.get("off") else "soft", "start" if left else "end")
    for f in s["flags"]:
        right = f["side"] == "r"
        d.line((f["from"], f["y"]), (f["x"], f["y"]), stroke=tone(f["kind"]), sw=0.2)
        d.text(f["x"] + (0.4 if right else -0.4), f["y"] + 0.33, f["text"], 0.95, "soft", "start" if right else "end")
    for w in s["wires"]:
        if w["tag"]:
            x, y = w["tag"][:2]
            size = 0.8
            half = text_width(w["id"], size) / 2 + 0.1
            d.rect(x - half, y - 0.98, 2 * half, 0.84, "bg", None)
            d.text(x, y - 0.28, w["id"], size, "faint", "middle")
    x, y, w, h = s["view"]
    return d.block(w, h, "", caption, f"{s['name']}, bağlantı şeması", x=x, y=y, min_px=int(w * 9))


def legend(plan: dict[str, Any], used: set[str]) -> Block:
    """Şemalardaki hat renkleri."""
    d = Draw()
    x, y = 4.0, 14.0
    for id, k in plan["kinds"].items():
        if id not in used:
            continue
        w = 34 + text_width(k["name"], 11) + 22
        if x + w > 720:
            x, y = 4.0, y + 20
        d.line((x, y - 4), (x + 24, y - 4), stroke=f"{k['color']}|{k['print']}", sw=2.4)
        d.text(x + 31, y, k["name"], 11, "soft")
        x += w
    return d.block(720, y + 8, "", "", "Şema renkleri", max_px=820)


def matrix(risks: list[dict[str, Any]], caption: str = "", key: tuple[str, str] = ("p", "i"), title: str = "Risk matrisi") -> Block:
    """5 x 5 olasılık ve etki matrisi. Hücrelerde risk numaraları."""
    d = Draw()
    w, h, x0, y0 = 116, 56, 118, 10
    for p in range(1, 6):
        for i in range(1, 6):
            score = p * i
            fill = "blush" if score >= 15 else "sun" if score >= 8 else "mint"
            x, y = x0 + (i - 1) * w, y0 + (5 - p) * h
            d.rect(x, y, w, h, fill, "plate", 2)
            here = [r["no"] for r in risks if r[key[0]] == p and r[key[1]] == i]
            for n, no in enumerate(here[:8]):
                d.text(x + 10 + (n % 4) * 26, y + 24 + (n // 4) * 18, f"R{no}", 11, "ink", bold=True)
    for k, name in enumerate(("Çok düşük", "Düşük", "Orta", "Yüksek", "Çok yüksek")):
        d.text(x0 - 10, y0 + (4 - k) * h + h / 2 + 4, f"{name} {k + 1}", 11, "soft", "end")
    for k, name in enumerate(("Önemsiz", "Az", "Orta", "Ağır", "Kritik")):
        d.text(x0 + k * w + w / 2, y0 + 5 * h + 18, f"{name} {k + 1}", 11, "soft", "middle")
    d.text(x0 + 2.5 * w, y0 + 5 * h + 38, "Etki", 11.5, "ink", "middle", bold=True)
    d.text(4, y0 + 5 * h + 18, "Olasılık", 11.5, "ink", bold=True)
    return d.block(x0 + 5 * w + 4, y0 + 5 * h + 46, title, caption, "Risklerin olasılık ve etkiye göre dağılımı", max_px=760)
