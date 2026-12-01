"""Stage explicitly supplied native resources, then build on the target host."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys


def stage_file(source, destination):
    try:
        destination.unlink(missing_ok=True)
    except PermissionError:
        if os.name != "nt" or destination.is_symlink() or destination.samefile(source):
            raise
        mode = destination.stat().st_mode
        if not stat.S_ISREG(mode) or mode & stat.S_IWRITE:
            raise
        # Windows refuses to delete a file while its read-only attribute is set.
        destination.chmod(mode | stat.S_IWRITE)
        destination.unlink()
    shutil.copy2(source, destination)


def source_files(root):
    sources = [*root.glob('anonim_core/*.py'), *root.glob('prototipo/afim/*.py'),
               *root.glob('prototipo/static/**/*'), *root.glob('prototipo/templates/**/*'),
               root / 'prototipo/server.py', root / 'desktop/main.py',
               root / 'desktop/runtime.py', root / 'desktop/selftest.py',
               root / 'desktop/workflow_probe.py',
               root / 'desktop/render_icon.py',
               root / 'desktop/specialist_profile.py']
    return sorted(path for path in sources if path.is_file())


def create_icons(source, staged):
    from PIL import Image, ImageOps
    with Image.open(source) as logo:
        image = ImageOps.contain(logo.convert('RGBA'), (1024, 1024), Image.Resampling.LANCZOS)
        square = Image.new('RGBA', (1024, 1024))
        square.alpha_composite(image, ((1024 - image.width) // 2, (1024 - image.height) // 2))
        square.save(staged / 'anonim.icns', format='ICNS')
        square.save(staged / 'anonim.ico', format='ICO', sizes=[(n, n) for n in (16, 32, 48, 64, 128, 256)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tesseract', type=Path, required=True)
    parser.add_argument('--tessdata', type=Path, required=True)
    parser.add_argument('--webview2', type=Path)
    parser.add_argument('--native-notices', type=Path, action='append', default=[])
    parser.add_argument('--minimum-macos', default='15.0')
    parser.add_argument('--output', type=Path, default=Path('deliverables/desktop'))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.output.resolve()
    staged = output / 'resources'
    staged.mkdir(parents=True, exist_ok=True)
    (staged / 'tessdata').mkdir(exist_ok=True)
    for language in ['spa', 'eng']:
        source = args.tessdata / f'{language}.traineddata'
        if not source.is_file():
            raise SystemExit(f'Missing {language} tessdata')
        stage_file(source, staged / 'tessdata' / source.name)
    ocr = staged / 'ocr'
    ocr.mkdir(exist_ok=True)
    source = args.tesseract.resolve()
    if not source.is_file():
        raise SystemExit('Native Tesseract executable is missing')
    stage_file(source, ocr / ('tesseract.exe' if os.name == 'nt' else 'tesseract'))
    if os.name == 'nt':
        for dll in source.parent.glob('*.dll'):
            stage_file(dll, ocr / dll.name)
        if args.webview2 is None or not (args.webview2 / 'msedgewebview2.exe').is_file():
            raise SystemExit('Pass --webview2 with a fixed offline native WebView2 runtime')
        shutil.copytree(args.webview2, staged / 'webview2', dirs_exist_ok=True)
    sys.path.insert(0, str(root))
    from desktop.notices import collect
    notice_roots = [*args.native_notices]
    if os.name == 'nt':
        notice_roots.extend([source.parent, args.webview2])
    collect(staged / 'notices', source, notice_roots)
    sources = source_files(root)
    manifest = {'source_sha256':{str(path.relative_to(root)):hashlib.sha256(path.read_bytes()).hexdigest()
                                 for path in sorted(sources) if path.is_file()},
                'ocr_sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
    (staged / 'build-manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    create_icons(root / 'prototipo/static/brand/anonim-icon.png', staged)
    env = {**os.environ, 'AFIM_BUILD_RESOURCES':str(staged), 'ANONIM_MACOS_MINIMUM':args.minimum_macos}
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
                    '--distpath', str(output / 'dist'), '--workpath', str(output / 'work'),
                    str(root / 'desktop/afim.spec')], cwd=root, env=env, check=True)
    binary = output / 'dist' / ('Anonim.app/Contents/MacOS/Anonim' if sys.platform == 'darwin' else 'Anonim/Anonim.exe')
    if sys.platform == 'darwin':
        from desktop.audit import audit_macos
        audit = audit_macos(output / 'dist/Anonim.app', args.minimum_macos)
        (output / 'macos-audit.json').write_text(json.dumps(audit, indent=2), encoding='utf-8')
    subprocess.run([str(binary), '--self-test', '--report', str(output / 'self-test.json')], check=True)


if __name__ == '__main__':
    main()
