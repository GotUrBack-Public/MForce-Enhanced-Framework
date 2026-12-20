#!/usr/bin/env python3
"""MForce HTTP Reflection Inspector — bounded, authorized active GET check.

Only a harmless unique alphanumeric marker is transmitted, never XSS code.
A reflected marker is not evidence of executable XSS.

Exit codes: 0 all parameters tested; 2 stopped before any result (validation,
DNS, connection or rate-limit stop); 3 stopped early after at least one
parameter result — the partial report is printed with ``stop_reason``.
"""
from __future__ import annotations

import argparse
import html
import http.client
import json
import os
import re
import secrets
import ssl
import sys
import urllib.parse
from html.parser import HTMLParser

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mfscope import addresses as scope  # noqa: E402
from mfscope import pinned, urls  # noqa: E402

MAX_BODY = 256 * 1024
MAX_PARAMS = 8
# One GET per tested parameter; enforced by the request counter in run().
MAX_REQUESTS = MAX_PARAMS
MAX_EXISTING_PARAMS = 40
USER_AGENT = "MForce-ReflectionInspector/1.0 (+authorized-security-review)"
EXIT_OK = 0
EXIT_STOPPED = 2
EXIT_PARTIAL = 3
REDIRECT_CODES = (301, 302, 303, 307, 308)
RAW_TEXT_CONTEXTS = {"script": "script_block", "style": "style_block"}


class StopCheck(Exception):
    """A per-request condition that ends the run; earlier results are kept."""


def validate_url(raw: str, allow_public: bool) -> tuple[str, str, str]:
    """Validate the URL and its DNS answers; return ``(url, hostname, pinned_ip)``."""
    parsed, port = urls.split_http_url(raw)
    permitted = scope.resolve_checked(parsed.hostname, port, allow_public)
    return raw, parsed.hostname, scope.pin(permitted)


def decode_body(data: bytes, charset: str | None) -> tuple[str, bool]:
    """Decode with the declared charset; fall back to UTF-8 for unknown ones."""
    if charset:
        try:
            return data.decode(charset, errors="replace"), False
        except (LookupError, UnicodeError, ValueError, TypeError):
            pass
    return data.decode("utf-8", errors="replace"), bool(charset)


def fetch(url: str, timeout: float, address: str | None = None):
    """Send one bounded GET to *url*, connecting to the pinned *address*.

    Returns ``(status, content_type, body, charset_fallback)``. Raises
    StopCheck for redirects, HTTP 429, oversize bodies and connection errors.
    """
    try:
        parsed, port = urls.split_http_url(url, max_length=4 * urls.MAX_URL_LENGTH)
    except ValueError as exc:
        raise StopCheck(str(exc)) from exc
    connection = pinned.open_connection(parsed.scheme, address or parsed.hostname,
                                        parsed.hostname, port, timeout)
    headers = {"Host": urls.host_header(parsed, port), "User-Agent": USER_AGENT,
               "Accept": "text/html,text/plain;q=.9,*/*;q=.2", "Connection": "close"}
    try:
        connection.request("GET", urls.request_target(parsed), headers=headers)
        response = connection.getresponse()
        status = response.status
        if status in REDIRECT_CODES:
            raise StopCheck(f"Redirect (HTTP {status}) not followed; provide the exact authorized URL")
        if status == 429:
            raise StopCheck("HTTP 429 rate-limit signal; stopped immediately")
        data = response.read(MAX_BODY + 1)
        if len(data) > MAX_BODY:
            raise StopCheck("Response exceeded 256 KiB safety limit")
        body, fallback = decode_body(data, response.msg.get_content_charset())
        return status, response.getheader("Content-Type", "") or "", body, fallback
    except (OSError, ssl.SSLError, http.client.HTTPException) as exc:
        raise StopCheck(f"Connection failed: {exc}") from exc
    finally:
        connection.close()


class ReflectionHTML(HTMLParser):
    def __init__(self, marker: str):
        super().__init__(convert_charrefs=True)
        self.marker = marker
        self.found: set[str] = set()
        self._raw_text: str | None = None

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if value and self.marker in value:
                self.found.add(f"attribute:{key}")
        if tag in RAW_TEXT_CONTEXTS:
            self._raw_text = tag

    def handle_endtag(self, tag):
        if tag == self._raw_text:
            self._raw_text = None

    def handle_data(self, data):
        if self.marker in data:
            self.found.add(RAW_TEXT_CONTEXTS[self._raw_text] if self._raw_text else "html_text")

    def handle_comment(self, data):
        if self.marker in data:
            self.found.add("html_comment")


