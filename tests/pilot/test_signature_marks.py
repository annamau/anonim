"""Printed captions, ambiguous pen marks and visually similar public controls."""
import io

import pymupdf as fitz
import pytest
from PIL import Image, ImageDraw

from anonim_core.document import extract_page
from anonim_core.pipeline import add_suggestions


def regions(page):
    record = extract_page(page, ocr_fn=lambda *args, **kwargs: ("", []))
    add_suggestions([record], {})
    return [r for r in record["regions"] if r["category"] == "OTRO" and r["source"] == "visual"]


def stroke(page, x=80, y=210):
    shape = page.new_shape()
    shape.draw_bezier((x, y), (x+8, y-32), (x+25, y+21), (x+45, y-5))
    shape.draw_bezier((x+45, y-5), (x+55, y-34), (x+43, y+23), (x+94, y-3))
    shape.finish(closePath=False, width=1.6)
    shape.commit()


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_captioned_signature_covers_ink_in_displayed_coordinates(rotation):
    with fitz.open() as pdf:
        page = pdf.new_page(width=400, height=550)
        page.insert_text((64, 181), "Firma del solicitante")
        stroke(page)
        page.set_rotation(rotation)
        marks = regions(page)
        assert len(marks) == 1 and marks[0]["selected"]
        rect = fitz.Rect(marks[0]["rect"]) * fitz.Matrix(page.rect.width, page.rect.height)
        assert (fitz.Point(80, 210) * page.rotation_matrix) in rect
        assert (fitz.Point(174, 207) * page.rotation_matrix) in rect
        assert (fitz.Point(70, 166) * page.rotation_matrix) not in rect


def test_unlabelled_authorisation_ink_can_be_reviewed():
    with fitz.open() as pdf:
        page = pdf.new_page(width=400, height=550)
        page.insert_text((60, 62), "Autorización")
        stroke(page)
        marks = regions(page)
        assert len(marks) == 1 and not marks[0]["selected"]


def test_cropped_signature_image_under_caption():
    with fitz.open() as pdf:
        page = pdf.new_page(width=400, height=550)
        page.insert_text((64, 170), "Signature")
        signature = Image.new("RGB", (320, 90), "white")
        ImageDraw.Draw(signature).line([(9,72),(47,14),(33,68),(105,45),(97,71),(274,43)], fill="navy", width=4)
        buf=io.BytesIO()
        signature.save(buf, format="PNG")
        page.insert_image(fitz.Rect(65,177,200,215), stream=buf.getvalue())
        assert any(r["selected"] for r in regions(page))


def test_chart_logo_and_empty_signature_line_stay_visible():
    with fitz.open() as pdf:
        page=pdf.new_page(width=400,height=550)
        page.insert_text((45,45),"Contrato de servicios")
        stroke(page,x=240,y=125)
        page.draw_circle((65,100),14,color=(0,0,1),fill=(0,0,1))
        page.insert_text((64,340),"Firma")
        page.draw_line((64,370),(210,370))
        assert not any(r["selected"] for r in regions(page))

def test_scanned_signature_below_ocr_caption_is_selected():
    with fitz.open() as pdf:
        page = pdf.new_page(width=400, height=550)
        page.insert_text((64, 175), "Firma")
        stroke(page)
        raster = page.get_pixmap(dpi=144)
    with fitz.open() as scanned:
        page = scanned.new_page(width=400, height=550)
        page.insert_image(page.rect, stream=raster.tobytes("png"))
        def ocr(*args, **kwargs):
            return "Firma", [{"start": 0, "end": 5, "bbox": [178, 459, 76, 30], "confidence": 97}]
        record = extract_page(page, ocr_fn=ocr)
        add_suggestions([record], {})
        assert any(r["category"] == "OTRO" and r["selected"] for r in record["regions"])


def test_model_keeps_printed_signature_caption_and_covers_the_signer():
    with fitz.open() as pdf:
        page = pdf.new_page(width=400, height=550)
        page.insert_text((64, 170), "Firma")
        stroke(page)
        page.insert_text((64, 295), "Firma")
        record = extract_page(page, ocr_fn=lambda *args, **kwargs: ("", []))
        words = record["channels"]["native"]["words"]
        predictions = [{"start": word["start"], "end": word["end"], "label": "person"}
                       for word in words]
        add_suggestions([record], {0: {"native": predictions}})
        fields = record["regions"]
        visual, = [r for r in fields if r["source"] == "visual"]
        assert visual["selected"]
        people = [r for r in fields if r["category"] == "PERSONA"]
        assert len(people) == 1
        assert people[0]["rect"][1] >= words[1]["box"][1] - .01
