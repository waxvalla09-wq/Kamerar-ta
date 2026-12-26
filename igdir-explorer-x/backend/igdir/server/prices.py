"""Satıcı sayfasından fiyat, stok ve ürün fotoğrafı okur.

Yalnızca katalogdaki ürün bağlantılarına gider. Kişisel ya da projeye ait bilgi göndermez.
Sitenin robots.txt kuralına uyar, aynı siteye istekler arasında bekler. Okunamayan fiyat boş kalır, tahmin edilmez.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from ..core.sizing import catalog
from .db import Database

log = logging.getLogger("igdir.fiyat")
AGENT = "Mozilla/5.0 (compatible; price-check/1.0)"
MAX_PAGE, MAX_IMAGE = 4_000_000, 3_000_000
GAP_S = 2.5
#: Türkçe ondalık ve binlik ayraçları dahil fiyat metni
_NUM = re.compile(r"\d[\d.,\s]*")


def parse_price(raw: Any) -> float | None:
    """"1.234,56", "1,234.56", "1234.5" ve "1.234 TL" yazımlarını sayıya çevirir."""
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw) if 0 < raw < 1e7 else None
    m = _NUM.search(str(raw or ""))
    if not m:
        return None
    s = re.sub(r"\s", "", m.group()).strip(".,")
    dot, comma = s.rfind("."), s.rfind(",")
    if dot >= 0 and comma >= 0:
        s = s.replace(".", "").replace(",", ".") if comma > dot else s.replace(",", "")
    elif comma >= 0:
        s = s.replace(",", ".") if len(s) - comma - 1 != 3 else s.replace(",", "")
    elif dot >= 0 and (s.count(".") > 1 or len(s) - dot - 1 == 3):
        s = s.replace(".", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if 0 < v < 1e7 else None


def _stock(raw: Any) -> str | None:
    s = str(raw or "").lower()
    if any(k in s for k in ("instock", "in stock", "limitedavailability", "onlineonly")):
        return "var"
    if any(k in s for k in ("outofstock", "out of stock", "soldout", "discontinued", "oos")):
        return "yok"
    return None


def _nodes(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, list):
        return [n for d in data for n in _nodes(d)]
    if not isinstance(data, dict):
        return []
    return [data, *_nodes(data.get("@graph")), *_nodes(data.get("hasVariant")), *_nodes(data.get("mainEntity"))]


def _kind(node: dict[str, Any], name: str) -> bool:
    t = node.get("@type")
    return name in (t if isinstance(t, list) else [t])


def _first(v: Any) -> Any:
    return v[0] if isinstance(v, list) and v else v


def parse_page(html: str, url: str) -> dict[str, Any]:
    """Ürün sayfasının yapısal verisinden fiyat, para birimi, stok, başlık ve fotoğraf adresi."""
    soup = BeautifulSoup(html, "html.parser")
    out: dict[str, Any] = {"price": None, "currency": None, "stock": None, "title": None, "image": None, "method": None}

    for tag in soup.find_all("script", type=re.compile("ld\\+json", re.I)):
        try:
            data = json.loads(tag.string or tag.get_text() or "", strict=False)
        except ValueError:
            continue
        for node in _nodes(data):
            if not (_kind(node, "Product") or _kind(node, "ProductGroup")):
                continue
            out["title"] = out["title"] or node.get("name")
            image = _first(node.get("image"))
            out["image"] = out["image"] or (image.get("url") if isinstance(image, dict) else image)
            offers = node.get("offers")
            for o in offers if isinstance(offers, list) else [offers]:
                if not isinstance(o, dict):
                    continue
                spec = _first(o.get("priceSpecification")) or {}
                price = parse_price(o.get("price") or o.get("lowPrice") or (spec.get("price") if isinstance(spec, dict) else None))
                if price and out["price"] is None:
                    out |= {"price": price, "currency": o.get("priceCurrency") or (spec.get("priceCurrency") if isinstance(spec, dict) else None), "stock": _stock(o.get("availability")), "method": "yapısal veri"}

    def meta(*names: str) -> str | None:
        for n in names:
            t = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n}) or soup.find(attrs={"itemprop": n})
            if t and (v := t.get("content") or t.get("href") or t.get_text(strip=True)):
                return str(v)
        return None

    if out["price"] is None and (p := parse_price(meta("product:price:amount", "og:price:amount", "product:sale_price:amount"))):
        out |= {"price": p, "currency": meta("product:price:currency", "og:price:currency"), "method": "sayfa etiketi"}
    if out["price"] is None and (p := parse_price(meta("price", "lowPrice"))):
        out |= {"price": p, "currency": meta("priceCurrency"), "method": "sayfa etiketi"}
    out["stock"] = out["stock"] or _stock(meta("product:availability", "og:availability", "availability"))
    out["title"] = out["title"] or meta("og:title") or (soup.title.get_text(strip=True) if soup.title else None)
    out["image"] = out["image"] or meta("og:image", "og:image:secure_url")
    if isinstance(out["title"], str):
        out["title"] = re.sub(r"\s+", " ", out["title"]).strip()[:200]
    if isinstance(out["image"], str):
        out["image"] = urljoin(url, out["image"])
    cur = str(out["currency"] or "TRY").upper().replace("TL", "TRY").replace("₺", "TRY")
    out["currency"] = cur if cur in ("TRY", "USD", "EUR") else "TRY"
    return out


def thumbnail(raw: bytes) -> bytes:
    """Fotoğrafı yeniden kodlar: en çok 640 piksel, WebP. Bozuk ya da görüntü olmayan veri reddedilir."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 40_000_000
    try:
        im = Image.open(io.BytesIO(raw))
    except Image.DecompressionBombError as e:
        raise ValueError(str(e)) from None
    with im:
        im = im.convert("RGBA")
        im.thumbnail((640, 640))
        flat = Image.new("RGB", im.size, "white")
        flat.paste(im, mask=im.getchannel("A"))
        buf = io.BytesIO()
        flat.save(buf, "WEBP", quality=84)
    return buf.getvalue()


