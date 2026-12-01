"""Small bootstrap kept independent of Cocoa, Flask and model imports."""
import importlib
import os
from pathlib import Path
import shutil
import sys
import threading


def bundle_root():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))


def configure_environment():
    # Runtime imports must leave signed application resources unchanged.
    sys.dont_write_bytecode = True
    os.environ.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONUNBUFFERED="1",
                      HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      TOKENIZERS_PARALLELISM="false")
    if getattr(sys, "frozen", False):
        resources = bundle_root() / "resources"
        os.environ["ANONIM_TESSERACT"] = str(resources / "ocr" / ("tesseract.exe" if os.name == "nt" else "tesseract"))
        os.environ["ANONIM_TESSDATA"] = str(resources / "tessdata")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="strict", line_buffering=True)


def dispatch_worker(arguments):
    if not arguments or arguments[0] != "--anonim-worker":
        return False
    from anonim_core.process import WORKER_MODULES
    if len(arguments) < 2 or arguments[1] not in WORKER_MODULES:
        raise ValueError("Unsupported bundled worker module")
    if sys.platform == "win32":
        _windows_worker_streams()
    module_name = arguments[1]
    old_argv = sys.argv
    try:
        sys.argv = [module_name, *arguments[2:]]
        importlib.import_module(module_name).main()
    finally:
        sys.argv = old_argv
    return True


def _windows_worker_streams():
    """Windowed bootloaders clear Python streams; restore inherited worker pipes."""
    import ctypes
    import msvcrt
    get_handle = ctypes.windll.kernel32.GetStdHandle
    get_handle.argtypes = [ctypes.c_ulong]
    get_handle.restype = ctypes.c_void_p
    for name, identifier in [("stdout", -11), ("stderr", -12)]:
        if getattr(sys, name) is None:
            handle = get_handle(identifier & 0xffffffff)
            if handle in (None, ctypes.c_void_p(-1).value):
                raise RuntimeError("Bundled worker requires inherited protocol streams")
            descriptor = msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_BINARY)
            setattr(sys, name, os.fdopen(descriptor, "w", encoding="utf-8", buffering=1))


def case_root(*, platform=None, home=None):
    platform = platform or sys.platform
    home = home or Path.home()
    if platform == "win32":
        cache = Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
    elif platform == "darwin":
        cache = home / "Library/Caches"
    else:
        cache = Path(os.environ.get("XDG_CACHE_HOME", home / ".cache"))
    return cache / "Anonim/cases"


class Lifecycle:
    def __init__(self, server, store, directory=None):
        self.server, self.store, self.directory = server, store, directory
        self.lock = threading.Lock()
        self.closed = False

    def close(self, *_):
        with self.lock:
            if self.closed:
                return
            self.closed = True
        from anonim_core.process import stop_all_workers
        self.store.close()
        stop_all_workers()
        self.server.shutdown()
        self.server.server_close()
        # Cancellation is set before workers stop; final cleanup follows process exit.
        if self.directory:
            shutil.rmtree(self.directory, ignore_errors=True)
