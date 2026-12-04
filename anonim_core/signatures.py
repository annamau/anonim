"""Conservative local suggestions for signature graphics in PDF signing areas."""
from itertools import groupby
import math
import re

import pymupdf as fitz


CAPTION = re.compile(r"(?:firma(?:\s+(?:del?|de la)\s+(?:solicitante|interesad[oa]|representante|titular|cliente))?|signatura|signature|fdo)[. :]*", re.I)
SIGNING_DOCUMENT = re.compile(r"^(?:autorizaci[oó]n|contrato|mandato|poder|declaraci[oó]n responsable)\b", re.I | re.M)


def _near_caption(rect, caption):
    gap = max(caption.y0 - rect.y1, rect.y0 - caption.y1, 0)
    return gap <= 45 and caption.x0 - 20 <= rect.x0 <= caption.x1 + 15


def is_printed_signature_caption(line, caption_boxes):
    if not caption_boxes or not CAPTION.fullmatch(line["text"]):
        return False
    bounds = fitz.Rect(line["rect"])
    center = (bounds.tl + bounds.br) / 2
    return any(center in fitz.Rect(box) for box in caption_boxes)


def _stroke_bounds(items):
    points = []
    for kind, *coords in items:
        if kind == "l":
            points.extend(coords)
        elif kind == "c":
            a, b, c, d = (fitz.Point(pt) for pt in coords)
            # Subdivide once. The two shorter control polygons still enclose
            # the entire curve, without dragging far-away handles into a label.
            points.extend([a, (a+b)/2, (a+b*2+c)/4, (b+c*2+d)/4, (c+d)/2, d])
        else:
            return None
    xs, ys = zip(*points)
    return fitz.Rect(min(xs), min(ys), max(xs), max(ys))


def _graphics(page, captions):
    for path in page.get_cdrawings():
        items = path["items"]
        if (path["type"] == "s" and not path["closePath"] and 0 < path["width"] <= 5
                and path["stroke_opacity"] > 0 and 2 <= len(items) <= 300
                and any(item[0] == "c" for item in items)):
            pad = path["width"] + 1
            rect = _stroke_bounds(items)
            if rect is not None:
                yield rect + (-pad, -pad, pad, pad)
    if captions:
        for image in page.get_image_info():
            rect = fitz.Rect(image["bbox"])
            if any(_near_caption(rect, caption) for caption in captions):
                yield rect


def _scanned_marks(page, captions, text_boxes, raster):
    display = fitz.Matrix(page.rect.width, page.rect.height)
    pixels = fitz.Matrix(*raster.size)
    marks = []
    for caption in captions:
        window = fitz.Rect(caption.x0 - 4, caption.y1 + 2, caption.x0 + 170, caption.y1 + 66)
        window &= page.rect * page.derotation_matrix
        if window.is_empty:
            continue
        crop_box = ((window * page.rotation_matrix / display) * pixels).irect
        with raster.crop(tuple(crop_box)).convert("L") as crop:
            upright = crop.rotate(page.rotation, expand=True)
            ink = upright.point(lambda light: 255 if light < 175 else 0)
            bounds = ink.getbbox()
            if not bounds:
                continue
            left, top, right, bottom = bounds
            if left <= 0 or top <= 0 or right >= ink.width or bottom >= ink.height:
                continue
            longest_run = max((sum(1 for _ in run) for filled, run in groupby(ink.getprojection()[0])
                               if filled), default=0)
            if longest_run < 36 * ink.width / window.width:
                continue
            width, height = right - left, bottom - top
            if height < 12 or not 1.4 * height <= width <= 20 * height:
                continue
            if ink.histogram()[255] > .50 * width * height:
                continue
            to_page = fitz.Rect(0, 0, ink.width, ink.height).torect(window)
            rect = (fitz.Rect(bounds) * to_page + (-2, -2, 2, 2)) * page.rotation_matrix
            shown = (rect & page.rect) / display
            if not any(shown.intersects(word) for word in text_boxes):
                marks.append({"rect": list(shown), "captioned": True,
                              "caption_rect": list(caption * page.rotation_matrix / display)})
    return marks


def find_signature_marks(page, native, raster, ocr):
    """Use printed captions as evidence. Unlabelled pen strokes require selection."""
    channel = native if native["words"] else ocr
    lines = []
    for _, words in groupby(channel["words"], key=lambda w: w["line"]):
        line = list(words)
        if CAPTION.fullmatch(" ".join(w["text"] for w in line)):
            rect = fitz.Rect(line[0]["box"])
            for word in line[1:]:
                rect |= fitz.Rect(word["box"])
            lines.append(rect)
    if not lines and not SIGNING_DOCUMENT.search(native["text"]):
        return []

    display = fitz.Matrix(page.rect.width, page.rect.height)
    captions = [rect * display * page.derotation_matrix for rect in lines[:64]]
    text_boxes = [fitz.Rect(w["box"]) for w in channel["words"]]
    if not native["words"]:
        return _scanned_marks(page, captions, text_boxes, raster)
    pixels = fitz.Matrix(*raster.size)
    marks = []
    for rect in _graphics(page, captions):
        if not (22 <= rect.width <= 250 and 5 <= rect.height <= 95):
            continue
        shown = (rect * page.rotation_matrix & page.rect) / display
        if shown.is_empty or any(shown.intersects(word) for word in text_boxes):
            continue
        # The visible extent rejects blank lines, filled emblems and invisible
        # strokes. Keep the whole graphic for the mask, including light ink.
        pixel_rect = (shown * pixels).irect
        with raster.crop(tuple(pixel_rect)).convert("L") as crop:
            ink = crop.point(lambda light: 255 if light < 200 else 0)
            bounds = ink.getbbox()
            if not bounds or ink.histogram()[255] > .50 * (bounds[2]-bounds[0]) * (bounds[3]-bounds[1]):
                continue
        width, height = bounds[2]-bounds[0], bounds[3]-bounds[1]
        if page.rotation in (90, 270):
            width, height = height, width
        if height < 8 or width < 1.4 * height or width > 20 * height:
            continue
        caption = next((c for c in captions if _near_caption(rect, c)), None)
        mark = {"rect": list(shown), "captioned": caption is not None}
        if caption is not None:
            mark["caption_rect"] = list(caption * page.rotation_matrix / display)
        marks.append(mark)
        if len(marks) >= 64:
            break
    return marks


def signature_fields(record):
    fields = []
    for index, mark in enumerate(record.get("signature_marks", []), 1):
        rect = mark["rect"]
        if (len(rect) != 4 or not all(math.isfinite(x) for x in rect)
                or not 0 <= rect[0] < rect[2] <= 1 or not 0 <= rect[1] < rect[3] <= 1
                or type(mark["captioned"]) is not bool):
            raise ValueError("Invalid signature suggestion")
        fields.append({"rect": list(rect), "category": "OTRO", "source": "visual", "uncertain": True,
                       "selected": mark["captioned"],
                       "value": f"Posible firma (pág. {record['index']+1}, zona {index})",
                       "reason": ("Gráfico junto al campo de firma. Compruebe los límites."
                                  if mark["captioned"] else "Posible trazo manuscrito. Seleccione el área si debe cubrirse.")})
    return fields
