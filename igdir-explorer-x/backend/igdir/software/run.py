"""Modül denemelerini çalıştırır.

    python -m igdir.software.run              hepsi
    python -m igdir.software.run nav2 slam    yalnız adı verilenler

Sunucu aynı dosyayı `--json` ile, her modül için ayrı süreçte açar.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Callable

from ..docs.blocks import code
from .checks import CHECKS
from .report import Report
from .sandbox import guard, python_folders
from .workspace import ROOT

MARK = {"ok": "+", "fail": "X", "info": " ", "skip": "-"}


class Used:
    """Denemenin okuduğu proje dosyaları. Hangi dosyadaki değişikliğin sonucu etkileyebileceğini gösterir."""

    def __init__(self) -> None:
        self._opened: set[str] = set()
        sys.addaudithook(self._hook)

    def _hook(self, event: str, args: tuple[Any, ...]) -> None:
        if event == "open" and isinstance(args[0], str) and not (isinstance(args[2], int) and args[2] & (os.O_WRONLY | os.O_RDWR)):
            self._opened.add(args[0])

    def files(self) -> list[str]:
        loaded = [f for m in list(sys.modules.values()) if (f := getattr(m, "__file__", None))]
        out = set()
        for name in [*self._opened, *loaded]:
            path = Path(name).resolve()
            if path.parent.name == "__pycache__":
                path = path.parent.parent / (path.name.split(".")[0] + ".py")
            if path.is_relative_to(ROOT) and path.suffix in (".py", ".json", ".yaml", ".xml", ".toml", ".onnx") and path.is_file():
                rel = path.relative_to(ROOT).as_posix()
                if "/.venv/" not in f"/{rel}":
                    out.add(rel)
        return sorted(out)


def check(module: str, on_step: Any) -> dict[str, Any]:
    r = Report(on_step)
    try:
        importlib.import_module(f"{__package__}.checks.{CHECKS[module]}").run(r)
    except Exception as e:  # noqa: BLE001 - yarıda kalan deneme de sonuç olarak gösterilir
        r.verify("Deneme sonuna kadar çalıştı", False, type(e).__name__, str(e)[:300])
        r.add(code(traceback.format_exc()[-4000:], "text"))
        r.summary = "Deneme yarıda kaldı: " + (str(e).splitlines() or [type(e).__name__])[0][:200]
    return r.result()


def show(module: str, d: dict[str, Any]) -> None:
    print(f"\n{module}: {'geçti' if d['ok'] else 'KALDI'}, {d['passed']}/{d['total']} denetim, {d['took_s']} s\n  {d['summary']}")
    for c in d["checks"]:
        value = f"{c['value']} {c['unit']}".strip()
        print(f"  {MARK[c['state']]} {c['name']}: {value}" + (f" (sınır: {c['limit']})" if c["limit"] else "") + (f"  {c['note']}" if c["note"] and c["state"] != "ok" else ""))


def serve(modules: list[str], emit: Callable[[dict[str, Any]], None], draft: bool = False) -> None:
    """Sunucunun istediği denemeler: adımlar ve sonuç olay olarak verilir. Taslak, kısıtlı izinlerle çalışır."""
    if draft:
        guard([str(ROOT), tempfile.gettempdir()], [str(ROOT), tempfile.gettempdir(), *python_folders(), "/proc", "/sys", "/dev", "/etc"], loopback=True, programs=(sys.executable,))
    used = Used()
    for m in modules:
        d = check(m, lambda text: emit({"t": "step", "text": text}))
        emit({"t": "result", "module": m, "result": d | {"used": used.files()}})


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m igdir.software.run", description="Yazılım modüllerini sanal simülasyonda dener.")
    ap.add_argument("module", nargs="*", metavar="MODÜL", help="boşsa hepsi: " + ", ".join(CHECKS))
    ap.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--taslak", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    if wrong := [m for m in args.module if m not in CHECKS]:
        ap.error(f"böyle bir modül yok: {', '.join(wrong)}")

    if not args.json:
        failed = []
        for m in args.module or CHECKS:
            d = check(m, lambda text: print(f"  {text}…", end="\r", flush=True) if sys.stdout.isatty() else None)
            show(m, d)
            failed += [] if d["ok"] else [m]
        print("\n" + (f"Kalan modüller: {', '.join(failed)}" if failed else "Hepsi geçti."))
        return bool(failed)

    out = os.fdopen(os.dup(1), "w", encoding="utf-8", newline="\n")
    os.dup2(2, 1)  # denemelerin yazdığı yazı olaylara karışmasın

    def emit(event: dict[str, Any]) -> None:
        out.write(json.dumps(event, ensure_ascii=False) + "\n")
        out.flush()

    serve(args.module, emit, args.taslak)
    return 0


if __name__ == "__main__":
    sys.exit(main())
