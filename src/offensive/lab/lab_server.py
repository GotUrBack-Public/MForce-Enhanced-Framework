#!/usr/bin/env python3
"""MForce local practice target for the active tools (loopback only).

Serves deterministic endpoints for ref403, cor404, met405, coo406, pth407
and tcp401 so they can be tried without touching any third-party system.
It binds to 127.0.0.1 or ::1 only, never stores requests and never executes
input: reflected values are HTML-escaped or JSON-encoded, so the pages show
*reflection* without being exploitable.

    python3 src/offensive/lab/lab_server.py --port 8000
    bash src/functions/ref403.sh 'http://127.0.0.1:8000/reflect?q=x' --authorized
"""
from __future__ import annotations

import argparse
import html
import http.server
import ipaddress
import json
import socket
import sys
import threading
import urllib.parse

LOOPBACK_HOSTS = ("127.0.0.1", "::1")
MAX_QUERY = 2048
LAB_COOKIE_VALUE = "lab-placeholder"
EXPOSED_PATHS = frozenset({"/.env"})
ALLOWED_METHODS = "GET, HEAD, OPTIONS"
TRUSTED_ORIGIN = "https://trusted.mforce-lab.invalid"

ENDPOINTS = (
    ("/", "This index"),
    ("/reflect?q=", "Marker in HTML text (escaped)"),
    ("/reflect/attribute?q=", "Marker in an attribute value (escaped)"),
    ("/reflect/script?q=", "Marker inside a <script> string (JSON-encoded)"),
    ("/reflect/comment?q=", "Marker inside an HTML comment"),
    ("/reflect/json?q=", "Marker in a JSON response"),
    ("/reflect/none?q=", "Parameter ignored (no reflection)"),
    ("/error?q=", "HTTP 404 page that reflects the marker"),
    ("/redirect", "HTTP 302 (never followed by the tools)"),
    ("/limited", "HTTP 429 rate-limit signal"),
    ("/cors", "Reflects any Origin with credentials (review signal)"),
    ("/cors/strict", "Allows one fixed origin only"),
    ("/cookies", "Set-Cookie headers with mixed attributes"),
    ("/cookies/good", "Set-Cookie with Secure, HttpOnly and SameSite=Strict"),
    ("/.env", "HEAD 200 exposure signal (GET returns a placeholder)"),
)

COOKIES = {
    "/cookies": (
        f"lab_session={LAB_COOKIE_VALUE}; Path=/",
        f"lab_pref={LAB_COOKIE_VALUE}; HttpOnly; SameSite=Bogus",
        f"lab_cross={LAB_COOKIE_VALUE}; HttpOnly; SameSite=None",
        f"lab_ok={LAB_COOKIE_VALUE}; Secure; HttpOnly; SameSite=Lax",
    ),
    "/cookies/good": (f"lab_ok={LAB_COOKIE_VALUE}; Secure; HttpOnly; SameSite=Strict",),
}


def script_literal(value: str) -> str:
    """JSON-encode for a <script> context without allowing tag breakout."""
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def page(title: str, body: str) -> str:
    return ("<!doctype html><html><head><meta charset=\"utf-8\">"
            f"<title>{html.escape(title)}</title></head><body>{body}</body></html>")


def render(path: str, q: str):
    """Return ``(status, content_type, body)`` for a GET; None if unknown."""
    text = html.escape(q)
    if path == "/":
        rows = "".join(f"<li><code>{html.escape(p)}</code> — {html.escape(d)}</li>" for p, d in ENDPOINTS)
        return 200, "text/html; charset=utf-8", page("MForce lab", f"<h1>MForce local lab</h1><ul>{rows}</ul>")
    if path == "/reflect":
        return 200, "text/html; charset=utf-8", page("Reflect", f"<p>You searched for {text}</p>")
    if path == "/reflect/attribute":
        return 200, "text/html; charset=utf-8", page("Attribute", f'<input name="q" value="{text}">')
    if path == "/reflect/script":
        return 200, "text/html; charset=utf-8", page(
            "Script", f"<script>var query = {script_literal(q)};</script><p>Done</p>")
    if path == "/reflect/comment":
        safe = q.replace("--", "")
        return 200, "text/html; charset=utf-8", page("Comment", f"<!-- query: {html.escape(safe)} --><p>Done</p>")
    if path == "/reflect/json":
        return 200, "application/json", json.dumps({"query": q})
    if path == "/reflect/none":
        return 200, "text/html; charset=utf-8", page("None", "<p>Nothing reflected here.</p>")
    if path == "/error":
        return 404, "text/html; charset=utf-8", page("Not found", f"<h1>No page for {text}</h1>")
    if path in ("/cors", "/cors/strict") or path in COOKIES:
        return 200, "text/plain; charset=utf-8", "MForce lab response\n"
    if path in EXPOSED_PATHS:
        return 200, "text/plain; charset=utf-8", "# MForce lab placeholder, not a real file\n"
    return None


