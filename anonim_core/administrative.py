"""Spanish administrative patterns and bounded table/address context.

No client dictionaries: these rules describe labels, formats and local geometry.
"""
import re

from .text import fold_accents
from .legal_context import public_legal_span

PREFIXES = [
    ('REFERENCIA', r'(?<![A-Z0-9])(?P<v>\d{6,9}-\d{1,3}-\d)(?![A-Z0-9])'),
    ('REFERENCIA', r'(?<![A-Z0-9])(?P<v>[A-Z]{2}\d{15,24})(?![A-Z0-9])'),
    ('REFERENCIA', r'(?i:(?:resoluci[oó]n|autorizaci[oó]n|providencia)\s+n[uú]mero|n[uú]mero\s+de\s+(?:liquidaci[oó]n|notificaci[oó]n|documento|justificante)|n[º°*.?]\s*(?:de\s+)?(?:liquidaci[oó]n|documento|registro)|recibo|diligencia)\s*[:=]?\s*(?P<v>[A-Z0-9][A-Z0-9./_-]{4,39})'),
    ('DNI_NIF', r'(?i:[DNC]\.?\s*[IN]\.?\s*[IF]\.?\s*[:=])\s*(?P<v>[A-Z0-9]{8,12})'),
    ('NSS', r'(?i:(?:n[uú]mero\s+)?de\s+afiliaci[oó]n|n[uú]mero\s+de\s+afiliaci[oó]n|n[º°*.?]\s*(?:de\s+)?afiliaci[oó]n)\s*[:=]?\s*(?P<v>[\d /-]{10,20})'),
    ('NSS', r'(?i:(?:afiliaci[oó]n|c[oó]digo\s*/\s*identificador))\s*[:=]?\s*(?:\d{2}\s+)?(?P<v>\d{12})'),
    ('CODIGO', r'(?i:c[oó]digo\s*seguro\s*(?:de\s*)?verificaci[oó]n|(?:c[oó]digo\s+)?C\.?S\.?V\.?|c[oó]digo\s+C\.?E\.?A\.?|huella)\s*[:=()]*(?P<v>[A-Z0-9][A-Z0-9_-]{6,63})'),
    ('REFERENCIA', r'(?<![A-Z0-9])(?P<v>\d{7}[ \t]*[A-Z]{2}\d{4}[A-Z0-9][ \t]*\d{4}[ \t]*[A-Z]{2})(?![A-Z0-9])'),
]
HEADER = re.compile(r'REFERENCIA\s+CATASTRAL|REFERENCIA|IDENTIFICACION|(?:N[.º°O]*\s*)?CEA|CODIGO\s+CEA|HUELLA|RECIBO|CSV|FECHA|IMPORTE|LOCALIZACION|FOLIO|PAGINA|PERIODO', re.I)
HEADER_CATEGORY = {'REFERENCIA': 'REFERENCIA', 'REFERENCIA CATASTRAL': 'REFERENCIA', 'IDENTIFICACION': 'REFERENCIA', 'RECIBO': 'REFERENCIA', 'CEA': 'CODIGO', 'CODIGO CEA': 'CODIGO', 'HUELLA': 'CODIGO', 'CSV': 'CODIGO'}
POSTAL = re.compile(r'^(?:0[1-9]|[1-4]\d|5[0-2])\d{3}$')
COMPANY = re.compile(r'\b(?:S\.?\s*L\.?\s*U?\.?|S\.?\s*A\.?\s*U?\.?|SLL|SCOOP|C\.?\s*B\.?)\s*$', re.I)
ROLE = re.compile(r'\b(?:APODERADO|APODERADA|GERENTE|DIRECTOR|DIRECTORA|JEFE|JEFA|DELEGADO|DELEGADA|FIRMADO)\b')
PUBLIC_CONTEXT = re.compile(r'\b(?:ADMINISTRACION|DELEGACION|AYUNTAMIENTO|AGENCIA\s+(?:ESTATAL|TRIBUTARIA)|TESORERIA|TRIBUNAL|MINISTERIO|CONSEJERIA)\b')
MONEY = re.compile(r'^[\s+\-€\d.,*]+$')


