"""Bounded exact-identity repetition across a single reviewed case."""
from collections import defaultdict
import secrets

from .identity import identity_key, identity_spans
from .text import rule_spans

CATEGORIES = {'PERSONA', 'EMPRESA', 'DNI_NIF', 'NSS', 'CUENTA', 'CODIGO', 'REFERENCIA', 'EMAIL', 'TELEFONO'}


def _contains(outer, inner):
    return all(outer[i] <= inner[i] + 1e-7 if i < 2 else outer[i] >= inner[i] - 1e-7 for i in range(4))


def add_repeats(pages):
    seeds = {}
    for page in pages:
        for region in page['regions']:
            if region['category'] not in CATEGORIES:
                continue
            value = region['value']
            values = [value] + [value[s['start']:s['end']] for s in rule_spans(value)]
            for needle in values:
                key = identity_key(region['category'], needle)
                if sum(c.isalnum() for c in key[1]) >= 8:
                    seeds.setdefault(key, (needle, region))
    for page in pages:
        for needle, original in seeds.values():
            for source, channel in page['channels'].items():
                compact = identity_key(original['category'], needle)[1]
                structured = (original['category'] in {'DNI_NIF', 'REFERENCIA'}
                              and len(compact) >= 8 and sum(c.isdigit() for c in compact) >= 6)
                # Outer quotation/field punctuation is presentation, while
                # internal name punctuation, accents and boundaries remain exact.
                query = needle.strip(" \t\r\n,;:()[]{}\"'«»") if original['category'] in {'PERSONA', 'EMPRESA'} else needle
                for start, end in identity_spans(channel['text'], original['category'], query, embedded=structured):
                    words = [w for w in channel['words'] if w['start'] < end and w['end'] > start]
                    lines = defaultdict(list)
                    for word in words:
                        lines[word['line']].append(word)
                    for line_words in lines.values():
                        box = [min(w['box'][i] for w in line_words) if i < 2
                               else max(w['box'][i] for w in line_words) for i in range(4)]
                        # A displayed vertical line can span the height; use word boxes then.
                        boxes = [box] if box[3] - box[1] <= .12 else [w['box'] for w in line_words]
                        for rect in boxes:
                            if any(r['label'] == original['label'] and _contains(r['rect'], rect)
                                   for r in page['regions']):
                                continue
                            page['regions'].append(dict(original, id=secrets.token_urlsafe(9), rect=list(rect),
                                value=channel['text'][start:end] if query != needle else original['value'],
                                uncertain=True, source=[source], reason='Repetición exacta; revisar el contexto. ' + original.get('check_summary', '')))
        if len(page['regions']) > 750:
            raise ValueError('Hay demasiadas sugerencias. Divida el documento para revisarlo.')
    return pages
