"""Local reusable recognizers; checksum failure never clears an AFIM candidate."""
import re

from .text import rule_spans


def load_recognizers():
    # Loaded only inside offline workers, never by the web server.
    from presidio_analyzer.predefined_recognizers import EsNifRecognizer, EsNieRecognizer, IbanRecognizer
    return EsNifRecognizer(), EsNieRecognizer(), IbanRecognizer(supported_language='es', exact_match=True)


def predict_checks(text, recognizers):
    nif, nie, iban = recognizers
    found = {}

    def add(start, end, label, recognizer, passed):
        if not 0 <= start < end <= len(text):
            raise ValueError('Recognizer returned invalid source offsets')
        key = (start, end, label, recognizer.name)
        found[key] = {'start':start, 'end':end, 'label':label,
            'confidence':1.0 if passed is True else .4, 'provider':'presidio',
            'check':{'recognizer':recognizer.name, 'kind':'checksum', 'passed':passed}}

    # Presidio's analysis API discards failed checksums. Keep plausible Spanish
    # identity formats as explicit uncertain suggestions instead of dropping them.
    for recognizer in (nif, nie):
        for pattern in recognizer.patterns:
            for match in re.finditer(pattern.regex, text, flags=re.IGNORECASE):
                value = match[0]
                if recognizer is nie and value[:1].upper() not in 'XYZ':
                    continue
                add(*match.span(), 'national_id_number', recognizer, recognizer.validate_result(value))
    for result in iban.analyze(text=text, entities=['IBAN_CODE']):
        add(result.start, result.end, 'iban', iban, iban.validate_result(text[result.start:result.end]))
    # Preserve the existing Spanish OCR fallback even when the checksum fails.
    for span in rule_spans(text):
        if span['label'] == 'iban':
            add(span['start'], span['end'], 'iban', iban, iban.validate_result(text[span['start']:span['end']]))
    return list(found.values())
