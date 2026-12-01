"""Review mutations operate on one current case and invalidate affected approvals."""
import math
import secrets

from anonim_core.fields import CATEGORIES
from anonim_core.identity import identity_key


def rectangle(value):
    if (not isinstance(value, list) or len(value) != 4
            or any(type(v) not in (int, float) or not math.isfinite(v) for v in value)):
        raise ValueError("La zona debe tener cuatro coordenadas válidas.")
    x0, y0, x1, y1 = map(float, value)
    if not 0 <= x0 < x1 <= 1 or not 0 <= y0 < y1 <= 1:
        raise ValueError("La zona debe quedar dentro de la página.")
    return [x0, y0, x1, y1]


def page_at(case, index):
    if type(index) is not int or not 0 <= index < len(case.pages):
        raise ValueError("Página inválida.")
    return case.pages[index]


def _touches(rect, box):
    intersection = max(0, min(rect[2], box[2]) - max(rect[0], box[0])) * max(0, min(rect[3], box[3]) - max(rect[1], box[1]))
    area = (box[2] - box[0]) * (box[3] - box[1])
    return area > 0 and intersection / area >= .1


def snap_and_value(page, raw):
    rect = rectangle(raw)
    channels = page["channels"]
    touched = {name: [word for word in channel["words"] if _touches(rect, word["box"])] for name, channel in channels.items()}
    words = [word for values in touched.values() for word in values]
    if words:
        rect = [min(rect[0], *(word["box"][0] for word in words)),
                min(rect[1], *(word["box"][1] for word in words)),
                max(rect[2], *(word["box"][2] for word in words)),
                max(rect[3], *(word["box"][3] for word in words))]
    # Native words can expose already-covered text; retain them privately for checks.
    values = touched.get("native") or touched.get("ocr") or []
    return rectangle(rect), " ".join(word["text"] for word in values)


def _next_label(case, category, value, *, fresh=False):
    key = identity_key(category, value)
    regions = [region for page in case.pages for region in page["regions"]]
    if value.strip() and not fresh:
        for region in regions:
            if identity_key(region["category"], region["value"]) == key:
                return region["label"]
    used = {region["label"] for region in regions}
    index = 1
    while f"{category}_{index}" in used:
        index += 1
    return f"{category}_{index}"


def mutate(case, payload):
    operation = payload.get("op")
    affected = set()
    if operation == "add":
        page = page_at(case, payload.get("page"))
        category = payload.get("category")
        if not isinstance(category, str) or category not in CATEGORIES:
            raise ValueError("Categoría inválida.")
        if len(page["regions"]) >= 1000:
            raise ValueError("La página tiene demasiadas zonas.")
        rect, value = snap_and_value(page, payload.get("rect"))
        page["regions"].append({"id": secrets.token_urlsafe(9), "rect": rect, "category": category,
                                "value": value, "label": _next_label(case, category, value),
                                "selected": True, "source": "manual", "reason": "Zona añadida y ajustada a palabras completas",
                                "uncertain": True})
        affected.add(page["index"])
    elif operation == "delete_many":
        page = page_at(case, payload.get("page"))
        ids = payload.get("ids")
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 1000
                or any(not isinstance(value, str) or not 1 <= len(value) <= 64 for value in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("Seleccione las marcas que desea borrar.")
        requested = set(ids)
        matches = [region for region in page["regions"] if region["id"] in requested]
        if len(matches) != len(ids):
            raise ValueError("Alguna marca ya no está disponible en esta página.")
        # Validate the entire batch before removing anything. The caller records
        # one history snapshot/revision and invalidates every previous export.
        page["regions"] = [region for region in page["regions"] if region["id"] not in requested]
        affected.add(page["index"])
    else:
        matches = [(page, region) for page in case.pages for region in page["regions"] if region["id"] == payload.get("id")]
        if len(matches) != 1:
            raise ValueError("La zona ya no está disponible.")
        page, region = matches[0]
        if operation == "delete":
            page["regions"].remove(region)
            affected.add(page["index"])
        elif operation == "update":
            if not any(key in payload for key in ["rect", "selected", "label"]):
                raise ValueError("No se ha indicado ningún cambio.")
            # Validate the entire mutation before applying any part of it.
            new_rect, new_value = snap_and_value(page, payload["rect"]) if "rect" in payload else (None, region["value"])
            if "selected" in payload and type(payload["selected"]) is not bool:
                raise ValueError("Selección inválida.")
            if "label" in payload:
                allowed = {r["label"] for p in case.pages for r in p["regions"] if r["category"] == region["category"]}
                if not isinstance(payload["label"], str) or payload["label"] not in allowed:
                    raise ValueError("Elija una etiqueta existente de la misma categoría.")
            old_label = region["label"]
            changed_identity = identity_key(region["category"], new_value) != identity_key(region["category"], region["value"])
            final_label = payload.get("label", old_label)
            if changed_identity and "label" not in payload:
                # Moving onto another person's name is not an explicit merge.
                final_label = _next_label(case, region["category"], new_value, fresh=True)
            # Invalidate the union, including pages left behind by a regrouping.
            affected.update(p["index"] for p in case.pages
                            if any(r["label"] in {old_label, final_label} for r in p["regions"]))
            if new_rect is not None:
                region["rect"] = new_rect
                region["value"] = new_value
                region.pop("checks", None)
                region.pop("check_summary", None)
                region["reason"] = "Zona ajustada manualmente; valor candidato del texto nativo/OCR: compruebe el dato y los límites con la imagen."
                region["uncertain"] = True
                affected.add(page["index"])
            region["label"] = final_label
            if "selected" in payload:
                # A combined label/selection command always targets its FINAL
                # group. Old-group siblings retain their previous selection.
                for related_page in case.pages:
                    for related in related_page["regions"]:
                        if related["label"] == final_label:
                            related["selected"] = payload["selected"]
                            affected.add(related_page["index"])
        else:
            raise ValueError("Operación de revisión inválida.")
    for index in affected:
        page = case.pages[index]
        page["revision"] += 1
        page["reviewed"] = False
        page["ocr_reviewed"] = False
    return affected
