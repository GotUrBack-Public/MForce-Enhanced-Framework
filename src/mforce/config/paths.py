"""Path resolution independent of the invoking working directory.

``root`` locates the repository. The data helpers locate the per-operator
state directory where engagement workspaces and the audit trail are kept,
so nothing is written inside the checkout at runtime. The location can be
redirected with ``MFORCE_HOME`` (tests and CI set it to a temp directory),
otherwise it follows the XDG state convention.
"""
import os
from pathlib import Path


def root():
    return Path(__file__).resolve().parents[3]


def data_dir():
    """Return the base directory for runtime state (not inside the repo)."""
    override = os.environ.get("MFORCE_HOME")
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_STATE_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "state"
    return base / "mforce"


def workspaces_dir(base=None):
    """Return the directory that holds engagement workspace files."""
    return (Path(base) if base is not None else data_dir()) / "workspaces"


def audit_log_path(base=None):
    """Return the path of the append-only audit trail (JSON Lines)."""
    return (Path(base) if base is not None else data_dir()) / "audit.log.jsonl"


def active_workspace_pointer(base=None):
    """Return the file recording which workspace is currently selected."""
    return (Path(base) if base is not None else data_dir()) / "active-workspace"
