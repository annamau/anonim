from pathlib import Path
from types import SimpleNamespace
import pytest

from anonim_core.process import WorkerError
from prototipo.afim.state import CaseStore


def test_worker_publishes_file_during_budget_check(tmp_path, monkeypatch):
    staging = tmp_path / ".export-work"
    staging.mkdir()
    source = staging / "reviewed.pdf"
    source.write_bytes(b"synthetic pdf")
    original = Path.is_file

    def publish_after_classification(path):
        present = original(path)
        if path == source and present:
            path.replace(tmp_path / "reviewed.pdf")
        return present

    monkeypatch.setattr(Path, "is_file", publish_after_classification)
    CaseStore._budget(SimpleNamespace(directory=tmp_path))


def test_published_output_counts_toward_case_limit(tmp_path):
    with (tmp_path / "reviewed.pdf").open("wb") as stream:
        stream.truncate(256 * 1024**2 + 1)
    with pytest.raises(WorkerError, match="espacio temporal"):
        CaseStore._budget(SimpleNamespace(directory=tmp_path))


def test_file_already_moved_before_stat_does_not_hide_remaining_files(tmp_path, monkeypatch):
    staging = tmp_path / "staging.pdf"
    final = tmp_path / "reviewed.pdf"
    with staging.open("wb") as stream:
        stream.truncate(256 * 1024**2 + 1)

    def publish_during_walk(path, pattern):
        staging.replace(final)
        yield staging
        yield final

    monkeypatch.setattr(Path, "rglob", publish_during_walk)
    with pytest.raises(WorkerError, match="espacio temporal"):
        CaseStore._budget(SimpleNamespace(directory=tmp_path))
