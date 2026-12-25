"""rob315 / robots mode: public-only scope and safe failure."""
import importlib.util
import subprocess
import sys
import unittest
from io import StringIO
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load_osint():
    spec = importlib.util.spec_from_file_location(
        "osint_inspect", ROOT / "src/osint/osint_inspect.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


osint = load_osint()


class Rob315ScopeTests(unittest.TestCase):
    def test_public_blocks_private_and_loopback(self):
        for host in ("127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.169.254", "::1"):
            with self.subTest(host=host):
                with self.assertRaises(osint.Error) as ctx:
                    osint.public(host, 80)
                self.assertIn("non-public", str(ctx.exception).lower())

    def test_cli_refuses_loopback_without_network(self):
        p = subprocess.run(
            ["python3", str(ROOT / "src/osint/osint_inspect.py"),
             "robots", "http://127.0.0.1/"],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(p.returncode, 2)
        self.assertIn("[NOTICE]", p.stderr)
        self.assertRegex(p.stderr.lower(), r"private|local|non-public")

    def test_wrapper_refuses_private_target(self):
        p = subprocess.run(
            ["bash", str(ROOT / "src/functions/rob315.sh"), "http://10.0.0.1/"],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(p.returncode, 2)
        combined = (p.stdout + p.stderr).lower()
        self.assertRegex(combined, r"private|local|non-public|notice")

    def test_robots_stops_on_rate_limit(self):
        """First hop 429 must not continue to sitemap.xml."""
        calls = []

        def fake_request(target, limit=None, same_origin=False):
            calls.append(target)
            return {
                "url": target,
                "code": 429,
                "headers": {},
                "body": b"",
                "elapsed": 0.0,
            }

        with mock.patch.object(osint, "request", side_effect=fake_request):
            with mock.patch.object(osint, "banner"), \
                 mock.patch.object(osint, "section"), \
                 mock.patch.object(osint, "line"), \
                 mock.patch.object(osint, "warning"), \
                 mock.patch.object(osint, "note"):
                osint.robots("https://example.org")

        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].endswith("/robots.txt"))

    def test_failed_http_becomes_notice_exit_2(self):
        """Request failure must exit 2 with [NOTICE], not a traceback."""
        def boom(*a, **k):
            raise osint.Error("HTTP request failed: connection refused")

        with mock.patch.object(osint, "request", side_effect=boom), \
             mock.patch.object(sys, "argv",
                               ["osint_inspect.py", "robots", "https://example.org"]), \
             mock.patch("sys.stderr", new_callable=StringIO) as err, \
             mock.patch("sys.stdout", new_callable=StringIO):
            code = osint.main()
        self.assertEqual(code, 2)
        self.assertIn("[NOTICE]", err.getvalue())
        self.assertIn("HTTP request failed", err.getvalue())


if __name__ == "__main__":
    unittest.main()
