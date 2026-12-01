"""Loopback-only AFIM pilot API; no model imports in the web process."""
import os
import io
from pathlib import Path
import secrets

import psutil

from flask import Request, Flask, jsonify, render_template, request, send_file, session
from werkzeug.exceptions import RequestEntityTooLarge

from anonim_core.fields import CATEGORIES
from anonim_core.models import ModelPaths
from anonim_core.pipeline import MAX_INPUT_BYTES
from anonim_core.process import WorkerError
from .afim.review import page_at
from .afim.state import CaseStore, StateError
from .afim import restoration, workflows
from anonim_core.mappings import MAX_ENVELOPE_BYTES
from anonim_core.word_restore import MAX_DOCX_BYTES


class BoundedUpload(io.BytesIO):
    def write(self, value):
        if self.tell() + len(value) > MAX_INPUT_BYTES + 65536:
            raise RequestEntityTooLarge()
        return super().write(value)


class MemoryRequest(Request):
    """Never spool confidential uploads into Werkzeug temporary files."""
    max_form_parts = 12
    max_form_memory_size = 256 * 1024

    def _get_file_stream(self, total_content_length, content_type, filename=None, content_length=None):
        return BoundedUpload()


def automatic_threads(engine):
    """Conservative capacity hint; the user's model choice stays explicit."""
    if engine != 'specialist' or (os.cpu_count() or 1) < 4:
        return 1
    try:
        return 4 if psutil.virtual_memory().available >= 8 * 1024**3 else 1
    except (OSError, AttributeError):
        return 1


