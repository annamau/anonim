"""Local OCR with strict output validation and explicit review flags."""
import csv
import io
import os
import re
import subprocess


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


def recognise(png, tessdata, threads=1, timeout=60):
    env = {**os.environ, "OMP_THREAD_LIMIT": str(threads)}
    result = subprocess.run([
        os.environ.get("ANONIM_TESSERACT", "tesseract"), "stdin", "stdout", "--tessdata-dir", str(tessdata),
        "-l", "spa", "--oem", "1", "--psm", "3", "-c", "tessedit_create_tsv=1",
    ], input=png, capture_output=True, env=env, check=True, timeout=timeout)
    return tsv_text(result.stdout.decode())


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
