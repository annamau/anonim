"""Optional Specialist paths persist independently of temporary document cases."""
import json
import os
from pathlib import Path
import tempfile
import unittest
import sys
from unittest.mock import Mock, patch

from desktop import specialist_profile as profiles


class SpecialistProfileTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='Anonim perfil á ')
        self.root = Path(self.temporary.name)
        self.profile = self.root / 'settings' / 'specialist.json'
        self.python = self.root / 'Python especial á' / ('python.exe' if os.name == 'nt' else 'python')
        self.python.parent.mkdir()
        self.python.write_bytes(b'synthetic executable')
        self.python.chmod(0o700)
        self.model = self.root / 'Modelo á'
        self.model.mkdir()
        for name in ['model.safetensors', 'config.json', 'tokenizer.json']:
            (self.model / name).write_bytes(b'synthetic local resource')
        self.values = {'specialist_python':str(self.python), 'specialist_model':str(self.model)}

    def tearDown(self):
        self.temporary.cleanup()

    def write(self, values):
        self.profile.parent.mkdir(parents=True, exist_ok=True)
        self.profile.write_text(json.dumps(values, ensure_ascii=False), encoding='utf-8')

    def test_profile_path_is_outside_case_directory(self):
        with patch('desktop.runtime.case_root', return_value=self.root / 'cases'):
            self.assertEqual(profiles.profile_path(), self.root / 'specialist.json')

    def test_missing_profile_never_scans_developer_caches(self):
        cached_python = self.root / 'runtime/detector-specialist' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        cached_python.parent.mkdir(parents=True)
        cached_python.write_bytes(b'synthetic cached interpreter')
        cached_python.chmod(0o700)
        cached_model = self.root / 'resources/models/gliner2-pii'
        cached_model.mkdir(parents=True)
        for name in ['model.safetensors', 'config.json', 'tokenizer.json']:
            (cached_model / name).write_bytes(b'synthetic cached model')
        environment = {'ANONIM_RESOURCES':str(self.root / 'resources'), 'ANONIM_RUNTIME':str(self.root / 'runtime'),
                       'ANONIM_LITE_PYTHON':'/lite-unchanged', 'ANONIM_TESSERACT':'/ocr-unchanged'}
        original = environment.copy()
        result = profiles.configure(self.profile, environ=environment)
        self.assertEqual(result['status'], 'missing')
        self.assertEqual(environment, original)

    def test_valid_profile_applies_only_the_two_specialist_paths(self):
        self.write(self.values)
        environment = {'ANONIM_LITE_PYTHON':'/lite-unchanged', 'ANONIM_TESSERACT':'/ocr-unchanged'}
        result = profiles.configure(self.profile, environ=environment)
        self.assertEqual(result['status'], 'configured')
        self.assertEqual(environment, {'ANONIM_LITE_PYTHON':'/lite-unchanged',
            'ANONIM_TESSERACT':'/ocr-unchanged', 'ANONIM_SPECIALIST_PYTHON':str(self.python),
            'ANONIM_SPECIALIST_MODEL':str(self.model)})

    def test_explicit_environment_wins_without_reading_profile(self):
        self.write({'unexpected':'invalid profile'})
        environment = {'ANONIM_SPECIALIST_PYTHON':str(self.python), 'ANONIM_SPECIALIST_MODEL':str(self.model)}
        original = environment.copy()
        result = profiles.configure(self.profile, environ=environment)
        self.assertEqual(result['status'], 'explicit')
        self.assertEqual(environment, original)

    def test_partial_environment_does_not_mix_with_profile(self):
        self.write(self.values)
        environment = {'ANONIM_SPECIALIST_PYTHON':str(self.python)}
        result = profiles.configure(self.profile, environ=environment)
        self.assertEqual(result['status'], 'invalid')
        self.assertNotIn('ANONIM_SPECIALIST_MODEL', environment)
        self.assertNotIn(str(self.root), result['message'])

    def test_malformed_or_unexpected_profile_is_actionable_without_path_leaks(self):
        invalid = [{**self.values, 'lite_python':'/must-not-apply'},
                   {**self.values, 'specialist_python':'relative/python'},
                   {**self.values, 'specialist_model':str(self.root / 'private missing')},
                   ['not an object'], {**self.values, 'specialist_python':False}]
        for values in invalid:
            with self.subTest(values_type=type(values).__name__):
                self.write(values)
                environment = {}
                result = profiles.configure(self.profile, environ=environment)
                self.assertEqual(result['status'], 'invalid')
                self.assertTrue(result['message'])
                self.assertNotIn(str(self.root), result['message'])
                self.assertEqual(environment, {})
        self.profile.write_text('{invalid JSON')
        self.assertEqual(profiles.configure(self.profile, environ={})['status'], 'invalid')

    def test_install_writes_private_validated_profile_and_survives_case_cleanup(self):
        profiles.install(self.python, self.model, path=self.profile)
        self.assertEqual(json.loads(self.profile.read_text(encoding='utf-8')), self.values)
        if os.name == 'posix':
            self.assertEqual(self.profile.stat().st_mode & 0o777, 0o600)
            self.assertEqual(self.profile.parent.stat().st_mode & 0o777, 0o700)
        session = self.profile.parent / 'cases/session'
        session.mkdir(parents=True)
        (session / 'synthetic-case.txt').write_text('synthetic')
        from desktop.runtime import Lifecycle
        with patch('anonim_core.process.stop_all_workers'):
            Lifecycle(Mock(), Mock(), session).close()
        self.assertFalse(session.exists())
        self.assertTrue(self.profile.is_file())
        environment = {}
        self.assertEqual(profiles.configure(self.profile, environ=environment)['status'], 'configured')

    def test_invalid_install_does_not_replace_existing_profile(self):
        self.write(self.values)
        before = self.profile.read_bytes()
        with self.assertRaises(profiles.ProfileError):
            profiles.install(self.root / 'missing interpreter', self.model, path=self.profile)
        self.assertEqual(self.profile.read_bytes(), before)

    def test_install_cli_writes_profile_without_loading_gui(self):
        from desktop.main import main
        report = self.root / 'report.json'
        with patch('desktop.specialist_profile.profile_path', return_value=self.profile), \
             patch.object(sys, 'argv', ['Anonim', '--install-specialist-profile',
                          '--specialist-python', str(self.python), '--specialist-model', str(self.model),
                          '--report', str(report)]), patch.dict(sys.modules, {'webview':None}):
            main()
        self.assertEqual(json.loads(self.profile.read_text(encoding='utf-8')), self.values)
        self.assertEqual(json.loads(report.read_text())['specialist_profile']['status'], 'configured')

    def test_oversized_profile_is_rejected_without_setting_paths(self):
        self.profile.parent.mkdir()
        self.profile.write_text(' ' * 16385)
        environment = {}
        result = profiles.configure(self.profile, environ=environment)
        self.assertEqual(result['status'], 'invalid')
        self.assertEqual(environment, {})


if __name__ == '__main__':
    unittest.main()
