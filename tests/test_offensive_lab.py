"""End-to-end runs of the active tools against the loopback practice lab."""
import contextlib
import importlib.util
import io
import json
import socket
import subprocess
import sys
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OFFENSIVE = ROOT / "src/offensive"
spec = importlib.util.spec_from_file_location("mforce_lab_server", OFFENSIVE / "lab/lab_server.py")
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


def tool(script, *args):
    return subprocess.run([sys.executable, str(OFFENSIVE / script), *args],
                          capture_output=True, text=True, timeout=20)


class LabServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server, cls.thread = lab.start_background()
        cls.url = cls.server.url

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def test_refuses_non_loopback_bind(self):
        for host in ("0.0.0.0", "192.168.1.10", "::"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                lab.LabServer(host, 0)
        for argv in (["--host", "0.0.0.0"], ["--port", "80"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    lab.main(argv)

    def test_index_lists_endpoints(self):
        with urllib.request.urlopen(self.url + "/", timeout=5) as response:  # nosec B310 - loopback lab
            body = response.read().decode()
        for path, _ in lab.ENDPOINTS:
            self.assertIn(path.split("?")[0], body)

    def test_reflection_is_escaped(self):
        self.assertNotIn("<b>", lab.render("/reflect", "<b>x</b>")[2].split("<body>")[1])
        self.assertIn("\\u003c/script\\u003e", lab.render("/reflect/script", "</script>")[2])
        self.assertNotIn("--x", lab.render("/reflect/comment", "--x")[2].split("query:")[1])

    def test_ref403_contexts(self):
        expected = {"/reflect": ["html_text"], "/reflect/attribute": ["attribute:value"],
                    "/reflect/script": ["script_block"], "/reflect/comment": ["html_comment"],
                    "/reflect/json": ["text_or_json"], "/reflect/none": []}
        for path, contexts in expected.items():
            with self.subTest(path=path):
                p = tool("reflection.py", f"{self.url}{path}?q=1", "--authorized", "--json")
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(json.loads(p.stdout)["findings"][0]["contexts"], contexts)

    def test_ref403_error_page_partial_report(self):
        p = tool("reflection.py", f"{self.url}/error?q=1&r=2", "--authorized", "--json")
        self.assertEqual(p.returncode, 3, p.stderr)
        report = json.loads(p.stdout)
        self.assertEqual(report["findings"][0]["contexts"], ["html_text"])
        self.assertIn("HTTP 404", report["stop_reason"])

    def test_ref403_redirect_and_rate_limit(self):
        self.assertEqual(tool("reflection.py", f"{self.url}/redirect?q=1", "--authorized").returncode, 2)
        self.assertEqual(tool("reflection.py", f"{self.url}/limited?q=1", "--authorized").returncode, 2)

    def test_cors_audit(self):
        p = tool("http_audit.py", "cors", self.url + "/cors", "--authorized", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("Arbitrary origins", json.loads(p.stdout)["review"])
        p = tool("http_audit.py", "cors", self.url + "/cors/strict", "--authorized", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("No confirmed", json.loads(p.stdout)["review"])

    def test_methods_audit(self):
        p = tool("http_audit.py", "methods", self.url + "/", "--authorized", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["allow"], ["GET", "HEAD", "OPTIONS"])

    def test_cookie_audit(self):
        p = tool("http_audit.py", "cookies", self.url + "/cookies", "--authorized", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn(lab.LAB_COOKIE_VALUE, p.stdout)
        cookies = json.loads(p.stdout)["cookies"]
        self.assertEqual([c["review"] for c in cookies], [True, True, True, False])
        self.assertIn("invalid SameSite value", cookies[1]["review_reasons"])
        self.assertIn("SameSite=None without Secure", cookies[2]["review_reasons"])
        p = tool("http_audit.py", "cookies", self.url + "/cookies/good", "--authorized", "--json")
        self.assertFalse(json.loads(p.stdout)["cookies"][0]["review"])

    def test_path_audit(self):
        p = tool("http_audit.py", "paths", self.url, "--authorized", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        results = {r["path"]: r["review"] for r in json.loads(p.stdout)["results"]}
        self.assertTrue(results["/.env"])
        self.assertFalse(results["/.git/config"])

    def test_tcp_scan_sees_lab_port(self):
        port = self.server.server_address[1]
        with socket.socket() as closed:
            closed.bind(("127.0.0.1", 0))
            closed_port = closed.getsockname()[1]
        p = tool("tcp_scan.py", "127.0.0.1", "--authorized", "--json",
                 "--ports", f"{port},{closed_port}", "--timeout", "0.5")
        self.assertEqual(p.returncode, 0, p.stderr)
        states = {r["port"]: r["state"] for r in json.loads(p.stdout)["results"]}
        self.assertEqual(states[port], "OPEN")
        self.assertEqual(states[closed_port], "CLOSED_OR_FILTERED")


if __name__ == "__main__":
    unittest.main()
