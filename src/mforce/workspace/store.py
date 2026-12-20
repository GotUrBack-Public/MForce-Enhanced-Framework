"""Filesystem persistence for engagement workspaces.

Each engagement is one JSON file under the per-operator state directory
(see :mod:`mforce.config.paths`); the ``base`` argument redirects that for
tests. Writes are atomic (write a temporary file, then replace) so a crash
never leaves a half-written engagement. One small pointer file records which
engagement is currently active.

Standard library only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from ..config import paths
from .model import Engagement, WorkspaceError, slugify


class StoreError(WorkspaceError):
    """Raised when an engagement cannot be read from or written to disk."""


def _dir(base):
    return paths.workspaces_dir(base)


def _path(engagement_id, base):
    return _dir(base) / f"{engagement_id}.json"


def _atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def list_ids(base=None):
    """Return the ids of every stored engagement, sorted."""
    directory = _dir(base)
    if not directory.is_dir():
        return []
    return sorted(p.stem for p in directory.glob("*.json"))


def exists(engagement_id, base=None):
    return _path(engagement_id, base).is_file()


def create(name, client="", operator="", base=None):
    """Create, persist and return a new engagement."""
    engagement_id = slugify(name)
    if exists(engagement_id, base):
        raise StoreError(f"engagement already exists: {engagement_id}")
    engagement = Engagement(id=engagement_id, name=name, client=client, operator=operator)
    save(engagement, base)
    return engagement


def save(engagement, base=None):
    """Persist *engagement* atomically."""
    if not isinstance(engagement, Engagement):
        raise StoreError("save expects an Engagement")
    text = json.dumps(engagement.to_dict(), indent=2, ensure_ascii=False) + "\n"
    _atomic_write(_path(engagement.id, base), text)
    return engagement


def load(engagement_id, base=None):
    """Load and return a stored engagement."""
    path = _path(engagement_id, base)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise StoreError(f"no such engagement: {engagement_id}")
    except (OSError, ValueError) as exc:
        raise StoreError(f"cannot read engagement {engagement_id}: {exc}") from exc
    engagement = Engagement.from_dict(data)
    if engagement.id != engagement_id:
        raise StoreError(f"engagement id mismatch in {path.name}: {engagement.id}")
    return engagement


def delete(engagement_id, base=None):
    """Delete a stored engagement; clears the active pointer if it matched."""
    path = _path(engagement_id, base)
    if not path.is_file():
        raise StoreError(f"no such engagement: {engagement_id}")
    path.unlink()
    if get_active(base) == engagement_id:
        clear_active(base)


# -- active workspace pointer ------------------------------------------
def get_active(base=None):
    """Return the id of the active engagement, or None."""
    pointer = paths.active_workspace_pointer(base)
    if not pointer.is_file():
        return None
    value = pointer.read_text(encoding="utf-8").strip()
    return value or None


def set_active(engagement_id, base=None):
    if not exists(engagement_id, base):
        raise StoreError(f"no such engagement: {engagement_id}")
    pointer = paths.active_workspace_pointer(base)
    _atomic_write(pointer, engagement_id + "\n")
    return engagement_id


def clear_active(base=None):
    pointer = paths.active_workspace_pointer(base)
    if pointer.is_file():
        pointer.unlink()


def load_active(base=None):
    """Load the active engagement, or return None when none is selected."""
    active = get_active(base)
    if active is None:
        return None
    return load(active, base)
