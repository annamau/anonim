# Native builds only: macOS arm64 on arm64; Windows x64 on Windows x64.
import os
from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules, copy_metadata

root = Path(SPECPATH).parent
staged = Path(os.environ['AFIM_BUILD_RESOURCES']).resolve()
if not (staged / 'tessdata/spa.traineddata').is_file():
    raise SystemExit('Spanish tessdata must be staged before packaging')
ocr = staged / 'ocr' / ('tesseract.exe' if sys.platform == 'win32' else 'tesseract')
if not ocr.is_file():
    raise SystemExit('Native Tesseract must be staged before packaging')
datas = [(str(root / 'prototipo/templates'), 'prototipo/templates'),
         (str(root / 'prototipo/static'), 'prototipo/static'),
         (str(root / 'anonim_core'), 'anonim_core'),
         (str(staged / 'notices'), 'resources/notices'),
         (str(staged / 'build-manifest.json'), 'resources'),
         (str(staged / 'tessdata'), 'resources/tessdata')]
binaries = [(str(ocr), 'resources/ocr')]
if sys.platform == 'win32':
    for dll in (staged / 'ocr').glob('*.dll'):
        binaries.append((str(dll), 'resources/ocr'))
    if not (staged / 'webview2/msedgewebview2.exe').is_file():
        raise SystemExit('A fixed offline WebView2 runtime must be staged')
    datas.append((str(staged / 'webview2'), 'resources/webview2'))
hidden = ['anonim_core.engine_worker', 'anonim_core.pipeline_worker', 'es_core_news_sm', 'zxingcpp']
for package in ['spacy', 'thinc', 'es_core_news_sm', 'presidio_analyzer']:
    data, binary, imports = collect_all(package, filter_submodules=lambda name: '.tests' not in name)
    datas.extend(data)
    binaries.extend(binary)
    hidden.extend(imports)
for package in ['pywebview', 'spacy', 'es-core-news-sm', 'presidio-analyzer', 'PyMuPDF', 'Pillow', 'zxing-cpp', 'cryptography', 'lxml']:
    datas.extend(copy_metadata(package))
a = Analysis([str(root / 'desktop/main.py')], pathex=[str(root)], binaries=binaries,
             datas=datas, hiddenimports=hidden, hookspath=[], runtime_hooks=[],
             excludes=['torch', 'transformers', 'gliner2', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6',
                       'pytest', 'IPython', 'matplotlib', 'scipy', 'pandas', 'tkinter'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [('X utf8', None, 'OPTION'), ('u', None, 'OPTION')],
          exclude_binaries=True, name='Anonim', debug=False,
          bootloader_ignore_signals=False, strip=False, upx=False,
          icon=str(staged / 'anonim.ico') if sys.platform == 'win32' else None,
          console=False, argv_emulation=False,
          target_arch='arm64' if sys.platform == 'darwin' else None)
collection = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='Anonim')
if sys.platform == 'darwin':
    app = BUNDLE(collection, name='Anonim.app', icon=str(staged / 'anonim.icns'), bundle_identifier='local.anonim.lite',
                 info_plist={'CFBundleName':'Anonim', 'CFBundleShortVersionString':'0.1.0',
                             'NSHighResolutionCapable':True, 'LSMinimumSystemVersion':os.environ.get('ANONIM_MACOS_MINIMUM', '15.0'),
                             'NSHumanReadableCopyright':'Anonim — procesamiento local'})
