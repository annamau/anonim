"""Per-browser cases, bounded jobs and revision-bound export publication."""
import atexit
import copy
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import sys
import tempfile
import threading
import time

from anonim_core.pipeline import analyse
from anonim_core.process import WorkerError, private_json, run_process
from .review import mutate, page_at
from .history import ReviewHistory
from .terms import apply_term
from .restoration import invalidate as invalidate_restoration, expire_preview
from .workflows import ARTIFACTS


class StateError(RuntimeError):
    def __init__(self, message, status=409):
        self.status = status
        super().__init__(message)


@dataclass
class Case:
    directory: Path
    filename: str
    engine: str
    threads: int
    id: str = field(default_factory=lambda: secrets.token_urlsafe(18))
    revision: int = 0
    cover_style: str = "white"
    state: str = "analysing"
    pages: list = field(default_factory=list)
    progress: dict = field(default_factory=lambda: {"stage": "ocr", "done": 0, "total": 0})
    error: str | None = None
    export_report: dict | None = None
    export_directory: Path | None = None
    verified_revision: int | None = None
    export_consent_revision: int | None = None
    export_consent_style: str | None = None
    artifact_hashes: dict = field(default_factory=dict)
    custom_terms: list = field(default_factory=list)
    history: ReviewHistory = field(default_factory=ReviewHistory)
    workflow_busy: bool = False
    cancel: threading.Event = field(default_factory=threading.Event)
    job_done: threading.Event = field(default_factory=threading.Event)


