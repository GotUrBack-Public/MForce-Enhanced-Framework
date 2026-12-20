"""A small, safe set of automatic repairs for a fresh checkout.

The bootstrap runs this after the read-only self-check so the common, harmless
problems a clone can have are fixed without the operator intervening. Only two
kinds of change are ever made, and both are idempotent:

* give every shell entry script that starts with ``#!`` its owner-execute bit,
  so modules launch (a missing execute bit was a real past failure);
* create the per-operator state directory for engagement workspaces.

Nothing else is touched: no file contents are edited, nothing is deleted and
nothing outside the checkout or the state directory is changed. ``dry_run``
reports what would change without changing it. Standard library only.
"""
from __future__ import annotations

import os
import stat
from pathlib import Path

from ..config import paths

_SCRIPT_GLOBS = ("src/functions/*.sh", "src/lib/*/*.sh", "*.sh")
_EXTRA_SCRIPTS = ("mforce",)


def _has_shebang(path):
    try:
        with path.open("rb") as handle:
            return handle.read(2) == b"#!"
    except OSError:
        return False


def _needs_exec(path):
    mode = path.stat().st_mode
    return not (mode & stat.S_IXUSR)


def repair(root, dry_run=False):
    """Apply the safe repairs under *root*; return a structured report."""
    root = Path(root).resolve()
    fixed = []
    scripts = []
    for pattern in _SCRIPT_GLOBS:
        scripts.extend(sorted(root.glob(pattern)))
    for name in _EXTRA_SCRIPTS:
        candidate = root / name
        if candidate.is_file():
            scripts.append(candidate)

    seen = set()
    for script in scripts:
        if script in seen or not script.is_file() or script.is_symlink():
            continue
        seen.add(script)
        if _has_shebang(script) and _needs_exec(script):
            rel = script.relative_to(root).as_posix()
            if not dry_run:
                mode = script.stat().st_mode
                script.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            fixed.append({"action": "chmod+x", "path": rel})

    state = paths.workspaces_dir()
    if not state.is_dir():
        if not dry_run:
            state.mkdir(parents=True, exist_ok=True)
        fixed.append({"action": "mkdir", "path": str(state)})

    return {"fixed": fixed, "checked_scripts": len(seen), "dry_run": dry_run}
