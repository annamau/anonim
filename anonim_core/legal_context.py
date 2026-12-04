"""Bounded Spanish form/legal syntax, never a blacklist of possible names."""
import re

from .text import fold_accents


COMPANY_SUFFIX = re.compile(r"\b(?:S\.?\s*L\.?\s*U?\.?|S\.?\s*A\.?\s*U?\.?|SLL|SCOOP|C\.?\s*B\.?)\s*$", re.I)
PRIVATE_LABEL = re.compile(
    r"\b(?:RAZON\s+SOCIAL|DENOMINACION\s+SOCIAL|EMPRESA|NOMBRE(?:\s+Y\s+APELLIDOS)?|"
    r"APELLIDOS(?:\s+Y\s+NOMBRE)?|DESTINATARI[OA]|TITULAR|REPRESENTANTE|SOLICITANTE)\s*[:=]\s*")
INVOICE = re.compile(r"\b(?:FACTURA|ALBARAN|CLIENTE|PROVEEDOR)\b")
AGENCY_ROLE = re.compile(r"\b(?:AGENCIA\s+TRIBUTARIA|DELEGACION\s+DE)\b")
AGENCY_ROOT = re.compile(r"(?:HTTPS?://)?WWW\.AGENCIATRIBUTARIA\.ES/?", re.I)
HACIENDA_CONTINUATION = re.compile(
    r"\bDELEGACION[ \t]+ESPECIAL[ \t]+DE[ \t]+ECONOMIA[ \t]*\n[ \t.]*"
    r"(?P<title>Y[ \t]+HACIENDA[ \t]+DE[ \t]+[A-Z]+)(?=[ \t]*,)")

# Each expression describes a complete public phrase or a term within an
# evidenced legal/form construction. A name elsewhere in that line survives.
PUBLIC_PHRASES = re.compile(r"|".join([
    r"\bRECURSOS\s+(?:Y\s+RECLAMACIONES|CONTRA\s+LA\s+LIQUIDACION)\b",
    r"\bPERIODO\s+DE\s+PAGO\s+VOLUNTARIO\b",
    r"\bFORMA\s+Y\s+LUGAR\s+DE\s+PAGO\b",
    r"\bRECAUDACION\s+EN\s+VIA\s+EJECUTIVA\b",
    r"\bINTERESES\s+DE\s+DEMORA\b",
    r"\bIMP\.?\s+PRINCIPAL\b",
    r"\b(?:PRINCIPAL\s+)?RECARGO\s+APREMIO(?:\s+INTERESES\s+COSTAS)?\b",
    r"\bTOTAL\s+A\s+PAGAR\b",
    r"\bCONCEPTO,\s*EJERCICIO\s+Y\s+PERIODO\b",
    r"\bIDENTIFICACION\s+DEL\s+DOCUMENTO\b",
    r"\bCONCEPTO(?:\s+TRIBUTARIO)?:\s*PAGO\s+A\s+CUENTA\s+DEL\s+IMPUESTO\b",
    r"\bLIQUIDACION\s+PROVISIONAL(?:\s+I\.?R\.?N\.?R\.?)?",
    r"\bNOTIFICACION\s+DE\s+RESOLUCION\s+CON\s+LIQUIDACION\s+PROVISIONAL\b",
    r"\bCORRECCION(?:ES)?\s+DE\s+RENTAS\b(?=[^\n]{0,160}(?:L\.?\s*I\.?\s*S\.?|L\.1\.S\.))",
    r"\bBONIFICACION(?:ES)?\s+(?:ENTIDADES|SOCIEDADES\s+COOPERATIVAS)\b(?=[^\n]{0,160}(?:LEY|L\.?\s*I?\.?\s*S\.?|L\.1\.S\.))",
    r"\bINTERSOC\.\s+AL\s+\d+%(?=[^\n]{0,100}(?:ART\.|L\.?\s*I\.?\s*S\.?))",
    r"\bD\.?I\.?\s+INTERNA\s+(?:EJERCICIOS\s+ANTERIORES|(?:19|20)\d{2})\b",
    r"\bIMPUESTO\s+SOBRE\s+LA\s+RENTA\s+DE\s+LAS\s+PERSONAS\s+FISICAS\b",
    r"\bDECLARACION\s+ANUAL\b",
    r"\bAL\s+SERVICIO\s+[\"“]TRAMITACION\b",
    r"\bDIFERENCIA,\s*MODALIDAD\s+SIMPLIFICADA\b",
    r"\bSITUACION[.:]\s*\d+\b",
    r"\b(?:AUTORIDADES\s+Y\s+)?PERSONAL\s+AL\s+SERVICIO\s+DE\s+LA\s+ADMINISTRACION\s+TRIBUTARIA\b",
    r"\bCON\s+OTRAS\s+PERSONAS\b",
    r"\bLEY(?:\s+\d{1,3}/\d{4}(?:,\s*DE\s+\d{1,2}\s+DE\s+[A-Z]+,?)?)?\s+GENERAL\s+TRIBUTARIA\b",
    r"\bORDEN\s+[A-Z]{2,6}/\d{1,5}/\d{4}\b",
    r"\bDELEGACION\s+(?:ESPECIAL\s+)?DE\s+(?:ECONOMIA|HACIENDA)\b",
    r"\b(?:DELEGACION[^\n]{0,80}|JEFE[^\n]{0,80})\n[ \t]*(?P<department>GESTION\s+TRIBUTARIA)\b",
    r"\bDATOS\s+DE\s+VALORACION\b",
    r"\bTRAMITE\s+APORTACION\s+DE\s+DOCUMENTACION\b",
    r"\bCLAUSULA[ \t]+(?:PRIMERA|SEGUNDA|TERCERA|CUARTA|QUINTA|SEXTA|SEPTIMA|OCTAVA|NOVENA|DECIMA)\b",
    r"\bPORCENTAJE\s*\(%\)",
    r"\bCOEFICIENTE:\s*DE\s+COORDINACION\b",
    r"\bE\.\s*SUPERFICIE\s+DISTINTA\s+A\s+LA\s+MINIMA\b",
    r"\bTOTAL\s+(?:SUELO|CONSTRUCCION)\s+ACTUALIZADO\s+A\s+\d{4}\b",
    r"\b(?:LINEA\s+DIRECTA\s+DEL|DIRECCION\s+GENERAL\s+DEL|FIGURABAN\s+EN)\s+CATASTRO\b",
    r"\bEN\s+PARTICULAR\s+FACILITARA\b",
    r"\bLAS\s+COPIAS\s+SE\s+FACILITARAN\b",
    r"\bAGENTES\s+DE\s+LA\s+AUTORIDAD\b",
    r"\bPENDIENTE\s+DE\s+APLICACION\b",
    r"\bRECLAMACIONES\s+ECONOMICO[- ]ADMINISTRATIVAS:\s*ARTICULOS\b",
    r"\bEDIFICABILIDAD\b(?=\s+BRUTA\s*:)",
    r"\bN[.oOº°]*\s+CERTIFICADO\b(?=[ \t]*:[ \t]*"
    r"(?=[A-Z0-9./_-]{0,34}\d)[A-Z0-9][A-Z0-9./_-]{7,34}(?![A-Z0-9./_-]))",
]))

