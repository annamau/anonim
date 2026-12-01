"""Conservative grouping keys, separate from tolerant benchmark/search anchors."""
import unicodedata


_STRUCTURED = {"DNI_NIF", "CUENTA", "NSS", "TELEFONO", "REFERENCIA", "CODIGO"}
_SEPARATORS = " ./-()"


def identity_key(category, value):
    """Canonical equivalents/case/whitespace group; accents and name words survive.

    Only known structured identifiers compact presentation separators. This is a
    candidate grouping key, never evidence that native/OCR text is visible.
    """
    value = " ".join(unicodedata.normalize("NFC", value).casefold().split())
    value = unicodedata.normalize("NFC", value)
    if category in _STRUCTURED:
        value = "".join(char for char in value if char not in _SEPARATORS)
    return category, value


def _fold_with_offsets(value, *, accents=False, compact=False):
    """Fold grapheme clusters while retaining complete original source spans."""
    chars, offsets, index = [], [], 0
    while index < len(value):
        end = index + 1
        while end < len(value) and unicodedata.combining(value[end]):
            end += 1
        cluster = unicodedata.normalize("NFC", value[index:end]).casefold()
        for char in cluster:
            if compact and (char.isspace() or char in _SEPARATORS):
                continue
            folded = char
            if accents and char != "ñ":
                folded = "".join(c for c in unicodedata.normalize("NFD", char)
                                 if not unicodedata.combining(c))
            for component in folded:
                component = " " if component.isspace() else component
                if component == " " and chars and chars[-1] == " ":
                    offsets[-1] = (offsets[-1][0], end)
                else:
                    chars.append(component)
                    offsets.append((index, end))
        index = end
    return "".join(chars), offsets


def _word_char(char):
    return char.isalnum() or char == "_" or bool(unicodedata.combining(char))


def literal_spans(text, value, *, accents=False, compact=False, embedded=False,
                  email=False):
    """Exact literal bounded search; no regex and no discarded name boundaries."""
    haystack, offsets = _fold_with_offsets(text, accents=accents, compact=compact)
    needle = _fold_with_offsets(value, accents=accents, compact=compact)[0].strip()
    if not needle:
        return
    position = 0
    while (position := haystack.find(needle, position)) >= 0:
        end = position + len(needle)
        left = haystack[position - 1] if position else ""
        right = haystack[end] if end < len(haystack) else ""
        if compact:
            # Compaction may join an identifier to the next prose word. Its
            # source whitespace still marks a boundary (not an identity digit).
            source_start, source_end = offsets[position][0], offsets[end - 1][1]
            left = text[source_start - 1] if source_start else ""
            right = text[source_end] if source_end < len(text) else ""
        boundary = lambda char: bool(char) and (_word_char(char) or (email and char in "@.+-"))
        if embedded or not (boundary(left) or boundary(right)):
            yield offsets[position][0], offsets[end - 1][1]
        position += len(needle)


def identity_spans(text, category, value, *, embedded=False):
    """Conservative identity occurrences with source offsets, including NFD text."""
    return literal_spans(text, value, compact=category in _STRUCTURED,
                         embedded=embedded, email=category == "EMAIL")
