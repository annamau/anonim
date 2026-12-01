"""Exercise a frozen Anonim app's loopback API with a fictional document."""
import argparse
import hashlib
import io
import json
from http.cookiejar import CookieJar
from pathlib import Path
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

import pymupdf
from werkzeug.datastructures import FileStorage
from werkzeug.test import encode_multipart


IDENTIFIER = "12345678Z"
PAGE_COUNT = 2


def fixture_pdf():
    with pymupdf.open() as document:
        page = document.new_page(width=595, height=842)
        for y, line in (
            (60, "PRUEBA DE INSTALACIÓN"),
            (140, "Nombre: ANA DEMO EJEMPLO"),
            (180, f"DNI: {IDENTIFIER}"),
            (280, "Total factura: 120,45 EUR"),
        ):
            page.insert_text((60, y), line, fontsize=18)
        scan = page.get_pixmap(dpi=180, alpha=False).tobytes("png")
        scan_page = document.new_page(width=595, height=842)
        scan_page.insert_image(scan_page.rect, stream=scan)
        return document.tobytes(deflate=True)


def test_installed_application(startup):
    endpoint = urlsplit(startup["url"])
    if not startup["frozen"] or endpoint.scheme != "http" or endpoint.hostname != "127.0.0.1" or not endpoint.port:
        raise RuntimeError("Expected the frozen app to report a loopback URL")
    client = build_opener(ProxyHandler({}), HTTPCookieProcessor(CookieJar()))
    base = f"http://127.0.0.1:{endpoint.port}"

    def request(path, data=None, headers=None):
        with client.open(Request(base + path, data=data, headers=headers or {}), timeout=15) as response:
            return response.read()

    def state_until(expected):
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            state = json.loads(request("/api/status"))
            if state["state"] == expected:
                return state
            if state["state"] in {"failed", "error"}:
                raise RuntimeError(f"App stopped before {expected}: {state.get('error')}")
            time.sleep(0.5)
        raise RuntimeError(f"App did not reach {expected}")

    if b"Anonim" not in request("/"):
        raise RuntimeError("Installed app did not return the Anonim page")
    config = json.loads(request("/api/config"))
    if not config["engines"]["lite"]["available"] or not config["ocr_available"]:
        raise RuntimeError("Lite or Spanish OCR is missing from the installed app")
    headers = {"X-Anonim-Token": config["token"]}
    boundary, body = encode_multipart({
        "pdf": FileStorage(stream=io.BytesIO(fixture_pdf()), filename="prueba-ficticia.pdf"),
        "engine": "lite",
        "threads": "1",
    })
    request("/api/analyze", body, {**headers, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    review = state_until("ready")
    if len(review["pages"]) != PAGE_COUNT:
        raise RuntimeError("The installed app did not analyze both the native and scanned pages")
    payload = {"document_id": review["document_id"], "revision": review["revision"]}
    json_headers = {**headers, "Content-Type": "application/json"}
    for index in range(PAGE_COUNT):
        request(f"/api/page/{index}?{urlencode(payload)}")
        request("/api/review", json.dumps({**payload, "page": index, "ocr_confirmed": True}).encode(), json_headers)
    request("/api/export", json.dumps(payload).encode(), json_headers)
    verified = state_until("verified")
    query = urlencode({"document_id": verified["document_id"], "revision": verified["revision"]})
    downloaded = request(f"/api/download/pdf?{query}")
    text = request(f"/api/download/text?{query}").decode()
    with pymupdf.open(stream=downloaded, filetype="pdf") as output:
        if len(output) != PAGE_COUNT or any(page.get_text().strip() for page in output):
            raise RuntimeError("The downloaded PDF does not match the verified raster-export format")
    if IDENTIFIER in text or "120,45" not in text:
        raise RuntimeError("The export did not remove the fixture DNI or retain the invoice total")
    return {
        "ok": True,
        "frozen": True,
        "engine": "lite",
        "verified_pages": PAGE_COUNT,
        "export_sha256": hashlib.sha256(downloaded).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--startup", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = test_installed_application(json.loads(args.startup.read_text(encoding="utf-8")))
    args.report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Installed app verified and downloaded {result['verified_pages']} pages with Lite.")


if __name__ == "__main__":
    main()
