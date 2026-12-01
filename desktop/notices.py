"""Collect exact installed dependency notices into the distributable."""
import importlib.metadata
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys


def is_notice(path):
    if not re.search(r'license|licence|copying|copyright|notice|readme\.ijg|eula|redistribution', path.name, re.I):
        return False
    if path.suffix.lower() in {'.so', '.dylib', '.dll', '.pyd', '.exe', '.a', '.pyc'}:
        return False
    with path.open('rb') as handle:
        return b'\0' not in handle.read(4096)


def native_dependencies(binary):
    pending, found = [binary.resolve()], set()
    while pending:
        path = pending.pop()
        if path in found:
            continue
        found.add(path)
        load = subprocess.run(['otool', '-l', str(path)], capture_output=True, text=True, check=True).stdout
        rpaths = re.findall(r'cmd LC_RPATH\n.*?\n\s*path (.*?) \(offset', load)
        rpaths = [p.replace('@loader_path', str(path.parent)) for p in rpaths]
        links = subprocess.run(['otool', '-L', str(path)], capture_output=True, text=True, check=True).stdout
        for line in links.splitlines()[1:]:
            dependency = line.strip().split(' (', 1)[0]
            if dependency.startswith(('/usr/lib/', '/System/Library/')):
                continue
            candidates = ([Path(dependency.replace('@loader_path', str(path.parent)))]
                          if not dependency.startswith('@rpath/') else
                          [Path(base) / dependency[len('@rpath/'):] for base in rpaths])
            for item in candidates:
                if item.is_file():
                    pending.append(item.resolve())
                    break
    return found


def collect(destination, tesseract, extra_roots=()):
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True, exist_ok=True)
    packages = []
    for distribution in importlib.metadata.distributions():
        name = distribution.metadata['Name']
        package = destination / 'python-packages' / f'{name}-{distribution.version}'
        package.mkdir(parents=True, exist_ok=True)
        (package / 'METADATA').write_text(distribution.read_text('METADATA') or '', encoding='utf-8')
        notices = []
        for entry in distribution.files or []:
            source = Path(distribution.locate_file(entry))
            if source.is_file() and is_notice(source):
                target = package / str(entry).replace('../', '')
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                notices.append(str(target.relative_to(package)))
        packages.append({'name':name, 'version':distribution.version, 'notices':notices})
    python_license = Path(sys.base_prefix) / f'lib/python{sys.version_info.major}.{sys.version_info.minor}/LICENSE.txt'
    if not python_license.is_file():
        python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    if not python_license.is_file():
        raise RuntimeError('CPython license text is missing')
    shutil.copy2(python_license, destination / 'CPython-LICENSE.txt')
    roots = set(Path(root).resolve() for root in extra_roots)
    if sys.platform == 'darwin':
        for binary in native_dependencies(tesseract):
            parts = binary.parts
            if 'Cellar' in parts:
                index = parts.index('Cellar')
                roots.add(Path(*parts[:index + 3]))
    native = []
    for root in sorted(roots):
        found = [p for p in root.rglob('*') if p.is_file() and is_notice(p)
                 and not any(part in {'node_modules', '.git'} for part in p.relative_to(root).parts)]
        # Leptonica retains its complete BSD notice at the top of its public header.
        header = root / 'include/leptonica/allheaders.h'
        if not found and header.is_file():
            found = [header]
        if not found:
            raise RuntimeError(f'Native notices missing for {root.name}')
        name = f'{root.parent.name}-{root.name}' if root.parent.parent.name == 'Cellar' else root.name
        for source in found:
            target = destination / 'native' / name / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        native.append({'component':name, 'notices':[str(p.relative_to(root)) for p in found]})
    (destination / 'manifest.json').write_text(json.dumps({'python':packages, 'native':native}, indent=2), encoding='utf-8')
    (destination / 'README.txt').write_text('Third-party notices for the packaged Python runtime, installed packages, model and OCR libraries.\nThe Python package metadata and exact license texts are retained alongside the native notices.\nPyMuPDF/MuPDF states AGPL-3.0 or an Artifex commercial license; see its included COPYING and metadata.\n', encoding='utf-8')
