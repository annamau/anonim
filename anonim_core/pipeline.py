"""Local extraction and detection pipeline with explicit resources and limits."""
import hashlib
import os
from pathlib import Path
import secrets
import sys

from .fields import detect_fields
from .models import detect
from .process import WorkerError, run_process
from .repeats import add_repeats
from .identity import identity_key


MAX_INPUT_BYTES = 15 * 1024**2


def extract(data, directory, tessdata, *, cancel=None, on_progress=None):
    if not data or len(data) > MAX_INPUT_BYTES or b"%PDF-" not in data[:1024]:
        raise ValueError("Seleccione un PDF de hasta 15 MiB.")
    if not (Path(tessdata) / "spa.traineddata").is_file():
        raise WorkerError("resources", "Falta el reconocimiento local de texto en español.")
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    source = directory / "source.pdf"
    fd = os.open(source, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    pages, expected, completed = [], [], []

    def receive(event):
        if event["event"] == "prepared":
            expected.append(event["pages"])
            if on_progress:
                on_progress("ocr", 0, event["pages"])
        elif event["event"] == "page":
            page = event["page"]
            if page["index"] != len(pages) or len(pages) >= 50:
                raise WorkerError("protocol")
            image_path = directory / f"page-{page['index']}.png"
            if not image_path.is_file() or hashlib.sha256(image_path.read_bytes()).hexdigest() != page["image_sha256"]:
                raise WorkerError("protocol")
            page["image_path"] = str(image_path)
            pages.append(page)
            if on_progress:
                on_progress("ocr", len(pages), expected[0] if expected else len(pages))
        elif event["event"] == "complete":
            completed.append(True)
    try:
        stats = run_process([sys.executable, "-m", "anonim_core.pipeline_worker", "extract", "--input", str(source),
                             "--directory", str(directory), "--tessdata", str(tessdata)],
                            directory=directory, cancel=cancel, on_event=receive)
    finally:
        source.unlink(missing_ok=True)
    if len(expected) != 1 or len(completed) != 1 or expected[0] != len(pages) or not pages:
        raise WorkerError("protocol")
    return pages, stats


def add_suggestions(pages, predictions):
    groups, counts = {}, {}
    for page in pages:
        suggestions = detect_fields(page, predictions.get(page["index"], {}))
        if len(suggestions) > 750:
            raise ValueError("Hay demasiadas sugerencias. Divida el documento para revisarlo.")
        for suggestion in suggestions:
            category = suggestion["category"]
            key = identity_key(category, suggestion["value"])
            if key not in groups:
                counts[category] = counts.get(category, 0) + 1
                groups[key] = f"{category}_{counts[category]}"
            suggestion.setdefault("selected", True)
            suggestion.update(id=secrets.token_urlsafe(9), label=groups[key])
        page.update(regions=suggestions, reviewed=False, ocr_reviewed=False, revision=0, viewed=False)
    return add_repeats(pages)


def analyse(data, engine, threads, directory, paths, *, cancel=None, on_progress=None):
    pages, extraction_stats = extract(data, directory, paths.tessdata, cancel=cancel, on_progress=on_progress)
    predictions, detection_stats = detect(pages, engine, threads, directory, paths, cancel=cancel,
        on_progress=(lambda done, total: on_progress("detection", done, total)) if on_progress else None)
    return add_suggestions(pages, predictions), {"extraction": extraction_stats, "detection": detection_stats}
