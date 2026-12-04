"""Local OCR with strict output validation and explicit review flags."""
import csv
import io
import os
import re
import subprocess
import time

from .spanish_geography import numbered_street_key
from .text import anchor_spans


def tsv_text(raw):
    if not raw.startswith("level\tpage_num\t"):
        raise ValueError("OCR output is not TSV; refusing to treat it as an empty page")
    words, parts, offset, last_line = [], [], 0, None
    for row in csv.DictReader(io.StringIO(raw), delimiter="\t", quoting=csv.QUOTE_NONE):
        value = row.get("text", "").strip()
        if row.get("level") != "5" or not value:
            continue
        line = tuple(row[k] for k in ("block_num", "par_num", "line_num"))
        separator = "" if last_line is None else (" " if line == last_line else "\n")
        parts.append(separator)
        offset += len(separator)
        words.append({
            "start": offset, "end": offset + len(value),
            "bbox": [int(row[k]) for k in ("left", "top", "width", "height")],
            "confidence": float(row["conf"]),
        })
        parts.append(value)
        offset += len(value)
        last_line = line
    return "".join(parts), words


def recognise(png, tessdata, threads=1, timeout=60, *, segmentation=3):
    env = {**os.environ, "OMP_THREAD_LIMIT": str(threads)}
    result = subprocess.run([
        os.environ.get("ANONIM_TESSERACT", "tesseract"), "stdin", "stdout", "--tessdata-dir", str(tessdata),
        "-l", "spa", "--oem", "1", "--psm", str(segmentation), "-c", "tessedit_create_tsv=1",
    ], input=png, capture_output=True, env=env, check=True, timeout=timeout)
    return tsv_text(result.stdout.decode())


def _street_occurrences(text, words, needle):
    """Match complete words on one physical row, even across TSV line breaks."""
    for start, end in anchor_spans(text, needle):
        row = [w for w in words if w["start"] < end and start < w["end"]]
        if not row:
            continue
        outside = text[row[0]["start"]:start] + text[end:row[-1]["end"]]
        boxes = [w["bbox"] for w in row]
        if any(c.isalnum() for c in outside):
            continue
        if max(y for x, y, w, h in boxes) >= min(y + h for x, y, w, h in boxes):
            continue
        if any(b[0] < a[0] or b[0] - (a[0] + a[2]) > 4 * max(a[3], b[3])
               for a, b in zip(boxes, boxes[1:])):
            continue
        yield row, (boxes[0][0], min(b[1] for b in boxes),
                    max(x + w for x, y, w, h in boxes), max(y + h for x, y, w, h in boxes))


def recognise_source(png, tessdata, threads=1, timeout=60):
    """Recover a separate occurrence of a numbered street that layout OCR already read."""
    started = time.monotonic()
    text, words = recognise(png, tessdata, threads, timeout)
    known = dict.fromkeys(" ".join(key) for line in text.splitlines()
                          if (key := numbered_street_key(line)))
    if not known:
        return text, words
    remaining = max(.01, timeout - (time.monotonic() - started))
    sparse, candidates = recognise(png, tessdata, threads, remaining, segmentation=11)
    for needle in known:
        seen = [rect for _, rect in _street_occurrences(text, words, needle)]
        for row, rect in _street_occurrences(sparse, candidates, needle):
            if any(rect[0] < r[2] and r[0] < rect[2] and rect[1] < r[3] and r[1] < rect[3] for r in seen):
                continue
            for index, word in enumerate(row):
                value = sparse[word["start"]:word["end"]]
                text += (" " if index else "\n") + value
                words.append(dict(word, start=len(text) - len(value), end=len(text)))
            seen.append(rect)
    return text, words


def review_status(text, words):
    """Prioritise OCR review without asserting that confidence proves accuracy."""
    low_confidence = []
    identifier_like = []
    for index, word in enumerate(words):
        value = text[word["start"]:word["end"]]
        if word["confidence"] < 85 and any(char.isalnum() for char in value):
            low_confidence.append(index)
        compact = re.sub(r"[^A-Za-z0-9]", "", value)
        if len(compact) >= 8 and any(char.isdigit() for char in compact):
            identifier_like.append(index)
    return {"required": True, "low_confidence_words": low_confidence,
            "identifier_like_words": identifier_like,
            "reason": "OCR requires visual review; high confidence does not verify identifiers"}
