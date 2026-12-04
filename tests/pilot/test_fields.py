"""Synthetic complete-field and displayed-coordinate pilot regressions."""
import io

import fitz
import pytest
from PIL import Image

from anonim_core.document import extract_native, extract_page, preflight_pdf
from anonim_core.fields import detect_fields


def channel(lines, source="native"):
    words, parts, offset = [], [], 0
    for index, (value, x, y) in enumerate(lines):
        if parts:
            parts.append("\n")
            offset += 1
        cursor = x
        for token in value.split():
            if parts and parts[-1] != "\n" and cursor != x:
                parts.append(" ")
                offset += 1
            width = len(token) * .007
            words.append({"text": token, "start": offset, "end": offset + len(token),
                          "box": [cursor, y, cursor + width, y + .014],
                          "confidence": 99.0, "line": str(index), "source": source})
            parts.append(token)
            offset += len(token)
            cursor += width + .004
    return {"text": "".join(parts), "words": words}


def record(lines, ocr=False):
    native = channel(lines)
    return {"index": 0, "width": 600, "height": 800,
            "channels": {"native": native, "ocr": channel(lines, "ocr") if ocr else {"text": "", "words": []}},
            "ocr_review": {"required": True}}


def hit(record, needle, label):
    text = record["channels"]["native"]["text"]
    start = text.index(needle)
    return {"native": [{"start": start, "end": start + len(needle), "label": label, "confidence": .94}]}


def covered(rect, box):
    return all((rect[i] <= box[i] + 1e-6 if i < 2 else rect[i] >= box[i] - 1e-6) for i in range(4))


def assert_field_covers(rec, fields, category, tokens):
    required = [w for w in rec["channels"]["native"]["words"] if w["text"] in tokens]
    assert len(required) == len(tokens)
    assert any(f["category"] == category and all(covered(f["rect"], w["box"]) for w in required) for f in fields)


def test_street_floor_door_postcode_stay_in_column_and_preserve_facts():
    rec = record([("Domicilio: Calle del Abedul 31", .08, .20),
                  ("Escalera 2, planta 4, puerta C", .08, .222),
                  ("28690 Villa Serena", .08, .244),
                  ("Fecha: 12/08/2026", .65, .20),
                  ("Importe: 940,15 EUR", .65, .222),
                  ("Conforme al articulo 12 de la ley", .08, .275)])
    fields = detect_fields(rec)
    assert_field_covers(rec, fields, "DIRECCION", ["Calle", "Abedul", "31", "Escalera", "planta", "puerta", "28690", "Villa", "Serena"])
    controls = [w for w in rec["channels"]["native"]["words"] if w["text"] in {"12/08/2026", "940,15", "Conforme"}]
    assert all(not covered(f["rect"], w["box"]) for f in fields for w in controls)
    assert all(f["rect"][3] - f["rect"][1] <= .12 for f in fields)


def test_horizontal_label_value_and_neighbor_labels():
    rec = record([("NIF:", .08, .10), ("Q5726408F", .30, .10),
                  ("Fecha:", .60, .10), ("05/09/2026", .72, .10),
                  ("NSS:", .08, .15), ("28 / 65837129 / 44", .30, .15),
                  ("Cuenta:", .08, .20), ("**** 3702", .30, .20)])
    fields = detect_fields(rec)
    assert_field_covers(rec, fields, "DNI_NIF", ["Q5726408F"])
    assert_field_covers(rec, fields, "NSS", ["28", "/", "65837129", "/", "44"])
    assert_field_covers(rec, fields, "CUENTA", ["****", "3702"])
    assert all("05/09/2026" not in f["value"] for f in fields)


def test_payroll_company_does_not_consume_adjacent_employee_heading():
    rec = record([("Empresa", .08, .10), ("Persona trabajadora", .55, .10),
                  ("Razón social: Talleres Tejada SL", .08, .125),
                  ("Nombre y apellidos: Ana Pena Vidal", .55, .125)])
    fields = detect_fields(rec, hit(rec, "Empresa\nPersona", "organization"))
    heading = [word for word in rec["channels"]["native"]["words"] if word["line"] == "1"]
    assert all(not covered(field["rect"], word["box"]) for field in fields for word in heading)
    assert_field_covers(rec, fields, "EMPRESA", ["Talleres", "Tejada", "SL"])
    assert_field_covers(rec, fields, "PERSONA", ["Ana", "Pena", "Vidal"])