class LabHandler(http.server.BaseHTTPRequestHandler):
    server_version = "MForceLab/1.0"
    sys_version = ""
    quiet = False

    def log_message(self, fmt, *args):
        if not self.quiet:
            sys.stderr.write("lab: %s %s\n" % (self.command, self.path.split("?", 1)[0][:80]))

    def split(self):
        parsed = urllib.parse.urlsplit(self.path)
        query = parsed.query[:MAX_QUERY]
        values = dict(urllib.parse.parse_qsl(query, keep_blank_values=True))
        return parsed.path or "/", values.get("q", "")

    def cors_headers(self, path):
        origin = self.headers.get("Origin")
        if path == "/cors" and origin:
            yield "Access-Control-Allow-Origin", origin
            yield "Access-Control-Allow-Credentials", "true"
            yield "Vary", "Origin"
        elif path == "/cors/strict":
            yield "Access-Control-Allow-Origin", TRUSTED_ORIGIN

    def send(self, status, content_type, body, path, include_body=True, extra=()):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for name, value in self.cors_headers(path):
            self.send_header(name, value)
        for cookie in COOKIES.get(path, ()):
            self.send_header("Set-Cookie", cookie)
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()
        if include_body:
            self.wfile.write(data)

    def respond(self, include_body):
        path, q = self.split()
        if path == "/redirect":
            return self.send(302, "text/plain; charset=utf-8", "", path, include_body,
                             (("Location", "/reflect?q=redirected"),))
        if path == "/limited":
            return self.send(429, "text/plain; charset=utf-8", "Too many requests\n", path,
                             include_body, (("Retry-After", "60"),))
        result = render(path, q)
        if result is None:
            return self.send(404, "text/plain; charset=utf-8", "Not found\n", path, include_body)
        status, content_type, body = result
        self.send(status, content_type, body, path, include_body)

    def do_GET(self):
        self.respond(True)

    def do_HEAD(self):
        self.respond(False)

    def do_OPTIONS(self):
        path, _ = self.split()
        self.send_response(204)
        self.send_header("Allow", ALLOWED_METHODS)
        self.send_header("Access-Control-Allow-Methods", ALLOWED_METHODS)
        for name, value in self.cors_headers(path):
            self.send_header(name, value)
        self.send_header("Content-Length", "0")
        self.end_headers()


class LabServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, host, port, quiet=False):
        if host not in LOOPBACK_HOSTS:
            raise ValueError("The lab binds to 127.0.0.1 or ::1 only")
        self.address_family = socket.AF_INET6 if ipaddress.ip_address(host).version == 6 else socket.AF_INET
        handler = type("QuietLabHandler" if quiet else "LabHandler", (LabHandler,), {"quiet": quiet})
        super().__init__((host, port), handler)

    @property
    def url(self):
        host, port = self.server_address[:2]
        return f"http://[{host}]:{port}" if ":" in host else f"http://{host}:{port}"


def start_background(host="127.0.0.1", port=0, quiet=True):
    """Start a lab server on a background thread; return ``(server, thread)``."""
    server = LabServer(host, port, quiet=quiet)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def main(argv=None):
    parser = argparse.ArgumentParser(description="MForce local practice target (loopback only)")
    parser.add_argument("--host", default="127.0.0.1", choices=LOOPBACK_HOSTS)
    parser.add_argument("--port", type=int, default=8000, help="TCP port, 1024-65535 (default 8000)")
    parser.add_argument("--quiet", action="store_true", help="Do not log requests")
    args = parser.parse_args(argv)
    if not 1024 <= args.port <= 65535:
        parser.error("Port must be between 1024 and 65535")
    try:
        server = LabServer(args.host, args.port, quiet=args.quiet)
    except OSError as exc:
        print(f"Lab server could not start: {exc}", file=sys.stderr)
        return 2
    print(f"MForce lab listening on {server.url} (Ctrl+C to stop)")
    print("Loopback only. Nothing is stored; reflected input is escaped.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nLab stopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
