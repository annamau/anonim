"""Desktop dispatch and lifecycle contracts, without importing native GUI code."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from anonim_core import process
from anonim_core.models import ModelPaths
from desktop import runtime


class DesktopTests(unittest.TestCase):
    def test_source_and_external_python_commands_are_unchanged(self):
        command = [sys.executable, '-m', 'anonim_core.engine_worker', '--input', 'á b.json']
        with patch.object(sys, 'frozen', False, create=True):
            self.assertEqual(process.worker_command(command), command)
        with patch.object(sys, 'frozen', True, create=True):
            external = ['/external specialist/bin/python', *command[1:]]
            self.assertEqual(process.worker_command(external), external)

    def test_frozen_allowlist_and_unicode_arguments(self):
        executable = '/Applications/AFIM Ligero á.app/Contents/MacOS/AFIM Lite'
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', executable):
            command = [executable, '-m', 'anonim_core.pipeline_worker', '--input', '/tmp/á b.pdf']
            self.assertEqual(process.worker_command(command), [executable, '--anonim-worker', *command[2:]])
            with self.assertRaises(ValueError):
                process.worker_command([executable, '-m', 'http.server'])

    def test_dispatch_rejects_unknown_target_before_import(self):
        with patch('importlib.import_module') as load:
            with self.assertRaises(ValueError):
                runtime.dispatch_worker(['--anonim-worker', 'os'])
            load.assert_not_called()

    def test_dispatch_restores_argv_and_does_not_import_gui(self):
        old = sys.argv
        module = Mock()
        with patch('importlib.import_module', return_value=module) as load:
            self.assertTrue(runtime.dispatch_worker(['--anonim-worker', 'anonim_core.engine_worker', '--threads', '1']))
            load.assert_called_once_with('anonim_core.engine_worker')
            module.main.assert_called_once_with()
        self.assertIs(sys.argv, old)

    def test_frozen_paths_ignore_local_cache_and_lite_override(self):
        with tempfile.TemporaryDirectory(prefix='AFIM á ') as directory:
            base = Path(directory)
            with patch.object(sys, 'frozen', True, create=True), patch.object(sys, '_MEIPASS', directory, create=True), patch.dict(os.environ, {'ANONIM_RESOURCES':'/absent/cache', 'ANONIM_RUNTIME':'/absent/runtime', 'ANONIM_LITE_PYTHON':'/absent/python'}):
                paths = ModelPaths.default()
                self.assertEqual(paths.lite_python, Path(sys.executable))
                self.assertEqual(paths.tessdata, base / 'resources/tessdata')
                self.assertFalse(paths.available()['specialist'])
                runtime.configure_environment()
                self.assertEqual(os.environ['ANONIM_TESSERACT'], str(base / 'resources/ocr' / ('tesseract.exe' if os.name == 'nt' else 'tesseract')))
                self.assertEqual(os.environ['HF_HUB_OFFLINE'], '1')

    def test_case_root_is_user_local_and_private(self):
        with tempfile.TemporaryDirectory(prefix='AFIM á ') as directory:
            with patch.dict(os.environ, {'LOCALAPPDATA':directory}, clear=True):
                self.assertEqual(runtime.case_root(platform='win32', home=Path('/unused')), Path(directory) / 'Anonim/cases')
            with patch.dict(os.environ, {}, clear=True):
                root = runtime.case_root(platform='darwin', home=Path(directory))
                self.assertEqual(root, Path(directory) / 'Library/Caches/Anonim/cases')

    def test_close_stops_children_and_cleans_store_once(self):
        store, server = Mock(), Mock()
        controller = runtime.Lifecycle(server, store)
        with patch('anonim_core.process.stop_all_workers') as stop:
            controller.close()
            controller.close()
            store.close.assert_called_once_with()
            stop.assert_called_once_with()
            server.shutdown.assert_called_once_with()
            server.server_close.assert_called_once_with()


class ResourceIntegrityTests(unittest.TestCase):
    def test_missing_bundled_spacy_resources_are_not_available(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(sys, 'frozen', True, create=True), patch.object(sys, '_MEIPASS', directory, create=True):
                paths = ModelPaths.default()
                self.assertFalse(paths.available()['lite'])

    def test_explicit_specialist_paths_survive_frozen_defaults(self):
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, '_MEIPASS', '/bundle', create=True), patch.dict(os.environ, {'ANONIM_SPECIALIST_PYTHON':'/Specialist á/bin/python', 'ANONIM_SPECIALIST_MODEL':'/Models á/pii'}):
            paths = ModelPaths.default()
            self.assertEqual(paths.specialist_python, Path('/Specialist á/bin/python'))
            self.assertEqual(paths.specialist_model, Path('/Models á/pii'))


if __name__ == '__main__':
    unittest.main()
