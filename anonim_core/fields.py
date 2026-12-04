"""Assistive complete-field suggestions; all geometry stays reviewable and bounded."""
import math
import re

from .text import rule_spans, fold_accents as _fold
from .administrative import detect_administrative, model_value_allowed, reference_value
from .barcodes import MAX_CODES
from .signatures import is_printed_signature_caption, signature_fields
from .legal_context import public_legal_span, legal_recipient_span
from .spanish_geography import postal_province_span


CATEGORIES = {"PERSONA", "EMPRESA", "DNI_NIF", "DIRECCION", "NSS", "CUENTA", "REFERENCIA", "CODIGO", "EMAIL", "TELEFONO", "OTRO"}
ALIASES = {
    "person": "PERSONA", "per": "PERSONA", "person_name": "PERSONA", "name": "PERSONA", "full_name": "PERSONA",
    "organization": "EMPRESA", "organisation": "EMPRESA", "org": "EMPRESA", "company": "EMPRESA", "company_name": "EMPRESA",
    "address": "DIRECCION", "street_address": "DIRECCION", "postal_address": "DIRECCION", "location": "DIRECCION", "loc": "DIRECCION",
    "tax_or_national_id": "DNI_NIF", "national_id": "DNI_NIF", "tax_id": "DNI_NIF", "dni": "DNI_NIF", "nif": "DNI_NIF", "nie": "DNI_NIF",
    "national_id_number": "DNI_NIF", "government_id": "DNI_NIF", "account_number": "CUENTA",
    "city": "DIRECCION", "postal_code": "DIRECCION", "state_or_region": "DIRECCION",
    "social_security_id": "NSS", "social_security_number": "NSS", "iban": "CUENTA", "bank_account": "CUENTA", "bank_account_number": "CUENTA",
    "cadastral_reference": "REFERENCIA", "case_reference": "REFERENCIA", "reference": "REFERENCIA", "verification_code": "CODIGO",
    "email": "EMAIL", "email_address": "EMAIL", "phone": "TELEFONO", "phone_number": "TELEFONO", "telephone": "TELEFONO",
}
LABELS = [
    ("CODIGO", r"CODIGO\s+SEGURO\s+(?:DE\s+)?VERIFICACION|CODIGO\s+(?:DE\s+)?(?:VERIFICACION|NOTIFICACION|REMESA|CERTIFICADO)|C?CSV|CEA|HUELLA|REMESA|CERTIFICADO"),
    ("REFERENCIA", r"REFERENCIA\s+(?:CATASTRAL|DEL\s+EXPEDIENTE|DE\s+(?:REGISTRO|TRANSFERENCIA)|PARA\s+EL\s+ESCRITO\s+DE\s+CONTESTACION)"
                   r"|REF\.?\s*CATASTRAL|NUMERO\s+DE\s+EXPEDIENTE|NUMERO\s+DE\s+DOCUMENTO|CLAVE\s+DE\s+LIQUIDACION|EXPEDIENTE|REFERENCIA|DOCUMENTO|IDENTIFICACION|OPERACION"),
    ("NSS", r"NUMERO\s+DE\s+AFILIACION|N[.º°O]*\s*(?:DE\s+)?AFILIACION|SEGURIDAD\s+SOCIAL\s+N[.º°O]*|NSS|NAF"),
    ("DNI_NIF", r"DNI\s*/\s*NIF|NIF\s*/\s*NIE|DNI|NIF|NIE|CIF"),
    ("CUENTA", r"NUMERO\s+DE\s+CUENTA|CUENTA\s+BANCARIA|DATOS\s+BANCARIOS|IBAN|CCC|CUENTA"),
    ("EMPRESA", r"RAZON\s+SOCIAL|DENOMINACION\s+SOCIAL|NOMBRE\s+DE\s+LA\s+EMPRESA|EMPRESA"),
    ("PERSONA", r"NOMBRE\s+Y\s+APELLIDOS|APELLIDOS\s+Y\s+NOMBRE|PERSONA\s+TRABAJADORA|NOMBRE(?:\s+COMPLETO)?|APELLIDOS|TITULAR|INTERESAD[OA]|DESTINATARI[OA]|REPRESENTANTE|SOLICITANTE|CONTRIBUYENTE"
                r"|CLIENTE|APODERAD[OA]|ARRENDADOR(?:A)?|ARRENDATARI[OA]|SUJETO\s+PASIVO"),
    ("DIRECCION", r"DOMICILIO(?:\s+(?:FISCAL|SOCIAL|DE\s+NOTIFICACIONES))?|DIRECCION(?:\s+POSTAL)?"),
    ("EMAIL", r"CORREO(?:\s+ELECTRONICO)?|E-?MAIL"),
    ("TELEFONO", r"TELEFONO|MOVIL|TEL[.]?"),
]
LABEL_RE = re.compile(r"(?<!\w)(?:" + "|".join(f"(?P<L{i}>{pattern})" for i, (_, pattern) in enumerate(LABELS)) + r")(?!\w)\s*[:=]?\s*", re.I)
STREET = re.compile(r"(?<!\w)(?:CALLE|C/|C\.|CL\.?|AVENIDA|AVDA\.?|AV\.|PLAZA|PZA\.?|PASEO|PSO\.?|CAMINO|CARRETERA|CTRA\.?|URBANIZACION|URB\.?|POLIGONO|RONDA|TRAVESIA|GLORIETA|PARTIDA)\s+", re.I)
PUBLIC = re.compile(r"\b(?:AGENCIA\s+(?:ESTATAL|TRIBUTARIA)|TESORERIA\s+GENERAL|SEGURIDAD\s+SOCIAL|DIRECCION\s+GENERAL|MINISTERIO|CONSEJERIA|AYUNTAMIENTO|JUZGADO|TRIBUNAL|ADMINISTRACION\s+PUBLICA|COMUNIDAD\s+AUTONOMA|SERVICIO\s+PUBLICO)\b")
FACT = re.compile(r"\b(?:FECHA|IMPORTE|TOTAL|BASE\s+IMPONIBLE|CUOTA|INTERESES|ARTICULO|CONFORME|FUNDAMENTOS|RESUELVE|ACUERDO|LEY|REAL\s+DECRETO|RECURSO|PLAZO|PERIODO|DEVENGO|PAGINA)\b|\d{1,2}\s*[/.-]\s*\d{1,2}\s*[/.-]\s*\d{2,4}|\d+[.,]\d{2}\s*(?:EUR|EUROS|€)", re.I)
NAME_STOP = re.compile(r"\b(?:CON\s+(?:DNI|NIF|NIE|DOMICILIO)|EN\s+CALIDAD|A\s+EFECTOS|EXPONE|SOLICITA|MANIFIESTA|REPRESENTAD[OA]|DOMICILIO|FECHA|IMPORTE)\b", re.I)
FLOOR = re.compile(r"\b(?:ESCALERA|ESC\.?|PLANTA|PISO|PUERTA|PTA\.?|BLOQUE|BLQ\.?|PORTAL|BAJO|BAJA|ENTRESUELO|ATICO|DUPLICADO|KM)\b|\d+\s*[ºª°]", re.I)
SECTION_HEADING = re.compile(r"^(?:DATOS\s+(?:DEL?|DE\s+LA)|INFORMACION\s+(?:SOBRE|DEL?)|DOCUMENTACION|ADVERTENCIAS|PROCEDIMIENTO)\b", re.I)
CODE = re.compile(r"^[A-Z0-9*][A-Z0-9\s*./_-]*$", re.I)
EMAIL_VALUE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
OCR_EMAIL_VALUE = re.compile(r"[\w.+-]+[O0][\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}")