@pytest.mark.parametrize("label", ["Codigo Seguro Verificacion", "CSV", "CEA", "Codigo de notificacion", "Remesa", "Certificado"])
def test_full_code_with_separators(label):
    rec = record([(label + ": 7GH2 - 83KP / 2TR9", .08, .10), ("Fecha: 08/11/2026", .08, .14)])
    fields = detect_fields(rec)
    assert_field_covers(rec, fields, "CODIGO", ["7GH2", "-", "83KP", "/", "2TR9"])
    assert all("08/11/2026" not in f["value"] for f in fields)


def test_model_person_and_company_expand_wrapped_field_only():
    rec = record([("Dona INES VEGA", .08, .10), ("SALCEDO RIVAS", .08, .122),
                  ("Fecha: 09/04/2026", .08, .15),
                  ("Razon social: TALLERES DEL LAGO", .08, .22), ("DEL NORTE SL", .08, .242),
                  ("AGENCIA ESTATAL DE ADMINISTRACION", .08, .40), ("TRIBUTARIA", .08, .422)])
    fields = detect_fields(rec, hit(rec, "INES", "person"))
    assert_field_covers(rec, fields, "PERSONA", ["INES", "VEGA", "SALCEDO", "RIVAS"])
    assert_field_covers(rec, fields, "EMPRESA", ["TALLERES", "LAGO", "NORTE", "SL"])
    assert all("AGENCIA" not in f["value"] and "09/04/2026" not in f["value"] for f in fields)


def test_public_authority_person_false_positive_is_not_whole_heading():
    rec = record([("DIRECCION GENERAL DE RECAUDACION", .08, .10), ("Fecha: 10/06/2026", .08, .14)])
    fields = detect_fields(rec, hit(rec, "DIRECCION", "person"))
    assert all("GENERAL DE RECAUDACION" not in f["value"] for f in fields)


@pytest.mark.parametrize("caption", ["Referencia del expediente", "Referencia de registro",
                                     "Referencia de transferencia", "Referencia para el escrito de contestación"])
def test_reference_caption_is_not_a_company_and_its_value_remains_suggested(caption):
    reference = "IVA-DEMO-2026-3T-00421"
    rec = record([(caption, .08, .10), (reference, .08, .125)])
    fields = detect_fields(rec, hit(rec, "Referencia", "organization"))
    assert not any(field["category"] == "EMPRESA" for field in fields)
    assert_field_covers(rec, fields, "REFERENCIA", [reference])


def test_native_ocr_duplicates_merge_and_retain_review_flag():
    rec = record([("DNI: 73164285M", .08, .10)], ocr=True)
    fields = [f for f in detect_fields(rec) if f["category"] == "DNI_NIF"]
    assert len(fields) == 1
    assert fields[0]["uncertain"] is True
    assert "ocr" in fields[0]["source"]


@pytest.mark.parametrize("rotation", [0, 90, 270])
def test_native_coordinates_use_display_with_cropbox(rotation):
    doc = fitz.open()
    page = doc.new_page(width=620, height=820)
    page.insert_text((130, 180), "Calle Abedul 31", fontsize=14)
    page.set_cropbox(fitz.Rect(70, 100, 570, 760))
    page.set_rotation(rotation)
    native = extract_native(page)
    assert native["text"] == "Calle Abedul 31"
    for word, raw in zip(native["words"], page.get_text("words")):
        expected = fitz.Rect(raw[:4]) * page.rotation_matrix
        expected = [expected.x0 / page.rect.width, expected.y0 / page.rect.height,
                    expected.x1 / page.rect.width, expected.y1 / page.rect.height]
        assert word["box"] == pytest.approx(expected)
        assert native["text"][word["start"]:word["end"]] == word["text"]
        assert all(0 <= v <= 1 for v in word["box"])
    # Independently inspect the displayed raster: each word region contains ink.
    pix = page.get_pixmap(dpi=90, alpha=False)
    raster = Image.open(io.BytesIO(pix.tobytes("png"))).convert("L")
    for word in native["words"]:
        box = [round(word["box"][i] * (raster.width if i % 2 == 0 else raster.height)) for i in range(4)]
        assert raster.crop(box).getextrema()[0] < 100


def test_native_source_offsets_and_column_line_groups():
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((40, 70), "NIF: Q5726408F")
    page.insert_text((350, 70), "Fecha: 11/11/2026")
    native = extract_native(page)
    assert all(native["text"][w["start"]:w["end"]] == w["text"] for w in native["words"])
    left = next(w for w in native["words"] if w["text"] == "NIF:")
    right = next(w for w in native["words"] if w["text"] == "Fecha:")
    assert left["line"] != right["line"]


