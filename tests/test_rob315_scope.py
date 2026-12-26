"""rob315 (Robots & Sitemap) scope and back-off checks. Offline: nothing is sent."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("mf_osint_rob315", ROOT / "src/osint/osint_inspect.py")
mf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mf)

PUBLIC = "93.184.216.34"

# Loaded only in the wrapper's Python child. Numeric addresses may be resolved,
# a DNS lookup aborts, and every connection fails before a packet is sent.
OFFLINE_GUARD = """
import ipaddress, sys

def offline(event, args):
    if event == "socket.getaddrinfo":
        try:
            ipaddress.ip_address(args[0])
        except ValueError:
            raise SystemExit("unexpected DNS lookup in offline test")
    elif event == "socket.connect":
        raise ConnectionRefusedError("offline test: connection attempted")

sys.addaudithook(offline)
"""


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "requires bash and jq")
class Rob315WrapperTests(unittest.TestCase):
    """rob315 takes no scope flags: it is public-only, with no override."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        Path(temp.name, "sitecustomize.py").write_text(OFFLINE_GUARD, encoding="utf-8")
        self.env = {**os.environ, "TERM": "dumb", "PYTHONPATH": temp.name}

    def invoke(self, *args, stdin=""):
        return subprocess.run(["bash", str(ROOT / "src/functions/rob315.sh"), *args],
                              env=self.env, input=stdin, capture_output=True,
                              text=True, timeout=20, check=False)

    def assert_refused(self, result, reason):
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn(reason, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("connection attempted", result.stderr)

    def test_scope_and_bypass_flags_are_refused(self):
        target = f"https://{PUBLIC}/"
        for flag in ("--authorized", "--allow-public", "--allow-private",
                     "--ignore-rate-limit", "--stealth", "--user-agent=Mozilla"):
            for args in ((flag, target), (target, flag)):
                with self.subTest(args=args):
                    self.assert_refused(self.invoke(*args), "unrecognized arguments")

    def test_only_one_target_is_accepted(self):
        result = self.invoke(f"https://{PUBLIC}/", "https://example.org/")
        self.assert_refused(result, "unrecognized arguments")

    def test_non_public_targets_are_refused(self):
        for host in ("127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.169.254",
                     "100.64.0.1", "0.0.0.0", "240.0.0.1", "224.0.0.1", "239.255.255.250",
                     "[::1]", "[fc00::1]", "[fe80::1]", "[fec0::1]", "[ff02::1]", "[ff0e::1]",
                     "[4000::1]", "[::ffff:127.0.0.1]", "[64:ff9b::7f00:1]", "[64:ff9b::a00:1]"):
            with self.subTest(host=host):
                self.assert_refused(self.invoke(f"http://{host}/"), "non-public targets are blocked")

    def test_missing_target_requests_nothing(self):
        abandoned = self.invoke()  # prompt reaches end of input
        self.assertEqual(abandoned.returncode, 0, abandoned.stderr)
        self.assertNotIn("robots.txt / sitemap.xml", abandoned.stdout)
        self.assert_refused(self.invoke(stdin="\n"), "Only HTTP(S)")

    def test_failed_connection_is_a_clean_notice(self):
        # Also the control for the guard: a public address does reach connect().
        result = self.invoke(f"http://{PUBLIC}/")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("[NOTICE] HTTP request failed: offline test: connection attempted",
                      result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class Rob315RequestTests(unittest.TestCase):
    def robots_requests(self, code, headers=None, body=b""):
        calls = []

        def fake_fetch(target, address, limit):
            calls.append(target)
            return code, headers or {}, body

        with mock.patch.object(mf, "public", return_value=[PUBLIC]), \
                mock.patch.object(mf, "fetch_once", side_effect=fake_fetch), \
                contextlib.redirect_stdout(io.StringIO()):
            mf.robots("https://example.org/some/page?x=1")
        return calls

    def test_listed_paths_are_never_visited(self):
        body = b"User-agent: *\nDisallow: /admin\nSitemap: https://other.example/map.xml\n"
        self.assertEqual(self.robots_requests(200, body=body),
                         ["https://example.org/robots.txt", "https://example.org/sitemap.xml"])

    def test_stops_when_told_to_back_off(self):
        for code, headers in ((429, {}), (429, {"retry-after": "60"}), (503, {"retry-after": "60"})):
            with self.subTest(code=code, headers=headers):
                self.assertEqual(self.robots_requests(code, headers),
                                 ["https://example.org/robots.txt"])

    def test_redirect_to_non_public_address_is_not_followed(self):
        def resolve(hostname, port, **kwargs):
            address = PUBLIC if hostname == "example.org" else hostname
            return [(2, 1, 6, "", (address, port))]

        for location in ("https://127.0.0.1/", "https://169.254.169.254/x", "https://[ff02::1]/"):
            with self.subTest(location=location), \
                    mock.patch.object(mf.socket, "getaddrinfo", side_effect=resolve), \
                    mock.patch.object(mf, "fetch_once",
                                      return_value=(302, {"location": location}, b"")) as fetch:
                with self.assertRaisesRegex(mf.Error, "non-public"):
                    mf.request("https://example.org/robots.txt")
                fetch.assert_called_once()

    def test_public_addresses_stay_allowed_and_one_bad_answer_refuses_all(self):
        def resolve(*addresses):
            answers = [(2, 1, 6, "", (address, 443)) for address in addresses]
            with mock.patch.object(mf.socket, "getaddrinfo", return_value=answers):
                return mf.public("example.org", 443)

        # 64:ff9b::808:808 is how an IPv6-only network reaches public 8.8.8.8.
        for address in (PUBLIC, "2606:2800:220:1::1", "64:ff9b::808:808"):
            with self.subTest(address=address):
                self.assertEqual(resolve(address), [address])
        with self.assertRaises(mf.Error):
            resolve(PUBLIC, "10.0.0.1")

    def test_requests_identify_the_tool(self):
        with mock.patch.object(mf.PinnedHTTPS, "request", side_effect=OSError("stop")) as send:
            with self.assertRaisesRegex(mf.Error, "HTTP request failed"):
                mf.fetch_once("https://example.org/robots.txt", PUBLIC, 1024)
        self.assertEqual(send.call_args.kwargs["headers"]["User-Agent"], mf.USER_AGENT)
        self.assertIn("MForce-OSINT/", mf.USER_AGENT)


if __name__ == "__main__":
    unittest.main(verbosity=2)