def _key(value):
    return re.sub(r"[^A-Z0-9]", "", _fold(value))


def _rect(words):
    return [min(w["box"][0] for w in words), min(w["box"][1] for w in words),
            max(w["box"][2] for w in words), max(w["box"][3] for w in words)]


def _rotate_box(box, rotation):
    a, b, c, d = box
    if rotation == 90:
        return [1 - d, a, 1 - b, c]
    if rotation == 180:
        return [1 - c, 1 - d, 1 - a, 1 - b]
    if rotation == 270:
        return [b, 1 - c, d, 1 - a]
    return list(box)


def _reading_rotation(channels, declared):
    if not declared:
        return 0
    upright, turned = 0, 0
    for channel in channels.values():
        words = channel["words"]
        for before, after in zip(words, words[1:]):
            if before["line"] != after["line"]:
                continue
            a, b = before["box"], after["box"]
            dx = b[0] + b[2] - a[0] - a[2]
            dy = b[1] + b[3] - a[1] - a[3]
            if dx > abs(dy):
                upright += 1
            elif dx or dy:
                turned += 1
    # A PDF rotation can already have made vertical source text upright.
    return 0 if upright > turned else declared


def _lines(channel):
    grouped = {}
    for word in channel["words"]:
        if not 0 <= word["start"] < word["end"] <= len(channel["text"]):
            raise ValueError("Invalid channel source offsets")
        if channel["text"][word["start"]:word["end"]] != word["text"]:
            raise ValueError("Word text does not match channel source offsets")
        if len(word["box"]) != 4 or not all(math.isfinite(v) and 0 <= v <= 1 for v in word["box"]):
            raise ValueError("Invalid normalised word geometry")
        grouped.setdefault(word["line"], []).append(word)
    result = []
    for words in grouped.values():
        words.sort(key=lambda w: w["start"])
        text = channel["text"][words[0]["start"]:words[-1]["end"]]
        folded, offsets = [], []
        for position, char in enumerate(text):
            component = _fold(char)
            folded.append(component)
            offsets.extend([position] * len(component))
        result.append({"text": text, "fold": "".join(folded), "offsets": offsets, "words": words, "rect": _rect(words), "start": words[0]["start"]})
    return sorted(result, key=lambda line: line["start"])


