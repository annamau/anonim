"""Explicit local engine choices; the web process never imports either model."""
from dataclasses import dataclass
import os
import shutil
import sys
from pathlib import Path

from anonim_core.process import WorkerError, private_json, run_process


@dataclass(frozen=True)
class ModelPaths:
    lite_python: Path
    specialist_python: Path
    specialist_model: Path
    tessdata: Path

    @classmethod
    def default(cls):
        if getattr(sys, "frozen", False):
            resources = Path(sys._MEIPASS) / "resources"
            return cls(
                Path(sys.executable),
                Path(os.environ.get("ANONIM_SPECIALIST_PYTHON", resources / "optional-specialist/python")),
                Path(os.environ.get("ANONIM_SPECIALIST_MODEL", resources / "optional-specialist/model")),
                resources / "tessdata",
            )
        cache = Path(os.environ.get("ANONIM_RESOURCES", Path.home() / "Library/Caches/Anonim-benchmark"))
        runtime = Path(os.environ.get("ANONIM_RUNTIME", Path.home() / "Library/Caches/Anonim-pilot"))
        executable = "Scripts/python.exe" if os.name == "nt" else "bin/python"
        return cls(
            Path(os.environ.get("ANONIM_LITE_PYTHON", runtime / "detector-lite" / executable)),
            Path(os.environ.get("ANONIM_SPECIALIST_PYTHON", runtime / "detector-specialist" / executable)),
            Path(os.environ.get("ANONIM_SPECIALIST_MODEL", cache / "models/gliner2-pii")),
            Path(os.environ.get("ANONIM_TESSDATA", cache / "tessdata")),
        )

    def available(self):
        lite = self.lite_python.is_file()
        if getattr(sys, "frozen", False) and self.lite_python.resolve() == Path(sys.executable).resolve():
            model_package = Path(sys._MEIPASS) / "es_core_news_sm"
            lite = lite and any(all((config.parent / name).is_file()
                                   for name in ["config.cfg", "tokenizer", "ner/model", "tok2vec/model"])
                               for config in model_package.glob("*/config.cfg"))
        return {
            "lite": lite,
            "specialist": self.specialist_python.is_file() and all(
                (self.specialist_model / name).is_file()
                for name in ["model.safetensors", "config.json", "tokenizer.json"]),
            "ocr": (self.tessdata / "spa.traineddata").is_file()
                   and shutil.which(os.environ.get("ANONIM_TESSERACT", "tesseract")) is not None,
        }


def detect(pages, engine, threads, directory, paths, *, cancel=None, on_progress=None):
    if engine not in {"lite", "specialist"} or type(threads) is not int or threads not in {1, 4}:
        raise ValueError("Motor o número de hilos inválido.")
    if not paths.available().get(engine):
        raise WorkerError("resources")
    directory = Path(directory)
    input_path = directory / "detector-input.json"
    private_json(input_path, {"pages": [{"index": p["index"], "channels": {
        name: {"text": p["channels"][name]["text"]} for name in ["native", "ocr"]}}
        for p in pages]})
    interpreter = paths.lite_python if engine == "lite" else paths.specialist_python
    results, complete = {}, []

    def receive(event):
        if event["event"] == "page":
            index = event["index"]
            if type(index) is not int or index in results or index not in {p["index"] for p in pages}:
                raise WorkerError("protocol")
            results[index] = event["predictions"]
            if on_progress:
                on_progress(len(results), len(pages))
        elif event["event"] == "complete":
            complete.append(event)

    stats = run_process([str(interpreter), "-m", "anonim_core.engine_worker", "--backend", engine,
                         "--threads", str(threads), "--model", str(paths.specialist_model),
                         "--input", str(input_path)], directory=directory, on_event=receive, cancel=cancel,
                        memory_limit=(768 * 1024**2 if engine == "lite" else 4 * 1024**3))
    if len(results) != len(pages) or len(complete) != 1:
        raise WorkerError("protocol")
    stats.update(network_disabled=True, torch_imported=complete[0]["torch_imported"],
                 providers=complete[0].get("providers", []))
    if "presidio" not in stats["providers"]:
        raise WorkerError("resources", "El detector no ha cargado los reconocedores locales de Presidio.")
    if engine == "lite" and stats["torch_imported"]:
        raise WorkerError("resources", "La instalación Ligero está cargando recursos de Especialista.")
    return results, stats
