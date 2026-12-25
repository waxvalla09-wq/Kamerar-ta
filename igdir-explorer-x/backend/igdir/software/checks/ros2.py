"""ROS 2 bağlantısı: platformun köprüsü sahte rover'a gerçek WebSocket üzerinden bağlanır, çalışma alanının dosyaları denetlenir."""

from __future__ import annotations

import ast
import asyncio
import math
import re
import shutil
import time
import xml.etree.ElementTree as ET

from ...core.text import num
from ...docs import blocks as b
from ...server.bridge.rosbridge import ADVERTISEMENTS, CAMERAS, SUBSCRIPTIONS
from ..link import linked, until
from ..report import Report
from ..workspace import CONFIG, ROS

#: Bizim düğümlerimizin değil, hazır ROS paketlerinin yayımladığı konular
READY = {
    "/odometry/filtered": "robot_localization", "/scan": "laser_filters", "/map": "slam_toolbox, map_server", "/plan": "nav2_navfn_planner",
    "/navigate_to_pose/_action/status": "nav2_bt_navigator", "/tf_static": "robot_state_publisher",
}
#: Hazır paketlerin dinlediği komutlar
LISTENED = {"/goal_pose": "nav2_bt_navigator"}
#: Sensörü olan rover için ayrılmış konu, bu tasarımda kimse yayımlamaz
RESERVED = {"/motors/temperature"}


async def _talk(r: Report) -> float:
    r.step("Sahte rover'a bağlanılıyor")
    async with linked() as (rover, bridge, events):
        took = await until(lambda: bridge.connected)
        r.check("Köprüye bağlanma", (took or 9) * 1000, "ms", most=1500, digits=0)
        first = await until(lambda: bridge.pose() and bridge.scan() and bridge.map)
        r.check("İlk konum, tarama ve haritanın gelmesi", (first or 9) * 1000, "ms", most=3000, digits=0)

        r.step("Konuların hızı ölçülüyor")
        await asyncio.sleep(2.5)
        rows = [t for t in bridge.topics() if t["hz"]]
        want = {"/odometry/filtered": 20, "/robot/pose": 10, "/scan": 5, "/joint_states": 20, "/battery_state": 2}
        slow = [t["topic"] for t in rows if t["topic"] in want and t["hz"] < 0.8 * want[t["topic"]]]
        r.verify("Ana konular beklenen hızda geliyor", not slow and len({t["topic"] for t in rows} & set(want)) == len(want), ", ".join(slow) or f"{len(rows)} konu")

        r.step("Sürüş, acil durdurma ve hedef komutları deneniyor")
        delay = []
        speed = lambda: abs(((bridge.snapshot()["velocity"]) or {}).get("v") or 0.0)  # noqa: E731
        for _ in range(3):
            t0 = time.perf_counter()
            await bridge.drive(0.3, 0.0)
            hit = await until(lambda: speed() > 0.05, 2.0)
            delay.append(time.perf_counter() - t0 if hit is not None else 9)
            await bridge.drive(0.0, 0.0)
            await until(lambda: speed() < 0.01, 2.0)
        r.check("Sürüş komutundan ölçülen hareketin gelmesine kadar", max(delay) * 1000, "ms", most=400, digits=0, note="Komut köprüden rover'a gider, odometri aynı yoldan döner. Üç denemenin en uzunu.")
        await bridge.request_estop(True)
        hit = await until(lambda: rover.estop and bridge.snapshot()["estop"])
        r.check("Acil durdurmanın rover'dan doğrulanması", (hit or 9) * 1000, "ms", most=500, digits=0)
        await bridge.drive(0.3, 0.0)
        await asyncio.sleep(0.4)
        r.verify("Acil durdurma etkinken sürüş komutu işlenmiyor", speed() < 0.01)
        await bridge.request_estop(False)
        await until(lambda: not rover.estop)
        at = bridge.pose() or {"x": 0.0, "y": 0.0}
        x, y = at["x"] + 0.8, at["y"] + 0.3
        await bridge.goal(x, y)
        t0 = time.perf_counter()
        there = await until(lambda: bridge.pose() and math.dist((bridge.pose()["x"], bridge.pose()["y"]), (x, y)) < 0.25, 15.0)  # type: ignore[index]
        r.check("Haritadan verilen hedefe varış", time.perf_counter() - t0 if there is not None else math.inf, "s", most=12, digits=1, note="Hedef 85 cm ötede. Sahte rover yolu basitçe izler, gerçek rover'da bunu Nav2 yapar.")
        r.verify("Rover'ın olayları ekrana geliyor", any("Acil durdurma" in e for e in events), f"{len(events)} olay")

        busiest = sorted(rows, key=lambda t: -(t["hz"] or 0))[:12]
        r.add(b.bars("En sık gelen konular", [t["topic"] for t in busiest], [t["hz"] for t in busiest], "Hz", caption="Köprü, ekranın gerektirdiğinden sık mesaj istemez."))
        return max(delay) * 1000