class CaseStore:
    def __init__(self, config):
        self.root = Path(config["CASE_ROOT"])
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.root.chmod(0o700)
        self.paths = config["MODEL_PATHS"]
        self.inline = config.get("INLINE_JOBS", False)
        self.analyser = config.get("ANALYSER", analyse)
        self.exporter = config.get("EXPORTER")
        self.lock = threading.RLock()
        self.job = threading.Semaphore(1)
        self.sessions = {}
        self.ttl = config.get("CASE_TTL", 1800)
        self.closed = threading.Event()
        if not config.get("TESTING"):
            threading.Thread(target=self._clean_loop, daemon=True).start()
            atexit.register(self.close)

    def _clean_loop(self):
        while not self.closed.wait(30):
            self.expire()

    def ensure(self, sid):
        with self.lock:
            self.expire()
            if sid not in self.sessions:
                if len(self.sessions) >= 4:
                    raise StateError("Hay demasiadas sesiones locales abiertas. Vacíe una para continuar.", 503)
                self.sessions[sid] = {"case": None, "access": time.monotonic()}
                invalidate_restoration(self.sessions[sid])
            self.sessions[sid]["access"] = time.monotonic()

    def expire(self):
        with self.lock:
            expired = [sid for sid, value in self.sessions.items() if time.monotonic() - value["access"] > self.ttl]
            for sid in expired:
                value = self.sessions.pop(sid)
                invalidate_restoration(value)
                self._dispose(value["case"])
            for value in self.sessions.values():
                expire_preview(value)

    def close(self):
        self.closed.set()
        with self.lock:
            for session in self.sessions.values():
                invalidate_restoration(session)
                self._dispose(session["case"])
            self.sessions.clear()

    @staticmethod
    def _dispose(case):
        if case:
            case.export_consent_revision = None
            case.export_consent_style = None
            case.cancel.set()
            shutil.rmtree(case.directory, ignore_errors=True)

    def get(self, sid):
        with self.lock:
            self.expire()
            value = self.sessions.get(sid)
            if value is None:
                raise StateError("La sesión ha caducado. Vuelva a abrir el piloto.", 401)
            value["access"] = time.monotonic()
            return value["case"]

    def current(self, sid, case):
        return (sid in self.sessions and self.sessions[sid]["case"] is case and not case.cancel.is_set())

    def clear(self, sid, payload):
        with self.lock:
            case = self.checked(sid, payload)
            invalidate_restoration(self.sessions[sid])
            self.sessions[sid]["case"] = None
            self.sessions[sid]["reset_done"] = case.job_done
            self._dispose(case)

    def checked(self, sid, payload, *, editable=False):
        case = self.get(sid)
        if (case is None or payload.get("document_id") != case.id
                or type(payload.get("revision")) is not int or payload["revision"] != case.revision):
            raise StateError("El documento ha cambiado. Actualice la revisión.")
        if editable and case.workflow_busy:
            raise StateError("Hay otro proceso local en curso.")
        if editable and (not case.pages or case.state not in {"ready", "verified", "failed"}):
            raise StateError("Espere a que termine el proceso local.")
        return case

    def _launch(self, function, *args):
        if self.inline:
            function(*args)
        else:
            threading.Thread(target=function, args=args, daemon=True).start()

    def start_analysis(self, sid, data, filename, engine, threads, previous):
        with self.lock:
            old = self.get(sid)
            if engine not in {"lite", "specialist"} or threads not in {1, 4}:
                raise ValueError("Motor o uso de CPU inválido.")
            available = self.paths.available()
            if not available.get(engine) or not available.get("ocr"):
                raise WorkerError("resources", "Faltan recursos locales del motor elegido o del OCR.")
            if old:
                self.checked(sid, previous)
            elif previous.get("document_id"):
                raise StateError("El caso anterior ya no está disponible.")
            if not self.job.acquire(blocking=False):
                raise StateError("Hay otro proceso local en curso. Espere o cancélelo.")
            try:
                directory = Path(tempfile.mkdtemp(prefix="afim-", dir=self.root))
                case = Case(directory, filename, engine, threads)
                invalidate_restoration(self.sessions[sid])
                self._dispose(old)
                self.sessions[sid]["case"] = case
            except Exception:
                self.job.release()
                raise
        self._launch(self._analyse, sid, case, data, case.job_done)
        return case

    @staticmethod
    def _budget(case):
        total = 0
        for path in case.directory.rglob("*"):
            try:
                entry = path.stat()
            except FileNotFoundError:
                # The worker publishes staging files by rename. The final,
                # post-worker budget check accounts for their stable paths.
                continue
            if stat.S_ISREG(entry.st_mode):
                total += entry.st_size
                if total > 256 * 1024**2:
                    raise WorkerError("storage", "El documento supera el espacio temporal del piloto.")

    def _progress(self, sid, case, stage, done, total):
        with self.lock:
            if not self.current(sid, case):
                raise WorkerError("cancelled")
            self._budget(case)
            case.progress = {"stage": stage, "done": done, "total": total}

    def _analyse(self, sid, case, data, completed):
        try:
            if case.cancel.is_set():
                return
            pages, stats = self.analyser(data, case.engine, case.threads, case.directory, self.paths,
                cancel=case.cancel, on_progress=lambda stage, done, total: self._progress(sid, case, stage, done, total))
            with self.lock:
                if self.current(sid, case):
                    case.pages, case.state, case.revision = pages, "ready", 1
                    case.progress = {"stage": "detection", "done": len(pages), "total": len(pages)}
        except Exception as error:
            self._failure(sid, case, error)
        finally:
            if case.cancel.is_set():
                self._dispose(case)
            with self.lock:
                self.job.release()
                completed.set()

    def _failure(self, sid, case, error):
        with self.lock:
            if self.current(sid, case):
                case.state = "failed"
                case.error = str(error) if isinstance(error, WorkerError) else "No se pudo completar la operación local. Revise el documento y sus selecciones."
                case.export_report = None
                case.verified_revision = None
                case.export_consent_revision = None
                case.export_consent_style = None

    def _invalidate_export(self, case):
        case.export_report = case.verified_revision = None
        case.export_consent_revision = None
        case.export_consent_style = None
        case.artifact_hashes.clear()
        if case.export_directory:
            shutil.rmtree(case.export_directory, ignore_errors=True)
        case.export_directory = None
        case.error = None
        case.state = "ready"

    def change(self, sid, payload):
        with self.lock:
            case = self.checked(sid, payload, editable=True)
            snapshot = case.history.capture(case.pages, case.custom_terms)
            mutate(case, payload)
            case.history.push(snapshot)
            case.revision += 1
            self._invalidate_export(case)

    def approve(self, sid, payload):
        with self.lock:
            case = self.checked(sid, payload, editable=True)
            page = page_at(case, payload.get("page"))
            if not page["viewed"] or payload.get("ocr_confirmed") is not True:
                raise StateError("Abra la página y confirme la comprobación visual del OCR.", 422)
            page["reviewed"] = page["ocr_reviewed"] = True

    def start_export(self, sid, payload):
        with self.lock:
            case = self.checked(sid, payload, editable=True)
            cover_style = payload.get("cover_style", "white")
            if cover_style not in ("black", "white"):
                raise StateError("Elija una cobertura negra o blanca.", 422)
            if not any(region["selected"] for page in case.pages for region in page["regions"]):
                raise StateError("Seleccione al menos un área para anonimizar.", 422)
            if not self.job.acquire(blocking=False):
                raise StateError("Hay otro proceso local en curso.")
            if cover_style != case.cover_style:
                case.revision += 1
                case.cover_style = cover_style
            revision, snapshot = case.revision, copy.deepcopy(case.pages)
            self._invalidate_export(case)
            # The explicit action authorizes this immutable snapshot only;
            # it does not claim individual pages or OCR have been reviewed.
            case.export_consent_revision = revision
            case.export_consent_style = cover_style
            case.state = "exporting"
            case.job_done = threading.Event()
            case.progress = {"stage": "export", "done": 0, "total": len(case.pages)}
            directory = case.directory / f"export-{revision}-{secrets.token_hex(4)}"
        self._launch(self._export, sid, case, revision, snapshot, cover_style, directory, case.job_done)

    def _export(self, sid, case, revision, snapshot, cover_style, directory, completed):
        try:
            if self.exporter:
                report = self.exporter(snapshot, directory, self.paths.tessdata, cover_style=cover_style,
                    on_progress=lambda done, total: self._progress(sid, case, "export", done, total))
            else:
                payload = case.directory / "export-input.json"
                private_json(payload, {"pages": snapshot, "cover_style": cover_style})
                complete = []
                def receive(event):
                    if event["event"] == "progress":
                        self._progress(sid, case, "export", event["done"], event["total"])
                    elif event["event"] == "complete":
                        complete.append(event["report"])
                run_process([sys.executable, "-m", "anonim_core.pipeline_worker", "export", "--input", str(payload),
                             "--directory", str(directory), "--tessdata", str(self.paths.tessdata)],
                            directory=case.directory, cancel=case.cancel, on_event=receive)
                if len(complete) != 1:
                    raise WorkerError("protocol")
                report = complete[0]
            pdf, text = directory / "reviewed.pdf", directory / "reviewed.txt"
            checks = ["fresh_pdf", "no_text_layer", "images_match", "ocr_completed", "selected_values_absent",
                      "ia_ocr_completed", "ia_selected_values_absent"]
            if (report.get("verified") is not True or report.get("pages") != len(snapshot)
                    or report.get("scope") != "selected_regions_only"
                    or report.get("cover_style") != cover_style
                    or not all(report.get("checks", {}).get(key) is True for key in checks)
                    or not pdf.is_file() or not text.is_file()
                    or hashlib.sha256(pdf.read_bytes()).hexdigest() != report.get("pdf_sha256")):
                raise WorkerError("protocol")
            with self.lock:
                if (not self.current(sid, case) or case.revision != revision
                        or case.state != "exporting" or case.export_consent_revision != revision
                        or case.cover_style != cover_style or case.export_consent_style != cover_style):
                    raise WorkerError("cancelled")
                self._budget(case)
                case.export_report = report
                case.export_directory = directory
                case.verified_revision = revision
                case.artifact_hashes = {"pdf": report["pdf_sha256"], "text": hashlib.sha256(text.read_bytes()).hexdigest()}
                case.state = "verified"
                case.error = None
        except Exception as error:
            shutil.rmtree(directory, ignore_errors=True)
            self._failure(sid, case, error)
        finally:
            if case.cancel.is_set():
                self._dispose(case)
            with self.lock:
                self.job.release()
                completed.set()

    def terms(self, sid, payload):
        with self.lock:
            case = self.checked(sid, payload, editable=True)
            snapshot = case.history.capture(case.pages, case.custom_terms)
            regions, terms, affected = apply_term(case.pages, case.custom_terms,
                payload.get("operation"), payload.get("term"), payload.get("category"))
            case.history.push(snapshot)
            for page in case.pages:
                values = regions[page["index"]]
                page["regions"] = values
                if page["index"] in affected:
                    page["revision"] += 1
                    page["reviewed"] = page["ocr_reviewed"] = False
            case.custom_terms = terms
            case.revision += 1
            self._invalidate_export(case)

    def undo(self, sid, payload):
        with self.lock:
            case = self.checked(sid, payload, editable=True)
            snapshot = case.history.pop()
            if snapshot is None:
                raise StateError("No hay cambios para deshacer.")
            # Snapshot holds only review data; approvals/artifacts never return.
            regions, terms = snapshot["regions"], snapshot["terms"]
            for page in case.pages:
                values = regions[page["index"]]
                if page["regions"] != values:
                    page["revision"] += 1
                    page["reviewed"] = page["ocr_reviewed"] = False
                page["regions"] = values
            case.custom_terms = terms
            case.revision += 1
            self._invalidate_export(case)

    def artifact(self, sid, document_id, revision, kind, *, allow_empty=False):
        with self.lock:
            case = self.checked(sid, {"document_id": document_id, "revision": revision})
            if (case.state != "verified" or case.verified_revision != case.revision
                    or case.export_consent_revision != case.revision
                    or case.export_consent_style != case.cover_style
                    or case.export_report.get("cover_style") != case.cover_style
                    or not case.export_directory or kind not in ARTIFACTS):
                raise StateError("La copia verificada ya no está vigente.")
            if kind == "text" and not allow_empty and not case.export_report.get("text_available"):
                raise StateError("No se ha reconocido texto para descargar.")
            if kind not in case.artifact_hashes:
                raise StateError("Prepare primero el mapa protegido y las instrucciones.")
            if kind in {"mapping", "prompt"}:
                for source in ("pdf", "text"):
                    source_path = case.export_directory / ARTIFACTS[source][0]
                    if (not source_path.is_file() or hashlib.sha256(source_path.read_bytes()).hexdigest()
                            != case.artifact_hashes.get(source)):
                        self._invalidate_export(case)
                        raise StateError("La copia ha cambiado; vuelva a verificarla.")
            path = case.export_directory / ARTIFACTS[kind][0]
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != case.artifact_hashes[kind]:
                self._invalidate_export(case)
                raise StateError("La copia ha cambiado; vuelva a verificarla.")
            return path

    def status(self, sid):
        with self.lock:
            case = self.get(sid)
            if not case:
                completed = self.sessions[sid].get("reset_done")
                if completed is not None and not completed.is_set():
                    return {"state": "empty", "pages": [], "reset_pending": True}
                self.sessions[sid].pop("reset_done", None)
                return {"state": "empty", "pages": []}
            pages = [{"index": page["index"], "width": page["width"], "height": page["height"],
                      "reviewed": page["reviewed"], "ocr_reviewed": page["ocr_reviewed"], "revision": page["revision"],
                      "ocr_review_required": True,
                      "ocr_warning_count": len(set(page["ocr_review"].get("low_confidence_words", []) + page["ocr_review"].get("identifier_like_words", []))),
                      "regions": copy.deepcopy(page["regions"])} for page in case.pages]
            return {"state": case.state, "document_id": case.id, "revision": case.revision,
                    "workflow_busy": case.workflow_busy,
                    "filename": case.filename, "cover_style": case.cover_style, "engine": case.engine, "threads": case.threads,
                    "progress": case.progress.copy(), "error": case.error, "pages": pages, "export": case.export_report,
                    "features": {"can_undo": bool(len(case.history)), "terms": copy.deepcopy(case.custom_terms),
                                 "mapping_available": "mapping" in case.artifact_hashes,
                                 "prompt_available": "prompt" in case.artifact_hashes}}
