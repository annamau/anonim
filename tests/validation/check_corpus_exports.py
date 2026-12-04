"""Verify exported PDF, OCR and text results against the annotated synthetic cases."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np
import pymupdf as fitz

from run_release_corpus import field_scores, image_array


def caption_scores(folder, case, export):
    # The sideways fixture is a scan of the same layout as the vector fixture.
    with fitz.open(folder / "inputs" / case["file"]) as original:
        page = original[0]
        with fitz.open(folder / "inputs" / "01-vector.pdf") as template:
            caption_source = template[0] if case["layout"] == ["scan"] else page
            captions = [
                {"page": 0, "kind": "keep", "field": caption,
                 "rect": list(rect * page.rotation_matrix / fitz.Matrix(page.rect.width, page.rect.height))}
                for caption in ("NIF:", "Firma") for rect in caption_source.search_for(caption)
            ]
        pixmap = page.get_pixmap(dpi=200, alpha=False)
        pixels = np.asarray(pixmap.samples_mv).reshape(pixmap.height, pixmap.width, 3)
        with fitz.open(export) as pdf:
            entry, = pdf[0].get_images(full=True)
            redacted = image_array(pdf.extract_image(entry[0])["image"])
        return field_scores(captions, [pixels], exported=[redacted])


def check(folder, run, gestoria):
    manifest = (folder / "expected.json").read_bytes()
    expected = {case["file"]: case for case in json.loads(manifest) if case["annotations"]}
    results = json.loads((run / "results.json").read_text())
    assert results["expected_sha256"] == hashlib.sha256(manifest).hexdigest()
    cases = {case["file"]: case for case in results["cases"] if case["file"] in expected}
    assert cases.keys() == expected.keys() and len(cases) == (12 if gestoria else 6)
    optional = ("10-poder-qr-firma.pdf", "Firma simulada") if gestoria else ("03-uncaptioned.pdf", "Trazo 1")
    counts = Counter()
    caption_results = {}
    for name, row in cases.items():
        assert row["source_unchanged"] and row["analysis"] == "ready", name
        for mode in ("automatic", "reviewed"):
            outcome = row[mode]
            assert outcome["state"] == "verified" and outcome["structure_ok"], (name, mode)
            assert not outcome["ocr_visible_sensitive"], (name, mode, "visible sensitive text")
            assert len(outcome["fields"]) == len(expected[name]["annotations"])
            for field in outcome["fields"]:
                verdict = "preserved" if field["kind"] == "keep" else "covered"
                if mode == "automatic" and (name, field["field"]) == optional:
                    verdict = "missed_or_partial"
                assert field["verdict"] == verdict, (name, mode, field)
                counts[f"{mode}_{verdict}"] += 1
            for item in outcome.get("text_literal_checks", []):
                if item["kind"] == "remove":
                    assert not item["literal_found"], (name, mode, item)
                    counts[f"{mode}_sensitive_text_checks"] += 1
        if not gestoria:
            caption_results[name] = caption_scores(folder, expected[name], run / "exports" / "automatic" / name)
            for field in caption_results[name]:
                assert field["verdict"] == "preserved", (name, field)
                counts["printed_captions_preserved"] += 1
    assert counts["automatic_sensitive_text_checks"] == (44 if gestoria else 6), counts
    assert counts["printed_captions_preserved"] == (0 if gestoria else 12), counts
    result = {"platform": results["platform"], "counts": dict(counts), "captions": caption_results}
    (run / "export-checks.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["counts"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--gestoria", action="store_true", help="Check the original twelve synthetic gestoría cases")
    args = parser.parse_args()
    check(args.folder, args.run, args.gestoria)
