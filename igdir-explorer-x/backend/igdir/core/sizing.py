"""Seçilen ürünlerin rover hesaplarına uygunluğu.

Her denetim, katalogdaki doğrulanmış teknik değeri rover_spec.json'dan hesaplanan gereksinimle karşılaştırır.
Üretici belgesinde bulunmayan değer için sonuç "bilinmiyor" olur, tahminle doldurulmaz.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from typing import Any

from .energy import rolling_force, sizing_report
from .spec import DATA_DIR, LIMITS, SPEC, WHEEL_RADIUS
from .text import num as tr

G = 9.81
KGCM = 0.0980665
#: Zemin sınıfının yuvarlanma direnci: düz ve sıkı zemin, gevşek yokuş
CRR_FLAT, CRR_SLOPE = 0.11, 0.15


@lru_cache(maxsize=1)
def catalog() -> dict[str, Any]:
    return json.loads((DATA_DIR / "catalog.json").read_text("utf-8"))


def tier_selection(tier: str) -> dict[str, dict[str, Any] | None]:
    """Hazır yapılandırmanın seçimi: kalem -> {"option": ürün, "qty": adet}. Listeye girmeyen kalem None olur."""
    out: dict[str, dict[str, Any] | None] = {}
    for item in catalog()["items"]:
        pick = catalog()["tiers"][tier]["picks"][item["id"]]
        out[item["id"]] = pick and {"option": next(o for o in item["options"] if o["id"] == pick["option"]), "qty": pick["qty"]}
    return out


def wheel_torque_kgcm(slope_deg: float) -> float:
    """Altı teker yükü eşit paylaşırken bir tekerin yenmesi gereken tork."""
    crr = CRR_FLAT if slope_deg == 0 else CRR_SLOPE
    return rolling_force(crr, math.radians(slope_deg), G) * WHEEL_RADIUS / 6 / KGCM


def slope_for_torque(kgcm: float) -> float:
    """Verilen sürekli torkla çıkılabilen eğim (derece)."""
    lo, hi = 0.0, 45.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if wheel_torque_kgcm(max(mid, 1e-6)) < kgcm else (lo, mid)
    return lo


def arm_torques() -> dict[str, float]:
    """Kol yatayda tam açıkken eklem momentleri (kg·cm). Kütleler tasarım tahminidir."""
    a, m = SPEC["arm"]["links"], SPEC["arm"]["mass_kg"]
    l2, l3 = a["upper"], a["fore"]
    end = m["tool"] + m["payload"]
    tip = 0.08  # takımın ağırlık merkezi bilekten bu kadar ileride
    shoulder = m["upper"] * l2 / 2 + m["elbow"] * l2 + m["fore"] * (l2 + l3 / 2) + m["wrist"] * (l2 + l3) + end * (l2 + l3 + tip)
    elbow = m["fore"] * l3 / 2 + m["wrist"] * l3 + end * (l3 + tip)
    yaw = shoulder * math.sin(math.radians(SPEC["arm"]["work_tilt_deg"]))
    return {k: v * G / KGCM for k, v in {"shoulder": shoulder, "elbow": elbow, "wrist": end * tip, "yaw": yaw}.items()}


# Tek telin gövde içi (şasi) akım sınırı, A. Kaynak: Handbook of Electronic Tables and Formulas, powerstream.com/Wire_Size.htm
AMPACITY = {10: 55, 12: 41, 14: 32, 16: 22, 18: 16, 20: 11, 22: 7, 24: 3.5, 26: 2.2}


def _v(sel: dict[str, Any], item: str, key: str) -> Any:
    s = sel.get(item)
    return s["option"].get("props", {}).get(key) if s else None


def checks(sel: dict[str, dict[str, Any] | None]) -> list[dict[str, Any]]:
    """Seçime mühendislik denetimleri uygular. Sonuç: ok, warn, fail ya da unknown."""
    out: list[dict[str, Any]] = []

    def add(id: str, title: str, status: str, detail: str, items: list[str], need: str = "", have: str = "") -> None:
        out.append({"id": id, "title": title, "status": status, "detail": detail, "items": items, "need": need, "have": have})

    def qty(item: str) -> int:
        s = sel.get(item)
        return s["qty"] if s else 0

    rep = sizing_report()
    steep = LIMITS["max_slope_deg"]
    need = wheel_torque_kgcm(steep)

    # ---- tahrik
    if not sel.get("motor"):
        add("motor", "Tahrik motoru", "fail", "Listede motor yok.", ["motor"])
    else:
        stall, cont, amps, rpm = (_v(sel, "motor", k) for k in ("stall_kgcm", "cont_kgcm", "stall_a", "rpm0"))
        if qty("motor") < 6:
            add("motor_adet", "Motor sayısı", "fail", "Altı tekerin her biri için bir motor gerekir.", ["motor"], "6 adet", f"{qty('motor')} adet")
        if stall is None:
            add("motor_tork", "Motor torku", "unknown", f"Bu motorun torku üretici belgesinde bulunamadı. {steep}° eğim için teker başına {tr(need, 1)} kg·cm gerekir. Tek motor alıp yük altında ölçün.", ["motor"], f"{tr(need, 1)} kg·cm", "belge yok")
        elif stall < 2 * need:
            add("motor_tork", "Motor torku", "fail", f"{steep}° eğimde teker başına {tr(need, 1)} kg·cm gerekir. Durma torku bunun en az iki katı olmalıdır.", ["motor"], f"{tr(2 * need, 0)} kg·cm", f"{tr(stall, 0)} kg·cm")
        elif cont is not None and cont < need:
            add("motor_tork", "Motor torku", "warn", f"Durma torku yeterli ({tr(stall / need, 1)} kat). Üreticinin sürekli yük sınırı {tr(cont, 0)} kg·cm olduğu için {tr(slope_for_torque(cont), 0)}° üzerindeki eğim yalnızca kısa süreli çıkılmalıdır.", ["motor"], f"{tr(need, 1)} kg·cm", f"{tr(stall, 0)} kg·cm")
        else:
            add("motor_tork", "Motor torku", "ok", f"Durma torku {steep}° eğimdeki gereksinimin {tr(stall / need, 1)} katı.", ["motor"], f"{tr(need, 1)} kg·cm", f"{tr(stall, 0)} kg·cm")
        if rpm:
            load = 1 - wheel_torque_kgcm(0) / stall if stall else 0.85
            v = rpm * load / 60 * 2 * math.pi * WHEEL_RADIUS
            add("motor_hiz", "Sürüş hızı", "ok" if v >= LIMITS["max_speed"] else "fail", "Düz zeminde yük altındaki hız." if stall else "Tork bilinmediği için yük altında %15 hız kaybı varsayıldı.", ["motor", "teker"], f"{tr(LIMITS['max_speed'], 1)} m/s", f"{tr(v, 2)} m/s")
        enc = _v(sel, "motor", "encoder")
        add("enkoder", "Enkoder", "ok" if enc else "fail", "Hız döngüsü ve odometri enkoder ölçümüyle çalışır." if enc else "Bu motorda enkoder yok. Hız döngüsü ve odometri çalışmaz.", ["motor"])
        # ---- sürücü
        if not sel.get("motor_surucu"):
            add("surucu", "Motor sürücü", "fail", "Listede motor sürücü yok.", ["motor_surucu"])
        else:
            ch, dc, vmin, vmax, logic = (_v(sel, "motor_surucu", k) for k in ("channels", "cont_a", "vmin", "vmax", "logic33"))
            have = (ch or 1) * qty("motor_surucu")
            add("surucu_kanal", "Sürücü kanalı", "ok" if have >= 6 else "fail", "Her motor ayrı kanaldan sürülür.", ["motor_surucu"], "6 kanal", f"{have} kanal")
            if amps is None or dc is None:
                add("surucu_akim", "Sürücü akımı", "unknown", "Motorun durma akımı ya da sürücünün sürekli akımı belgelenmemiş.", ["motor", "motor_surucu"], f"{tr(amps, 1)} A" if amps else "belge yok", f"{tr(dc, 0)} A sürekli" if dc else "belge yok")
            else:
                add("surucu_akim", "Sürücü akımı", "ok" if dc >= amps * 1.2 else "warn" if dc >= amps else "fail", "Sürücü, motor kilitlendiğinde de bu akımı sürekli taşımalıdır.", ["motor", "motor_surucu"], f"{tr(amps, 1)} A", f"{tr(dc, 0)} A sürekli")
            if logic is None:
                add("surucu_lojik", "Sinyal seviyesi", "warn", "Sürücünün 3,3 V sinyalle tetiklendiği belgelenmemiş. ESP32 ile arasına seviye dönüştürücü konmalıdır.", ["motor_surucu", "seviye_cevirici"])
            awg = _v(sel, "kablo_motor", "awg")
            if awg is None:
                add("motor_kablo", "Motor kablosu", "fail", "Listede sürücülerden motorlara giden kablo yok.", ["kablo_motor"])
            elif awg in AMPACITY:
                add("motor_kablo", "Motor kablosu", "ok" if AMPACITY[awg] >= (amps or 0) * 1.5 else "warn", "Kablo, kilitlenen motorun akımını ısınmadan taşımalıdır.", ["kablo_motor", "motor"], f"{tr(amps * 1.5, 1)} A" if amps else "belge yok", f"{tr(AMPACITY[awg], 0)} A ({awg} AWG)")
            lo, hi = _v(sel, "batarya", "vmin"), _v(sel, "batarya", "vmax")
            if lo and hi and vmin and vmax:
                good = vmin <= lo and vmax >= hi
                add("surucu_gerilim", "Sürücü gerilimi", "ok" if good else "fail", "Batarya boşken de doluyken de sürücünün aralığında kalmalıdır.", ["batarya", "motor_surucu"], f"{tr(lo, 1)}-{tr(hi, 1)} V", f"{tr(vmin, 1)}-{tr(vmax, 0)} V")

    d = _v(sel, "teker", "d")
    if d:
        same = abs(d - 2 * WHEEL_RADIUS) < 0.02
        w = _v(sel, "teker", "w")
        narrow = same and w is not None and w < 0.08
        add("teker", "Teker ölçüsü", "warn" if narrow else "ok" if same else "fail",
            "Genişlik tasarımın yarısı. Kumda batma ve kayma artar." if narrow else "Rover geometrisi, engel aşma ve hız hesabı bu çapa göredir." if same else "Süspansiyon geometrisi 200 mm tekere göre. Bu çapla gövde yere yaklaşır ve engel aşma düşer.",
            ["teker"], f"{tr(WHEEL_RADIUS * 2000, 0)} mm", f"{tr(d * 1000, 0)} mm")

    # ---- güç
    ah, bv, c = (_v(sel, "batarya", k) for k in ("ah", "v", "c"))
    amps = _v(sel, "motor", "stall_a")
    if not ah:
        add("batarya", "Batarya", "fail", "Listede batarya yok.", ["batarya"])
    else:
        loads = SPEC["loads_w"]
        base = rep["avg_power_flat_w"] - loads["computer_busy"] + (_v(sel, "ana_bilgisayar", "w_typ") or loads["computer_busy"])
        wh = ah * bv * qty("batarya")
        hours = wh * 0.8 / base
        add("sure", "Çalışma süresi", "ok" if hours >= 1.5 else "warn", f"Düz zeminde 0,35 m/s ile sürekli sürüş, bataryanın %80'i kullanılırken. Yaklaşık {tr(hours * 0.35 * 3.6, 1)} km." + (" Bataryalar sırayla kullanılır." if qty("batarya") > 1 else ""), ["batarya", "ana_bilgisayar"], "1,5 saat", f"{tr(hours, 1)} saat")
        # Yokuşta motor akımı, bilgisayar ve sensörlerle birlikte
        drive = SPEC["drive"]
        per = need * KGCM / drive["motor_kt_out"] + drive["motor_no_load_current"]
        climb = per * 6 + (base - (rep["avg_power_flat_w"] - (loads["computer_busy"] + loads["lidar"] + loads["cameras"] + loads["controllers"] + loads["comms"]))) / bv
        fuse = _v(sel, "sigorta", "a")
        if amps and c:
            peak = amps * 6
            add("batarya_akim", "Batarya akımı", "ok" if ah * c >= peak * 1.5 else "fail", "Altı motor aynı anda kilitlendiğinde çekilen akım.", ["batarya", "motor"], f"{tr(peak, 0)} A", f"{tr(ah * c, 0)} A")
        elif c is None:
            add("batarya_akim", "Batarya akımı", "unknown", "Bataryanın sürekli akım değeri belgelenmemiş. BMS sınırını satıcıdan doğrulayın.", ["batarya"], f"{tr(climb, 0)} A", "belge yok")
        if fuse is None:
            add("sigorta", "Ana sigorta", "fail", "Bataryadan çıkan ilk eleman sigorta olmalıdır.", ["sigorta"])
        else:
            good = 1.25 * climb <= fuse <= 30
            add("sigorta", "Ana sigorta", "ok" if good else "warn", f"{steep}° eğimde hesaplanan akım {tr(climb, 0)} A. Sigorta bunun en az 1,25 katı olmalı, XT60 konektörün 30 A sınırını aşmamalıdır.", ["sigorta", "kablo_ana", "konnektor_guc"], f"{tr(1.25 * climb, 0)}-30 A", f"{tr(fuse, 0)} A")
        shunt = _v(sel, "sont", "a")
        if sel.get("akim_sensoru"):
            good = bool(shunt) and shunt >= (fuse or 30)
            add("sont", "Akım ölçüm aralığı", "ok" if good else "warn", "Şönt, ana sigortanın akımını taşımalıdır. Modülün üstündeki direnç yalnızca 0,8 A ölçer.", ["sont", "akim_sensoru"], f"{tr(fuse or 30, 0)} A", f"{tr(shunt, 0)} A" if shunt else "0,8 A")
        relay = _v(sel, "role", "a")
        if relay is None or not sel.get("acil_stop"):
            add("acil", "Acil durdurma", "fail", "Motor hattını donanım düzeyinde kesen düğme ve röle zorunludur.", ["role", "acil_stop"])
        else:
            add("acil", "Acil durdurma", "ok" if relay >= (fuse or 30) else "warn", "Röle kontağı ana sigortanın akımını taşıyabilmelidir.", ["role", "acil_stop"], f"{tr(fuse or 30, 0)} A", f"{tr(relay, 0)} A")

    # ---- 5 V hatları
    pc = sel.get("ana_bilgisayar")
    conv, count = _v(sel, "dcdc_5v", "a"), qty("dcdc_5v")
    if not pc:
        add("bilgisayar", "Ana bilgisayar", "fail", "Listede ana bilgisayar yok.", ["ana_bilgisayar"])
    elif _v(sel, "ana_bilgisayar", "v") == 5:
        top = _v(sel, "ana_bilgisayar", "w_max") / 5
        if not conv or count < 2:
            add("bes_volt", "Bilgisayar beslemesi", "fail", "Bilgisayar ve sensörler için iki ayrı 5 V dönüştürücü gerekir.", ["dcdc_5v", "ana_bilgisayar"], "2 adet", f"{count} adet")
        else:
            add("bes_volt", "Bilgisayar beslemesi", "ok" if conv >= top else "warn", "Bilgisayara ayrılan dönüştürücü tam yükteki akımı verebilmelidir." + ("" if conv >= top else " Bu dönüştürücü yoğun yükte gerilim düşürebilir, USB aygıtlarını harici beslemeli çoklayıcıya bağlayın."), ["dcdc_5v", "ana_bilgisayar"], f"{tr(top, 0)} A", f"{tr(conv, 0)} A")
    else:
        lo, hi = _v(sel, "ana_bilgisayar", "vmin"), _v(sel, "ana_bilgisayar", "vmax")
        b0, b1 = _v(sel, "batarya", "vmin"), _v(sel, "batarya", "vmax")
        if b0 and b1:
            add("bes_volt", "Bilgisayar beslemesi", "ok" if lo <= b0 and hi >= b1 else "fail", "Bu bilgisayar bataryadan doğrudan beslenebilir. Kendi sigortası olmalıdır.", ["ana_bilgisayar", "batarya"], f"{tr(b0, 1)}-{tr(b1, 1)} V", f"{tr(lo, 0)}-{tr(hi, 0)} V")

    def watts(*items: str) -> float:
        return sum((_v(sel, i, "w") or 0) * qty(i) for i in items)

    # ---- veri bağlantıları
    cams = ("kamera_on", "kamera_stereo", "kamera_kol")
    csi, ports = sum((_v(sel, i, "csi") or 0) * qty(i) for i in cams), _v(sel, "ana_bilgisayar", "csi")
    if pc and ports is not None:
        add("csi", "Kamera girişi", "ok" if csi <= ports else "fail", "Bilgisayarın CSI girişi sayısı." if csi <= ports else "Seçilen CSI kameralar için giriş yetmiyor. Birini USB sürümüyle değiştirin.", [*cams, "ana_bilgisayar"], f"{csi} giriş", f"{ports} giriş")
    if _v(sel, "kamera_stereo", "iface") == "csi":
        run = SPEC["geometry"]["mast"]["head_z"] - SPEC["geometry"]["body"]["bottom"] + 0.2
        have_m = _v(sel, "kamera_kablosu", "len")
        add("direk_kablo", "Direk kamerasının kablosu", "unknown" if have_m is None else "ok" if have_m >= run else "fail", "Şerit kablo direğin içinden gövdeye inmelidir. Türkiye'de satılan en uzun şerit kablo 500 mm. USB kamera seçin.", ["kamera_stereo", "kamera_kablosu"], f"{tr(run, 1)} m", f"{tr(have_m, 1)} m" if have_m else "boy yazmıyor")
    usb = [i for i in (*cams, "lidar", "wifi_anten") if (_v(sel, i, "iface") or "usb") == "usb" and sel.get(i)]
    limit = _v(sel, "ana_bilgisayar", "usb_a")
    if pc and limit:
        amp = watts(*usb) / 5 + 0.2 * qty("mikrodenetleyici")
        powered = bool(_v(sel, "usb_hub", "powered"))
        room = powered or amp <= limit * 0.8
        add("usb", "USB akımı", "ok" if room else "warn", "Kameralar, LiDAR, Wi-Fi ve kontrol kartlarının toplam akımı. Aygıt değerlerinin bir bölümü tahmindir." + (" Harici beslemeli çoklayıcı bu akımı bilgisayardan almaz." if powered else "" if room else " Harici beslemeli USB çoklayıcı kullanın."), [*usb, "usb_hub"], f"{tr(amp, 1)} A", f"{tr(limit, 1)} A")
    if sel.get("kamera_stereo") and not _v(sel, "kamera_stereo", "depth"):
        add("derinlik", "Hedef uzaklığı", "warn", "Direk kamerası derinlik ölçmez. Uzaklık düz zemin varsayımıyla kestirilir, eğimli arazide sapma büyür.", ["kamera_stereo"])
    for item, title in (("lidar", "LiDAR"), ("imu", "Ataletsel ölçüm birimi"), ("akim_sensoru", "Akım ölçümü")):
        if not sel.get(item):
            add(item, title, "fail" if item != "akim_sensoru" else "warn", {"lidar": "Harita ve engel algılama LiDAR ile yapılır.", "imu": "Eğim ve dönüş ölçülmeden devrilme koruması çalışmaz."}.get(item, "Kalan enerji hesaplanamaz."), [item])

    # ---- denetleyici pinleri ve sinyal seviyesi
    pins = _v(sel, "mikrodenetleyici", "pins")
    if not sel.get("mikrodenetleyici") or qty("mikrodenetleyici") < 2:
        add("pin", "Kontrol kartı", "fail", "Sol ve sağ taraf için birer kontrol kartı gerekir.", ["mikrodenetleyici"], "2 adet", f"{qty('mikrodenetleyici')} adet")
    elif pins:
        from .wiring import esp_pins  # bağlantı modülü bu modülü içe aktarır

        need = max(len(esp_pins("sol")), len(esp_pins("sag")))
        text = "" if pins >= need else " Bu projenin pin haritası karta sığmaz, bağlantı ve yazılım baştan düzenlenmelidir."
        add("pin", "Kontrol kartı pinleri", "ok" if pins >= need else "warn" if pins >= 18 else "fail", "Üç motorun sürücü, enkoder ve akım hatları, ultrasonik sensörler ve çevre birimleri." + text, ["mikrodenetleyici"], f"{need} pin", f"{pins} pin")
    # Her ultrasonik ECHO için bir, ön ve arka çiftin ortak TRIG hattı için birer kanal
    lines = (12 if _v(sel, "motor", "encoder") else 0) + (qty("ultrasonik") + 2 if sel.get("ultrasonik") else 0)
    if sel.get("motor_surucu") and _v(sel, "motor_surucu", "logic33") is None:
        lines += 3 * 6
    have = qty("seviye_cevirici") * 4
    if lines:
        add("seviye", "Seviye dönüştürme", "ok" if have >= lines else "warn", "5 V'luk enkoder, ultrasonik ve sürücü hatları 3,3 V'luk ESP32'ye dönüştürücüyle bağlanır.", ["seviye_cevirici", "motor", "ultrasonik"], f"{lines} kanal", f"{have} kanal")

    # ---- 12 V'luk anahtarlanan yükler
    loads = [n for i, n in (("led_far", "farlar"), ("matkap_motoru", "delme motoru")) if sel.get(i)]
    if loads:
        have = qty("yuk_anahtari")
        add("yuk", "Yük anahtarları", "ok" if have >= len(loads) else "warn", f"Kontrol kartının pini 12 V'luk yükü süremez. Anahtarlanan yükler: {', '.join(loads)}.", ["yuk_anahtari", "led_far", "matkap_motoru"], f"{len(loads)} adet", f"{have} adet")

    # ---- kol
    big, mid = _v(sel, "servo_buyuk", "stall_kgcm"), _v(sel, "servo_orta", "stall_kgcm")
    t = arm_torques()

    def joint(id: str, title: str, need_t: float, have_t: float | None, items: list[str], detail: str, floor: float = 2.0) -> None:
        if have_t is None:
            add(id, title, "fail" if not sel.get(items[0]) else "unknown", "Listede bu eklemin servosu yok." if not sel.get(items[0]) else "Servonun torku belgelenmemiş.", items, f"{tr(need_t, 0)} kg·cm", "")
            return
        k = have_t / need_t
        add(id, title, "ok" if k >= floor else "warn" if k >= 1.2 else "fail", detail, items, f"{tr(need_t, 0)} kg·cm", f"{tr(have_t, 0)} kg·cm")

    if sel.get("servo_buyuk") or sel.get("servo_orta"):
        n = max(qty("servo_buyuk") - 1, 0)
        joint("omuz", "Omuz torku", t["shoulder"], big * n if big and n else None, ["servo_buyuk"], f"Kol yatayda tam açıkken. Omuzda {n} servo birlikte çalışır. Kütleler tasarım tahminidir.")
        joint("dirsek", "Dirsek torku", t["elbow"], big, ["servo_buyuk"], "Ön kol yatayda tam açıkken.")
        joint("taban", "Kol tabanı torku", t["yaw"], mid, ["servo_orta"], f"Gövde {SPEC['arm']['work_tilt_deg']}° yana yatıkken tam açık kolu döndürmek için.", 1.5)
        bus, stalls = _v(sel, "dcdc_6v", "a"), [(_v(sel, i, "stall_a"), qty(i)) for i in ("servo_buyuk", "servo_orta", "servo_kucuk")]
        if bus and all(a is not None for a, _ in stalls):
            # Aynı anda bütün servolar zorlanmaz: durma akımlarının %45'i alınır
            draw = 0.45 * sum(a * q for a, q in stalls)
            cap = bus * qty("dcdc_6v")
            add("servo_hatti", "Servo beslemesi", "ok" if cap >= draw else "warn", "Bütün servoların durma akımı toplamının %45'i alındı. Yetmezse kol hızla kalkarken servolar titrer.", ["dcdc_6v", "servo_buyuk", "servo_orta"], f"{tr(draw, 0)} A", f"{tr(cap, 0)} A")
        elif not bus:
            add("servo_hatti", "Servo beslemesi", "fail", "Servolar bilgisayarın 5 V hattından beslenemez. Ayrı 6 V dönüştürücü gerekir.", ["dcdc_6v"])
    return out


def summary(result: list[dict[str, Any]]) -> dict[str, int]:
    return {k: sum(c["status"] == k for c in result) for k in ("ok", "warn", "fail", "unknown")}