def _slice(line, start, end=None):
    """Map folded matches back before selecting source words (ligatures expand)."""
    offsets = line["offsets"]
    end = len(offsets) if end is None else min(end, len(offsets))
    start = offsets[start] if start < len(offsets) else len(line["text"])
    end = offsets[end - 1] + 1 if end else 0
    return [w for w in line["words"] if w["end"] > line["start"] + start and w["start"] < line["start"] + end]


def _nearby(line, lines, right=False):
    box = line["rect"]
    if right:
        return sorted([other for other in lines if other is not line and abs(other["rect"][1] - box[1]) < .009
                       and other["rect"][0] >= box[2] - .005], key=lambda other: other["rect"][0])
    # Aligned local lines only; a neighbouring column may share the same baseline.
    return sorted([other for other in lines if other is not line and other["rect"][1] > box[1] + .004
                   and abs(other["rect"][0] - box[0]) <= .045], key=lambda other: other["rect"][1])


def _has_label(line):
    return LABEL_RE.search(line["fold"]) is not None


def _value_words(line, start=0, end=None):
    value = line["fold"][start:end]
    stops = [match.start() for match in (FACT.search(value), LABEL_RE.search(value)) if match]
    if stops:
        end = start + min(stops)
    return [w for w in _slice(line, start, end) if w["text"].strip(" :;=,")]


def _name_like(value):
    folded = _fold(value)
    return (not FACT.search(folded) and not PUBLIC.search(folded) and not re.search(r"\b(?:ADMINISTRACION|DELEGACION)\b", folded) and not re.search(r"\d", folded)
            and len(value.split()) <= 12 and bool(re.search(r"[A-Z]", folded))
            and all(token[0].isupper() or _fold(token) in {"DE", "DEL", "LA", "LAS", "LOS", "Y", "E", "DA", "DOS", "VAN", "VON"}
                    for token in re.findall(r"[^\W\d_]+", value, re.UNICODE)))


def _identifier_words(words):
    """A prose sentence after a code is not part of the identifier."""
    result = []
    for index, word in enumerate(words):
        if SECTION_HEADING.search(_fold(" ".join(w["text"] for w in words[index:index + 4]))):
            break
        token = word["text"].strip(" :;,")
        if not token or not (CODE.fullmatch(_fold(token)) or re.fullmatch(r"[./_-]+", token)):
            break
        if token.isalpha() and not token.isupper():
            break
        if token.isalpha() and result and not result[-1]["text"].rstrip().endswith(("-", "/", "_")):
            break
        result.append(word)
    while result and not _key(result[-1]["text"]):
        result.pop()
    return result


