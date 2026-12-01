"""Pure, literal custom-term review commands over native and OCR word geometry."""
import copy
import secrets
import unicodedata

from anonim_core.fields import CATEGORIES
from anonim_core.identity import identity_key, literal_spans
from .review import rectangle


MAX_TERMS = 50
MAX_TERM_CHARS = 200
MAX_REGIONS_PER_PAGE = 1000
MAX_NEW_REGIONS = 5000
MAX_MATCHES = 10000


def _validate_term(term):
    if (not isinstance(term, str) or not 1 <= len(term) <= MAX_TERM_CHARS
            or not term.strip() or not any(c.isalnum() for c in term)
            or any(unicodedata.category(c).startswith("C") and not c.isspace() for c in term)):
        raise ValueError("Escriba un término literal de hasta 200 caracteres.")
    return term.strip()


def _entry(operation, term, category):
    if not isinstance(operation, str) or operation not in {"include", "exclude"}:
        raise ValueError("Operación de término inválida.")
    if operation == "include":
        if not isinstance(category, str) or category not in CATEGORIES:
            raise ValueError("Categoría inválida.")
    elif category is not None:
        raise ValueError("Una exclusión no necesita categoría.")
    return {"term": _validate_term(term), "operation": operation, "category": category}


def _contains(outer, inner):
    return all(outer[i] <= inner[i] + 1e-7 if i < 2 else outer[i] >= inner[i] - 1e-7 for i in range(4))


def _manual(region):
    source = region.get("source")
    return source == "manual" or isinstance(source, (list, tuple)) and "manual" in source


def _geometry(channel, start, end):
    text = channel["text"]
    words = [word for word in channel["words"] if word["start"] < end and word["end"] > start]
    if not words or any(text[word["start"]:word["end"]] != word["text"] for word in words):
        raise ValueError("No se puede ajustar el término a palabras completas.")
    if any(text[i].isalnum() and not any(w["start"] <= i < w["end"] for w in words)
           for i in range(start, end)):
        raise ValueError("No se puede ajustar el término a palabras completas.")
    lines = {}
    for word in words:
        rectangle(word["box"])
        # Some extraction channels use a list for the block/line identifier.
        line = word.get("line", 0)
        key = tuple(line) if isinstance(line, list) else line
        lines.setdefault(key, []).append(word)
    result = []
    for values in lines.values():
        rect = [min(w["box"][i] for w in values) if i < 2 else max(w["box"][i] for w in values) for i in range(4)]
        # Avoid one tall rectangle masking unrelated text between distant words.
        groups = [values] if rect[3] - rect[1] <= .12 else [[w] for w in values]
        for group in groups:
            box = [min(w["box"][i] for w in group) if i < 2 else max(w["box"][i] for w in group) for i in range(4)]
            value = text[min(w["start"] for w in group):max(w["end"] for w in group)]
            result.append((rectangle(box), value))
    return result


def _label(pages, category, term):
    regions = [r for p in pages for r in p["regions"]]
    key = identity_key(category, term)
    for region in regions:
        if identity_key(region["category"], region["value"]) == key:
            return region["label"]
    used = {r["label"] for r in regions}
    index = 1
    while f"{category}_{index}" in used:
        index += 1
    return f"{category}_{index}"


def apply_term(pages, terms, operation, term, category=None):
    """Return (regions_by_page, new_terms, affected_indices), without mutation.

    Include uses one label for this explicit term, reusing only a conservative
    identity match. Existing whole-word masks are not duplicated. Exclude keeps
    candidates available and only deselects automatic, matching subregions fully
    inside a matched line's word geometry. Caller owns approvals and history.
    """
    entry = _entry(operation, term, category)
    if not isinstance(terms, list) or len(terms) > MAX_TERMS:
        raise ValueError("Se admiten como máximo 50 términos.")
    new_terms = []
    duplicate = False
    key = identity_key("OTRO", entry["term"])
    for old in terms:
        if not isinstance(old, dict) or set(old) != {"term", "operation", "category"}:
            raise ValueError("Lista de términos inválida.")
        valid = _entry(old["operation"], old["term"], old["category"])
        same = valid["operation"] == operation and identity_key("OTRO", valid["term"]) == key
        new_terms.append(dict(entry) if same and valid["category"] != category else valid)
        duplicate = duplicate or same
    if not duplicate:
        if len(new_terms) >= MAX_TERMS:
            raise ValueError("Se admiten como máximo 50 términos.")
        new_terms.append(entry)
    result = {p["index"]: copy.deepcopy(p["regions"]) for p in pages}
    if any(len(regions) > MAX_REGIONS_PER_PAGE for regions in result.values()):
        raise ValueError("La página tiene demasiadas zonas.")
    label = _label(pages, category, entry["term"]) if operation == "include" else None
    affected, additions, matches = set(), 0, 0
    for page in pages:
        regions = result[page["index"]]
        for source, channel in page["channels"].items():
            for start, end in literal_spans(channel["text"], entry["term"], accents=True):
                matches += 1
                if matches > MAX_MATCHES:
                    raise ValueError("El término aparece demasiadas veces; use uno más específico.")
                for rect, value in _geometry(channel, start, end):
                    if operation == "include":
                        # Any existing selected enclosing mask already hides the
                        # occurrence, even if its larger field has another label.
                        enclosing = [r for r in regions if _contains(r["rect"], rect)]
                        if any(r.get("selected") for r in enclosing):
                            continue
                        exact = next((r for r in enclosing if _contains(rect, r["rect"])
                                      and r["category"] == category and not _manual(r)), None)
                        if exact is not None:
                            exact["selected"] = True
                            affected.add(page["index"])
                            continue
                        if len(regions) >= MAX_REGIONS_PER_PAGE or additions >= MAX_NEW_REGIONS:
                            raise ValueError("El término crearía demasiadas zonas; use uno más específico.")
                        regions.append(dict(id=secrets.token_urlsafe(9), rect=rect, category=category,
                                            value=value, label=label, selected=True, source=source,
                                            uncertain=True, reason="Término incluido; valor candidato: revise texto e imagen."))
                        additions += 1
                        affected.add(page["index"])
                    else:
                        for region in regions:
                            if (_manual(region) or not region.get("selected")
                                    or not _contains(rect, region["rect"])):
                                continue
                            # Geometry alone is insufficient when a source layer
                            # disagrees with another candidate at those pixels.
                            if any(literal_spans(value, region["value"], accents=True)):
                                region["selected"] = False
                                affected.add(page["index"])
    return result, new_terms, affected
