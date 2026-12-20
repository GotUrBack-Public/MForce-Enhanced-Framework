"""Tests of the real menu launcher open.sh with a capture-only browser opener."""
import os
import shutil
import sys
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

import dashboard_support as support

OPENER = '#!/bin/sh\nprintf "%s\\n" "$1" > "$HOME/opened"\n'


def fake_opener_env(home):
    """Return an environment whose browser openers only record the link."""
    bin_dir = Path(home) / 'bin'
    bin_dir.mkdir()
    for name in ('xdg-open', 'termux-open-url', 'open'):
        opener = bin_dir / name
        opener.write_text(OPENER, encoding='utf-8')
        opener.chmod(0o700)
    python_dir = str(Path(sys.executable).parent)
    path = os.pathsep.join([str(bin_dir), python_dir, os.environ.get('PATH', '')])
    return dict(os.environ, HOME=str(home), PATH=path)


@unittest.skipUnless(shutil.which('bash'), 'bash unavailable')
class LauncherTests(unittest.TestCase):
    def test_launcher_passes_bash_syntax_check(self):
        subprocess.run(['bash', '-n', str(support.DASHBOARD / 'open.sh')], check=True)

    @unittest.skipUnless(support.running_as_root(), 'only meaningful when run as root')
    def test_launcher_refuses_root(self):
        result = subprocess.run(['bash', 'open.sh'], cwd=support.DASHBOARD,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 1)
        self.assertIn('regular user', result.stderr)

    @unittest.skipIf(support.skip_reason(), support.skip_reason() or '')
    def test_menu_launch_opens_private_link_and_enter_stops_server(self):
        with tempfile.TemporaryDirectory() as home:
            marker = Path(home) / 'opened'
            env = fake_opener_env(home)
            with subprocess.Popen(['bash', str(support.DASHBOARD / 'open.sh')], env=env,
                                  cwd=home, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True) as proc:
                try:
                    for _ in range(300):
                        if (marker.exists() and marker.read_text().strip()) or proc.poll() is not None:
                            break
                        time.sleep(0.1)
                    self.assertTrue(marker.exists(), 'browser opener was not called')
                    port, key, link = support.parse_link(marker.read_text())
                    self.assertGreaterEqual(len(key), 40)
                    self.assertEqual(support.loopback_request(port, '/').status, 200)
                    client = support.Client(port, key)
                    self.assertEqual(client.request().status, 200)
                    stdout, _ = proc.communicate('\n', timeout=10)
                    self.assertEqual(proc.returncode, 0)
                    self.assertIn(link, stdout)
                    self.assertIn('Enter beendet', stdout)
                    with self.assertRaises(OSError):
                        support.loopback_request(port, '/', timeout=1)
                finally:
                    if proc.poll() is None:
                        proc.kill()

    @unittest.skipIf(support.skip_reason(), support.skip_reason() or '')
    def test_each_menu_start_uses_a_new_key(self):
        keys = set()
        for _ in range(2):
            with tempfile.TemporaryDirectory() as home:
                env = fake_opener_env(home)
                with subprocess.Popen(['bash', str(support.DASHBOARD / 'open.sh')], env=env,
                                      cwd=home, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, text=True) as proc:
                    try:
                        line = proc.stdout.readline()
                        keys.add(support.parse_link(line)[1])
                        proc.communicate('\n', timeout=10)
                    finally:
                        if proc.poll() is None:
                            proc.kill()
        self.assertEqual(len(keys), 2)


if __name__ == '__main__':
    unittest.main()