def classify(body: str, marker: str, content_type: str) -> list[str]:
    contexts: set[str] = set()
    if marker not in body and marker not in html.unescape(body):
        return []
    if "html" in content_type.lower():
        parser = ReflectionHTML(marker)
        try:
            parser.feed(body)
            parser.close()
        except Exception:  # malformed markup from the target must not abort the run
            pass
        contexts |= parser.found
        if not contexts:
            contexts.add("html_other")
    else:
        contexts.add("text_or_json")
    return sorted(contexts)


def build_target(parsed, original, name, marker):
    query = [(key, value) for key, value in original if key != name]
    query.append((name, marker))
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path or "/",
                                    urllib.parse.urlencode(query), ""))


def run(url, names, original, timeout, address):
    """Test each parameter once; return ``(results, requests, stop_reason)``."""
    parsed = urllib.parse.urlsplit(url)
    results = []
    requests = 0
    for name in names:
        if requests >= MAX_REQUESTS:
            return results, requests, f"Request limit of {MAX_REQUESTS} reached"
        marker = "MFORCE" + secrets.token_hex(8).upper()
        target = build_target(parsed, original, name, marker)
        requests += 1
        # No follow redirects, no POSTs, no authentication, no payload execution.
        try:
            status, content_type, body, fallback = fetch(target, timeout, address=address)
        except StopCheck as exc:
            return results, requests, str(exc)
        contexts = classify(body, marker, content_type)
        item = {"parameter": name, "reflected": bool(contexts), "contexts": contexts, "status": status}
        if fallback:
            item["charset_fallback"] = True
        results.append(item)
        if not 200 <= status < 300:
            return results, requests, (f"HTTP {status} received for parameter {name}; "
                                       "remaining parameters were not tested")
    return results, requests, None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Authorized bounded HTTP GET parameter reflection checks")
    parser.add_argument("url", help="Authorized http(s) URL with optional query parameters")
    parser.add_argument("--authorized", action="store_true", help="Confirm permission to test this URL")
    parser.add_argument("--allow-public", action="store_true", help="Permit explicitly authorized public hosts")
    parser.add_argument("--param", action="append", help=f"Parameter name; repeat for multiple (max {MAX_PARAMS})")
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.authorized:
        parser.error("Use --authorized only when you own or have explicit permission for the target")
    if not 0.5 <= args.timeout <= 10:
        parser.error("Timeout must be between 0.5 and 10 seconds")
    try:
        _, _, address = validate_url(args.url, args.allow_public)
        parsed = urllib.parse.urlsplit(args.url)
        original = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        if len(original) > MAX_EXISTING_PARAMS:
            raise ValueError("Too many existing query parameters")
        names = list(dict.fromkeys(args.param or [key for key, _ in original]))
        if not names:
            raise ValueError("Specify at least one --param or include query parameters in the URL")
        if len(names) > MAX_PARAMS:
            raise ValueError(f"Maximum {MAX_PARAMS} parameters per run")
        if any(not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name) for name in names):
            raise ValueError("Parameter names must be 1-64 simple ASCII characters")
    except (ValueError, OSError, UnicodeError) as exc:
        print(f"Reflection check stopped: {exc}", file=sys.stderr)
        return EXIT_STOPPED
    results, requests, stop_reason = run(args.url, names, original, args.timeout, address)
    if stop_reason and not results:
        print(f"Reflection check stopped: {stop_reason}", file=sys.stderr)
        return EXIT_STOPPED
    report = {"url": urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", "")),
              "tested_parameters": len(results), "requests": requests,
              "complete": stop_reason is None, "stop_reason": stop_reason, "findings": results,
              "warning": "Reflection is NOT proof of XSS; no exploit payloads were sent."}
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("MFORCE / HTTP REFLECTION INSPECTOR\nEducational Purpose · Professional Usage · Authorized Targets Only")
        for item in results:
            label = ", ".join(item["contexts"]) if item["contexts"] else "not reflected"
            print(f'{item["parameter"]}: {label} (HTTP {item["status"]})')
        if stop_reason:
            print(f"Stopped early: {stop_reason}")
        print(report["warning"])
    return EXIT_PARTIAL if stop_reason else EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
