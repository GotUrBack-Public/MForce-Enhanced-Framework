"""HTTP(S) connections pinned to an address that already passed validation.

The TCP destination is the validated IP; the original hostname is still used
for the Host header, SNI and certificate verification, so a DNS answer that
changes between validation and connection cannot redirect the request.
"""
from __future__ import annotations

import http.client
import socket
import ssl


class PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, address, hostname, port, timeout):
        super().__init__(hostname, port=port, timeout=timeout)
        self.pinned_address = address

    def connect(self):
        self.sock = socket.create_connection((self.pinned_address, self.port), self.timeout)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, address, hostname, port, timeout, context=None):
        super().__init__(hostname, port=port, timeout=timeout,
                         context=context or ssl.create_default_context())
        self.pinned_address = address

    def connect(self):
        raw = socket.create_connection((self.pinned_address, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def open_connection(scheme, address, hostname, port, timeout):
    """Return an unopened pinned connection for *scheme* (http or https)."""
    if scheme == "https":
        return PinnedHTTPSConnection(address, hostname, port, timeout)
    if scheme == "http":
        return PinnedHTTPConnection(address, hostname, port, timeout)
    raise ValueError("Only http and https are supported")