def _root(host: str) -> str:
    parts = host.split(".")
    return ".".join(parts[-3:] if host.endswith((".com.tr", ".co.uk")) else parts[-2:])


class Refused(Exception):
    """Sayfa okunmadı. Metin operatöre gösterilir."""


class PriceChecker:
    """Seçilen tekliflerin sayfalarını arka planda okur."""

    def __init__(self, db: Database, folder: Path, enabled: bool = True) -> None:
        self.db, self.folder, self.enabled = db, folder / "photos", enabled
        self.offers = {f["id"]: (o["id"], f) for i in catalog()["items"] for o in i["options"] for f in o["offers"]}
        self.task: asyncio.Task[None] | None = None
        #: Testlerde sahte satıcı sitesi takılır
        self.transport: httpx.AsyncBaseTransport | None = None
        self.job: dict[str, Any] = {"running": False, "total": 0, "done": 0, "ok": 0, "failed": 0, "started_at": None, "finished_at": None, "errors": {}}

    def start(self, offer_ids: list[str]) -> dict[str, Any]:
        if self.job["running"]:
            return self.job
        ids = list(dict.fromkeys(i for i in offer_ids if i in self.offers))
        self.job = {"running": True, "total": len(ids), "done": 0, "ok": 0, "failed": 0, "started_at": time.time(), "finished_at": None, "errors": {}}
        self.task = asyncio.create_task(self._run(ids))
        return self.job

    async def stop(self) -> None:
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    async def _run(self, ids: list[str]) -> None:
        hosts: dict[str, list[str]] = {}
        for i in ids:
            hosts.setdefault(urlsplit(self.offers[i][1]["url"]).hostname or "", []).append(i)
        gate = asyncio.Semaphore(4)
        timeout = httpx.Timeout(20, connect=10)
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=timeout, headers={"User-Agent": AGENT, "Accept-Language": "tr-TR,tr;q=0.9", "Accept": "text/html,application/xhtml+xml,image/*;q=0.8"}) as web:

                async def site(host: str, queue: list[str]) -> None:
                    async with gate:
                        await self._site(web, host, queue)

                await asyncio.gather(*(site(h, q) for h, q in hosts.items()))
        finally:
            self.job |= {"running": False, "finished_at": time.time()}

    async def _site(self, web: httpx.AsyncClient, host: str, queue: list[str]) -> None:
        dead: str | None = None  # siteye hiç ulaşılamıyorsa kalan sayfalar denenmez
        rules: RobotFileParser | None = None
        for n, offer_id in enumerate(queue):
            option, offer = self.offers[offer_id]
            found: dict[str, Any] = {}
            error = dead
            if not dead:
                try:
                    if rules is None:
                        rules = await self._robots(web, host)
                    if not rules.can_fetch("price-check", offer["url"]):
                        raise Refused("Satıcı sayfanın otomatik okunmasına izin vermiyor.")
                    if n:
                        await asyncio.sleep(min(max(float(rules.crawl_delay("price-check") or 0), GAP_S), 15))
                    html, final = await self._get(web, offer["url"], host, MAX_PAGE, "html")
                    found = await asyncio.to_thread(parse_page, html.decode("utf-8", "replace"), final)
                    if found["price"] is None:
                        error = "Sayfada okunabilir fiyat bilgisi yok."
                    if found["image"] and not self.db.one("SELECT 1 FROM photos WHERE option_id = ?", (option,)):
                        await self._photo(web, option, offer, found["image"])
                except Refused as e:
                    error = str(e)
                except httpx.ProxyError:
                    error = dead = "Ağ ayarları bu siteye izin vermiyor."
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    error = dead = "Siteye bağlanılamadı."
                except httpx.HTTPError:
                    error = "Sayfa zamanında yanıt vermedi."
                except Exception:  # noqa: BLE001 - tek sayfanın hatası bütün taramayı durdurmamalı
                    log.exception("fiyat okunamadı: %s", offer_id)
                    error = "Sayfa çözümlenemedi."
            ok = found.get("price") is not None
            self.db.run(
                "INSERT INTO offer_checks (offer_id, ts, ok, price, currency, availability, title, method, error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (offer_id, time.time(), int(ok), found.get("price"), found.get("currency"), found.get("stock"), found.get("title"), found.get("method"), None if ok else error),
            )
            self.job["done"] += 1
            self.job["ok" if ok else "failed"] += 1
            if not ok and error:
                self.job["errors"].setdefault(host, error)

    async def _robots(self, web: httpx.AsyncClient, host: str) -> RobotFileParser:
        rp = RobotFileParser()
        r = await web.get(f"https://{host}/robots.txt", follow_redirects=True)
        if r.status_code in (401, 403):
            rp.disallow_all = True
        elif r.status_code >= 400:
            rp.allow_all = True
        else:
            rp.parse(r.text[:200_000].splitlines())
        rp.modified()
        return rp

    async def _get(self, web: httpx.AsyncClient, url: str, host: str, limit: int, kind: str) -> tuple[bytes, str]:
        """Sayfayı boyut sınırıyla indirir. Yönlendirme yalnızca aynı satıcının içinde izlenir."""
        for _ in range(5):
            parts = urlsplit(url)
            if parts.scheme != "https" or (kind == "html" and _root(parts.hostname or "") != _root(host)):
                raise Refused("Bağlantı başka bir siteye yönlendiriyor.")
            async with web.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers.get("location", ""))
                    continue
                if r.status_code in (404, 410):
                    raise Refused("Ürün sayfası kaldırılmış.")
                if r.status_code in (403, 429, 503):
                    raise Refused("Satıcı otomatik okumayı engelledi.")
                if r.status_code != 200:
                    raise Refused(f"Satıcı {r.status_code} yanıtı verdi.")
                if kind not in r.headers.get("content-type", ""):
                    raise Refused("Beklenen türde içerik gelmedi.")
                body = bytearray()
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > limit:
                        raise Refused("Sayfa çok büyük.")
                return bytes(body), url
        raise Refused("Çok fazla yönlendirme.")

    async def _photo(self, web: httpx.AsyncClient, option: str, offer: dict[str, Any], url: str) -> None:
        try:
            raw, _ = await self._get(web, url, urlsplit(url).hostname or "", MAX_IMAGE, "image")
            data = await asyncio.to_thread(thumbnail, raw)
        except (Refused, httpx.HTTPError, OSError, ValueError):
            return
        self.folder.mkdir(parents=True, exist_ok=True)
        name = hashlib.sha256(data).hexdigest()[:24] + ".webp"
        (self.folder / name).write_bytes(data)
        self.db.run(
            "INSERT INTO photos (option_id, file, seller, source_url, ts) VALUES (?, ?, ?, ?, ?) ON CONFLICT (option_id) DO UPDATE SET file = excluded.file, seller = excluded.seller, source_url = excluded.source_url, ts = excluded.ts",
            (option, name, offer["seller"], url, time.time()),
        )
