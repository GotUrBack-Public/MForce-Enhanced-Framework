"""Functional offline tests for five new MForce security tools."""
import contextlib
import http.server
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


http_audit = load("http_audit", "src/offensive/http_audit.py")
secret_audit = load("secrets_audit", "src/defensive/secrets_audit.py")


class Handler(http.server.BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *args):
        pass

    def do_OPTIONS(self):
        self.__class__.calls.append(("OPTIONS", self.path))
        self.send_response(204)
        self.send_header("Allow", "GET, HEAD, OPTIONS")
        self.end_headers()

    def do_HEAD(self):
        self.__class__.calls.append(("HEAD", self.path))
        self.send_response(200 if self.path == "/.env" else 404)
        self.end_headers()

    def do_GET(self):
        self.__class__.calls.append(("GET", self.path))
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/never")
        elif self.path == "/limited":
            self.send_response(429)
        elif self.path == "/cookie-variants":
            self.send_response(200)
            for cookie in ("a=PRIVATE_ONE; HttpOnly; Secure; SameSite=Bogus",
                           "b=PRIVATE_TWO; HttpOnly; SameSite=None",
                           "c=PRIVATE_THREE; HttpOnly; SameSite=Strict",
                           "d=PRIVATE_FOUR; HttpOnly; SameSite"):
                self.send_header("Set-Cookie", cookie)
        else:
            self.send_response(200)
            origin = self.headers.get("Origin")
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Credentials", "true")
            self.send_header("Set-Cookie", "session=PRIVATE_TEST_VALUE; HttpOnly; SameSite=Lax")
            self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"not a real vulnerability")


class HTTPAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def setUp(self):
        Handler.calls.clear()

    def run_cli(self, mode, suffix="", *flags):
        return subprocess.run(
            ["python3", str(ROOT / "src/offensive/http_audit.py"),
             mode, self.url + suffix, "--authorized", "--json", *flags],
            capture_output=True, text=True, timeout=10,
        )

    def test_cors_two_bounded_get_requests(self):
        p = self.run_cli("cors")
        self.assertEqual(p.returncode, 0, p.stderr)
        report = json.loads(p.stdout)
        self.assertEqual(report["requests"], 2)
        self.assertEqual(len(Handler.calls), 2)
        self.assertTrue(all(x[0] == "GET" for x in Handler.calls))
        self.assertTrue(all(x["origin_reflected"] for x in report["results"]))

    def test_options_one_request(self):
        p = self.run_cli("methods")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout)["allow"], ["GET", "HEAD", "OPTIONS"])
        self.assertEqual(Handler.calls, [("OPTIONS", "/")])

    def test_cookie_values_are_not_disclosed(self):
        p = self.run_cli("cookies")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("PRIVATE_TEST_VALUE", p.stdout)
        report = json.loads(p.stdout)
        self.assertTrue(report["cookies"][0]["httponly"])
        self.assertFalse(report["cookies"][0]["secure"])
        self.assertEqual(len(Handler.calls), 1)

    def test_invalid_or_unsafe_samesite_is_flagged(self):
        p = self.run_cli("cookies", "/cookie-variants")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("PRIVATE_", p.stdout)
        bogus, none_without_secure, strict, empty = json.loads(p.stdout)["cookies"]
        self.assertIsNone(bogus["samesite"])
        self.assertTrue(bogus["samesite_invalid"])
        self.assertTrue(bogus["review"])
        self.assertIn("invalid SameSite value", bogus["review_reasons"])
        self.assertEqual(none_without_secure["samesite"], "none")
        self.assertTrue(none_without_secure["review"])
        self.assertIn("SameSite=None without Secure", none_without_secure["review_reasons"])
        self.assertEqual(strict["samesite"], "strict")
        self.assertFalse(strict["review"])
        self.assertTrue(empty["samesite_invalid"])
        self.assertTrue(empty["review"])

    def test_cookie_attribute_summary_unit(self):
        item = http_audit.cookie_attributes("id=x; Secure; HttpOnly; SameSite=Lax")
        self.assertEqual(item["reasons"], [])
        item = http_audit.cookie_attributes("id=x")
        self.assertEqual(item["reasons"], ["missing Secure", "missing HttpOnly", "missing SameSite"])
        self.assertFalse(item["samesite_invalid"])

    def test_requests_are_pinned_with_original_host_header(self):
        seen = []
        original = Handler.do_OPTIONS
        def capture(handler):
            seen.append(handler.headers.get("Host"))
            original(handler)
        Handler.do_OPTIONS = capture
        try:
            parsed, address, port, host, target = http_audit.validate_target(self.url + "/x?y=1", False)
            status, _ = http_audit.request(parsed, address, port, host, target, "OPTIONS", 3)
        finally:
            Handler.do_OPTIONS = original
        self.assertEqual(status, 204)
        self.assertEqual(address, "127.0.0.1")
        self.assertEqual(target, "/x?y=1")
        self.assertEqual(seen, [f"127.0.0.1:{self.server.server_port}"])

    def test_link_local_target_refused_before_network(self):
        p = subprocess.run(
            ["python3", str(ROOT / "src/offensive/http_audit.py"), "cors",
             "http://169.254.169.254/latest/", "--authorized", "--allow-public"],
            capture_output=True, text=True, timeout=10)
        self.assertEqual(p.returncode, 2)
        self.assertIn("link-local", p.stderr)

    def test_path_checks_use_head_only(self):
        p = self.run_cli("paths")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len(Handler.calls), 5)
        self.assertTrue(all(method == "HEAD" for method, _ in Handler.calls))
        self.assertTrue(json.loads(p.stdout)["results"][0]["review"])

    def test_no_auth_no_network(self):
        p = subprocess.run(
            ["python3", str(ROOT / "src/offensive/http_audit.py"),
             "cors", self.url], capture_output=True, text=True, timeout=5)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(Handler.calls, [])

    def test_no_redirect_follow_and_stop_on_rate_limit(self):
        p = self.run_cli("cookies", "/redirect")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(Handler.calls, [("GET", "/redirect")])
        Handler.calls.clear()
        p = self.run_cli("cors", "/limited")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(len(Handler.calls), 1)

    def test_rejects_credentials_fragments_and_bad_timeout(self):
        for url in ("http://user:pass@127.0.0.1/", "http://127.0.0.1/#frag"):
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    http_audit.validate_target(url, False)
        p = self.run_cli("methods", "", "--timeout", "100")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(Handler.calls, [])

    def test_module_wrappers_are_registered_and_help_works(self):
        for module in ("cor404", "met405", "coo406", "pth407"):
            with self.subTest(module=module):
                p = subprocess.run(
                    ["bash", str(ROOT / "src/functions" / (module + ".sh")), "--help"],
                    capture_output=True, text=True, timeout=8)
                # Bash wrapper expects mode + --help, no network request.
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertIn("--authorized", p.stdout)


