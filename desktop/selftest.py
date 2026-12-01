"""Synthetic bundled-resource probes; no private input and no network access."""
import importlib.metadata
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def probe():
    from PIL import Image, ImageDraw
    from anonim_core.models import ModelPaths, detect
    from anonim_core.ocr import recognise
    from anonim_core.text import network_guard
    import zxingcpp
    import es_core_news_sm

    started = time.monotonic()
    network_guard()
    from desktop.workflow_probe import probe as workflow_probe
    workflows = workflow_probe()
    paths = ModelPaths.default()
    if not paths.available()['lite'] or not paths.available()['ocr']:
        raise RuntimeError('Bundled resources unavailable')
    canvas = Image.new('RGB', (1100, 200), 'white')
    ImageDraw.Draw(canvas).text((35, 60), 'AFIM PRUEBA LOCAL 12345', fill='black', font_size=56)
    png = io.BytesIO()
    canvas.save(png, format='PNG')
    text, words = recognise(png.getvalue(), paths.tessdata)
    if 'PRUEBA' not in text or not words:
        raise RuntimeError('Bundled Spanish OCR probe failed')
    symbol = zxingcpp.create_barcode('ANONIM LOCAL PROBE', zxingcpp.BarcodeFormat.QRCode)
    bitmap = zxingcpp.write_barcode_to_image(symbol, scale=5)
    image = Image.frombytes('L', (bitmap.shape[1], bitmap.shape[0]), bytes(bitmap))
    if len(zxingcpp.read_barcodes(image)) != 1:
        raise RuntimeError('Bundled QR decoder probe failed')
    with tempfile.TemporaryDirectory(prefix='AFIM prueba á ') as directory:
        pages = [{'index':0, 'channels':{'native':{'text':'María García DNI 12345678Z'}, 'ocr':{'text':''}}}]
        predictions, stats = detect(pages, 'lite', 1, Path(directory), paths)
        if not predictions[0]['native'] or stats['torch_imported'] or 'presidio' not in stats['providers']:
            raise RuntimeError('Bundled Lite/Presidio probe failed')
    versions = {name:importlib.metadata.version(name) for name in
                ['pywebview', 'spacy', 'es-core-news-sm', 'presidio-analyzer', 'PyMuPDF', 'Pillow', 'zxing-cpp', 'cryptography', 'lxml']}
    tesseract = Path(os.environ['ANONIM_TESSERACT'])
    version = subprocess.run([str(tesseract), '--version'], capture_output=True, check=True, text=True).stdout.splitlines()[0]
    return {'ok': True, **workflows, 'frozen': bool(getattr(sys, 'frozen', False)), 'python': sys.version.split()[0],
            'versions': versions, 'tesseract': version, 'resources': paths.available(),
            'ocr': True, 'lite': True, 'presidio': True, 'barcode': hasattr(zxingcpp, 'read_barcodes'),
            'qr_decode': True, 'paths': {'executable':sys.executable, 'tessdata':str(paths.tessdata),
                                       'tesseract':str(tesseract), 'spacy_model':str(Path(es_core_news_sm.__file__).parent)},
            'torch_imported': stats['torch_imported'], 'lite_metrics': stats,
            'seconds': time.monotonic() - started}
