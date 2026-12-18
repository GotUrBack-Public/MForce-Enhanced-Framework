"""Smoke test of the real menu launcher with a capture-only browser opener."""
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.request import urlopen

with tempfile.TemporaryDirectory() as home:
    marker = Path(home)/'opened'
    for name in ('xdg-open', 'termux-open-url'):
        opener = Path(home)/name
        opener.write_text('#!/bin/sh\necho "$1" > "$HOME/opened"\n')
        opener.chmod(0o700)
    env = dict(os.environ, HOME=home, PATH=home+':'+os.environ['PATH'])
    with subprocess.Popen(['bash','open.sh'], env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as proc:
        try:
            for _ in range(300):
                if marker.exists() or proc.poll() is not None:
                    break
                time.sleep(.1)
            link = marker.read_text().strip()
            assert link.startswith('http://127.0.0.1:') and '/#' in link
            url = link.split('#')[0]
            with urlopen(url, timeout=3) as response:
                assert response.status == 200
            stdout, _ = proc.communicate('\n', timeout=5)
            assert proc.returncode == 0 and link in stdout
            try:
                urlopen(url, timeout=1)
            except OSError:
                pass
            else:
                raise AssertionError('Server still listening')
        finally:
            if proc.poll() is None:
                proc.kill()
print('PASS')
