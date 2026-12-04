"""Reduced reproductions from the Anonim Lite release corpus."""
import pytest

from anonim_core.fields import detect_fields
from anonim_core.pipeline import add_suggestions
from tests.pilot.test_fields import assert_field_covers, channel, covered, hit, record


@pytest.mark.parametrize("caption", [
    "Cliente", "Apoderada", "Apoderado", "Arrendadora", "Arrendatario", "Sujeto pasivo",
])
def test_role_label_recognises_person_without_model_support(caption):
    page = record([(caption, .08, .1), ("Ana Varela Pena", .35, .1)])
    fields = detect_fields(page)
    assert_field_covers(page, fields, "PERSONA", ["Ana", "Varela", "Pena"])
    assert all(caption not in field["value"] for field in fields)


def test_lease_name_is_covered_on_an_unlabelled_second_page():
    first = record([("Arrendadora", .08, .1), ("Ana Varela Pena", .35, .1)])
    second = record([("Ana Varela Pena", .35, .1)])
    second["index"] = 1
    add_suggestions([first, second], {})
    assert_field_covers(second, second["regions"], "PERSONA", ["Ana", "Varela", "Pena"])


def test_banking_operation_code_does_not_consume_amount():
    page = record([("Operación", .08, .1), ("TRF-2026-893096", .35, .1),
                   ("Importe", .08, .15), ("215,00 EUR", .35, .15)])
    fields = detect_fields(page)
    assert_field_covers(page, fields, "REFERENCIA", ["TRF-2026-893096"])
    assert all("215,00" not in field["value"] for field in fields)


@pytest.mark.parametrize("value,expected", [("altaOgestoria.example.invalid", True),
                                            ("alta@gestoria.example.invalid", True),
                                            ("informe.pdf", False),
                                            ("Sin notificaciones", False)])
def test_email_caption_supports_bounded_ocr_recovery(value, expected):
    page = record([])
    page["channels"]["ocr"] = channel([("Correo", .08, .1), (value, .35, .1)], "ocr")
    fields = detect_fields(page)
    assert any(field["category"] == "EMAIL" and field["value"] == value for field in fields) == expected


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_rotated_scan_suggestions_use_displayed_coordinates(rotation):
    page = record([])
    page["rotation"] = rotation
    page["channels"]["ocr"] = channel(
        [("Representante", .08, .1), ("Expediente", .08, .16),
         ("Irene Núñez Mora", .35, .1), ("REC-2026-991821", .35, .16)], "ocr")
    for word in page["channels"]["ocr"]["words"]:
        a, b, c, d = word["box"]
        word["box"] = {90: [1-d, a, 1-b, c], 180: [1-c, 1-d, 1-a, 1-b],
                       270: [b, 1-c, d, 1-a]}[rotation]
    fields = detect_fields(page)
    for category, tokens in [("PERSONA", {"Irene", "Núñez", "Mora"}), ("REFERENCIA", {"REC-2026-991821"})]:
        words = [word for word in page["channels"]["ocr"]["words"] if word["text"] in tokens]
        assert any(field["category"] == category and all(covered(field["rect"], word["box"]) for word in words)
                   for field in fields)


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_rotation_that_displays_an_upright_scan_keeps_upright_fields(rotation):
    page = record([])
    page["rotation"] = rotation
    page["channels"]["ocr"] = channel(
        [("Representante", .08, .1), ("Irene Núñez Mora", .35, .1)], "ocr")
    fields = detect_fields(page)
    assert any(field["category"] == "PERSONA" and field["value"] == "Irene Núñez Mora"
               for field in fields)


def test_model_span_crossing_rows_does_not_cover_useful_content():
    email = "taller@example.invalid"
    page = record([("Private email", .08, .1), (email, .08, .12),
                   ("Department", .55, .1), ("Administració i finances", .55, .12)])
    fields = detect_fields(page, hit(page, email + "\nDepartment\nAdministració i finances", "organization"))
    assert_field_covers(page, fields, "EMAIL", [email])
    assert all("finances" not in field["value"] for field in fields)


def test_caption_and_row_useful_value_do_not_seed_person_mask():
    text = "Trámite Aportación de documentación"
    page = record([(text, .08, .1)])
    assert not detect_fields(page, hit(page, "Trámite Aportación", "person"))


def test_lease_clause_heading_stays_visible():
    page = record([("Cláusula quinta", .08, .1), ("Forma y lugar de pago", .35, .1)])
    assert not detect_fields(page, hit(page, "Cláusula", "organization"))


def test_company_with_ordinal_clause_name_remains_covered():
    company = "Cláusula Quinta SL"
    page = record([("Razón social: " + company, .08, .1)])
    fields = detect_fields(page, hit(page, company, "organization"))
    assert_field_covers(page, fields, "EMPRESA", company.split())