def model_value_allowed(category, value, lines):
    """Reject demonstrated type mistakes, retaining explicit labelled-field rules."""
    compact = re.sub(r'[^A-Z0-9]', '', value.upper())
    folded = fold_accents(value)
    if category == 'EMPRESA' and folded.strip() in {'EUR', 'EUROS', 'USD', 'GBP'}:
        return False
    if category == 'DIRECCION' and re.search(r'\b(?:FECHA|IMPORTE|CUOTA|BASE\s+IMPONIBLE)\s*[:=]', folded):
        return False
    if MONEY.fullmatch(value) and (re.search(r'\d[.,]\d{2}(?:\D|$)', value) or '€' in value):
        return False
    if category == 'DNI_NIF':
        return bool(re.fullmatch(r'(?:\d{8}[A-Z]|[A-Z]\d{7}[A-Z0-9])', compact))
    if category == 'CUENTA':
        return bool(re.fullmatch(r'[A-Z]{2}\d{2}[A-Z0-9]{11,30}|\d{20}', compact)
                    or ('*' in value and re.search(r'\d', value)))
    if category == 'TELEFONO':
        return bool(re.fullmatch(r'(?:34)?[6789]\d{8}', compact))
    if category in {'EMPRESA', 'PERSONA'}:
        return not PUBLIC_CONTEXT.search(fold_accents(value))
    if category == 'DIRECCION':
        if any(PUBLIC_CONTEXT.search(line['fold']) for line in lines):
            return False
        return bool(POSTAL.fullmatch(value.strip()) or (re.search(r'\d', value) and re.search(r'[A-Za-zÁÉÍÓÚÑáéíóúñ]', value)))
    return True


def reference_value(value):
    compact = re.sub(r'[^A-Z0-9]', '', value.upper())
    return (bool(re.fullmatch(r'[A-Z0-9./_-]+', value.strip())) and 8 <= len(compact) <= 35
            and bool(re.search(r'\d', compact))
            and not re.fullmatch(r'\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}', value.strip()))


def _words_for(channel, start, end):
    return [w for w in channel['words'] if w['start'] < end and w['end'] > start]


def _code(words):
    result = []
    for word in words:
        value = word['text'].strip(' :;,|')
        if not value:
            continue
        if not re.fullmatch(r'[A-Z0-9./_*-]+', value) or re.fullmatch(r'\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}', value):
            break
        result.append(word)
    text = ''.join(w['text'] for w in result)
    return result if len(re.sub(r'\W', '', text)) >= 5 and re.search(r'\d', text) else []