def _continuation(line, lines, category, initial_words):
    words, last = list(initial_words), line
    for other in _nearby(line, lines):
        box, previous = other["rect"], last["rect"]
        if box[1] - previous[3] > .024 or box[3] - line["rect"][1] > .12:
            break
        if _has_label(other) or FACT.search(other["fold"]) or PUBLIC.search(other["fold"]):
            break
        text = other["fold"]
        if category == "DIRECCION":
            plausible = bool(FLOOR.search(text) or re.search(r"\b\d{5}\b", text) or STREET.search(text)
                             or (re.search(r"\b\d{1,4}\b", text) and len(text) < 100)
                             or (re.search(r"\b\d{5}\b", last["fold"]) and _name_like(text)))
        elif category in {"PERSONA", "EMPRESA"}:
            plausible = _name_like(text) and (other["text"].isupper() or category == "EMPRESA")
        else:
            continuation = _identifier_words(other["words"])
            plausible = bool(continuation and len(continuation) == len(other["words"]) and len(_key(text)) >= 4
                             and (re.search(r"\d", text) or (category == "CODIGO"
                                  and (last["text"].rstrip().endswith(("-", "/", "_"))
                                       or re.search(r"[-/_]", text)))))
        if not plausible:
            break
        words.extend(other["words"])
        last = other
        if category == "DIRECCION" and re.search(r"\b\d{5}\b", text):
            # A following locality is accepted, but subsequent legal prose is not.
            continue
    return words


def _add(output, words, category, reason, source, uncertain=False):
    if not words:
        return
    rect = _rect(words)
    if rect[3] - rect[1] > .120001 or rect[2] <= rect[0] or rect[3] <= rect[1]:
        return
    value = " ".join(w["text"] for w in sorted(words, key=lambda w: w["start"]))
    if category == "EMPRESA" and PUBLIC.search(_fold(value)):
        return
    field = {"rect": rect, "category": category, "value": value, "reason": reason,
             "uncertain": bool(uncertain or source == "ocr"), "source": source}
    output.append(field)
    return field


def _labelled(lines, output, source):
    for line in lines:
        matches = list(LABEL_RE.finditer(line["fold"]))
        for index, match in enumerate(matches):
            category = LABELS[int(match.lastgroup[1:])][0]
            if category == "DIRECCION" and PUBLIC.search(line["fold"]):
                continue
            end = matches[index + 1].start() if index + 1 < len(matches) else len(line["fold"])
            words = _value_words(line, match.end(), end)
            value_line = line
            if not words:
                candidates = _nearby(line, lines, right=True)
                if not candidates:
                    candidates = _nearby(line, lines)
                if candidates:
                    candidate = candidates[0]
                    if not _has_label(candidate) and not FACT.search(candidate["fold"]) and candidate["rect"][1] - line["rect"][3] <= .03:
                        words, value_line = _value_words(candidate), candidate
            if not words:
                continue
            value = " ".join(w["text"] for w in words)
            if category == "EMAIL" and not (EMAIL_VALUE.fullmatch(value)
                                           or (source == "ocr" and OCR_EMAIL_VALUE.fullmatch(value))):
                continue
            if category in {"PERSONA", "EMPRESA"}:
                stop = NAME_STOP.search(_fold(value))
                if stop:
                    words = words[:len(value[:stop.start()].split())]
                # A visible delimiter or a standalone caption supports mixed
                # case names. An incidental 'titular' in prose does not.
                explicit = bool(re.search(r"[:=]", match.group()) or not (
                    line["fold"][:match.start()].strip() or line["fold"][match.end():].strip()))
                value = " ".join(w["text"] for w in words)
                if not words or not (_name_like(value) or (explicit and _name_like(value.title()))):
                    continue
            if category in {"CODIGO", "REFERENCIA", "NSS", "CUENTA", "DNI_NIF"}:
                words = _identifier_words(words)
                value = " ".join(w["text"] for w in words)
                if not value or (category != "CODIGO" and not any(c.isdigit() for c in value)):
                    continue
                if match[0].rstrip(" :=") == "OPERACION" and not reference_value(value):
                    continue
            if category in {"PERSONA", "EMPRESA", "DIRECCION", "CODIGO", "REFERENCIA", "NSS", "CUENTA"}:
                words = _continuation(value_line, lines, category, words)
            _add(output, words, category, "Campo etiquetado completo; revisar limites", source)


