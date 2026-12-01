"""Reject macOS bundles that depend on developer paths or a newer declared OS."""
import json
from pathlib import Path
import re
import subprocess


def version(value):
    return tuple(int(p) for p in value.split('.')) + (0,) * (3 - len(value.split('.')))


def audit_macos(bundle, minimum='15.0'):
    root = bundle / 'Contents'
    results, failures = [], []
    magic_values = {b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca'}
    for path in root.rglob('*'):
        if not path.is_file() or path.is_symlink():
            continue
        with path.open('rb') as handle:
            if handle.read(4) not in magic_values:
                continue
        load = subprocess.run(['otool', '-l', str(path)], capture_output=True, text=True, check=True).stdout
        minimums = re.findall(r'\bminos\s+(\d+(?:\.\d+)+)', load)
        for command in load.split('Load command '):
            if 'LC_VERSION_MIN_MACOSX' in command:
                minimums.extend(re.findall(r'\bversion\s+(\d+(?:\.\d+)+)', command))
        links = subprocess.run(['otool', '-L', str(path)], capture_output=True, text=True, check=True).stdout
        dependencies = [line.strip().split(' (', 1)[0] for line in links.splitlines()[1:]]
        external = [d for d in dependencies if d.startswith('/') and not d.startswith(('/usr/lib/', '/System/Library/'))]
        rpaths = re.findall(r'cmd LC_RPATH\n.*?\n\s*path (.*?) \(offset', load)
        external.extend(p for p in rpaths if p.startswith('/') and not p.startswith(('/usr/lib/', '/System/Library/')))
        if external or any(version(v) > version(minimum) for v in minimums):
            failures.append(str(path.relative_to(root)))
        results.append({'path':str(path.relative_to(root)), 'minimum':minimums, 'external':external})
    payload = {'ok':not failures, 'declared_minimum':minimum, 'binaries':results, 'failures':failures}
    if failures:
        raise RuntimeError('macOS dependency audit failed: ' + json.dumps(payload))
    return payload
