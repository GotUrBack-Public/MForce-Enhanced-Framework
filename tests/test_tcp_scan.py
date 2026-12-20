import importlib.util
import io
import json
import socket
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "src/offensive/tcp_scan.py"
spec = importlib.util.spec_from_file_location("tcp_scan", FILE)
scanner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanner)


class TcpScanTests(unittest.TestCase):
    def test_ports(self):
        self.assertEqual(scanner.parse_ports("443,80,81-82"), [80, 81, 82, 443])
        for invalid in ("", "0", "65536", "4-2", "1-129", "1,,2"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                scanner.parse_ports(invalid)

    def test_localhost_allowed(self):
        self.assertIn("127.0.0.1", scanner.resolve_target("127.0.0.1", False))

    def test_public_requires_opt_in(self):
        with self.assertRaises(ValueError):
            scanner.resolve_target("8.8.8.8", False)

    def test_link_local_and_shared_space_policy(self):
        with self.assertRaisesRegex(ValueError, "link-local"):
            scanner.resolve_target("169.254.169.254", True)
        with self.assertRaisesRegex(ValueError, "allow-public"):
            scanner.resolve_target("100.64.0.10", False)
        self.assertEqual(scanner.resolve_target("100.64.0.10", True), ["100.64.0.10"])
        self.assertEqual(scanner.resolve_target("[::1]", False), ["::1"])

    def test_rejects_urls_ranges_and_empty_input(self):
        for target in ("", "http://127.0.0.1", "10.0.0.0/24", "127.0.0.1 8.8.8.8"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                scanner.resolve_target(target, False)

    def test_help_states_defaults_and_limits(self):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit):
            scanner.main(["--help"])
        text = " ".join(output.getvalue().split())
        self.assertIn("default 4", text)
        self.assertIn("default 0.7", text)
        self.assertIn("max 128", text)
        help_file = (FILE.parents[2] / "src/lib/tcp401/tcp401.help").read_text(encoding="utf-8")
        self.assertIn("4 workers", help_file)
        self.assertIn("0.7", help_file)

    def test_socket_probe(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            port = server.getsockname()[1]
            self.assertEqual(scanner.probe("127.0.0.1", port, 0.3)["state"], "OPEN")

    def test_json_result(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            port = server.getsockname()[1]
            output = io.StringIO()
            with redirect_stdout(output):
                scanner.main(["127.0.0.1", "--ports", str(port), "--authorized", "--json"])
            self.assertEqual(json.loads(output.getvalue())["results"][0]["state"], "OPEN")


if __name__ == "__main__":
    unittest.main()
