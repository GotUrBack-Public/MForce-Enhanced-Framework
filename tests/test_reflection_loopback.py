"""ref403 end-to-end checks against a 127.0.0.1 test server only."""
import http.server
import json
import subprocess
import sys
import threading
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src/offensive/reflection.py"


class Handler(http.server.BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *args):
        pass

    def reply(self, status, body, content_type="text/html; charset=utf-8", headers=()):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        values = dict(query)
        self.__class__.calls.append((parsed.path, self.headers.get("Host"), query))
        markers = " ".join(v for _, v in query)
        if parsed.path == "/badcharset":
            self.reply(200, f"<p>{markers}</p>", "text/html; charset=x-bogus")
        elif parsed.path == "/script":
            self.reply(200, f"<script>var a=1;</script><p>{values.get('q', '')}</p>")
        elif parsed.path == "/notfound":
            self.reply(404, f"<h1>Not found: {markers}</h1>")
        elif parsed.path == "/second-fails":
            if len(self.__class__.calls) == 1:
                self.reply(200, f"<p>{markers}</p>")
            else:
                self.reply(500, "server error")
        elif parsed.path == "/limited":
            self.reply(429, "slow down", headers=(("Retry-After", "60"),))
        elif parsed.path == "/redirect":
            self.reply(302, "", headers=(("Location", "/never"),))
        else:
            self.reply(200, f"<p>{markers}</p>")


class ReflectionLoopbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def setUp(self):
        Handler.calls.clear()

    def run_cli(self, path, *flags):
        return subprocess.run([sys.executable, str(SCRIPT), self.base + path, "--authorized",
                               "--json", *flags], capture_output=True, text=True, timeout=20)

    def test_unknown_charset_is_reported_not_a_traceback(self):
        p = self.run_cli("/badcharset?q=1")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        report = json.loads(p.stdout)
        self.assertTrue(report["findings"][0]["reflected"])
        self.assertTrue(report["findings"][0]["charset_fallback"])

    def test_marker_after_script_is_html_text_only(self):
        p = self.run_cli("/script?q=1")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["findings"][0]["contexts"], ["html_text"])

    def test_error_status_keeps_partial_results(self):
        p = self.run_cli("/notfound?q=1&r=2")
        self.assertEqual(p.returncode, 3, p.stderr)
        report = json.loads(p.stdout)
        self.assertFalse(report["complete"])
        self.assertIn("HTTP 404", report["stop_reason"])
        self.assertEqual(report["requests"], 1)
        self.assertEqual(report["findings"][0]["status"], 404)
        self.assertTrue(report["findings"][0]["reflected"])
        self.assertEqual(len(Handler.calls), 1)

    def test_failure_after_first_parameter_reports_first_result(self):
        p = self.run_cli("/second-fails?q=1&r=2&s=3")
        self.assertEqual(p.returncode, 3, p.stderr)
        report = json.loads(p.stdout)
        self.assertEqual([item["status"] for item in report["findings"]], [200, 500])
        self.assertEqual(report["requests"], 2)
        self.assertEqual(len(Handler.calls), 2)

    def test_rate_limit_and_redirect_stop_without_results(self):
        for path, text in (("/limited?q=1&r=2", "429"), ("/redirect?q=1&r=2", "not followed")):
            with self.subTest(path=path):
                Handler.calls.clear()
                p = self.run_cli(path)
                self.assertEqual(p.returncode, 2)
                self.assertIn(text, p.stderr)
                self.assertEqual(len(Handler.calls), 1)

    def test_text_report_shows_stop_reason(self):
        p = subprocess.run([sys.executable, str(SCRIPT), self.base + "/notfound?q=1&r=2",
                            "--authorized"], capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, 3)
        self.assertIn("Stopped early: HTTP 404", p.stdout)

    def test_one_request_per_parameter_and_host_header_kept(self):
        p = self.run_cli("/?a=1&b=2&c=3")
        self.assertEqual(p.returncode, 0, p.stderr)
        report = json.loads(p.stdout)
        self.assertTrue(report["complete"])
        self.assertEqual(report["requests"], 3)
        self.assertEqual(len(Handler.calls), 3)
        self.assertTrue(all(host == f"127.0.0.1:{self.server.server_port}"
                            for _, host, _ in Handler.calls))

    def test_more_than_eight_parameters_is_refused_before_network(self):
        query = "&".join(f"p{i}=1" for i in range(9))
        p = self.run_cli("/?" + query)
        self.assertEqual(p.returncode, 2)
        self.assertEqual(Handler.calls, [])


if __name__ == "__main__":
    unittest.main()
