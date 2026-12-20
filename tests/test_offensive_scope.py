"""Shared target-address policy for tcp401, ref403 and cor404..pth407 (offline)."""
import importlib.util
import ipaddress
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
OFFENSIVE = ROOT / "src/offensive"


def load(name):
    spec = importlib.util.spec_from_file_location("scope_test_" + name, OFFENSIVE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tcp_scan = load("tcp_scan")
http_audit = load("http_audit")
reflection = load("reflection")
scope = sys.modules["mfscope.addresses"]
urls = sys.modules["mfscope.urls"]


def answers(*addresses):
    rows = []
    for address in addresses:
        family = 10 if ":" in address else 2
        rows.append((family, 1, 6, "", (address, 0)))
    return rows


def checks(allow_public):
    """The three tools' entry points for one resolved name."""
    return {
        "tcp401": lambda: tcp_scan.resolve_target("target.example", allow_public),
        "ref403": lambda: reflection.validate_url("http://target.example/?q=1", allow_public),
        "http_audit": lambda: http_audit.validate_target("http://target.example/", allow_public),
    }


class ClassificationTests(unittest.TestCase):
    def test_scopes(self):
        expected = {
            "127.0.0.1": scope.LOOPBACK, "::1": scope.LOOPBACK,
            "::ffff:127.0.0.1": scope.LOOPBACK,
            "10.1.2.3": scope.PRIVATE, "192.168.1.10": scope.PRIVATE,
            "172.16.0.1": scope.PRIVATE, "fd00::1": scope.PRIVATE,
            "100.64.0.1": scope.SHARED, "100.127.255.254": scope.SHARED,
            "8.8.8.8": scope.PUBLIC, "2606:4700:4700::1111": scope.PUBLIC,
            "::ffff:8.8.8.8": scope.PUBLIC, "64:ff9b::808:808": scope.PUBLIC,
            "64:ff9b::a00:1": scope.PRIVATE,
        }
        for address, result in expected.items():
            with self.subTest(address=address):
                self.assertEqual(scope.classify(address), result)

    def test_always_rejected(self):
        for address in ("169.254.169.254", "fe80::1", "fe80::1%eth0", "0.0.0.0", "0.1.2.3",
                        "::", "224.0.0.1", "ff02::1", "240.0.0.1", "255.255.255.255",
                        "::ffff:169.254.169.254"):
            with self.subTest(address=address), self.assertRaises(scope.ScopeError):
                scope.classify(address)

    def test_invalid_address_text(self):
        with self.assertRaises(scope.ScopeError):
            scope.parse_address("not-an-ip")

    def test_pin_prefers_lowest_ipv4(self):
        addresses = [ipaddress.ip_address(a) for a in ("::1", "127.0.0.2", "127.0.0.1")]
        self.assertEqual(scope.pin(addresses), "127.0.0.1")
        with self.assertRaises(scope.ScopeError):
            scope.pin([])


class ConsistencyTests(unittest.TestCase):
    """Every active tool applies the same decision to the same DNS answers."""

    def decisions(self, rows, allow_public):
        outcome = {}
        with mock.patch("socket.getaddrinfo", return_value=rows):
            for tool, check in checks(allow_public).items():
                try:
                    check()
                    outcome[tool] = "allowed"
                except ValueError as exc:
                    outcome[tool] = str(exc)
        return outcome

    def assert_all(self, rows, allow_public, needle):
        outcome = self.decisions(rows, allow_public)
        for tool, result in outcome.items():
            with self.subTest(tool=tool, rows=rows, allow_public=allow_public):
                if needle == "allowed":
                    self.assertEqual(result, "allowed")
                else:
                    self.assertIn(needle, result)

    def test_loopback_and_private_need_no_opt_in(self):
        for address in ("127.0.0.1", "10.0.0.5", "::1"):
            self.assert_all(answers(address), False, "allowed")

    def test_public_needs_opt_in(self):
        self.assert_all(answers("8.8.8.8"), False, "--allow-public")
        self.assert_all(answers("8.8.8.8"), True, "allowed")

    def test_shared_address_space_needs_opt_in_everywhere(self):
        self.assert_all(answers("100.64.1.1"), False, "Shared address space")
        self.assert_all(answers("100.64.1.1"), True, "allowed")

    def test_link_local_metadata_rejected_everywhere(self):
        for allow_public in (False, True):
            self.assert_all(answers("169.254.169.254"), allow_public, "link-local")
            self.assert_all(answers("fe80::1"), allow_public, "link-local")

    def test_mixed_resolution_rejected_everywhere(self):
        for allow_public in (False, True):
            self.assert_all(answers("127.0.0.1", "8.8.8.8"), allow_public, "Mixed")

    def test_reserved_and_multicast_rejected_everywhere(self):
        self.assert_all(answers("240.0.0.1"), True, "reserved")
        self.assert_all(answers("224.0.0.1"), True, "multicast")

    def test_idna_errors_are_clean_value_errors(self):
        name = "a" * 64 + ".example"
        with self.assertRaisesRegex(ValueError, "IDNA"):
            tcp_scan.resolve_target(name, False)
        with self.assertRaisesRegex(ValueError, "IDNA"):
            http_audit.validate_target(f"http://{name}/", False)

    def test_tools_run_as_scripts_import_the_shared_package(self):
        for script in ("tcp_scan.py", "http_audit.py", "reflection.py"):
            with self.subTest(script=script):
                p = subprocess.run([sys.executable, str(OFFENSIVE / script), "--help"],
                                   capture_output=True, text=True, timeout=10, cwd="/")
                self.assertEqual(p.returncode, 0, p.stderr)


class UrlTests(unittest.TestCase):
    def test_rejections(self):
        for raw in ("ftp://127.0.0.1/", "http://user:pw@127.0.0.1/", "http://127.0.0.1/#x",
                    "http://127.0.0.1:0/", "http://127.0.0.1:99999/", "http://127.0.0.1/\nX",
                    "http:///nohost", "http://127.0.0.1/" + "a" * 3000):
            with self.subTest(raw=raw[:60]), self.assertRaises(ValueError):
                urls.split_http_url(raw)

    def test_host_header_and_target(self):
        parsed, port = urls.split_http_url("http://[::1]:8080/a?b=1")
        self.assertEqual(port, 8080)
        self.assertEqual(urls.host_header(parsed, port), "[::1]:8080")
        self.assertEqual(urls.request_target(parsed), "/a?b=1")
        parsed, port = urls.split_http_url("https://example.org")
        self.assertEqual((port, urls.host_header(parsed, port), urls.request_target(parsed)),
                         (443, "example.org", "/"))


if __name__ == "__main__":
    unittest.main()
