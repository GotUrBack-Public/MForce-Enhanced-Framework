"""Target-address policy shared by the MForce active tools.

One set of rules for ``tcp401``, ``ref403`` and ``cor404`` .. ``pth407``:

* loopback and private (RFC 1918, ULA, documentation/benchmark) addresses are
  *local* and may be tested with ``--authorized`` alone;
* globally routable addresses and the shared address space ``100.64.0.0/10``
  (carrier-grade NAT, other subscribers) are *non-local* and additionally
  require ``--allow-public``;
* link-local (``169.254.0.0/16``, ``fe80::/10``, including cloud metadata
  endpoints), multicast, unspecified, "this network" (``0.0.0.0/8``),
  reserved and other special-purpose addresses are always rejected;
* a name that resolves to both local and non-local addresses is rejected.

IPv4-mapped IPv6 (``::ffff:a.b.c.d``) and NAT64 (``64:ff9b::/96``) addresses are
judged by the embedded IPv4 address.
"""
from __future__ import annotations

import ipaddress
import socket

LOOPBACK = "loopback"
PRIVATE = "private"
SHARED = "shared"
PUBLIC = "public"
LOCAL_SCOPES = frozenset({LOOPBACK, PRIVATE})

SHARED_ADDRESS_SPACE = ipaddress.ip_network("100.64.0.0/10")
THIS_NETWORK = ipaddress.ip_network("0.0.0.0/8")
NAT64_PREFIX = ipaddress.ip_network("64:ff9b::/96")


class ScopeError(ValueError):
    """Raised when a target address is outside the permitted scope."""


def parse_address(text):
    """Return an ``ipaddress`` object for *text*, dropping any IPv6 zone ID."""
    try:
        return ipaddress.ip_address(str(text).split("%", 1)[0])
    except ValueError as exc:
        raise ScopeError(f"Invalid IP address: {text}") from exc


def embedded_ipv4(ip):
    """Return the IPv4 address carried by a mapped or NAT64 IPv6 address."""
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        if ip in NAT64_PREFIX:
            return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def classify(ip):
    """Return LOOPBACK, PRIVATE, SHARED or PUBLIC, or raise ScopeError."""
    if isinstance(ip, str):
        ip = parse_address(ip)
    inner = embedded_ipv4(ip)
    if inner is not None:
        return classify(inner)
    if ip.is_unspecified or (ip.version == 4 and ip in THIS_NETWORK):
        raise ScopeError(f"Unsupported target address (unspecified): {ip}")
    if ip.is_multicast:
        raise ScopeError(f"Unsupported target address (multicast): {ip}")
    if ip.is_link_local:
        raise ScopeError(f"Unsupported target address (link-local): {ip}")
    if ip.is_loopback:
        return LOOPBACK
    if ip.version == 4 and ip in SHARED_ADDRESS_SPACE:
        return SHARED
    if ip.is_reserved:
        raise ScopeError(f"Unsupported target address (reserved): {ip}")
    if ip.is_global:
        return PUBLIC
    if ip.is_private:
        return PRIVATE
    raise ScopeError(f"Unsupported target address (special purpose): {ip}")


def is_local(ip):
    """True when *ip* may be tested without ``--allow-public``."""
    return classify(ip) in LOCAL_SCOPES


def check_addresses(addresses, allow_public):
    """Apply the policy to resolved addresses; return them sorted."""
    parsed = {parse_address(item) if isinstance(item, str) else item for item in addresses}
    if not parsed:
        raise ScopeError("Target did not resolve to any address")
    scopes = {ip: classify(ip) for ip in parsed}
    local = [ip for ip, scope in scopes.items() if scope in LOCAL_SCOPES]
    remote = [ip for ip, scope in scopes.items() if scope not in LOCAL_SCOPES]
    if local and remote:
        raise ScopeError("Mixed public/private DNS resolution is not accepted")
    if remote and not allow_public:
        if any(scopes[ip] == SHARED for ip in remote):
            raise ScopeError("Shared address space (100.64.0.0/10) targets require "
                             "--allow-public and explicit authorization")
        raise ScopeError("Public targets require --allow-public and explicit authorization")
    return sorted(parsed, key=lambda ip: (ip.version, int(ip)))


def resolve(hostname, port=None):
    """Resolve *hostname* to a set of addresses with clean error messages."""
    try:
        rows = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except UnicodeError as exc:
        raise ScopeError("Invalid hostname (IDNA encoding failed)") from exc
    except (socket.gaierror, OSError) as exc:
        raise ScopeError(f"DNS resolution failed: {exc}") from exc
    return {parse_address(row[4][0]) for row in rows}


def resolve_checked(hostname, port, allow_public):
    """Resolve and validate *hostname*; return the sorted permitted addresses."""
    return check_addresses(resolve(hostname, port), allow_public)


def pin(addresses):
    """Choose the single destination address used for every connection."""
    ordered = sorted(addresses, key=lambda ip: (ip.version, int(ip)))
    if not ordered:
        raise ScopeError("No address available to pin")
    return str(ordered[0])