RECIPIENT_SENTENCE = re.compile(
    r"(?i:(?:la\s+interesada|el\s+interesado)\s+)"
    r"(?P<name>[^\W\d_]+(?:\s+[^\W\d_]+){1,7}?)"
    r"(?i:\s+(?:presenta|interpone|solicita|manifiesta|comparece)\b)")


def legal_recipient_span(text, start, end):
    """Narrow only when the entire remainder is a closed public clause."""
    match = RECIPIENT_SENTENCE.match(text[start:end])
    if match and re.fullmatch(r"\s+recurso\s+conforme\s+a\s+la\s+ley[.;]?",
                              text[start + match.end():end], re.I):
        a, b = match.span('name')
        return start + a, start + b
    return None


def private_field_context(text, start, end):
    """Explicit private values and invoice identities are not form captions."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    line_end = len(text) if line_end < 0 else line_end
    before = fold_accents(text[line_start:start])
    line = fold_accents(text[line_start:line_end])
    return bool(PRIVATE_LABEL.search(before) or INVOICE.search(line))


def _agency_root_ranges(folded):
    """Only complete known public root tokens; URI suffixes remain private."""
    punctuation = '\"\'()[]{}.,;'
    for match in re.finditer(r"\S+", folded):
        token = match[0].strip(punctuation)
        if not AGENCY_ROOT.fullmatch(token):
            continue
        # Inspect the full source token before considering a partial model
        # prediction: a root inside a query/path/subdomain is not exempt.
        start = match.start() + len(match[0]) - len(match[0].lstrip(punctuation))
        end = start + len(token)
        if AGENCY_ROLE.search(folded[max(0, start - 400):min(len(folded), end + 400)]):
            yield start, end


def public_legal_span(text, start, end, category):
    """Return true only for evidenced public syntax covering this source span.

    Source offsets are retained when accent folding expands a ligature. This
    classification never changes identity matching or any export safety check.
    """
    if category not in {"PERSONA", "EMPRESA"}:
        return False
    value = text[start:end]
    if COMPANY_SUFFIX.search(value.strip(" :;,|[]")) or private_field_context(text, start, end):
        return False
    # Models may include punctuation outside the identity. Ignore only that
    # surrounding punctuation when checking containment in public syntax.
    while start < end and not text[start].isalnum():
        start += 1
    while end > start and not text[end - 1].isalnum():
        end -= 1
    folded = fold_accents(text)
    left, right = len(fold_accents(text[:start])), len(fold_accents(text[:end]))
    public_ranges = list(_agency_root_ranges(folded))
    public_ranges.extend(match.span('title') for match in HACIENDA_CONTINUATION.finditer(folded))
    for match in PUBLIC_PHRASES.finditer(folded):
        a, b = match.span('department') if match.lastgroup == 'department' else match.span()
        public_ranges.append((a, b))
        if a <= left and right <= b:
            return True
    required = [position for position in range(left, right) if folded[position].isalnum()]
    if required and all(any(a <= position < b for a, b in public_ranges) for position in required):
        return True
    # This grammar has a generic recipient and no open name slot. An unknown
    # sentence remains private, including names supplied only within a wide
    # model prediction or names written entirely in lowercase.
    if re.fullmatch(
            r"SE\s+NOTIFICARA\s+LA\s+RESOLUCION\s+AL\s+INTERESADO\s+CONFORME\s+AL\s+"
            r"PROCEDIMIENTO(?:\s+PREVISTO)?\s+EN\s+LA\s+LEY[.;]?", fold_accents(value)):
        return True
    return False
