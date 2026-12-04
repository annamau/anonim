"""Reproduce a repeated numbered address missed by automatic OCR segmentation."""
import hashlib
from types import SimpleNamespace

import pymupdf as fitz
import pytest
from PIL import Image

from anonim_core.document import extract_page
from anonim_core.export import export_case
from anonim_core.fields import detect_fields


ADDRESS = "CTRA NUBARRIA, 5439 B"


def tsv(rows):
    lines = ["level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"]
    for row, (y, value, *position) in enumerate(rows, 1):
        left = position[0] if position else 40
        for index, word in enumerate(value.split(), 1):
            width = len(word) * 7
            lines.append(f"5\t1\t1\t1\t{row}\t{index}\t{left}\t{y}\t{width}\t15\t98\t{word}")
            left += width + 5
    return ("\n".join(lines) + "\n").encode()


def test_sparse_read_finds_only_missing_copy_of_the_known_street(tmp_path, monkeypatch):
    (tmp_path / "spa.traineddata").touch()
    def read(command, **kwargs):
        rows = [(100, ADDRESS), (320, "PLAZO DE ENTREGA")]
        if command[command.index("--psm") + 1] == "11":
            rows += [(540, "CTRA NUBARRIA,"), (542, "5439B", 158), (650, "Calle Muestra 13")]
        return SimpleNamespace(stdout=tsv(rows))
    monkeypatch.setattr("anonim_core.ocr.subprocess.run", read)
    with fitz.open() as pdf:
        page = pdf.new_page(width=360, height=360)
        record = extract_page(page, tessdata=tmp_path)
    fields = [f for f in detect_fields(record) if f["category"] == "DIRECCION"]
    assert sorted(round(f["rect"][1], 2) for f in fields) == [.10, .54]
    assert {f["value"].replace(" ", "") for f in fields} == {ADDRESS.replace(" ", "")}


@pytest.mark.parametrize("channel", [0, 1])
def test_export_blocks_full_selected_street_read_back_from_either_download(tmp_path, channel):
    png = tmp_path / "page.png"
    Image.new("RGB", (200, 200), "white").save(png)
    page = {"index": 0, "width": 72, "height": 72, "image_path": str(png),
            "image_sha256": hashlib.sha256(png.read_bytes()).hexdigest(),
            "channels": {}, "regions": [{"selected": True, "category": "DIRECCION", "value": ADDRESS,
                                         "label": "DIRECCION_1", "rect": [.1, .1, .9, .2]}]}
    reads = iter([(ADDRESS if i == channel else "Plazo de entrega", []) for i in range(2)])
    output = tmp_path / "out"
    with pytest.raises(ValueError):
        export_case([page], output, tmp_path, recognise_fn=lambda *args, **kwargs: next(reads))
    assert not list(output.iterdir())