def create_app(config=None):
    here = Path(__file__).resolve().parent
    app = Flask(__name__, template_folder=str(here / "templates"), static_folder=str(here / "static"))
    app.request_class = MemoryRequest
    app.config.update(SECRET_KEY=secrets.token_hex(32), MAX_CONTENT_LENGTH=MAX_INPUT_BYTES + 65536,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                      CASE_ROOT=Path(os.environ.get("ANONIM_CASE_ROOT", Path.home() / "Library/Caches/Anonim-pilot/cases")),
                      MODEL_PATHS=ModelPaths.default())
    if config:
        app.config.update(config)
    store = CaseStore(app.config)
    app.extensions["cases"] = store

    @app.before_request
    def local_access():
        if request.host.split(":", 1)[0].lower() not in {"127.0.0.1", "localhost"}:
            return jsonify(error="El piloto solo admite acceso local."), 403
        origin = request.headers.get("Origin")
        if origin and origin.rstrip("/") != request.host_url.rstrip("/"):
            return jsonify(error="Origen de solicitud no permitido."), 403
        if request.path.startswith("/api/"):
            if not session.get("sid") or not session.get("token"):
                return jsonify(error="Abra el piloto para iniciar una sesión local."), 401
            if request.method not in {"GET", "HEAD", "OPTIONS"}:
                token = request.headers.get("X-Anonim-Token", "")
                if not secrets.compare_digest(token, session["token"]):
                    return jsonify(error="Solicitud de revisión no autorizada."), 403

    @app.after_request
    def private_response(response):
        response.headers.update({"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
        return response

    @app.errorhandler(StateError)
    def state_error(error):
        return jsonify(error=str(error)), error.status

    @app.errorhandler(ValueError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @app.errorhandler(WorkerError)
    def worker_error(error):
        return jsonify(error=str(error)), 422

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(error):
        return jsonify(error="La solicitud supera el tamaño permitido (PDF hasta 15 MiB; Word hasta 10 MiB)."), 413

    def payload():
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            raise ValueError("Datos de revisión inválidos.")
        return value

    @app.get("/")
    def home():
        if not session.get("sid"):
            session["sid"] = secrets.token_urlsafe(24)
            session["token"] = secrets.token_urlsafe(32)
        store.ensure(session["sid"])
        return render_template("index.html")

    @app.get("/api/config")
    def configuration():
        store.get(session["sid"])
        available = store.paths.available()
        profile = app.config.get('SPECIALIST_PROFILE') or {}
        specialist_detail = '' if available['specialist'] else profile.get('message') or 'Requiere una instalación adicional.'
        return jsonify(token=session["token"], engines={
            "lite": {"available": bool(available["lite"]), "name": "Ligero (Lite)", "recommended_threads": 1},
            "specialist": {"available": bool(available["specialist"]), "name": "Especialista",
                           "recommended_threads": automatic_threads('specialist'), 'detail': specialist_detail}},
            ocr_available=bool(available["ocr"]), limits={"max_mib": 15, "max_pages": 50}, categories=sorted(CATEGORIES))

    @app.get("/api/status")
    def status():
        return jsonify(store.status(session["sid"]))

    @app.post("/api/analyze")
    def analyse():
        upload = request.files.get("pdf")
        if not upload:
            raise ValueError("Seleccione un PDF.")
        data = upload.stream.read(MAX_INPUT_BYTES + 1)
        if not data or len(data) > MAX_INPUT_BYTES or b"%PDF-" not in data[:1024]:
            raise ValueError("Seleccione un PDF de hasta 15 MiB.")
        try:
            threads = int(request.form.get("threads", "1"))
            revision = int(request.form["revision"]) if request.form.get("revision") is not None else None
        except ValueError:
            raise ValueError("Uso de CPU o revisión inválidos.") from None
        filename = (upload.filename or "documento.pdf").replace("\\", "/").split("/")[-1][:160]
        case = store.start_analysis(session["sid"], data, filename, request.form.get("engine", "lite"), threads,
                                    {"document_id": request.form.get("document_id"), "revision": revision})
        return jsonify(document_id=case.id), 202

    @app.get("/api/page/<int:index>")
    def image(index):
        with store.lock:
            case = store.get(session["sid"])
            if not case or request.args.get("document_id") != case.id:
                raise StateError("La página ya no está disponible.")
            page = page_at(case, index)
            if request.args.get("view") == "export":
                try:
                    revision = int(request.args.get("revision", ""))
                except ValueError:
                    raise StateError("Copia no vigente.") from None
                store.artifact(session["sid"], case.id, revision, "pdf")
                path = case.export_directory / f"clean-{index}.png"
            else:
                path = Path(page["image_path"])
                page["viewed"] = True
            if not path.is_file():
                raise StateError("La imagen ya no está disponible.")
            return send_file(path, mimetype="image/png", conditional=False)

    @app.post("/api/region")
    def region():
        store.change(session["sid"], payload())
        return jsonify(store.status(session["sid"]))

    @app.post("/api/review")
    def review():
        store.approve(session["sid"], payload())
        return jsonify(store.status(session["sid"]))

    @app.post("/api/export")
    def export():
        store.start_export(session["sid"], payload())
        return jsonify(store.status(session["sid"])), 202

    @app.get("/api/download/<kind>")
    def download(kind):
        try:
            revision = int(request.args.get("revision", ""))
        except ValueError:
            raise StateError("Copia no vigente.") from None
        with store.lock:
            path = store.artifact(session["sid"], request.args.get("document_id"), revision, kind)
            return send_file(path, mimetype=workflows.ARTIFACTS[kind][1],
                             as_attachment=True, download_name=workflows.ARTIFACTS[kind][2], conditional=False)

    @app.post("/api/terms")
    def terms():
        store.terms(session["sid"], payload())
        return jsonify(store.status(session["sid"]))

    @app.post("/api/undo")
    def undo():
        store.undo(session["sid"], payload())
        return jsonify(store.status(session["sid"]))

    @app.get("/api/mapping/candidates")
    def mapping_candidates():
        try:
            revision = int(request.args.get("revision", ""))
        except ValueError:
            raise StateError("Copia no vigente.") from None
        return jsonify(workflows.candidates(store, session["sid"], {
            "document_id": request.args.get("document_id"), "revision": revision}))

    @app.post("/api/mapping")
    def mapping():
        return jsonify(workflows.prepare_mapping(store, session["sid"], payload()))

    @app.post("/api/restoration/preview")
    def restore_preview():
        # Admission precedes multipart parsing, file reads, KDF and ZIP work.
        sid = session["sid"]
        owner, epoch = restoration.begin(store, sid)
        try:
            mapping = request.files.get("mapping")
            word = request.files.get("word")
            password = request.form.get("password")
            if (not mapping or not word or not (word.filename or "").lower().endswith(".docx")):
                raise ValueError(restoration.MESSAGE)
            mapping_data = mapping.stream.read(MAX_ENVELOPE_BYTES + 1)
            word_data = word.stream.read(MAX_DOCX_BYTES + 1)
        except Exception as error:
            store.job.release()
            if isinstance(error, RequestEntityTooLarge):
                raise
            raise ValueError(restoration.MESSAGE) from None
        return jsonify(restoration.prepare(store, sid, owner, epoch, mapping_data, password, word_data))

    @app.post("/api/restoration/confirm")
    def restore_confirm():
        value = payload()
        with store.lock:
            if value.get("reviewed") is not True:
                raise StateError("Revise y confirme los cambios antes de descargar.", 422)
            restoration.checked(store, session["sid"], value.get("token"))["confirmed"] = True
        return jsonify(confirmed=True)

    @app.get("/api/restoration/download/<token>")
    def restore_download(token):
        with store.lock:
            value = restoration.checked(store, session["sid"], token)
            if not value["confirmed"]:
                raise StateError("Revise y confirme los cambios antes de descargar.")
            return send_file(io.BytesIO(value["data"]),
                mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                as_attachment=True, download_name="afim-restaurado.docx", conditional=False)

    @app.delete("/api/restoration")
    def restore_clear():
        with store.lock:
            store.get(session["sid"])
            restoration.invalidate(store.sessions[session["sid"]])
        return "", 204

    @app.delete("/api/document")
    def clear():
        store.clear(session["sid"], payload())
        return jsonify(state="empty", pages=[])

    return app
