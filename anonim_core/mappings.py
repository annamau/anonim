"""Bounded, authenticated local mappings. Plaintext and keys live only in memory."""
import base64
import json
import re
import secrets
import unicodedata

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAX_MAPPING_BYTES = 1024 * 1024
MAX_LABELS = 1000
MAX_ENVELOPE_BYTES = ((MAX_MAPPING_BYTES + 16 + 2) // 3) * 4 + 2048
LABEL = re.compile(r'[A-Z][A-Z0-9_]{0,79}', re.ASCII)
CASE_TOKEN = re.compile(r'[0-9A-F]{32}', re.ASCII)
PDF_SHA256 = re.compile(r'[0-9a-f]{64}', re.ASCII)
PLACEHOLDER = re.compile(r'\[[A-Z][A-Z0-9_]{0,79}\]')
PAYLOAD_FIELDS = {'version', 'case_token', 'pdf_sha256', 'replacements'}
ENVELOPE_FIELDS = {'version', 'algorithm', 'kdf', 'case_token', 'pdf_sha256', 'salt', 'nonce', 'ciphertext'}
MESSAGE = 'El mapa protegido no es válido o la contraseña no coincide.'


class MappingError(ValueError):
    """Safe public error with no submitted content."""


def _fail():
    raise MappingError(MESSAGE) from None


def _json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode('utf-8')


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            _fail()
        result[key] = value
    return result


def _decode_json(data):
    return json.loads(data.decode('utf-8'), object_pairs_hook=_unique_object,
                      parse_constant=lambda _: _fail())


def _value(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 500:
        _fail()
    value = unicodedata.normalize('NFC', value)
    if (not value.strip() or any(unicodedata.category(c).startswith('C') or c in '\u2028\u2029' for c in value)
            or PLACEHOLDER.search(value) or 'ANONIM_CASO_' in value):
        _fail()
    return value


def _context(token, sha):
    if (not isinstance(token, str) or CASE_TOKEN.fullmatch(token) is None
            or not isinstance(sha, str) or PDF_SHA256.fullmatch(sha) is None):
        _fail()


def validate_mapping(payload):
    """Return a normalized independent copy, rejecting unknown schema fields."""
    try:
        if type(payload) is not dict or set(payload) != PAYLOAD_FIELDS or type(payload['version']) is not int or payload['version'] != 1:
            _fail()
        _context(payload['case_token'], payload['pdf_sha256'])
        replacements = payload['replacements']
        if type(replacements) is not dict or not 1 <= len(replacements) <= MAX_LABELS:
            _fail()
        checked = {}
        for label, value in replacements.items():
            if not isinstance(label, str) or LABEL.fullmatch(label) is None or label.startswith('ANONIM_CASO_'):
                _fail()
            checked[label] = _value(value)
        result = dict(version=1, case_token=payload['case_token'], pdf_sha256=payload['pdf_sha256'], replacements=checked)
        if len(_json_bytes(result)) > MAX_MAPPING_BYTES:
            _fail()
        return result
    except (TypeError, KeyError, UnicodeError, RecursionError, OverflowError):
        _fail()


def mapping_candidates(pages):
    """Expose alternatives for human review, without accent-lossy grouping."""
    try:
        rows = {}
        for page in pages:
            for region in page.get('regions', []):
                value = region.get('value')
                if not region.get('selected') or not isinstance(value, str) or not value.strip():
                    continue
                label, category = region['label'], region['category']
                if (not isinstance(label, str) or LABEL.fullmatch(label) is None or label.startswith('ANONIM_CASO_')
                        or not isinstance(category, str) or len(category) > 80):
                    _fail()
                value = unicodedata.normalize('NFC', region['value'])
                if label not in rows:
                    rows[label] = {'label': label, 'values': [], 'category': category}
                if rows[label]['category'] != category:
                    _fail()
                if value not in rows[label]['values']:
                    rows[label]['values'].append(value)
                if len(rows) > MAX_LABELS:
                    _fail()
        return list(rows.values())
    except (TypeError, KeyError, AttributeError, UnicodeError):
        _fail()


def make_mapping(pages, case_token, pdf_sha256, replacements):
    expected = {row['label'] for row in mapping_candidates(pages)}
    if type(replacements) is not dict or set(replacements) != expected:
        _fail()
    return validate_mapping(dict(version=1, case_token=case_token, pdf_sha256=pdf_sha256, replacements=replacements))


def _password(password):
    if not isinstance(password, str) or not 12 <= len(password) <= 1024:
        _fail()
    return password.encode('utf-8')


def _key(password, salt):
    return Scrypt(salt=salt, length=32, n=32768, r=8, p=1).derive(_password(password))


def _aad(envelope):
    return b'ANONIM-MAPPING\x00' + _json_bytes({key: envelope[key] for key in ENVELOPE_FIELDS - {'ciphertext'}})


def encrypt_mapping(payload, password):
    try:
        payload = validate_mapping(payload)
        _password(password)
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        envelope = dict(version=1, algorithm='AES-256-GCM', kdf='scrypt-N32768-r8-p1',
                        case_token=payload['case_token'], pdf_sha256=payload['pdf_sha256'],
                        salt=base64.b64encode(salt).decode('ascii'), nonce=base64.b64encode(nonce).decode('ascii'))
        envelope['ciphertext'] = base64.b64encode(AESGCM(_key(password, salt)).encrypt(nonce, _json_bytes(payload), _aad(envelope))).decode('ascii')
        return _json_bytes(envelope)
    except MappingError:
        raise
    except Exception:
        _fail()


def decrypt_mapping(data, password):
    try:
        _password(password)
        if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_ENVELOPE_BYTES:
            _fail()
        envelope = _decode_json(data)
        if (type(envelope) is not dict or set(envelope) != ENVELOPE_FIELDS
                or type(envelope['version']) is not int or envelope['version'] != 1
                or envelope['algorithm'] != 'AES-256-GCM' or envelope['kdf'] != 'scrypt-N32768-r8-p1'):
            _fail()
        _context(envelope['case_token'], envelope['pdf_sha256'])
        decoded = {}
        for name, maximum in [('salt', 16), ('nonce', 12), ('ciphertext', MAX_MAPPING_BYTES + 16)]:
            value = envelope[name]
            if not isinstance(value, str) or len(value) > ((maximum + 2) // 3) * 4:
                _fail()
            decoded[name] = base64.b64decode(value, validate=True)
            if base64.b64encode(decoded[name]).decode('ascii') != value:
                _fail()
        if len(decoded['salt']) != 16 or len(decoded['nonce']) != 12 or not 16 <= len(decoded['ciphertext']) <= MAX_MAPPING_BYTES + 16:
            _fail()
        plain = AESGCM(_key(password, decoded['salt'])).decrypt(decoded['nonce'], decoded['ciphertext'], _aad(envelope))
        if len(plain) > MAX_MAPPING_BYTES:
            _fail()
        payload = validate_mapping(_decode_json(plain))
        if any(payload[key] != envelope[key] for key in ('case_token', 'pdf_sha256')):
            _fail()
        return payload
    except MappingError:
        raise
    except Exception:
        _fail()
