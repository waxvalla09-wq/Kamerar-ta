"""Tarayıcıya gidecek Python dosyalarını hazırlar. `build.mjs` bunu Pyodide'ın içinde çalıştırır.

Derlenmiş dosyalar (.pyc) yalnız aynı Python sürümünde geçerlidir, bu yüzden derleme de tarayıcıdaki Python ile yapılır.
Onlar olmadan ilk açılış iki kat sürer.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import sys
import time
import zipfile
from importlib import _bootstrap_external as boot
from importlib import util
from pathlib import Path

SKIP = re.compile(r"(^|/)(tests?|testing|__pycache__|\.pio|build)/|\.(pyi|pxd|pyx|h|c|cpp|so\.\d+|typed)$")
#: scipy'nin kullanılan bölümü. Kalanı on kat büyüktür ve açılışta saniyeler alır
SCIPY = re.compile(r"^scipy/(__init__|__config__|version|_distributor_init|_cyutility[^/]*|_lib/.*|_external/.*|ndimage/.*|sparse/[^/]*|sparse/csgraph/[^/]*)(\.py|\.so)?$")
#: Kullanılmayan bölümleri içe aktaran dosyaların yerine geçenler
SLIM = {
    "scipy/special/__init__.py": '"""Web sürümüne alınmadı."""\n',
    "scipy/linalg/__init__.py": '"""Web sürümüne alınmadı."""\n',
    "scipy/sparse/csgraph/__init__.py": "from ._shortest_path import NegativeCycleError, bellman_ford, dijkstra, floyd_warshall, johnson, shortest_path, yen\nfrom ._tools import (\n    construct_dist_matrix, csgraph_from_dense, csgraph_from_masked, csgraph_masked_from_dense, csgraph_to_dense, csgraph_to_masked, reconstruct_path,\n)\n",
}


def compiled(source: bytes, name: str) -> bytes:
    """Kaynağı denetlemeyen .pyc: dosya tarihleri tarayıcıda anlamsızdır."""
    code = compile(source, name, "exec", dont_inherit=True, optimize=0)
    return bytes(boot._code_to_hash_pyc(code, util.source_hash(source), checked=False))


def pack(files: dict[str, bytes], out: Path, times: dict[str, float] | None = None) -> dict[str, object]:
    """Dosyaları sıkıştırır. İçerik aynıysa çıkan dosya da aynıdır. `times`: dosyaların değişme anları (UTC)"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(files):
            at = time.gmtime((times or {}).get(name, 1577836800))
            z.writestr(zipfile.ZipInfo(name, at[:6]), files[name], zipfile.ZIP_DEFLATED)
    out.write_bytes(buf.getvalue())
    return {"file": out.name, "size": len(buf.getvalue()), "sha256": hashlib.sha256(buf.getvalue()).hexdigest()}


def modules(files: dict[str, bytes]) -> dict[str, bytes]:
    """Kaynak yerine yalnız derlenmişini bırakır."""
    out = {}
    for name, data in files.items():
        if name.endswith(".py"):
            out[name + "c"] = compiled(data, f"/lib/{name}")
        else:
            out[name] = data
    return out


def read(wheel: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(wheel) as z:
        return {n: z.read(n) for n in z.namelist() if not n.endswith("/") and not SKIP.search(n)}


def packages(cache: Path, out: Path, pins: dict) -> dict[str, dict]:
    """Saf Python paketleri tek arşivde, PDF paketleri ayrı arşivde, scipy'nin kullanılan bölümü kendi paketinde."""
    site: dict[str, bytes] = {}
    pdf: dict[str, bytes] = {}
    for name, pin in pins["pure"].items():
        files = read(cache / pin["url"].rsplit("/", 1)[1])
        files = {k: v for k, v in files.items() if not k.endswith(".so")}
        # PDF paketleri yalnız belge istenince indirilir
        (pdf if name in ("reportlab", "charset-normalizer") else site).update(files)
    keep = re.compile(r"\.dist-info/(?!METADATA$)|^(fastapi/_cli|scripts|bin)/")
    site, pdf = ({k: v for k, v in g.items() if not keep.search(k)} for g in (site, pdf))
    full = read(cache / pins["scipy"]["url"].rsplit("/", 1)[1])
    science = {k: v for k, v in full.items() if SCIPY.match(k) and k not in SLIM} | {k: v.encode() for k, v in SLIM.items()}
    version = pins["scipy"]["version"]
    science |= {k: v for k, v in full.items() if re.search(r"\.dist-info/(METADATA|WHEEL)$", k)} | {f"scipy-{version}.dist-info/RECORD": b""}
    return {
        "site": pack(modules(site), out / "site.zip"),
        "pdf": pack(modules(pdf), out / "pdf.zip"),
        # Adı asıl paketinkiyle aynıdır: yükleyici dosya adını paketin kendi bilgisiyle karşılaştırır
        "scipy": pack(modules(science), out / f"scipy-{version}-cp314-cp314-pyemscripten_2026_0_wasm32.whl") | {"version": version},
    }


#: Sunucunun paketine giren klasörler ve dosya türleri
FOLDERS = ("backend/igdir", "backend/tests", "ros2_ws/src", "firmware", "ml", "scripts")
KINDS = {".py", ".json", ".yaml", ".xml", ".toml", ".xacro", ".rviz", ".sdf", ".world", ".csv", ".h", ".c", ".cpp", ".txt", ".md", ".cfg", ".service", ".rules", ".sh", ".ini", ".onnx", ".jpg", ".ttf"}
#: Yalnız belge ve görüntü işleri isteyince indirilenler
EXTRA = re.compile(r"^backend/igdir/(data/(figures|vision_samples)/|data/vision\.onnx|docs/fonts/)")


def project(root: Path, out: Path) -> dict[str, dict]:
    """Projenin dosyaları. Kaynaklar Yazılım Merkezi'nde gösterildiği için derlenmişlerin yanında durur."""
    config = root / "backend/pyproject.toml"
    main: dict[str, bytes] = {"proje/backend/pyproject.toml": config.read_bytes()}
    extra: dict[str, bytes] = {}
    # Yazılım Merkezi, denemeden sonra değişen dosyayı değişme anından anlar
    times = {"proje/backend/pyproject.toml": config.stat().st_mtime}
    tag = sys.implementation.cache_tag
    for folder in FOLDERS:
        for file in sorted((root / folder).rglob("*")):
            name = file.relative_to(root).as_posix()
            if not file.is_file() or SKIP.search(name.replace("backend/tests/", "")) or file.suffix not in KINDS:
                continue
            data = file.read_bytes()
            (extra if EXTRA.match(name) else main)[f"proje/{name}"] = data
            times[f"proje/{name}"] = file.stat().st_mtime
            if file.suffix == ".py" and name.startswith("backend/igdir/"):
                main[f"proje/{Path(name).parent.as_posix()}/__pycache__/{file.stem}.{tag}.pyc"] = compiled(data, f"/proje/{name}")
    return {"sunucu": pack(main, out / "sunucu.zip", times), "ek": pack(extra, out / "ek.zip", times)}


def build(root: str, cache: str, out: str, pins: str) -> str:
    target = Path(out)
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    data = json.loads(pins)
    return json.dumps({"packages": packages(Path(cache), target, data), "project": project(Path(root), target)})


