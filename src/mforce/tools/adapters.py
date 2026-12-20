"""Adapters that drive established external security tools behind the gate.

The framework's own modules cover recon and auditing; for the heavier,
well-known tools an organization already trusts (for example nmap, tcpdump,
John the Ripper and an operator-driven Metasploit console) the framework does
not reimplement them -- it wraps the installed binary. Each adapter:

* is only offered when its binary is actually present on the host;
* carries a gate-compatible manifest (id, permission, risk, options, ...), so
  the same authorization gate and audit trail apply as to any module;
* builds a bounded, non-evasive command line -- no stealth, decoy, timing or
  fragmentation options are ever added.

Adapters deliberately exclude any tool whose purpose is to deceive end users or
harvest their credentials (for example reverse-proxy phishing kits); those are
out of scope for this framework regardless of engagement.

Standard library only.
"""
from __future__ import annotations

import dataclasses
import shutil


class AdapterError(ValueError):
    """Raised when an adapter cannot build a valid command from its options."""


@dataclasses.dataclass
class ToolAdapter:
    id: str
    name: str
    category: str
    permission: str
    risk: str
    binary: str
    description: str
    builder: callable
    requires_authorization: bool = True
    handoff: bool = False
    options: tuple = ()
    references: tuple = ()
    tags: tuple = ()

    @property
    def manifest(self):
        """A gate- and console-compatible view of the adapter."""
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "permission": self.permission,
            "risk": self.risk,
            "requires_authorization": self.requires_authorization,
            "handoff": self.handoff,
            "description": self.description,
            "options": [dict(o) for o in self.options],
            "references": list(self.references),
            "tags": list(self.tags),
            "external_tool": self.binary,
            "enabled": True,
        }

    def available(self):
        return shutil.which(self.binary) is not None

    def build_command(self, options):
        """Return the full argv (binary first) for the given option values."""
        args = self.builder(dict(options or {}))
        if not isinstance(args, list) or any(not isinstance(a, str) for a in args):
            raise AdapterError(f"{self.id}: command builder must return a list of strings")
        return [self.binary] + args


def _opt(name, description, required=False, default=None):
    option = {"name": name, "description": description, "required": required}
    if default is not None:
        option["default"] = default
    return option


def _require(options, name):
    value = str(options.get(name, "")).strip()
    if not value:
        raise AdapterError(f"missing required option {name}")
    return value


def _is_true(value):
    return str(value).strip().lower() in ("1", "true", "yes", "on")


# -- nmap: bounded TCP connect / service scan, no evasion ------------------
def _nmap_build(options):
    target = _require(options, "TARGET")
    args = ["-sT", "-Pn", "--open"]
    ports = str(options.get("PORTS", "")).strip()
    if ports:
        args += ["-p", ports]
    if _is_true(options.get("SERVICE_DETECTION", "")):
        args.append("-sV")
    args.append(target)
    return args


# -- tcpdump: bounded local capture, non-promiscuous by default -----------
def _tcpdump_build(options):
    interface = _require(options, "INTERFACE")
    count = _require(options, "COUNT")
    if not count.isdigit() or int(count) <= 0:
        raise AdapterError("COUNT must be a positive integer")
    args = ["-n", "-p", "-c", count, "-i", interface]
    snaplen = str(options.get("SNAPLEN", "")).strip()
    if snaplen:
        if not snaplen.isdigit():
            raise AdapterError("SNAPLEN must be an integer")
        args += ["-s", snaplen]
    bpf = str(options.get("FILTER", "")).strip()
    if bpf:
        args += bpf.split()
    return args


# -- john: offline password-hash audit against operator-held hashes -------
def _john_build(options):
    hashfile = _require(options, "HASHFILE")
    args = []
    fmt = str(options.get("FORMAT", "")).strip()
    if fmt:
        args.append(f"--format={fmt}")
    wordlist = str(options.get("WORDLIST", "")).strip()
    if wordlist:
        args.append(f"--wordlist={wordlist}")
    args.append(hashfile)
    return args


# -- metasploit: operator-driven console handoff, no automation -----------
def _msfconsole_build(options):
    quiet = ["-q"] if _is_true(options.get("QUIET", "true")) else []
    return quiet


ADAPTERS = (
    ToolAdapter(
        id="nmap", name="Nmap Service Scan", category="offensive",
        permission="authorized-network", risk="medium", binary="nmap",
        description="Bounded TCP connect and optional service scan of an authorized target. "
                    "No stealth, decoy, timing or fragmentation options are used.",
        builder=_nmap_build, requires_authorization=True,
        options=(
            _opt("TARGET", "Host or address to scan; must be inside the active scope.", True),
            _opt("PORTS", "Port list or range (nmap -p syntax); default is nmap's top ports.", False),
            _opt("SERVICE_DETECTION", "Add service/version detection (-sV).", False, "false"),
        ),
        references=("https://nmap.org/book/man.html",),
        tags=("network", "port-scan", "authorized", "external"),
    ),
    ToolAdapter(
        id="tcpdump", name="Packet Capture", category="defensive",
        permission="local", risk="medium", binary="tcpdump",
        description="Capture a bounded number of packets on a local interface for diagnostics. "
                    "Non-promiscuous by default; requires a signed engagement.",
        builder=_tcpdump_build, requires_authorization=True,
        options=(
            _opt("INTERFACE", "Local interface to capture on (for example eth0).", True),
            _opt("COUNT", "Maximum number of packets to capture.", True),
            _opt("SNAPLEN", "Bytes to capture per packet (optional).", False),
            _opt("FILTER", "Optional BPF filter expression (for example 'tcp port 443').", False),
        ),
        references=("https://www.tcpdump.org/manpages/tcpdump.1.html",),
        tags=("network", "capture", "diagnostics", "external"),
    ),
    ToolAdapter(
        id="john", name="Password Hash Audit", category="offensive",
        permission="local", risk="high", binary="john",
        description="Offline password-strength audit of a hash file you own or are authorized "
                    "to assess, using John the Ripper. Requires a signed engagement.",
        builder=_john_build, requires_authorization=True,
        options=(
            _opt("HASHFILE", "Path to the hash file to audit.", True),
            _opt("FORMAT", "Hash format (john --format= name), if known.", False),
            _opt("WORDLIST", "Path to a wordlist for a dictionary audit (optional).", False),
        ),
        references=("https://www.openwall.com/john/doc/",),
        tags=("credentials", "offline", "authorized", "external"),
    ),
    ToolAdapter(
        id="msfconsole", name="Metasploit Console (operator handoff)", category="offensive",
        permission="authorized-network", risk="high", binary="msfconsole",
        description="Launch the operator's installed Metasploit console for interactive use. "
                    "The framework automates nothing inside it; it only opens the console after "
                    "a signed, scoped engagement is on record, and logs the handoff.",
        builder=_msfconsole_build, requires_authorization=True, handoff=True,
        options=(
            _opt("QUIET", "Start msfconsole without its banner (-q).", False, "true"),
        ),
        references=("https://docs.metasploit.com/",),
        tags=("exploitation", "handoff", "authorized", "external"),
    ),
)

_BY_ID = {a.id: a for a in ADAPTERS}


def all_adapters():
    return list(ADAPTERS)


def get(adapter_id):
    return _BY_ID.get(adapter_id)


def discover():
    """Return the adapters whose binary is installed on this host."""
    return [a for a in ADAPTERS if a.available()]
