"""Shared helpers for the Local dashboard tests.

All requests go to 127.0.0.1 through http.client, so no URL scheme or remote
host can be reached from these tests.
"""
import contextlib
import http.client
import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

DASHBOARD = Path(__file__).resolve().parents[1]
LOOPBACK = '127.0.0.1'


def dependencies_available():
    return all(importlib.util.find_spec(name) for name in ('starlette', 'uvicorn'))


def running_as_root():
    return hasattr(os, 'geteuid') and os.geteuid() == 0


def skip_reason():
    """Return why the live dashboard cannot be tested here, or None.

    With MFORCE_DASHBOARD_TESTS=required (set in CI) a missing prerequisite is
    an error instead of a silent skip.
    """
    reason = None
    if running_as_root():
        reason = 'The dashboard refuses to run as root.'
    elif not dependencies_available():
        reason = 'starlette/uvicorn missing; install src/local_health/requirements.txt.'
    if reason and os.environ.get('MFORCE_DASHBOARD_TESTS') == 'required':
        raise RuntimeError('Dashboard tests are required but cannot run: ' + reason)
    return reason


def free_port():
    with socket.socket() as sock:
        sock.bind((LOOPBACK, 0))
        return sock.getsockname()[1]


class Response:
    def __init__(self, status, headers, body):
        self.status = status
        self.headers = headers
        self.body = body

    def json(self):
        return json.loads(self.body)

    def lines(self):
        return [json.loads(line) for line in self.body.splitlines() if line.strip()]


def loopback_request(port, path='/', method='GET', headers=None, timeout=5):
    """Send one request to the dashboard on 127.0.0.1 and return the response."""
    if not path.startswith('/'):
        raise ValueError('Path must be absolute')
    connection = http.client.HTTPConnection(LOOPBACK, port, timeout=timeout)
    try:
        connection.request(method, path, headers=dict(headers or {}))
        reply = connection.getresponse()
        return Response(reply.status, {k.lower(): v for k, v in reply.getheaders()}, reply.read())
    finally:
        connection.close()


def parse_link(line):
    """Split the private start link printed by start.py into port and key."""
    link = line.strip().split()[-1]
    base, _, key = link.partition('#')
    prefix = 'http://' + LOOPBACK + ':'
    if not base.startswith(prefix) or not key:
        raise AssertionError('Unexpected start link: ' + line)
    return int(base[len(prefix):].rstrip('/')), key, link


def wait_until_listening(port, deadline=10.0):
    end = time.monotonic() + deadline
    while time.monotonic() < end:
        try:
            loopback_request(port, '/', timeout=1)
            return True
        except OSError:
            time.sleep(0.05)
    return False


class Client:
    """Authorized client bound to one running dashboard instance."""

    def __init__(self, port, key):
        self.port = port
        self.key = key
        self.host = f'{LOOPBACK}:{port}'

    def request(self, path='/state', method=None, **headers):
        sent = {'Authorization': 'Bearer ' + self.key}
        sent.update(headers)
        if method is None:
            method = 'POST' if path.startswith('/audit') else 'GET'
        return loopback_request(self.port, path, method, sent)

    def audit(self, checks):
        return self.request('/audit?checks=' + checks)

    def state(self):
        return self.request('/state').json()


@contextlib.contextmanager
def dashboard(home, port=None):
    """Run start.py with a temporary HOME and yield an authorized Client."""
    port = port or free_port()
    env = dict(os.environ, HOME=str(home))
    proc = subprocess.Popen(
        [sys.executable, '-I', '-B', 'start.py', '--port', str(port)],
        cwd=DASHBOARD, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        line = proc.stdout.readline()
        if not line:
            raise AssertionError('Dashboard did not start: ' + proc.stderr.read())
        actual_port, key, _ = parse_link(line)
        if actual_port != port:
            raise AssertionError(f'Dashboard bound {actual_port}, expected {port}')
        if not wait_until_listening(port):
            raise AssertionError('Dashboard is not listening on ' + str(port))
        yield Client(port, key)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        for stream in (proc.stdout, proc.stderr):
            if stream:
                stream.close()
