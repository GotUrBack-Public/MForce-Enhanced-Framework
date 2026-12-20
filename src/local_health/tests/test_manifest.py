"""Static checks of the Local dashboard package (stdlib only, no server)."""
import importlib.util
import json
import os
import re
import stat
import tempfile
import unittest
from pathlib import Path

from dashboard_support import DASHBOARD

_spec = importlib.util.spec_from_file_location('update_manifest', DASHBOARD / 'tools/update_manifest.py')
update_manifest = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(update_manifest)


class ManifestTests(unittest.TestCase):
    def test_manifest_matches_program_files(self):
        self.assertEqual(update_manifest.differences(), [],
                         'Run python3 src/local_health/tools/update_manifest.py --write')

    def test_manifest_lists_exactly_the_hashed_files(self):
        manifest = json.loads((DASHBOARD / 'manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(set(manifest), set(update_manifest.program_files()))
        for name, value in manifest.items():
            with self.subTest(name=name):
                self.assertRegex(value, r'^[0-9a-f]{64}$')

    def test_difference_report_detects_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'start.py').write_text("FILES = ('a.txt', 'start.py')\n", encoding='utf-8')
            (root / 'a.txt').write_text('one', encoding='utf-8')
            manifest = update_manifest.expected_manifest(root)
            (root / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
            self.assertEqual(update_manifest.differences(root), [])
            (root / 'a.txt').write_text('two', encoding='utf-8')
            self.assertEqual(update_manifest.differences(root), ['a.txt: hash differs from file content'])
            manifest.pop('a.txt')
            manifest['old.txt'] = '0' * 64
            (root / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
            self.assertEqual(update_manifest.differences(root), [
                'a.txt: missing from manifest.json',
                'old.txt: listed in manifest.json but not in start.py FILES'])


class PackageLayoutTests(unittest.TestCase):
    def test_launcher_is_executable(self):
        mode = (DASHBOARD / 'open.sh').stat().st_mode
        self.assertTrue(mode & stat.S_IXUSR, 'open.sh must keep its executable bit')

    def test_requirements_are_exact_pins(self):
        lines = (DASHBOARD / 'requirements.txt').read_text(encoding='utf-8').splitlines()
        self.assertTrue(lines)
        for line in lines:
            with self.subTest(line=line):
                self.assertRegex(line, r'^[A-Za-z0-9][A-Za-z0-9._-]*==[0-9][0-9A-Za-z.]*$')

    def test_launcher_uses_menu_mode_on_loopback(self):
        launcher = (DASHBOARD / 'open.sh').read_text(encoding='utf-8')
        self.assertIn('start.py --menu', launcher)
        self.assertIn('EUID == 0', launcher)
        server = (DASHBOARD / 'start.py').read_text(encoding='utf-8')
        self.assertIn("sock.bind(('127.0.0.1', 0 if args.menu else args.port))", server)
        self.assertNotIn('.'.join(['0'] * 4), server)

    def test_settings_text_matches_menu_launch(self):
        page = (DASHBOARD / 'index.html').read_text(encoding='utf-8')
        settings = re.search(r'<section id="settings".*?</section>', page, re.S).group(0)
        self.assertNotIn('--port', settings)
        self.assertIn('freien Port', settings)
        self.assertIn('Enter', settings)

    def test_readme_documents_current_verification(self):
        readme = (DASHBOARD / 'README.md').read_text(encoding='utf-8')
        self.assertIn('unittest discover -s src/local_health/tests', readme)
        self.assertIn('tools/update_manifest.py', readme)
        for name in ('test_local.py', 'test_menu.py'):
            self.assertFalse((DASHBOARD / name).exists(), name + ' was replaced by tests/')

    def test_tests_only_contact_loopback(self):
        for path in sorted((DASHBOARD / 'tests').glob('*.py')):
            source = path.read_text(encoding='utf-8')
            with self.subTest(path=path.name):
                self.assertNotIn('url' + 'open', source)
                self.assertNotIn('create_' + 'connection', source)
                for call in re.findall(r'HTTPS?Connection\(([^,)]*)', source):
                    self.assertEqual(call.strip(), 'LOOPBACK')
        self.assertIn("LOOPBACK = '127.0.0.1'", (DASHBOARD / 'tests/dashboard_support.py').read_text(encoding='utf-8'))

    @unittest.skipUnless(hasattr(os, 'geteuid'), 'POSIX only')
    def test_no_world_writable_files(self):
        for path in DASHBOARD.rglob('*'):
            if '__pycache__' in path.parts:
                continue
            with self.subTest(path=str(path.relative_to(DASHBOARD))):
                self.assertFalse(path.stat().st_mode & stat.S_IWOTH)


if __name__ == '__main__':
    unittest.main()
