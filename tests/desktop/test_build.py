import os
from pathlib import Path
import stat
import tempfile
import unittest

from desktop.build import stage_file


class BuildTests(unittest.TestCase):
    def test_rebuild_replaces_readonly_executable_without_changing_source(self):
        with tempfile.TemporaryDirectory(prefix='Anonim á ') as directory:
            root = Path(directory)
            source, target = root / 'source', root / 'tesseract'
            source.write_bytes(b'new')
            target.write_bytes(b'old')
            target.chmod(0o555)
            source.chmod(0o555)
            stage_file(source, target)
            self.assertEqual(target.read_bytes(), b'new')
            self.assertTrue(os.access(target, os.X_OK))
            self.assertEqual(source.read_bytes(), b'new')
            self.assertFalse(source.stat().st_mode & stat.S_IWRITE)


class ManifestTests(unittest.TestCase):
    def test_icon_renderer_is_in_source_manifest(self):
        from desktop.build import source_files
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            renderer = root / 'desktop/render_icon.py'
            renderer.parent.mkdir()
            renderer.write_text('canonical icon renderer\n')
            self.assertIn(renderer, source_files(root))

    def test_nested_brand_asset_is_in_source_manifest(self):
        from desktop.build import source_files
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / 'prototipo/static/brand/anonim-a.png'
            image.parent.mkdir(parents=True)
            image.write_bytes(b'synthetic logo')
            self.assertIn(image, source_files(root))


if __name__ == '__main__':
    unittest.main()
