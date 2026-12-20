#!/usr/bin/env python3
"""Four bounded, authorized HTTP configuration checks; standard library only.

Uses pinned DNS resolution, no redirects, no authentication, no payloads and
never prints cookie values. HEAD is used for path checks (no response body).
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import ssl
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mfscope import addresses as scope  # noqa: E402
from mfscope import pinned, urls  # noqa: E402

MAX_BODY = 4096
PATHS = ("/.env", "/.git/config", "/backup.zip", "/config.json", "/server-status")
ORIGINS = ("https://mforce-audit-a.invalid", "https://mforce-audit-b.invalid")
SAMESITE_VALUES = ("lax", "strict", "none")
MAX_COOKIES = 20

# Kept for callers of the previous module-level class name.
PinnedHTTPS = pinned.PinnedHTTPSConnection


def validate_target(url, allow_public):
    parsed, port = urls.split_http_url(url)
    permitted = scope.resolve_checked(parsed.hostname, port, allow_public)
    # Pin the actual TCP destination to the IP that passed validation.
    address = scope.pin(permitted)
    return parsed, address, port, urls.host_header(parsed, port), urls.request_target(parsed)


def request(parsed, address, port, host_header, target, method, timeout, extra=None):
    connection = pinned.open_connection(parsed.scheme, address, parsed.hostname, port, timeout)
    headers = {"Host": host_header, "User-Agent": "MForce-HTTP-Audit/1.0",
               "Accept": "*/*", "Connection": "close"}
    headers.update(extra or {})
    try:
        connection.request(method, target, headers=headers)
        response = connection.getresponse()
        status = response.status
        headers_list = response.getheaders()
        # Bound reads; no response content is ever displayed or persisted.
        if method != "HEAD":
            response.read(MAX_BODY + 1)
        if status == 429:
            raise ValueError("HTTP 429: rate limited; stopped")
        return status, headers_list
    finally:
        connection.close()


def values(headers, key):
    return [value for name, value in headers if name.lower() == key.lower()]


def cors(parsed, address, port, host, target, timeout):
    findings = []
    for origin in ORIGINS:
        status, headers = request(parsed, address, port, host, target, "GET", timeout,
                                  {"Origin": origin})
        allowed = values(headers, "Access-Control-Allow-Origin")
        credentials = values(headers, "Access-Control-Allow-Credentials")
        reflected = origin in allowed
        findings.append({
            "status": status, "origin_reflected": reflected,
            "wildcard": "*" in allowed,
            "credentials_allowed": any(v.lower().strip() == "true" for v in credentials),
        })
    risk = all(x["origin_reflected"] and x["credentials_allowed"] for x in findings)
    return {"mode": "cors", "requests": 2, "results": findings,
            "review": "Arbitrary origins with credentials accepted" if risk else
            "No confirmed credentialed arbitrary-origin reflection in these probes",
            "warning": "CORS headers alone do not prove cross-origin data exposure."}


def methods(parsed, address, port, host, target, timeout):
    status, headers = request(parsed, address, port, host, target, "OPTIONS", timeout)
    allow = sorted({v.strip().upper() for value in values(headers, "Allow")
                    for v in value.split(",") if v.strip()})
    acam = sorted({v.strip().upper() for value in values(headers, "Access-Control-Allow-Methods")
                   for v in value.split(",") if v.strip()})
    return {"mode": "methods", "requests": 1, "status": status,
            "allow": allow, "cors_allow_methods": acam,
            "warning": "Advertised methods are not proof that a method is usable."}


def cookie_attributes(value):
    """Summarize one Set-Cookie header without its name or value."""
    parts = value.split(";")[1:]
    attributes = {part.split("=", 1)[0].strip().lower() for part in parts}
    same_site = next((part.split("=", 1)[1].strip().lower() if "=" in part else ""
                      for part in parts
                      if part.split("=", 1)[0].strip().lower() == "samesite"), None)
    normalized = same_site if same_site in SAMESITE_VALUES else None
    secure = "secure" in attributes
    reasons = []
    if not secure:
        reasons.append("missing Secure")
    if "httponly" not in attributes:
        reasons.append("missing HttpOnly")
    if same_site is None:
        reasons.append("missing SameSite")
    elif normalized is None:
        reasons.append("invalid SameSite value")
    elif normalized == "none" and not secure:
        reasons.append("SameSite=None without Secure")
    return {"secure": secure, "httponly": "httponly" in attributes,
            "samesite": normalized,
            "samesite_invalid": same_site is not None and normalized is None,
            "reasons": reasons}


def cookies(parsed, address, port, host, target, timeout):
    status, headers = request(parsed, address, port, host, target, "GET", timeout)
    found = []
    set_cookies = values(headers, "Set-Cookie")
    for value in set_cookies[:MAX_COOKIES]:
        # Do not report names or values, including potentially sensitive tokens.
        item = cookie_attributes(value)
        reasons = item.pop("reasons")
        if parsed.scheme != "https":
            # Secure cannot be expected on plain HTTP; still review SameSite=None.
            reasons = [r for r in reasons if r != "missing Secure"]
        item["review"] = bool(reasons)
        item["review_reasons"] = reasons
        found.append(item)
    return {"mode": "cookies", "requests": 1, "status": status, "cookies": found,
            "truncated": len(set_cookies) > MAX_COOKIES,
            "warning": "Not all cookies require identical flags; review by cookie purpose."}


def paths(parsed, address, port, host, target, timeout):
    results = []
    for path in PATHS:
        status, _ = request(parsed, address, port, host, path, "HEAD", timeout)
        results.append({"path": path, "status": status,
                        "review": status in (200, 206)})
    return {"mode": "paths", "requests": len(results), "results": results,
            "warning": "HEAD 200 can be a generic fallback; no file content was fetched."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("cors", "methods", "cookies", "paths"))
    parser.add_argument("url", help="Explicitly authorized HTTP(S) target")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--allow-public", action="store_true")
    parser.add_argument("--timeout", type=float, default=4.0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.authorized:
        parser.error("Explicit permission required: pass --authorized")
    if not 0.5 <= args.timeout <= 8:
        parser.error("Timeout must be between 0.5 and 8 seconds")
    try:
        parsed, address, port, host, target = validate_target(args.url, args.allow_public)
        result = globals()[args.mode](parsed, address, port, host, target, args.timeout)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(f"MFORCE / {args.mode.upper()} AUDIT — authorized targets only")
            print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError, ssl.SSLError, http.client.HTTPException) as exc:
        print(f"HTTP audit stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