def _model_fields(channel, lines, predictions, output, source, channels=None, signature_captions=()):
    for prediction in predictions:
        label = prediction.get("label", "")
        # spaCy MISC includes laws, headings and dates; it is not a PII category.
        if label.lower() == "misc":
            continue
        category = label.upper() if label.upper() in CATEGORIES else ALIASES.get(label.lower(), "OTRO")
        start, end = prediction["start"], prediction["end"]
        if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= len(channel["text"]):
            raise ValueError("Model returned invalid source offsets")
        if category == "PERSONA":
            recipient = legal_recipient_span(channel["text"], start, end)
            if recipient:
                start, end = recipient
        words = [w for w in channel["words"] if w["end"] > start and w["start"] < end]
        related = [line for line in lines if any(w in line["words"] for w in words)]
        if not words:
            continue
        # A model span can bridge separated PDF blocks or adjacent form rows.
        # The independent labelled and format rules still cover valid values.
        if category in {"PERSONA", "EMPRESA", "DIRECCION"} and any(
                abs(right["rect"][0] - left["rect"][0]) > .045
                or right["rect"][1] <= left["rect"][1]
                or right["rect"][1] - left["rect"][3] > .024
                for left, right in zip(related, related[1:])):
            continue
        if category == "EMPRESA" and postal_province_span(channel, words, output, source, STREET, channels):
            continue
        if public_legal_span(channel["text"], start, end, category):
            continue
        if (category in {"PERSONA", "EMPRESA"} and len(related) == 1
                and is_printed_signature_caption(related[0], signature_captions)):
            continue
        # Native extraction and OCR group adjacent table captions differently.
        caption = LABEL_RE.fullmatch(_fold(" ".join(word["text"] for word in words)))
        if (category in {"PERSONA", "EMPRESA", "DIRECCION"} and related
                and all(not LABEL_RE.sub("", line["fold"]).strip() for line in related)):
            continue
        # A caption sharing a line with other text needs a matching identifier.
        if (category in {"PERSONA", "EMPRESA", "DIRECCION"} and caption
                and LABELS[int(caption.lastgroup[1:])][0] in {"REFERENCIA", "DNI_NIF"}):
            following = [word for word in channel["words"]
                         if word["start"] >= words[-1]["end"] and word["line"] == words[-1]["line"]]
            if following:
                token = following[0]["text"].strip(" :;=,")
                kind = LABELS[int(caption.lastgroup[1:])][0]
                if ((kind == "REFERENCIA" and reference_value(token))
                        or (kind == "DNI_NIF" and model_value_allowed(kind, token, related))):
                    continue
        if category in {"PERSONA", "EMPRESA", "DIRECCION"} and any(
                line["start"] + line["offsets"][match.start()] <= start
                and end <= line["start"] + line["offsets"][match.end()-1] + 1
                for line in related for match in PUBLIC.finditer(line["fold"])):
            continue
        original_words = words
        if len(related) == 1:
            line = related[0]
            if category in {"PERSONA", "EMPRESA"} and _name_like(line["text"]):
                expanded = _continuation(line, lines, category, _value_words(line))
                if all(word in expanded for word in original_words):
                    words = expanded
            elif category == "DIRECCION":
                street = STREET.search(line["fold"])
                if street:
                    words = _continuation(line, lines, category, _value_words(line, street.start()))
        if not model_value_allowed(category, channel["text"][start:end], related):
            if category in {"DNI_NIF", "NSS", "CUENTA"} and reference_value(channel["text"][start:end]):
                category = "REFERENCIA"
            else:
                continue
        if category == "DIRECCION" and not model_value_allowed(category, " ".join(w["text"] for w in words), related):
            continue
        if words and public_legal_span(channel["text"], min(w["start"] for w in words),
                                       max(w["end"] for w in words), category):
            if (category not in {"PERSONA", "EMPRESA"} or words == original_words
                    or public_legal_span(channel["text"], original_words[0]["start"], original_words[-1]["end"], category)):
                continue
            words = original_words
        field = _add(output, words, category, "Sugerencia del modelo ampliada al campo plausible", source,
                     prediction.get("confidence", 1) < .8)
        if field is not None and prediction.get("provider") == "presidio" and isinstance(prediction.get("check"), dict):
            field["checks"] = [dict(prediction["check"], source=source, provider="Presidio")]