def _pattern(node: ast.expr) -> str | None:
    """Kaynak kodda konu adı: düz yazı ya da içinde değişken olan f-dizgisi."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return re.escape(node.value)
    if isinstance(node, ast.JoinedStr):
        return "".join(re.escape(str(v.value)) if isinstance(v, ast.Constant) else r"[^/]+" for v in node.values)
    return None


def _files(r: Report) -> None:
    if not ROS.exists():
        r.skip("Çalışma alanı dosyaları", "ros2_ws klasörü bu kurulumda yok.")
        return
    import yaml

    broken, out, listens, uses = [], [], [], {}
    packages = sorted(p.parent for p in ROS.glob("*/package.xml"))
    names, count = {p.name for p in packages}, 0
    for pkg in packages:
        try:
            tree = ET.parse(pkg / "package.xml").getroot()
        except ET.ParseError as e:
            broken.append(f"{pkg.name}/package.xml: {e}")
            continue
        declared = {d.text for d in tree if d.tag.endswith("depend")}
        used: set[str] = set()
        for f in sorted(pkg.rglob("*.py")):
            if pkg.name == "igdir_core" and f.parent != pkg:
                continue  # backend/igdir klasörünün kendisi, Python modülünde denenir
            count += 1
            try:
                code = ast.parse(f.read_text("utf-8"), f.name)
            except SyntaxError as e:
                broken.append(f"{f.relative_to(ROS)}:{e.lineno}")
                continue
            for n in ast.walk(code):
                if isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                    used.add(n.module.split(".")[0])
                elif isinstance(n, ast.Import):
                    used |= {a.name.split(".")[0] for a in n.names}
                elif isinstance(n, ast.Call):
                    name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                    if len(n.args) >= 2 and name in ("create_publisher", "pub", "create_subscription", "sub") and (t := _pattern(n.args[1])):
                        (out if "pub" in name else listens).append(t)
                elif isinstance(n, ast.Dict):  # kamera düğümünün konusu açılış dosyasından verilir
                    out += [re.escape(v.value) for k, v in zip(n.keys, n.values) if isinstance(k, ast.Constant) and k.value == "konu" and isinstance(v, ast.Constant)]
        need = {u for u in used if u in names or u in ("rclpy", "tf2_ros", "cv_bridge") or u.endswith("_msgs")} | ({"igdir_core"} if "igdir" in used else set())
        uses |= {f"{pkg.name}: {u}": u for u in need - declared - {pkg.name}}
    for f in sorted(CONFIG.glob("*.yaml")):
        count += 1
        try:
            yaml.safe_load(f.read_text("utf-8"))
        except yaml.YAMLError as e:
            broken.append(f"{f.name}: {str(e).splitlines()[0]}")
    r.verify("Python, ayar ve paket dosyaları okunuyor", not broken, "; ".join(broken) or f"{len(packages)} paket, {count} dosya")
    r.verify("Kullanılan ROS paketleri package.xml içinde yazılı", not uses, ", ".join(uses) or "eksik yok")
    has = lambda topic, rows: any(re.fullmatch(p, topic) for p in rows)  # noqa: E731
    wanted = [*SUBSCRIPTIONS, *(topic for _, topic in CAMERAS.values())]
    orphan = [t for t in wanted if t not in READY and t not in RESERVED and not has(t, out)]
    r.verify("Platformun dinlediği her konuyu yayımlayan bir düğüm var", not orphan, ", ".join(orphan) or f"{len(wanted) - len(RESERVED)} konu")
    deaf = [t for t in ADVERTISEMENTS if t not in LISTENED and not has(t, listens)]
    r.verify("Platformun her komutunu dinleyen bir düğüm var", not deaf, ", ".join(deaf) or f"{len(ADVERTISEMENTS)} komut")
    r.add(b.table(
        ["Konu", "Mesaj tipi", "Yayımlayan"],
        [[t, SUBSCRIPTIONS[t][0].split("/")[-1] if t in SUBSCRIPTIONS else "CompressedImage", READY.get(t) or ("yok (ayrılmış)" if t in RESERVED else "igdir düğümleri")] for t in wanted],
        caption="Platformun dinlediği konular. Motor sıcaklığı konusu ayrılmıştır, malzeme listesinde sıcaklık sensörü yoktur.",
    ))


def run(r: Report) -> None:
    delay = asyncio.run(_talk(r))
    r.step("Çalışma alanındaki paketler denetleniyor")
    _files(r)
    r.info("Bu bilgisayarda ROS 2", "kurulu" if shutil.which("ros2") else "kurulu değil", note="Platform için gerekmez. Rover'ın kendisinde ve Gazebo için gerekir.")
    r.summary = f"Köprü sahte rover'la konuştu, sürüş komutunun karşılığı {num(delay, 0)} ms içinde geldi."
