"""Strict URL parsing shared by the MForce HTTP-based active tools."""
from __future__ import annotations

import urllib.parse

MAX_URL_LENGTH = 2048
DEFAULT_PORTS = {"http": 80, "https": 443}


def split_http_url(raw, max_length=MAX_URL_LENGTH):
    """Validate an absolute http(s) URL; return ``(parsed, effective_port)``.

    Rejects other schemes, embedded credentials, fragments, control
    characters, over-long input and invalid ports.
    """
    if not isinstance(raw, str) or len(raw) > max_length:
        raise ValueError("Invalid or excessively long URL")
    if any(ord(char) < 32 or ord(char) == 127 for char in raw):
        raise ValueError("Control characters are not accepted in URLs")
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme not in DEFAULT_PORTS or not parsed.hostname:
        raise ValueError("Target must be an absolute http(s) URL")
    if parsed.username is not None or parsed.password is not None or parsed.fragment:
        raise ValueError("Credentials and URL fragments are not accepted")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid port") from exc
    if port is not None and not 1 <= port <= 65535:
        raise ValueError("Invalid port")
    return parsed, port or DEFAULT_PORTS[parsed.scheme]


def host_header(parsed, port):
    """Build the Host header value for a pinned request."""
    hostname = parsed.hostname
    value = f"[{hostname}]" if ":" in hostname else hostname
    if parsed.port is not None:
        value += f":{port}"
    return value


def request_target(parsed, path=None):
    """Return the origin-form request target (path plus query)."""
    target = path if path is not None else (parsed.path or "/")
    if path is None and parsed.query:
        target += "?" + parsed.query
    return target
