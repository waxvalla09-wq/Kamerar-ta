"""Baskı parçaları: malzeme listesindeki ürünler ve kumpasla ölçülen değerler, basılacak dosyalara dönüşür."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import time
import zipfile
from collections.abc import Mapping
from typing import Any

from ..core.guide import guide
from ..core.text import tr
from ..prints import assembly, plates, registry
from ..prints.export import entry as add
from ..prints.export import glb, stl, threemf
from ..prints.measure import DimError, Dims, clean, resolve, table
from ..prints.piece import STAY, Piece, wanted
from ..prints.registry import BY_ID, DENSITY, ENTRIES, Entry
from .db import Database
from .materials import Materials

SETTING = "prints"
STATUS = {"kaynak": "Kaynakta bulundu", "olc": "Doğrulanmadı, ölçün", "ayar": "Yazıcı ayarı", "elle": "Elle girildi"}
#: Alüminyumun yoğunluğu, g/cm³
ALU = 2.7


class Prints:
    """Bir isteğin gördüğü baskı listesi: ürünler, ölçüler ve onlardan üretilen katılar"""

    def __init__(self, db: Database) -> None:
        self.db = db
        m = Materials(db)
        self.tier = m.prefs()["tier"]
        lines = m.lines(self.tier, m.prices())
        self.options: dict[str, str | None] = {r["item"]: r["option"] if r["included"] else None for r in lines}
        self.products = {i: self._product(m, i) for i in self.options}
        self.names = {i: row["name"] for i, row in m.items.items()}
        self.manual = self._saved()
        self.values, self.groups = resolve(self.options, self.manual)
        self.steps = {s["id"]: s for s in guide()["steps"]}

    def _product(self, m: Materials, item: str) -> str | None:
        option = self.options[item]
        return m.options[item][option]["name"] if option else None

    # ---- ölçüler

    def _saved(self) -> dict[str, float]:
        out = {}
        for key, value in (self.db.get_setting(SETTING) or {}).get("dims", {}).items():
            # Sınırı sonradan daraltılan ya da kaldırılan ölçü sessizce atlanır
            try:
                out |= clean({key: value})
            except DimError:
                continue
        return out

    def save(self, changes: Mapping[str, float | None]) -> None:
        """None olan ölçü başlangıç değerine döner"""
        new = self.manual | clean({k: v for k, v in changes.items() if v is not None})
        for key in (k for k, v in changes.items() if v is None):
            new.pop(key, None)
        self.db.set_setting(SETTING, {"dims": new})
        self.manual = new
        self.values, self.groups = resolve(self.options, new)

    # ---- parçalar

    def built(self) -> dict[str, tuple[list[Piece], frozenset[str]]]:
        return registry.build(self.values)

    def needed(self) -> dict[str, list[Piece]]:
        return {k: [p for p in ps if p.needed(self.options)] for k, (ps, _) in self.built().items()}

    def reason(self, p: Piece) -> str | None:
        """Parça neden gerekmiyor?"""
        if p.needed(self.options):
            return None
        item = p.when[0]  # type: ignore[index]
        product = self.products.get(item)
        return f"Listenizdeki {product} bu parçayı kullanmaz." if product else f"Malzeme listenizde bu kalem yok: {self.names[item]}."

    def _piece(self, e: Entry, p: Piece) -> dict[str, Any]:
        x0, y0, z0, x1, y1, z1 = p.printed().bounding_box()
        walls, infill = e.print_setting(p.id)
        return {
            "id": p.id, "name": p.name, "note": p.note, "qty": p.qty, "size": [round(x1 - x0, 1), round(y1 - y0, 1), round(z1 - z0, 1)], "walls": walls, "infill": infill,
            "needed": p.needed(self.options), "reason": self.reason(p), "problem": registry.problem(p),
        } | registry.effort(e.id, p)  # fmt: skip

    def state(self) -> dict[str, Any]:
        built = self.built()
        entries, grams, minutes, files, copies = [], dict.fromkeys(DENSITY, 0.0), 0, 0, 0
        for e in ENTRIES:
            ps, used = built[e.id]
            rows = [self._piece(e, p) for p in ps]
            on = [r for r in rows if r["needed"]]
            entries.append({
                "id": e.id, "name": e.name, "step": e.step, "step_no": self.steps[e.step]["no"], "step_title": self.steps[e.step]["title"], "material": e.material, "brim": e.brim, "note": e.note,
                "dims": sorted(used), "pieces": rows, "screws": [{"size": s.size, "qty": s.qty, "nut": s.nut, "use": s.use} for s in registry.screws_of(e, self.options)],
                "grams": round(sum(r["grams"] * r["qty"] for r in on), 1), "minutes": sum(r["minutes"] * r["qty"] for r in on),
            })  # fmt: skip
            grams[e.material] += entries[-1]["grams"]
            minutes += entries[-1]["minutes"]
            files += len(on)
            copies += sum(r["qty"] for r in on)
        s = registry.slices()
        return {
            "tier": self.tier, "revision": self.revision(), "checked_at": table()["checked_at"], "slicer": s["slicer"], "nozzle_mm": s["nozzle_mm"], "layer_mm": s["layer_mm"], "bed_mm": registry.BED,
            "groups": [g | {"product": self.products.get(g["item"]) if g["item"] else None} for g in self.groups if g["shown"]], "changed": len(self.manual), "entries": entries,
            "plates": [
                {"id": p.id, "name": p.name, "qty": p.qty, "thick_mm": plates.PLATE, "grams": round(p.area() * plates.PLATE * ALU / 1000), "note": p.note, "outline": self._cut(p.outline), "holes": [self._cut(h) for h in p.holes]}
                for p in self.plates()
            ],
            "screws": registry.screws(self.options), "totals": {"files": files, "copies": copies, "minutes": minutes, "grams": {k: round(v) for k, v in grams.items()}},
        }  # fmt: skip

    @staticmethod
    def _cut(c: plates.Cut) -> dict[str, Any]:
        return {"name": c.name, "x": c.at[0], "y": c.at[1], "w": c.w, "h": c.h, "r": c.r}

    def revision(self) -> str:
        """Dosyaların özeti: ölçü ya da ürün değişince değişir, arayüz önceki 3B gövdeyi kullanmaz"""
        return hashlib.sha256(json.dumps([sorted(self.values.items()), sorted(self.options.items(), key=lambda r: r[0])]).encode()).hexdigest()[:12]

    # ---- dosyalar

    def file_name(self, e: Entry, p: Piece, ext: str) -> str:
        return f"{self.steps[e.step]['no']:02d}-{e.id}-{p.id}-{p.qty}adet.{ext}"

    def find(self, entry: str, piece: str) -> tuple[Entry, Piece] | None:
        e = BY_ID.get(entry)
        return next(((e, p) for p in self.built()[entry][0] if p.id == piece), None) if e else None

    @staticmethod
    def file(e: Entry, p: Piece, ext: str) -> bytes:
        body = p.printed()
        return stl(body, f"IGDIR-EXPLORER X {e.id}/{p.id} mm") if ext == "stl" else threemf([(p.name, body, (110, 110))], p.name)

    def archive(self, only: str | None = None) -> bytes:
        """Gereken bütün parçalar adım klasörlerinde, plakalar ve ölçü listesiyle birlikte. only: tek kalem"""
        out = io.BytesIO()
        ready = {k: [p for p in ps if not registry.problem(p)] for k, ps in self.needed().items() if only in (None, k)}
        with zipfile.ZipFile(out, "w") as z:
            for key, ps in ready.items():
                e = BY_ID[key]
                step = self.steps[e.step]
                folder = "" if only else f"adim-{step['no']:02d}-{e.step}/"
                for p in ps:
                    add(z, folder + self.file_name(e, p, "stl"), self.file(e, p, "stl"))
            if not only:
                for plate in self.plates():
                    add(z, f"plakalar/{plate.id}-{plate.qty}adet-{plates.PLATE:g}mm.dxf", plates.dxf(plate))
                add(z, "olculer.csv", self._dims_csv())
            add(z, "parcalar.csv", self._pieces_csv(ready))
            add(z, "BENI-OKU.txt", self._readme(ready, only))
        return out.getvalue()

    @staticmethod
    def _csv(rows: list[list[Any]]) -> bytes:
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
        w.writerows([[tr(f"{c:g}") if isinstance(c, float) else c for c in r] for r in rows])
        return ("\ufeff" + buf.getvalue()).encode("utf-8")

    def _pieces_csv(self, ready: Mapping[str, list[Piece]]) -> bytes:
        rows: list[list[Any]] = [["Adım", "Kalem", "Parça", "Dosya", "Adet", "Malzeme", "Duvar", "Doluluk (%)", "Kenarlık (mm)", "Bir adedi (g)", "Bir adedi (dk)", "Not"]]
        for key, ps in ready.items():
            e = BY_ID[key]
            for p in ps:
                w, i = e.print_setting(p.id)
                x = registry.effort(key, p)
                rows.append([self.steps[e.step]["no"], e.name, p.name, self.file_name(e, p, "stl"), p.qty, e.material, w, i, e.brim, float(x["grams"]), x["minutes"], p.note or e.note])
        return self._csv(rows)

    def _dims_csv(self) -> bytes:
        rows: list[list[Any]] = [["Grup", "Listenizdeki ürün", "Ölçü", "Değer (mm)", "Durum", "Kaynak"]]
        for g in self.groups:
            for d in g["dims"] if g["shown"] else []:
                src = d["source"]
                rows.append([g["name"], self.products.get(g["item"]) or "" if g["item"] else "", d["name"], float(d["value"]), STATUS[d["status"]], (src["url"] or src["label"]) if src and d["status"] == "kaynak" else ""])
        return self._csv(rows)

    def _readme(self, ready: Mapping[str, list[Piece]], only: str | None) -> bytes:
        s = registry.slices()
        lines = [
            "İĞDIR-EXPLORER X baskı parçaları", f"Üretildi: {time.strftime('%d.%m.%Y %H:%M')}", "",
            "Birim milimetredir. Parçalar tablaya yatırılmış gelir, döndürmeyin. Destek gerekmez.",
            tr(f"{s['nozzle_mm']} mm uç, {s['layer_mm']} mm katman. Duvar, doluluk ve malzeme parcalar.csv dosyasındadır."),
            "Bazı deliklerin içinde ince bir zar vardır: köprüyle basılabilsin diye bırakıldı, cıvatayı takmadan matkapla açın.", "",
        ]  # fmt: skip
        if not only:
            lines += ["Önce deneme parçalarını basın. Sıkı ya da bol gelen yuvanın payını platformda düzeltip dosyaları yeniden indirin.", ""]
        todo = [f"  {g['name']}: {d['name']} = {tr(format(d['value'], 'g'))} mm" for g in self.groups if g["shown"] for d in g["dims"] if d["status"] == "olc" and any(d["id"] in self.built()[k][1] for k, ps in ready.items() if ps)]
        if todo:
            lines += ["Doğrulanmamış ölçüler. Bu parçaları basmadan önce elinizdeki ürünü kumpasla ölçün:", *todo, ""]
        lines += ["Dosyalar dilimleyicide ve montaj denetiminde sınandı, gerçek bir yazıcıda basılıp denenmedi."]
        return ("\ufeff" + "\r\n".join(lines) + "\r\n").encode("utf-8")

    def plates(self) -> list[plates.Plate]:
        return [p for p in plates.plates(Dims(self.values)) if wanted(p.when, self.options)]

    def plate(self, id: str) -> plates.Plate | None:
        return next((p for p in plates.plates(Dims(self.values)) if p.id == id), None)

    # ---- montaj

    def scene(self) -> bytes:
        """Basılan parçalar ve ürünlerin kaba gövdeleri, montajdaki yerlerinde"""
        shapes, nodes = {}, []
        for key, ps in self.needed().items():
            for p in ps:
                if p.loose or p.body.is_empty():
                    continue
                shapes[f"{key}/{p.id}"] = p.body
                nodes += [(f"{key}/{p.id}", m, {"entry": key, "piece": p.id, "name": p.name, "material": BY_ID[key].material}) for m in p.places]
        for i, b in enumerate(assembly.everything(Dims(self.values), self.options)):
            shapes[f"urun/{i}"] = b.body
            nodes.append((f"urun/{i}", STAY, {"name": b.name}))
        return glb(shapes, nodes)

    def check(self) -> dict[str, Any]:
        t = time.perf_counter()
        poses = assembly.standard_poses()
        hits = assembly.check(self.needed(), Dims(self.values), poses, self.options)
        merged: dict[tuple[str, str], dict[str, Any]] = {}
        for h in hits:
            row = merged.setdefault((h.a, h.b), {"a": h.a, "b": h.b, "volume": 0.0, "at": h.at, "poses": []})
            row["poses"].append(h.pose)
            if h.volume > row["volume"]:
                row |= {"volume": h.volume, "at": h.at}
        return {"poses": [p.name for p in poses], "hits": sorted(merged.values(), key=lambda r: -r["volume"]), "seconds": round(time.perf_counter() - t, 1)}
