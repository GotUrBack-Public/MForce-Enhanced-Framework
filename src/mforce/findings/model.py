"""Structured engagement findings and their severity model.

A finding is one observation recorded against an engagement: what was seen,
on which target, by which module, how serious it is and what to do about it.
Severities follow a fixed, ordered band so reports and summaries can sort and
count them deterministically. Standard library only.
"""
from __future__ import annotations

import dataclasses
import re
from datetime import datetime, timezone

SEVERITIES = ("info", "low", "medium", "high", "critical")
_SEVERITY_RANK = {name: index for index, name in enumerate(SEVERITIES)}
STATUSES = ("open", "confirmed", "remediated", "accepted", "false-positive")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")


class FindingError(ValueError):
    """Raised when a finding cannot be built from the given values."""


def severity_rank(severity):
    """Return the ordinal of *severity* (higher is more serious)."""
    try:
        return _SEVERITY_RANK[severity]
    except KeyError:
        raise FindingError(f"unknown severity {severity!r}; expected one of {list(SEVERITIES)}")


def utc_now_iso():
    """Return the current time as a second-resolution UTC ISO string."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclasses.dataclass
class Finding:
    """One recorded observation in an engagement."""

    id: str
    title: str
    severity: str
    target: str
    module: str = ""
    description: str = ""
    recommendation: str = ""
    evidence: str = ""
    status: str = "open"
    created_at: str = ""

    def __post_init__(self):
        if not isinstance(self.id, str) or not _ID_RE.fullmatch(self.id):
            raise FindingError(f"invalid finding id {self.id!r}")
        if not isinstance(self.title, str) or not self.title.strip():
            raise FindingError("finding title must be nonempty text")
        if self.severity not in _SEVERITY_RANK:
            raise FindingError(f"unknown severity {self.severity!r}; expected one of {list(SEVERITIES)}")
        if self.status not in STATUSES:
            raise FindingError(f"unknown status {self.status!r}; expected one of {list(STATUSES)}")
        if not isinstance(self.target, str) or not self.target.strip():
            raise FindingError("finding target must be nonempty text")
        if not self.created_at:
            self.created_at = utc_now_iso()

    @property
    def rank(self):
        return _SEVERITY_RANK[self.severity]

    def to_dict(self):
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise FindingError("finding must be a JSON object")
        fields = {f.name for f in dataclasses.fields(cls)}
        unknown = set(data) - fields
        if unknown:
            raise FindingError(f"unknown finding keys: {sorted(unknown)}")
        return cls(**data)


def sort_by_severity(findings):
    """Return findings ordered most-severe first, then by creation time."""
    return sorted(findings, key=lambda f: (-f.rank, f.created_at, f.id))


def severity_counts(findings):
    """Return a count per severity band, including bands with zero findings."""
    counts = {name: 0 for name in SEVERITIES}
    for finding in findings:
        counts[finding.severity] += 1
    return counts
