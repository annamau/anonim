"""Typed postal provinces, using public INE metadata (verified 2026-11-17).

Names/codes: https://www.ine.es/daco/daco42/codmun/cod_provincia.htm
Postal prefix: https://www.boe.es/buscar/doc.php?id=BOE-A-1995-21835
This is role evidence inside an address, never a global place/name exemption.
"""
import re
from .text import fold_accents
from .legal_context import COMPANY_SUFFIX, PRIVATE_LABEL, INVOICE

STREET = re.compile(r"(?<!\w)(?:CALLE|C/|C\.|CL\.?|AVENIDA|AVDA\.?|AV\.|PLAZA|PZA\.?|PASEO|PSO\.?|CAMINO|CARRETERA|CTRA\.?|URBANIZACION|URB\.?|POLIGONO|RONDA|TRAVESIA|GLORIETA|PARTIDA)\s+", re.I)

def numbered_street_key(value):
    """Identify a street name plus house number, with an optional single-letter unit."""
    line = fold_accents(value)
    prefix = STREET.search(line)
    if not prefix:
        return None
    words = re.findall(r"[A-Z0-9]+", line[prefix.end():])
    for i, word in enumerate(words[:11]):
        if not word.isalpha():
            if i and re.fullmatch(r"[0-9]{1,5}[A-Z]?", word):
                end = i + 1
                if end < len(words) and re.fullmatch("[A-Z]", words[end]):
                    end += 1
                return (prefix[0].strip(), *words[:end])
            break
    return None


PROVINCES = {
    '01':'Araba/Álava','02':'Albacete','03':'Alicante/Alacant','04':'Almería',
    '05':'Ávila','06':'Badajoz','07':'Balears, Illes','08':'Barcelona',
    '09':'Burgos','10':'Cáceres','11':'Cádiz','12':'Castellón/Castelló',
    '13':'Ciudad Real','14':'Córdoba','15':'Coruña, A','16':'Cuenca',
    '17':'Girona','18':'Granada','19':'Guadalajara','20':'Gipuzkoa',
    '21':'Huelva','22':'Huesca','23':'Jaén','24':'León','25':'Lleida',
    '26':'Rioja, La','27':'Lugo','28':'Madrid','29':'Málaga','30':'Murcia',
    '31':'Navarra','32':'Ourense','33':'Asturias','34':'Palencia',
    '35':'Palmas, Las','36':'Pontevedra','37':'Salamanca','38':'Santa Cruz de Tenerife',
    '39':'Cantabria','40':'Segovia','41':'Sevilla','42':'Soria','43':'Tarragona',
    '44':'Teruel','45':'Toledo','46':'Valencia/València','47':'Valladolid',
    '48':'Bizkaia','49':'Zamora','50':'Zaragoza','51':'Ceuta','52':'Melilla',
}


def _names(value):
    for name in value.split('/'):
        yield fold_accents(name)
        if ', ' in name:
            noun,article=name.split(', ')
            yield fold_accents(article+' '+noun)


def postal_province_span(channel,words,fields,source,street,channels=None):
    """Require a terminal parenthesized province within an existing address.

    Unknown names, company suffixes, explicit identities and invoices keep their
    model identity seed so subsequent private occurrences remain protected.
    """
    if not words or len({w['line'] for w in words})!=1:
        return False
    start,end=words[0]['start'],words[-1]['end']
    text=channel['text']; value=text[start:end]
    if not re.fullmatch(r'\([\w ,/]+\)',value) or COMPANY_SUFFIX.search(value[1:-1]):
        return False
    line_words=[w for w in channel['words'] if w['line']==words[0]['line']]
    if end!=line_words[-1]['end']:
        return False
    prefix=text[line_words[0]['start']:start]
    match=re.fullmatch(r'(\d{5})\s+[^\W\d_][\w .\'-]{1,79}\s+',prefix)
    if not match or fold_accents(value[1:-1]) not in set(_names(PROVINCES.get(match[1][:2],''))):
        return False
    for field in fields:
        if field['category']!='DIRECCION' or field['source']!=source:
            continue
        rect=field['rect']
        if not all(all(rect[i]<=w['box'][i]+1e-7 if i<2 else rect[i]>=w['box'][i]-1e-7
                       for i in range(4)) for w in line_words):
            continue
        address_words=[w for w in channel['words'] if all(
            rect[i]<=w['box'][i]+1e-7 if i<2 else rect[i]>=w['box'][i]-1e-7 for i in range(4))]
        first=min(w['start'] for w in address_words)
        if first>=line_words[0]['start']:
            continue
        scope=text[text.rfind('\n',0,first)+1:end]
        if not street.search(fold_accents(scope)):
            continue
        if not PRIVATE_LABEL.search(fold_accents(scope)) and not INVOICE.search(fold_accents(scope)):
            return True
    # OCR may split an address into incompatible line groups. Independently
    # proved native text at the same position can establish the province role;
    # matching names elsewhere on the page cannot. No recursive corroboration.
    if channels and source == 'ocr':
        # Contradictory private OCR context takes precedence over native proof.
        # Inspect this postal block even when OCR split the street off so no
        # single enclosing address field was produced in this channel.
        preceding = ''.join(text[:line_words[0]['start']].splitlines(keepends=True)[-2:])
        block = preceding + text[line_words[0]['start']:line_words[-1]['end']]
        if len(block) > 400 or PRIVATE_LABEL.search(fold_accents(block)) or INVOICE.search(fold_accents(block)):
            return False
        other = channels.get('native', {})
        native_words = other.get('words', [])
        box = [min(w['box'][i] for w in words) if i < 2 else max(w['box'][i] for w in words) for i in range(4)]
        for candidate in native_words:
            if fold_accents(candidate['text']) != fold_accents(value):
                continue
            rect = candidate['box']
            intersection = max(0, min(box[2], rect[2])-max(box[0], rect[0])) * max(0, min(box[3], rect[3])-max(box[1], rect[1]))
            union = (box[2]-box[0])*(box[3]-box[1]) + (rect[2]-rect[0])*(rect[3]-rect[1]) - intersection
            if union > 0 and intersection/union >= .8 and postal_province_span(other, [candidate], fields, 'native', street):
                return True
    return False
