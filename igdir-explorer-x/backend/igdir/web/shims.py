"""Tarayıcıdaki Python'da iş parçacığı, süreç ve bazı paketler yoktur. Sunucunun kodu yüklenmeden önce karşılıkları konur."""

from __future__ import annotations

import asyncio
import concurrent.futures as futures
import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
from types import ModuleType
from typing import Any, Callable, Iterable, Iterator

#: Kodun içe aktardığı ama web sürümünde hiç kullanılmayan paketler: seri kapı, satıcı sayfası okuma, parola özeti, süreç ölçümü
ABSENT = ("serial", "httpx", "bs4", "argon2", "psutil")
#: İlk kullanıldıkları anda yüklenenler. Büyük paketler açılışı bekletmez
LATER = ("cv2", "igdir.docs.pdf")

#: İşi başka işçiye veren işlev. Veremiyorsa None döndürür (`jobs.py` yerleştirir)
offload: Callable[[Callable[..., Any], tuple[Any, ...]], futures.Future[Any] | None] = lambda f, args: None


def install() -> None:
    futures.ThreadPoolExecutor = futures.ProcessPoolExecutor = Pool  # type: ignore[assignment,misc]
    asyncio.to_thread = _to_thread
    import anyio.to_thread

    anyio.to_thread.run_sync = _run_sync  # type: ignore[assignment]
    if sys.platform == "emscripten":
        from pyodide.webloop import WebLoop  # type: ignore[import-not-found]

        WebLoop.run_in_executor = _run_in_executor
    sys.meta_path.insert(0, _Absent())
    for name in LATER:
        sys.modules[name] = _Later(name)
    for name, ours in (("manifold3d", "solids"), ("websockets", "sockets"), ("websockets.exceptions", "sockets"), ("websockets.asyncio", "sockets"), ("websockets.asyncio.server", "sockets")):
        sys.modules[name] = _Later(name, f"igdir.web.{ours}")


class Pool(futures.Executor):
    """İş parçacığı ve süreç havuzunun yerine geçer: iş başka işçiye verilemezse hemen burada yapılır."""

    def __init__(self, *args: Any, **kw: Any) -> None:
        pass

    def submit(self, f: Callable[..., Any], /, *args: Any, **kw: Any) -> futures.Future[Any]:
        if not kw and (later := offload(f, args)) is not None:
            return later
        out: futures.Future[Any] = futures.Future()
        try:
            out.set_result(f(*args, **kw))
        except Exception as e:  # noqa: BLE001 - hata sonucu bekleyene ulaşır
            out.set_exception(e)
        return out

    def map(self, f: Callable[..., Any], *rows: Iterable[Any], timeout: float | None = None, chunksize: int = 1, buffersize: int | None = None) -> Iterator[Any]:
        return map(f, *rows)

    def shutdown(self, wait: bool = True, *, cancel_futures: bool = False) -> None:
        pass


async def _to_thread(f: Callable[..., Any], /, *args: Any, **kw: Any) -> Any:
    if not kw and (later := offload(f, args)) is not None:
        return await asyncio.wrap_future(later)
    await asyncio.sleep(0)  # bekleyen telemetri önce gönderilir
    return f(*args, **kw)


def _run_in_executor(loop: asyncio.AbstractEventLoop, executor: Any, f: Callable[..., Any], *args: Any) -> asyncio.Future[Any]:
    """Pyodide'nin olay döngüsü havuza bakmaz, işi o anda yapar: arka arkaya verilen işler sunucuyu kilitler."""
    return loop.create_task(_to_thread(f, *args))


async def _run_sync(f: Callable[..., Any], *args: Any, abandon_on_cancel: bool = False, cancellable: bool | None = None, limiter: Any = None) -> Any:
    await asyncio.sleep(0)
    return f(*args)


class _Later(ModuleType):
    """Asıl modül ilk kullanıldığında yüklenir. Paketin dosyaları o ana kadar indirilmiş olmalıdır (`app.need`)."""

    def __init__(self, name: str, real: str | None = None) -> None:
        super().__init__(name)
        self.__dict__["_real"] = real or name
        self.__path__ = []

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__") and name != "__version__":
            raise AttributeError(name)
        real = self.__dict__["_real"]
        if real == self.__name__:
            if sys.modules.get(real) is self:
                del sys.modules[real]
            try:
                found = importlib.import_module(real)
            except ImportError:
                sys.modules[real] = self
                raise
            if (parent := real.rpartition(".")[0]) and parent in sys.modules:
                setattr(sys.modules[parent], real.rpartition(".")[2], found)
        else:
            found = importlib.import_module(real)
        self.__dict__.update({k: v for k, v in vars(found).items() if not k.startswith("__")})
        return getattr(found, name)


class _Absent(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Olmayan paket içe aktarılabilir, kullanılınca hata verir."""

    def find_spec(self, name: str, path: Any = None, target: Any = None) -> importlib.machinery.ModuleSpec | None:
        return importlib.util.spec_from_loader(name, self, is_package=True) if name.split(".")[0] in ABSENT else None

    def exec_module(self, module: ModuleType) -> None:
        made: dict[str, Any] = {}

        def find(name: str) -> Any:
            if name.startswith("__"):
                raise AttributeError(name)
            if name not in made:
                made[name] = type(name, (_Nothing,), {}) if name[:1].isupper() else _refuse(f"{module.__name__}.{name}")
            return made[name]

        module.__getattr__ = find  # type: ignore[method-assign]


class _Nothing(Exception):
    """Olmayan paketin sınıfları: `except` satırlarında ve tür bildirimlerinde kullanılabilir."""


def _refuse(name: str) -> Callable[..., Any]:
    def call(*args: Any, **kw: Any) -> Any:
        raise RuntimeError(f"{name} web sürümünde yok.")

    return call