def test_injected_ocr_pixel_boxes_are_normalized_display_coordinates():
    doc = fitz.open()
    page = doc.new_page(width=300, height=500)
    page.set_rotation(90)
    def fake(png, tessdata, threads=1, timeout=60):
        im = Image.open(io.BytesIO(png))
        return "73164285M", [{"start": 0, "end": 9, "bbox": [im.width / 4, im.height / 5, im.width / 2, im.height / 10], "confidence": 97}]
    rec = extract_page(page, ocr_fn=fake)
    assert rec["width"] == 500 and rec["height"] == 300
    assert rec["channels"]["ocr"]["words"][0]["box"] == pytest.approx([.25, .2, .75, .3])
    assert rec["ocr_review"]["required"] is True


def test_preflight_rejects_page_count_and_page_pixels():
    doc = fitz.open()
    for _ in range(51):
        doc.new_page(width=50, height=50)
    with pytest.raises(ValueError, match="50|pages"):
        preflight_pdf(doc)
    huge = fitz.open()
    huge.new_page(width=5000, height=5000)
    with pytest.raises(ValueError, match="pixel"):
        preflight_pdf(huge)


def test_preflight_rejects_oversize_embedded_image():
    doc = fitz.open()
    page = doc.new_page(width=100, height=100)
    image = Image.new("RGB", (5100, 5000), "white")
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    page.insert_image(fitz.Rect(0, 0, 100, 100), stream=stream.getvalue())
    with pytest.raises(ValueError, match="image|pixel"):
        preflight_pdf(doc)


@pytest.mark.parametrize("label,category,value", [("national_id_number", "DNI_NIF", "73164285M"), ("account_number", "CUENTA", "****3702"), ("government_id", "DNI_NIF", "X4716293R"), ("postal_code", "DIRECCION", "28690")])
def test_actual_worker_labels_have_contract_categories(label, category, value):
    rec = record([(value, .08, .10)])
    assert detect_fields(rec, hit(rec, value, label))[0]["category"] == category


def test_same_line_street_stops_at_new_field_with_unicode_offsets():
    rec = record([("Domicilio: Calle Oﬁcina 8 NIF: Q5726408F Fecha: 06/03/2026", .08, .10)])
    fields = detect_fields(rec)
    addresses = [f for f in fields if f["category"] == "DIRECCION"]
    assert addresses and all("NIF" not in f["value"] and "Fecha" not in f["value"] for f in addresses)
    assert_field_covers(rec, fields, "DIRECCION", ["Calle", "Oﬁcina", "8"])


def test_code_stops_before_sentence_and_model_person_preserves_legal_prose():
    rec = record([("Expediente: ZA-2026/731 se comunica la resolucion", .08, .10),
                  ("La interesada Ines Vega presenta este recurso", .08, .20)])
    fields = detect_fields(rec, hit(rec, "Ines Vega", "person"))
    assert any(f["category"] == "REFERENCIA" and f["value"] == "ZA-2026/731" for f in fields)
    assert all("se comunica" not in f["value"] and "presenta este recurso" not in f["value"] for f in fields)


def test_all_letter_csv_is_a_valid_identifier():
    rec = record([("CSV: AZQW - RTYU / PLKM", .08, .10)])
    assert_field_covers(rec, detect_fields(rec), "CODIGO", ["AZQW", "-", "RTYU", "/", "PLKM"])


@pytest.mark.parametrize("label", ["MISC", "misc"])
def test_spacy_misc_law_citation_is_not_a_sensitive_field(label):
    rec = record([("Ley 14/2024 Articulo 8", .08, .10),
                  ("DNI: 73164285M", .08, .15)])
    fields = detect_fields(rec, hit(rec, "Ley 14/2024 Articulo 8", label))
    assert all("Ley" not in field["value"] for field in fields)
    assert any(field["category"] == "DNI_NIF" for field in fields)


def test_explicit_other_category_remains_reviewable():
    rec = record([("Clave interna reservada", .08, .10)])
    fields = detect_fields(rec, hit(rec, "Clave interna reservada", "OTRO"))
    assert len(fields) == 1 and fields[0]["category"] == "OTRO"


def test_model_keeps_nif_caption_next_to_private_number():
    rec = record([("NIF: 87654321X", .08, .20)])
    fields = detect_fields(rec, hit(rec, "NIF:", "organization"))
    assert_field_covers(rec, fields, "DNI_NIF", ["87654321X"])
    caption = rec["channels"]["native"]["words"][0]["box"]
    assert not any(covered(field["rect"], caption) for field in fields)
