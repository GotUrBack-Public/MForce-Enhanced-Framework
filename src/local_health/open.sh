#!/usr/bin/env bash
set -eu
umask 077
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if (( EUID == 0 )); then echo 'Please run as a regular user.' >&2; exit 1; fi
py=$(command -v python3 || command -v python) || { echo 'Python 3.11+ required.' >&2; exit 1; }
"$py" -I -c 'import sys, sqlite3; sys.exit(0 if sys.version_info >= (3,11) else "Python 3.11+ required")'
ready() {
    "$1" -I -B -c '
from importlib.metadata import version
from pathlib import Path
import starlette, uvicorn
for line in Path("requirements.txt").read_text().splitlines():
    name, expected = line.split("==")
    if version(name) != expected:
        raise SystemExit(1)' 2>/dev/null
}
if ! ready "$py"; then
    root="${HOME:?}/.mforce-local"
    mkdir -p -- "$root"
    [[ -O "$root" && ! -L "$root" ]] || exit 1
    chmod 700 "$root"
    envdir="$root/venv"
    [[ ! -L "$envdir" ]] || exit 1
    if ! ready "$envdir/bin/python"; then
        echo 'Preparing private Python environment for Local dashboard…'
        "$py" -I -m venv "$envdir" || { echo 'Install Python venv support and retry.' >&2; exit 1; }
        "$envdir/bin/python" -I -m pip install --disable-pip-version-check --no-input -r requirements.txt
        ready "$envdir/bin/python" || exit 1
    fi
    py="$envdir/bin/python"
fi
exec "$py" -I -B start.py --menu
