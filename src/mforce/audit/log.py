"""An append-only audit trail of framework actions.

Every consequential action -- selecting a workspace, granting authorization,
and above all each decision to run (or refuse to run) a module against a
target -- is appended as one JSON object per line. The file is never rewritten
in place, so the trail is tamper-evident by append order and suitable as
evidence of how an engagement was conducted.

Standard library only.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from ..config import paths

_FIELDS = ("at", "actor", "workspace", "action", "module", "target", "decision", "reason", "detail")


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def record(action, actor="", workspace="", module="", target="", decision="",
           reason="", detail="", base=None):
    """Append one audit entry and return the stored record."""
    entry = {
        "at": _now(),
        "actor": str(actor),
        "workspace": str(workspace),
        "action": str(action),
        "module": str(module),
        "target": str(target),
        "decision": str(decision),
        "reason": str(reason),
        "detail": str(detail),
    }
    path = paths.audit_log_path(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, ensure_ascii=False, sort_keys=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    return entry


def record_decision(decision, actor="", workspace="", detail="", base=None):
    """Append an audit entry derived from an authorization Decision."""
    return record(
        action="module-run",
        actor=actor,
        workspace=workspace,
        module=decision.module,
        target=decision.target,
        decision="allowed" if decision.allowed else "refused",
        reason=decision.reason,
        detail=detail,
        base=base,
    )


def read(base=None):
    """Return every audit entry in order; empty list when the trail is absent."""
    path = paths.audit_log_path(base)
    if not path.is_file():
        return []
    entries = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        raw = raw.strip()
        if not raw:
            continue
        try:
            entries.append(json.loads(raw))
        except ValueError as exc:
            raise ValueError(f"corrupt audit entry on line {number}: {exc}") from exc
    return entries


def fields():
    return _FIELDS