class SecretScannerTests(unittest.TestCase):
    def test_offline_scan_reports_only_location_and_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "config.py").write_text(
                'password = "NOT_REAL_SECRET_123456"\n'
                'safe = 1\n', encoding="utf-8")
            (root / ".git").mkdir()
            (root / ".git" / "ignored.py").write_text(
                'password = "OTHER_SECRET_VALUE"\n')
            report = secret_audit.scan(root)
            self.assertEqual(report["checked_files"], 1)
            self.assertEqual(len(report["findings"]), 1)
            self.assertEqual(report["findings"][0]["file"], "src/config.py")
            self.assertNotIn("NOT_REAL_SECRET", json.dumps(report))

    def test_rejects_symlink_and_limits_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "file.py").write_text("hello\n")
            (root / "alias.py").symlink_to(root / "file.py")
            with self.assertRaises(ValueError):
                secret_audit.scan(root / "alias.py")
            self.assertEqual(secret_audit.scan(root)["checked_files"], 1)

    def test_additional_private_key_headers_and_fine_grained_tokens(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "keys.txt"
            token = "github_pat_11ABCDEFGHIJKLMNOPQRSTUV_" + "x" * 59
            file.write_text(
                "-----BEGIN ENCRYPTED PRIVATE KEY-----\n"
                "-----BEGIN DSA PRIVATE KEY-----\n"
                "-----BEGIN PGP PRIVATE KEY BLOCK-----\n"
                "-----BEGIN EC PRIVATE KEY-----\n"
                "-----BEGIN PUBLIC KEY-----\n"
                f"token = {token}\n", encoding="utf-8")
            report = secret_audit.scan(file)
            rules = [(item["line"], item["rule"]) for item in report["findings"]]
            self.assertEqual(rules[:4], [(1, "private_key_marker"), (2, "private_key_marker"),
                                         (3, "private_key_marker"), (4, "private_key_marker")])
            self.assertNotIn(5, [line for line, _ in rules])
            self.assertIn((6, "github_fine_grained_token"), rules)
            self.assertNotIn(token, json.dumps(report))

    def test_oversized_files_are_reported_with_incomplete_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            big = root / "big.env"
            big.write_bytes(b"x" * (secret_audit.MAX_FILE_SIZE + 1)
                            + b'\npassword = "NOT_REAL_SECRET_123"\n')
            (root / "small.txt").write_text("hello\n")
            p = subprocess.run(["python3", str(ROOT / "src/defensive/secrets_audit.py"), str(root)],
                               capture_output=True, text=True, timeout=8)
            self.assertEqual(p.returncode, 3, p.stderr)
            self.assertIn("1 file(s) over 1 MiB were skipped", p.stdout)
            self.assertIn("skipped: big.env", p.stdout)
            self.assertIn("Coverage is incomplete", p.stdout)
            self.assertNotIn("NOT_REAL_SECRET", p.stdout)
            p = subprocess.run(["python3", str(ROOT / "src/defensive/secrets_audit.py"), str(root), "--json"],
                               capture_output=True, text=True, timeout=8)
            self.assertEqual(p.returncode, 3)
            report = json.loads(p.stdout)
            self.assertEqual(report["skipped_large"], 1)
            self.assertEqual(report["skipped_large_files"], ["big.env"])
            self.assertFalse(report["complete"])

    def test_truncation_is_reported_in_text_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "many.txt"
            file.write_text("-----BEGIN PRIVATE KEY-----\n" * 150, encoding="utf-8")
            p = subprocess.run(["python3", str(ROOT / "src/defensive/secrets_audit.py"), str(file)],
                               capture_output=True, text=True, timeout=8)
            self.assertEqual(p.returncode, 1)
            self.assertIn("stopped after 100 matches", p.stdout)
            self.assertEqual(p.stdout.count("private_key_marker"), 100)
            # Nothing was skipped, so the wording must name the real cause.
            self.assertIn("further unreported matches may exist", p.stdout)
            self.assertNotIn("skipped files", p.stdout)

    def test_more_than_250_files_refuses_the_whole_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index in range(secret_audit.MAX_FILES + 1):
                (root / f"f{index}.txt").write_text("ok\n")
            p = subprocess.run(["python3", str(ROOT / "src/defensive/secrets_audit.py"), str(root)],
                               capture_output=True, text=True, timeout=8)
            self.assertEqual(p.returncode, 2)
            self.assertIn("251 found, maximum 250", p.stderr)
            self.assertEqual(p.stdout, "")

    def test_clean_complete_scan_exits_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.txt").write_text("nothing here\n")
            report = secret_audit.scan(Path(tmp))
            self.assertTrue(report["complete"])
            self.assertEqual(secret_audit.exit_code(report), 0)

    def test_cli_exit_status_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "config.txt"
            file.write_text("-----BEGIN PRIVATE KEY-----\n", encoding="utf-8")
            p = subprocess.run(
                ["bash", str(ROOT / "src/functions/sec601.sh"), str(file), "--json"],
                capture_output=True, text=True, timeout=8)
            self.assertEqual(p.returncode, 1, p.stderr)
            self.assertEqual(json.loads(p.stdout)["findings"][0]["rule"],
                             "private_key_marker")


if __name__ == "__main__":
    unittest.main()
