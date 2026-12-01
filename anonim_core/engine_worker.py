"""Offline model subprocess. JSON input and source offsets stay on this machine."""
import argparse
import json
import os
from pathlib import Path
import sys

from anonim_core.text import network_guard, source_span, text_chunks


LABELS = ["person", "organization", "address", "email", "phone_number", "national_id_number",
          "tax_id", "iban", "account_number", "government_id", "street_address", "city",
          "postal_code", "state_or_region"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=["lite", "specialist"], required=True)
    parser.add_argument("--threads", type=int, choices=[1, 4], required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    for name in ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"]:
        os.environ[name] = str(args.threads)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      TOKENIZERS_PARALLELISM="false", USE_FLASHDEBERTA="0")
    network_guard()
    try:
        from .presidio_support import load_recognizers, predict_checks
        recognizers = load_recognizers()
    except ImportError:
        print(json.dumps({"event":"error", "message":"Faltan los reconocedores locales de Presidio. Ejecute la preparación del piloto."}), flush=True)
        raise SystemExit(2) from None
    if args.backend == "lite":
        import spacy
        model = spacy.load("es_core_news_sm", exclude=["morphologizer", "parser", "senter", "attribute_ruler", "lemmatizer"])

        def predict(text):
            return [{"start": item.start_char, "end": item.end_char, "label": item.label_, "confidence": 1.0}
                    for item in model(text).ents]
    else:
        import torch
        from gliner2 import AutoExtractor
        torch.set_num_threads(args.threads)
        torch.set_num_interop_threads(1)
        model = AutoExtractor.from_pretrained(str(args.model), local_files_only=True, map_location="cpu")
        model.eval()

        def predict(text):
            found = {}
            with torch.inference_mode():
                for offset, chunk in text_chunks(text):
                    result = model.extract_entities(chunk, LABELS, threshold=.3, include_confidence=True, include_spans=True)
                    for label, items in result.get("entities", {}).items():
                        for item in items:
                            start, end, _ = source_span(item, chunk, offset)
                            key = (start, end, label)
                            prediction = {"start": start, "end": end, "label": label,
                                          "confidence": float(item["confidence"])}
                            if key not in found or prediction["confidence"] > found[key]["confidence"]:
                                found[key] = prediction
            return list(found.values())

    payload = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(payload.get("pages"), list) or len(payload["pages"]) > 50:
        raise ValueError("Invalid page payload")
    for page in payload["pages"]:
        predictions = {}
        for name in ["native", "ocr"]:
            text = page["channels"][name]["text"]
            if not isinstance(text, str) or len(text) > 1000000:
                raise ValueError("Invalid text payload")
            predictions[name] = (predict(text) + predict_checks(text, recognizers)) if text.strip() else []
        print(json.dumps({"event": "page", "index": page["index"], "predictions": predictions}), flush=True)
    print(json.dumps({"event": "complete", "torch_imported": "torch" in sys.modules,
                      "providers": ["spacy" if args.backend == "lite" else "gliner2", "presidio"]}), flush=True)


if __name__ == "__main__":
    main()