def detect_administrative(channel, lines, emit, *, name_like, street):
    text = channel['text']
    for category, pattern in PREFIXES:
        for match in re.finditer(pattern, text):
            words = _words_for(channel, *match.span('v'))
            emit(words, category, 'Formato administrativo con contexto; comprobar OCR')

    # Column headings can be a single OCR line, or separate native blocks.
    headers = []
    for line in lines:
        for match in HEADER.finditer(line['fold']):
            start = line['offsets'][match.start()] + line['start']
            end = line['offsets'][match.end() - 1] + line['start'] + 1
            words = _words_for(channel, start, end)
            if words:
                headers.append((match[0].upper(), [min(w['box'][0] for w in words), min(w['box'][1] for w in words),
                    max(w['box'][2] for w in words), max(w['box'][3] for w in words)]))
    for title, box in headers:
        category = HEADER_CATEGORY.get(title)
        if not category:
            continue
        right = min([b[0] - .006 for _, b in headers if abs(b[1] - box[1]) < .009 and b[0] > box[2] + .005] or [1.0])
        candidates = [w for w in channel['words'] if w['box'][0] >= box[0] - .025 and w['box'][0] < right
                      and box[3] - .001 <= w['box'][1] <= box[3] + .035]
        if not candidates:
            continue
        top = min(w['box'][1] for w in candidates)
        row = sorted([w for w in candidates if abs(w['box'][1] - top) < .008], key=lambda w:w['start'])
        words = _code(row)
        if words:
            emit(words, category, 'Valor bajo cabecera de columna; revisar limites')

    for index, line in enumerate(lines):
        words = line['words']
        content = line['text'].strip()
        folded = line['fold'].strip()
        if COMPANY.search(content) and name_like(content) and len(content.split()) >= 2:
            emit(words, 'EMPRESA', 'Denominación con forma societaria; revisar')
        # Postal/locality lines are separate from an indented street field.
        first = next((i for i,w in enumerate(words) if w['text'].strip(' -|;')), None)
        if first is not None and POSTAL.fullmatch(words[first]['text'].strip(' -|;')):
            place = [words[first]]
            for w in words[first+1:]:
                token = w['text'].strip(' -/,();|')
                if not token:
                    if w['box'][0] - place[-1]['box'][2] < .04:
                        place.append(w)
                    continue
                if not re.fullmatch(r'[^\W\d_]+(?:[/.-][^\W\d_]+)*', token) or w['box'][0] - place[-1]['box'][2] > .06:
                    break
                place.append(w)
            if len(place) >= 2:
                nearby = [l for l in lines if l is not line and 0 <= line['rect'][1]-l['rect'][3] < .05
                          and abs(l['rect'][0]-line['rect'][0]) < .13]
                if not any(PUBLIC_CONTEXT.search(l['fold']) for l in nearby):
                    following = [l for l in lines if .001 < l['rect'][1] - line['rect'][3] < .025
                                 and any(abs(w['box'][0] - line['rect'][0]) < .04 for w in l['words'] if w['text'].isalpha()) and name_like(l['text'])]
                    if following and content.count(' ') <= 3:
                        place += [w for w in following[0]['words'] if w['box'][0] >= line['rect'][0] - .02]
                    emit(place, 'DIRECCION', 'Código postal y localidad; revisar domicilio')
        if street.search(folded):
            local_header = any('LOCALIZACION' in l['fold'] for l in lines
                if 0 <= line['rect'][1] - l['rect'][3] < .035 and abs(l['rect'][0]-line['rect'][0]) < .04)
            if local_header:
                address = list(words)
                number_headers = [{'rect': w['box']} for w in channel['words']
                                  if fold_accents(w['text']).strip(' .:') in {'NUMERO', 'NUM', 'Nº', 'N°'}
                                  and 0 <= line['rect'][1]-w['box'][3] < .04]
                for header in number_headers:
                    address += [w for w in channel['words'] if re.fullmatch(r'\d{1,4}[A-Z]?', w['text'])
                                and abs(w['box'][1]-line['rect'][1]) < .008
                                and header['rect'][0]-.025 <= w['box'][0] <= header['rect'][2]+.025]
                following = [l for l in lines if .001 < l['rect'][1]-line['rect'][3] < .025
                             and abs(l['rect'][0]-line['rect'][0]) < .04 and name_like(l['text'])
                             and 1 <= len(l['words']) <= 5 and not ROLE.search(l['fold'])]
                if following:
                    address += following[0]['words']
                emit(address, 'DIRECCION', 'Localización catastral con número y localidad; revisar')
        # Recipient name above a street, and a named official below their role.
        name_words = words
        role = ROLE.search(folded)
        if role:
            name_words = [w for w in words if w['end'] <= line['start'] + role.start()]
        candidate = ' '.join(w['text'] for w in name_words)
        if 2 <= len(candidate.split()) <= 8 and name_like(candidate) and candidate.isupper():
            below = [l for l in lines if .001 < l['rect'][1]-line['rect'][3] < .045
                     and (abs(l['rect'][0]-line['rect'][0]) < .06 or abs(l['rect'][2]-line['rect'][2]) < .06)]
            above_role = any(ROLE.search(l['fold']) for l in lines if .001 < line['rect'][1]-l['rect'][3] < .035
                             and abs(l['rect'][0]-line['rect'][0]) < .06)
            if (role and name_words) or above_role or any(street.search(l['fold']) for l in below):
                if (not COMPANY.search(candidate) and not ROLE.search(candidate)
                        and not public_legal_span(text, name_words[0]['start'], name_words[-1]['end'], 'PERSONA')):
                    emit(name_words, 'PERSONA', 'Nombre en bloque de destinatario o firma; revisar')

    # Capitalised personal names introduced in a notification narrative, including wraps.
    name_pattern = r'(?i:notificad[oa]|concedid[oa])[\s\S]{0,80}?\ba\s+(?P<v>[A-ZÁÉÍÓÚÑÜ]{2,}(?:\s+(?:[A-ZÁÉÍÓÚÑÜ]{2,}|[YDELA]{1,3})){1,7})'
    for match in re.finditer(name_pattern, text):
        value = match['v']
        if name_like(value):
            emit(_words_for(channel, *match.span('v')), 'PERSONA', 'Destinatario de notificación; revisar')
