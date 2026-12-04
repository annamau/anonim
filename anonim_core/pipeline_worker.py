"""PDF processing worker: documents are decoded outside the local web server."""
import argparse
import hashlib
import json
import os
from pathlib import Path

from .text import network_guard


def emit(event):
    print(json.dumps(event, ensure_ascii=False), flush=True)


def extract_file(args):
    import pymupdf
    from .document import extract_page, preflight_pdf
    from .ocr import recognise_source
    total_bytes = 0
    with pymupdf.open(args.input) as document:
        if not document.is_pdf or document.needs_pass:
            raise ValueError("El PDF no se puede abrir o necesita contraseña.")
        preflight_pdf(document)
        emit({"event": "prepared", "pages": len(document)})
        for page in document:
            image_path = args.directory / f"page-{page.number}.png"
            image_hash = []

            def ocr_and_store(png, tessdata, threads=1, timeout=60):
                nonlocal total_bytes
                total_bytes += len(png)
                if total_bytes > 256 * 1024**2:
                    raise ValueError("El documento supera el espacio temporal del piloto.")
                descriptor = os.open(image_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(png)
                image_hash.append(hashlib.sha256(png).hexdigest())
                return recognise_source(png, tessdata, threads=threads, timeout=timeout)

            record = extract_page(page, tessdata=args.tessdata, ocr_fn=ocr_and_store)
            if sum(len(channel["text"]) for channel in record["channels"].values()) > 1000000:
                raise ValueError("La página contiene demasiado texto para este piloto.")
            record["image_sha256"] = image_hash[0]
            emit({"event": "page", "page": record})
    emit({"event": "complete"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["extract", "export"])
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--tessdata", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    network_guard()
    if args.operation == "extract":
        from .barcodes import _decoder
        try:
            _decoder()
        except ValueError:
            emit({"event": "error", "message": "Falta el detector local de códigos. Ejecute PREPARAR o reinstale la aplicación."})
            raise SystemExit(2) from None
        extract_file(args)
    else:
        from .export import FAILURE, export_case
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        try:
            report = export_case(payload["pages"], args.directory, args.tessdata,
                                 cover_style=payload.get("cover_style", "white"),
                                 on_progress=lambda done, total: emit({"event": "progress", "done": done, "total": total}))
        except ValueError:
            emit({"event": "error", "message": FAILURE})
            raise SystemExit(2) from None
        emit({"event": "complete", "report": report})


if __name__ == "__main__":
    main()
