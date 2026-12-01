"""Bounded local child processes; no confidential data in command arguments."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time

import psutil


ROOT = Path(__file__).resolve().parents[1]
WORKER_MODULES = frozenset({"anonim_core.engine_worker", "anonim_core.pipeline_worker"})
_workers = set()
_workers_lock = threading.Lock()


def worker_command(command):
    """Frozen executables dispatch workers; external Python keeps its module CLI."""
    command = [os.fspath(value) for value in command]
    if (getattr(sys, "frozen", False) and len(command) >= 3
            and Path(command[0]).resolve() == Path(sys.executable).resolve()
            and command[1] == "-m"):
        if command[2] not in WORKER_MODULES:
            raise ValueError("Unsupported bundled worker module")
        return [command[0], "--anonim-worker", *command[2:]]
    return command


def stop_all_workers():
    """Native-window shutdown also terminates OCR grandchildren."""
    with _workers_lock:
        active = tuple(_workers)
        for process in active:
            _stop(process)
    for process in active:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _stop(process)


class WorkerError(RuntimeError):
    def __init__(self, code, message=None):
        self.code = code
        super().__init__(message or {
            "timeout": "El proceso local ha superado el tiempo permitido.",
            "memory": "El proceso ha superado el límite de memoria. Pruebe Ligero o menos páginas.",
            "cancelled": "Proceso cancelado.",
            "protocol": "El proceso local devolvió una respuesta incompleta.",
            "failed": "El proceso local no pudo completar el documento.",
            "resources": "Faltan recursos del motor elegido. Seleccione un motor instalado.",
        }.get(code, "No se pudo completar la operación local."))


def private_json(path, value):
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False)


def _stop(process):
    if process.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL)
        else:
            for child in psutil.Process(process.pid).children(recursive=True):
                child.kill()
            process.kill()
    except (ProcessLookupError, psutil.Error):
        pass


def run_process(command, *, directory, on_event=None, cancel=None, timeout=600,
                memory_limit=1024**3):
    cancel = cancel or threading.Event()
    if cancel.is_set():
        raise WorkerError("cancelled")
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    started = time.monotonic()
    peak = [0]
    failure = []
    stop_monitor = threading.Event()
    env = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONUNBUFFERED": "1",
           "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
           "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"}
    with open(directory / "worker-stderr.log", "ab", buffering=0) as errors:
        os.chmod(directory / "worker-stderr.log", 0o600)
        with _workers_lock:
            if cancel.is_set():
                raise WorkerError("cancelled")
            process = subprocess.Popen(worker_command(command), cwd=ROOT, env=env, stdout=subprocess.PIPE,
                                       stderr=errors, text=True, encoding="utf-8", bufsize=1,
                                       start_new_session=os.name == "posix")
            _workers.add(process)

        def monitor():
            while not stop_monitor.wait(.1):
                reason = "cancelled" if cancel.is_set() else "timeout" if time.monotonic() - started > timeout else None
                try:
                    parent = psutil.Process(process.pid)
                    rss = 0
                    for item in [parent, *parent.children(recursive=True)]:
                        try:
                            rss += item.memory_info().rss
                        except psutil.Error:
                            pass
                    peak[0] = max(peak[0], rss)
                    if rss > memory_limit:
                        reason = "memory"
                except psutil.Error:
                    pass
                if reason:
                    failure.append(reason)
                    _stop(process)
                    return
                if process.poll() is not None:
                    return

        watcher = threading.Thread(target=monitor, daemon=True)
        watcher.start()
        try:
            while True:
                line = process.stdout.readline(8 * 1024**2 + 1)
                if not line:
                    break
                if len(line) > 8 * 1024**2:
                    raise WorkerError("protocol")
                try:
                    event = json.loads(line)
                except (ValueError, TypeError):
                    raise WorkerError("protocol") from None
                if not isinstance(event, dict) or not isinstance(event.get("event"), str):
                    raise WorkerError("protocol")
                if event["event"] == "error":
                    raise WorkerError("failed", event.get("message", "Falló el proceso local."))
                if on_event:
                    on_event(event)
            code = process.wait()
            if failure:
                raise WorkerError(failure[0])
            if cancel.is_set():
                raise WorkerError("cancelled")
            if code:
                raise WorkerError("failed")
        finally:
            stop_monitor.set()
            _stop(process)
            process.wait()
            process.stdout.close()
            watcher.join()
            with _workers_lock:
                _workers.discard(process)
    return {"seconds": time.monotonic() - started, "peak_rss_bytes": peak[0]}
