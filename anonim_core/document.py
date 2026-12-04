"""Exact-offset PDF/OCR channels in normalised displayed-page coordinates."""
import math
import statistics
from pathlib import Path

import pymupdf as fitz
from PIL import Image

from .barcodes import detect_visual_codes
from .ocr import recognise_source, review_status
from .signatures import find_signature_marks


DPI = 200
MAX_PIXELS = 25_000_000


def _check_page(page, max_pixels=MAX_PIXELS, dpi=DPI):
    width, height = page.rect.width, page.rect.height
    if not all(math.isfinite(value) and value > 0 for value in (width, height)):
        raise ValueError("Invalid page dimensions")
    if math.ceil(width * dpi / 72) * math.ceil(height * dpi / 72) > max_pixels:
        raise ValueError("Page exceeds rendered pixel limit")
    # Metadata inspection includes inline images, without rendering/decompressing them.
    for image in page.get_image_info():
        if image["width"] <= 0 or image["height"] <= 0 or image["width"] * image["height"] > max_pixels:
            raise ValueError("Embedded image exceeds pixel limit")


def preflight_pdf(doc, max_pages=50, max_pixels=MAX_PIXELS, dpi=DPI):
    """Reject decompression/render size hazards before any pixmap is requested."""
    if not 0 < doc.page_count <= max_pages:
        raise ValueError(f"PDF must contain between 1 and {max_pages} pages")
    for page in doc:
        _check_page(page, max_pixels, dpi)
    return {"pages": doc.page_count, "dpi": dpi, "max_pixels": max_pixels}


def _normalised_box(rect, width, height):
    result = [rect.x0 / width, rect.y0 / height, rect.x1 / width, rect.y1 / height]
    if not all(math.isfinite(value) for value in result):
        raise ValueError("Non-finite word geometry")
    return [min(1.0, max(0.0, value)) for value in result]


def extract_native(page):
    """Build text from word tokens; each source span is exact, even for repeats."""
    raw = sorted(page.get_text("words", sort=False), key=lambda w: (w[5], w[6], w[7]))
    words, parts, offset, previous, segment = [], [], 0, None, 0
    heights = [word[3] - word[1] for word in raw if word[3] > word[1]]
    gap_limit = max(24, statistics.median(heights) * 2.5) if heights else 24
    for item in raw:
        x0, y0, x1, y1, value, block, line, _ = item[:8]
        if not value:
            continue
        same_line = previous is not None and (block, line) == (previous[5], previous[6])
        if not same_line:
            segment = 0
        elif x0 - previous[2] > gap_limit:
            segment += 1
            same_line = False
        separator = "" if not words else (" " if same_line else "\n")
        parts.append(separator)
        offset += len(separator)
        rect = fitz.Rect(x0, y0, x1, y1) * page.rotation_matrix
        words.append({"text": value, "start": offset, "end": offset + len(value),
                      "box": _normalised_box(rect, page.rect.width, page.rect.height),
                      "confidence": 100.0, "line": f"{block}:{line}:{segment}", "source": "native"})
        parts.append(value)
        offset += len(value)
        previous = item
    return {"text": "".join(parts), "words": words}


def extract_page(page, tessdata=None, ocr_fn=None):
    if page.parent.page_count > 50:
        raise ValueError("PDF exceeds 50 pages")
    _check_page(page)
    native = extract_native(page)
    if ocr_fn is None and (tessdata is None or not (Path(tessdata) / "spa.traineddata").is_file()):
        raise ValueError("Missing local Spanish OCR resource: spa.traineddata")
    pixmap = page.get_pixmap(dpi=DPI, alpha=False)
    text, raw_words = (ocr_fn or recognise_source)(pixmap.tobytes("png"), tessdata, threads=1, timeout=60)
    words = []
    for index, raw in enumerate(raw_words):
        start, end = raw["start"], raw["end"]
        if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= len(text):
            raise ValueError("OCR returned invalid source offsets")
        x, y, width, height = raw["bbox"]
        if width <= 0 or height <= 0 or not all(math.isfinite(v) for v in (x, y, width, height)):
            raise ValueError("OCR returned invalid word geometry")
        line = text.count("\n", 0, start)
        words.append({"text": text[start:end], "start": start, "end": end,
                      "box": _normalised_box(fitz.Rect(x, y, x + width, y + height), pixmap.width, pixmap.height),
                      "confidence": float(raw["confidence"]), "line": str(line), "source": "ocr"})
    ocr = {"text": text, "words": words}
    with Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples) as image:
        visual_codes = detect_visual_codes(image)
        signature_marks = find_signature_marks(page, native, image, ocr)
    return {"index": page.number, "width": page.rect.width, "height": page.rect.height, "rotation": page.rotation,
            "channels": {"native": native, "ocr": ocr},
            "visual_codes": visual_codes, "signature_marks": signature_marks,
            "ocr_review": review_status(text, words)}
