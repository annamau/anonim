"""Normal native startup must not add Python bytecode to signed resources."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('import_process', ['current', 'child'])
def test_runtime_imports_leave_signed_source_directory_unchanged(tmp_path, import_process):
    module = tmp_path / 'signed_resource_probe.py'
    module.write_text('VALUE = 42\n')
    script = '''
import json, pathlib, runpy, subprocess, sys
assert not sys.dont_write_bytecode, 'Probe must start as normal Python, without -B'
runtime, directory, mode = sys.argv[1:]
runpy.run_path(runtime)['configure_environment']()
source = pathlib.Path(directory)
sys.path.insert(0, directory)
if mode == 'current':
    import signed_resource_probe
    assert signed_resource_probe.VALUE == 42
else:
    subprocess.run([sys.executable, '-c',
        'import signed_resource_probe; assert signed_resource_probe.VALUE == 42'],
        cwd=source, check=True)
print(json.dumps(sorted(str(path.relative_to(source)) for path in source.rglob('*') if path.is_file())))
'''
    env = {key: value for key, value in os.environ.items()
           if key not in {'PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX', 'PYTHONPATH'}}
    result = subprocess.run([sys.executable, '-c', script, str(ROOT / 'desktop/runtime.py'),
                             str(tmp_path), import_process], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == ['signed_resource_probe.py']
