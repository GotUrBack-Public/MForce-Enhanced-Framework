"""The engagement workspace: one authorized assessment and its state.

An engagement groups everything about a single piece of authorized work: who
is running it and for whom, the written authorization that permits it, the
in-scope targets, a target inventory, the findings recorded so far and an
append-only log of the module runs performed. It serializes to a single JSON
object so it can be version-controlled or handed to another operator.

Standard library only.
"""
from __future__ import annotations

import dataclasses
import re

from ..findings import Finding, sort_by_severity, utc_now_iso
from .scope import Scope

_ID_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")


class WorkspaceError(ValueError):
    """Raised when an engagement cannot be built or mutated safely."""


def slugify(name):
    """Derive a safe engagement id from a human name."""
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).strip().lower()).strip("-")
    if not slug or not _ID_RE.fullmatch(slug):
        raise WorkspaceError(f"cannot derive a valid id from {name!r}")
    return slug


@dataclasses.dataclass
class Authorization:
    """The written permission that makes an engagement lawful to run."""

    authorized: bool = False
    authorized_by: str = ""
    reference: str = ""
    authorized_at: str = ""
    note: str = ""

    def grant(self, authorized_by, reference, note=""):
        if not str(authorized_by).strip():
            raise WorkspaceError("authorization needs the name of who approved it")
        if not str(reference).strip():
            raise WorkspaceError("authorization needs a reference (engagement or ticket id)")
        self.authorized = True
        self.authorized_by = authorized_by.strip()
        self.reference = reference.strip()
        self.note = note.strip()
        self.authorized_at = utc_now_iso()

    def revoke(self):
        self.authorized = False

    def to_dict(self):
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data):
        data = data or {}
        fields = {f.name for f in dataclasses.fields(cls)}
        unknown = set(data) - fields
        if unknown:
            raise WorkspaceError(f"unknown authorization keys: {sorted(unknown)}")
        return cls(**data)


class Engagement:
    """One authorized assessment and all of its recorded state."""

    def __init__(self, id, name, client="", operator="", created_at="",
                 authorization=None, scope=None, findings=None, hosts=None,
                 notes="", run_log=None):
        if not _ID_RE.fullmatch(str(id)):
            raise WorkspaceError(f"invalid engagement id {id!r}")
        if not str(name).strip():
            raise WorkspaceError("engagement name must be nonempty text")
        self.id = id
        self.name = name.strip()
        self.client = str(client).strip()
        self.operator = str(operator).strip()
        self.created_at = created_at or utc_now_iso()
        self.authorization = authorization or Authorization()
        self.scope = scope if isinstance(scope, Scope) else Scope.from_list(scope)
        self.findings = list(findings or [])
        self.hosts = list(hosts or [])
        self.notes = str(notes)
        self.run_log = list(run_log or [])

    # -- findings -------------------------------------------------------
    def add_finding(self, finding):
        if not isinstance(finding, Finding):
            raise WorkspaceError("add_finding expects a Finding")
        if any(f.id == finding.id for f in self.findings):
            raise WorkspaceError(f"duplicate finding id {finding.id!r}")
        self.findings.append(finding)
        return finding

    def sorted_findings(self):
        return sort_by_severity(self.findings)

    # -- hosts ----------------------------------------------------------
    def add_host(self, address, hostname="", note=""):
        record = {"address": str(address).strip(), "hostname": str(hostname).strip(),
                  "note": str(note).strip(), "added_at": utc_now_iso()}
        if not record["address"] and not record["hostname"]:
            raise WorkspaceError("a host needs an address or a hostname")
        self.hosts.append(record)
        return record

    # -- run log --------------------------------------------------------
    def record_run(self, module, target, decision, detail=""):
        entry = {"at": utc_now_iso(), "module": str(module), "target": str(target),
                 "decision": str(decision), "detail": str(detail)}
        self.run_log.append(entry)
        return entry

    # -- serialization --------------------------------------------------
    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "client": self.client,
            "operator": self.operator,
            "created_at": self.created_at,
            "authorization": self.authorization.to_dict(),
            "scope": self.scope.to_list(),
            "hosts": self.hosts,
            "findings": [f.to_dict() for f in self.findings],
            "notes": self.notes,
            "run_log": self.run_log,
        }

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise WorkspaceError("engagement must be a JSON object")
        known = {"id", "name", "client", "operator", "created_at", "authorization",
                 "scope", "hosts", "findings", "notes", "run_log"}
        unknown = set(data) - known
        if unknown:
            raise WorkspaceError(f"unknown engagement keys: {sorted(unknown)}")
        return cls(
            id=data["id"],
            name=data["name"],
            client=data.get("client", ""),
            operator=data.get("operator", ""),
            created_at=data.get("created_at", ""),
            authorization=Authorization.from_dict(data.get("authorization")),
            scope=Scope.from_list(data.get("scope")),
            findings=[Finding.from_dict(f) for f in data.get("findings", [])],
            hosts=list(data.get("hosts", [])),
            notes=data.get("notes", ""),
            run_log=list(data.get("run_log", [])),
        )
