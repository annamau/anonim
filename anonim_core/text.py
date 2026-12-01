"""Shared evaluation semantics; no client data or model dependencies."""
import re
import unicodedata


def normalise_with_offsets(text):
    chars, offsets = [], []
    for offset, char in enumerate(text):
        for component in unicodedata.normalize("NFKD", char).casefold():
            if component.isalnum():
                chars.append(component)
                offsets.append(offset)
    return "".join(chars), offsets


def anchor_spans(text, value):
    normalised, offsets = normalise_with_offsets(text)
    needle, _ = normalise_with_offsets(value)
    if not needle:
        raise ValueError("An anchor must contain letters or digits")
    spans, position = [], 0
    while (position := normalised.find(needle, position)) >= 0:
        spans.append((offsets[position], offsets[position + len(needle) - 1] + 1))
        position += len(needle)
    return spans


def fully_covered(text, gold, predictions):
    """Every letter/digit must be covered; punctuation/spacing is immaterial."""
    start, end = gold
    required = [i for i in range(start, end) if text[i].isalnum()]
    return bool(required) and all(
        any(span["start"] <= position < span["end"] for span in predictions)
        for position in required
    )


def source_span(entity, text, offset=0):
    """Map GLiNER2's documented appended punctuation back to original text."""
    start, end = entity["start"], entity["end"]
    clipped = False
    if (end == len(text) + 1 and not text.endswith((".", "!", "?"))
            and entity["text"] == text[start:] + "."):
        end = len(text)
        clipped = True
    if not 0 <= start < end <= len(text):
        raise ValueError("Model returned invalid source offsets")
    expected = entity["text"][:-1] if clipped else entity["text"]
    if text[start:end] != expected:
        raise ValueError("Model span does not match original source text")
    return start + offset, end + offset, clipped


def text_chunks(text, max_chars=700, overlap_words=15):
    words = list(re.finditer(r"\S+", text))
    index = 0
    while index < len(words):
        end = index + 1
        while end < len(words) and words[end].end() - words[index].start() <= max_chars:
            end += 1
        start_char, end_char = words[index].start(), words[end - 1].end()
        # Split exceptional long uninterrupted strings instead of dropping them.
        if end_char - start_char > max_chars:
            for offset in range(start_char, end_char, max_chars - 100):
                yield offset, text[offset:min(offset + max_chars, end_char)]
        else:
            yield start_char, text[start_char:end_char]
        if end == len(words):
            break
        index = max(index + 1, end - overlap_words)


RULES = [
    ("tax_or_national_id", r"(?<![A-Z0-9])(?:\d{8}[A-Z]|[XYZ]\d{7}[A-Z]|[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J])(?![A-Z0-9])"),
    ("iban", r"\bES\s*\d{2}(?:[ -]*\d){20}\b"),
    ("email", r"\b[\w.+-]+@[\w.-]+\.[A-Z]{2,}\b"),
    ("phone", r"(?<!\d)(?:\+34[ .-]*)?[679]\d{2}[ .-]?\d{3}[ .-]?\d{3}(?!\d)"),
    ("cadastral_reference", r"(?<![A-Z0-9])\d{7}[A-Z]{2}\d{4}[A-Z]\d{4}[A-Z]{2}(?![A-Z0-9])"),
    ("social_security_id", r"(?im)\b(?:NSS|NAF|N[ÚU]MERO DE AFILIACI[ÓO]N)\s*[:.]?\s*([\d /-]{10,20})"),
    ("verification_code", r"(?im)(?:C[ÓO]DIGO SEGURO DE VERIFICACI[ÓO]N|N[º°o]?\s*DE VERIFICACI[ÓO]N|CSV)\s*[):. ]*\s*([A-Z0-9]{12,30})\b"),
    ("case_reference", r"(?im)\b(?:EXPEDIENTE|REFERENCIA|N[ÚU]MERO DE DOCUMENTO|CLAVE DE LIQUIDACI[ÓO]N)\s*[:.]\s*([A-Z0-9][A-Z0-9/.-]{5,35})"),
]


def rule_spans(text):
    spans = []
    for label, pattern in RULES:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            start, end = match.span(1) if match.lastindex else match.span()
            spans.append({"start": start, "end": end, "label": label, "confidence": 1.0})
    return spans


def network_guard():
    """Fail rather than use a network fallback during document processing."""
    import socket

    def blocked(*args, **kwargs):
        raise RuntimeError("Network access is disabled during local benchmarking")

    socket.socket.connect = blocked
    socket.socket.connect_ex = blocked
    socket.create_connection = blocked
    socket.getaddrinfo = blocked


def fold_accents(value):
    """Uppercase accent folding for Spanish label/context rules."""
    return "".join(c for c in unicodedata.normalize("NFKD", value.upper()) if not unicodedata.combining(c))
