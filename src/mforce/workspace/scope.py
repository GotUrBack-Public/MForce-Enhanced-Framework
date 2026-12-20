"""The authorized-target scope of an engagement.

A scope is the explicit list of targets an engagement is permitted to touch:
individual addresses, CIDR networks, exact hostnames or a single-label
wildcard such as ``*.example.com``. Nothing is in scope unless it is listed;
there is no implicit or default allowance. The authorization gate consults
``contains`` before any active module may run against a target.

Standard library only. Hostname matching is case-insensitive and never
resolves names over the network, so adding an entry cannot trigger traffic.
"""
from __future__ import annotations

import ipaddress
import re

_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_HOSTNAME_RE = re.compile(rf"^{_LABEL}(?:\.{_LABEL})*$")
_WILDCARD_RE = re.compile(rf"^\*\.{_LABEL}(?:\.{_LABEL})*$")


class ScopeError(ValueError):
    """Raised when a scope entry or target cannot be understood."""


def _as_network(text):
    """Return an ip_network for *text* if it is an address or CIDR, else None."""
    try:
        return ipaddress.ip_network(text, strict=False)
    except ValueError:
        return None


def normalize_entry(text):
    """Validate and canonicalize one scope entry."""
    if not isinstance(text, str) or not text.strip():
        raise ScopeError("scope entry must be nonempty text")
    entry = text.strip()
    network = _as_network(entry)
    if network is not None:
        return str(network)
    lowered = entry.lower()
    if _WILDCARD_RE.fullmatch(lowered):
        return lowered
    if _HOSTNAME_RE.fullmatch(lowered) and len(lowered) <= 253:
        return lowered
    raise ScopeError(f"not an address, CIDR, hostname or wildcard: {text!r}")


class Scope:
    """An ordered, de-duplicated set of authorized target entries."""

    def __init__(self, entries=None):
        self._entries = []
        for entry in entries or []:
            self.add(entry)

    def add(self, text):
        entry = normalize_entry(text)
        if entry not in self._entries:
            self._entries.append(entry)
        return entry

    def remove(self, text):
        entry = normalize_entry(text)
        if entry not in self._entries:
            raise ScopeError(f"not in scope: {entry}")
        self._entries.remove(entry)

    @property
    def entries(self):
        return list(self._entries)

    def __len__(self):
        return len(self._entries)

    def __bool__(self):
        return bool(self._entries)

    def contains(self, target):
        """Return True when *target* (address or hostname) is in scope."""
        if not isinstance(target, str) or not target.strip():
            return False
        candidate = target.strip()
        address = _as_network(candidate)
        if address is not None:
            for entry in self._entries:
                network = _as_network(entry)
                if network is not None and self._network_contains(network, address):
                    return True
            return False
        host = candidate.lower()
        for entry in self._entries:
            if _as_network(entry) is not None:
                continue
            if entry.startswith("*."):
                if host.endswith(entry[1:]) and host != entry[2:]:
                    return True
            elif host == entry:
                return True
        return False

    @staticmethod
    def _network_contains(network, candidate):
        if network.version != candidate.version:
            return False
        return (candidate.network_address >= network.network_address
                and candidate.broadcast_address <= network.broadcast_address)

    def to_list(self):
        return list(self._entries)

    @classmethod
    def from_list(cls, data):
        if data is None:
            return cls()
        if not isinstance(data, list):
            raise ScopeError("scope must be a list of entries")
        return cls(data)