def _merge(fields):
    result = []
    for field in sorted(fields, key=lambda f: ((f["rect"][3] - f["rect"][1]) * (f["rect"][2] - f["rect"][0])), reverse=True):
        a = field["rect"]
        for existing in result:
            if field["category"] != existing["category"]:
                continue
            b = existing["rect"]
            intersection = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
            area = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
            key, other = _key(field["value"]), _key(existing["value"])
            if area and intersection / area >= .8 and key and (key in other or other in key):
                union = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                if union[3] - union[1] <= .120001:
                    existing["rect"] = union
                    existing["uncertain"] |= field["uncertain"]
                    for check in field.get("checks", []):
                        if check not in existing.setdefault("checks", []):
                            existing["checks"].append(check)
                    existing["source"] = "+".join(sorted(set(existing["source"].split("+") + field["source"].split("+"))))
                    break
        else:
            result.append(field)
    for field in result:
        checks = field.get("checks", [])
        if checks:
            if any(c.get("passed") is False for c in checks):
                summary = "Presidio: el control no coincide; revise el OCR y el original."
                field["uncertain"] = True
            elif any(c.get("passed") is not True for c in checks):
                summary = "Presidio: control no verificable; comprobación visual obligatoria."
                field["uncertain"] = True
            else:
                summary = "Presidio: el control formal coincide; confirme el dato con la imagen."
            field["check_summary"] = summary
            field["reason"] += ". " + summary
    return result


def detect_fields(record, predictions=None):
    """Return complete editable suggestions; human review remains mandatory."""
    output, predictions = [], predictions or {}
    channels = record["channels"]
    rotation = _reading_rotation(channels, record.get("rotation", 0))
    signature_captions = [_rotate_box(mark["caption_rect"], (-rotation) % 360)
                          for mark in record.get("signature_marks", []) if "caption_rect" in mark]
    if rotation:
        # Match captions in reading orientation. Return boxes in the same
        # displayed coordinates used by the preview, review and export.
        channels = {source: dict(channel, words=[
            dict(word, box=_rotate_box(word["box"], (-rotation) % 360))
            for word in channel["words"]
        ]) for source, channel in channels.items()}
    for source in ("native", "ocr"):
        channel = channels.get(source, {"text": "", "words": []})
        lines = _lines(channel)
        _labelled(lines, output, source)
        detect_administrative(channel, lines, lambda words, category, reason: _add(output, words, category, reason, source, True),
                              name_like=_name_like, street=STREET)
        for line in lines:
            street = STREET.search(line["fold"])
            if street and not PUBLIC.search(line["fold"]):
                words = _continuation(line, lines, "DIRECCION", _value_words(line, street.start()))
                _add(output, words, "DIRECCION", "Via y continuaciones de domicilio", source)
        for span in rule_spans(channel["text"]):
            if span["label"] == "case_reference" and not any(c.isdigit() for c in channel["text"][span["start"]:span["end"]]):
                continue
            words = [w for w in channel["words"] if w["end"] > span["start"] and w["start"] < span["end"]]
            _add(output, words, ALIASES[span["label"]], "Patron de identificador", source)
        _model_fields(channel, lines, predictions.get(source, []), output, source, channels, signature_captions)
    fields = _merge(output)
    if rotation:
        for field in fields:
            field["rect"] = _rotate_box(field["rect"], rotation)
    fields.extend(signature_fields(record))
    codes = record.get("visual_codes", [])
    if not isinstance(codes, list) or len(codes) >= MAX_CODES or len(codes) + len(fields) > 750:
        raise ValueError("Too many or invalid visual-code suggestions")
    if codes and (type(record.get("index")) is not int or not 0 <= record["index"] < 50):
        raise ValueError("Invalid visual-code page index")
    for index, code in enumerate(codes):
        rect = code.get("rect") if isinstance(code, dict) else None
        if (not isinstance(rect, (list, tuple)) or len(rect) != 4
                or any(type(value) not in (int, float) or not math.isfinite(value) for value in rect)
                or not 0 <= rect[0] < rect[2] <= 1 or not 0 <= rect[1] < rect[3] <= 1
                or not isinstance(code.get("kind"), str) or code["kind"] not in {"barcode", "matrix"}):
            raise ValueError("Invalid normalised visual-code geometry")
        fields.append({"rect": list(rect), "category": "CODIGO",
                       "value": f"Código visual: página {record['index'] + 1}, zona {index + 1}",
                       "reason": "Código de barras o QR localizado en la imagen; revise el símbolo completo y ajuste o elimine la zona. Puede haber códigos dañados o no detectados.",
                       "uncertain": True, "source": "visual"})
    return fields
