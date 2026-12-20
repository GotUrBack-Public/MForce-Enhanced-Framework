"""Offline unit tests for XSS lab and real HTTP reflection inspector."""
import importlib.util
import json
import subprocess
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SECURITY = ROOT / "src/offensive"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SECURITY / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


xss = load("xss_lab")
reflection = load("reflection")


class XSSLabTests(unittest.TestCase):
    def test_library_contains_100_real_lab_examples(self):
        items = xss.library()
        self.assertEqual(len(items), 100)
        self.assertTrue(any("<script>alert(1)</script>" == x.payload for x in items))
        self.assertTrue(any("innerHTML" in x.context for x in items))
        self.assertEqual(len(set((x.category, x.context, x.payload) for x in items)), 100)

    def test_offline_json_output_and_category_filter(self):
        result = subprocess.run([sys.executable, str(SECURITY / "xss_lab.py"),
                                 "--category", "html", "--format", "json"],
                                check=True, capture_output=True, text=True)
        data = json.loads(result.stdout)
        self.assertGreater(data["count"], 10)
        self.assertTrue(all(item["category"] == "html" for item in data["payloads"]))

    def test_local_filter_does_not_access_network(self):
        with patch("socket.create_connection", side_effect=AssertionError("network access")):
            self.assertEqual(len([p for p in xss.library() if p.category == "url"]), 8)


class ReflectionTests(unittest.TestCase):
    def test_marker_classification(self):
        marker = "MFORCE123ABC"
        self.assertIn("html_text", reflection.classify(f"<p>{marker}</p>", marker, "text/html"))
        self.assertIn("attribute:data-q", reflection.classify(
            f'<div data-q="{marker}"></div>', marker, "text/html"))
        self.assertIn("script_block", reflection.classify(
            f"<script>let q='{marker}'</script>", marker, "text/html"))
        self.assertEqual(reflection.classify("<p>not present</p>", marker, "text/html"), [])

    def test_script_context_only_inside_script_element(self):
        marker = "MFORCE123ABC"
        self.assertEqual(reflection.classify(
            f"<script>var a=1;</script><p>{marker}</p>", marker, "text/html"), ["html_text"])
        self.assertEqual(reflection.classify(
            f"<script>var a='{marker}';</script>", marker, "text/html"), ["script_block"])
        self.assertEqual(reflection.classify(
            f"<SCRIPT type='module'>x='{marker}'</SCRIPT><p>{marker}</p>", marker, "text/html"),
            ["html_text", "script_block"])
        self.assertEqual(reflection.classify(
            f"<script src='/a.js'/><p>{marker}</p>", marker, "text/html"), ["html_text"])
        self.assertEqual(reflection.classify(
            f"<style>.x{{content:'{marker}'}}</style>", marker, "text/html"), ["style_block"])

    def test_trailing_text_and_other_contexts(self):
        marker = "MFORCE123ABC"
        self.assertEqual(reflection.classify(f"plain {marker}", marker, "text/html"), ["html_text"])
        self.assertEqual(reflection.classify(f"<!-- {marker} -->", marker, "text/html"), ["html_comment"])
        self.assertEqual(reflection.classify(f'{{"q": "{marker}"}}', marker, "application/json"),
                         ["text_or_json"])
        self.assertEqual(reflection.classify(f"<{marker}>", marker, "text/html"), ["html_other"])

    def test_unknown_charset_falls_back_to_utf8(self):
        self.assertEqual(reflection.decode_body("é".encode(), "x-bogus"), ("é", True))
        self.assertEqual(reflection.decode_body(b"abc", "base64"), ("abc", True))
        self.assertEqual(reflection.decode_body("é".encode("latin-1"), "latin-1"), ("é", False))
        self.assertEqual(reflection.decode_body(b"abc", None), ("abc", False))

    def test_request_limit_constant_matches_parameter_limit(self):
        self.assertEqual(reflection.MAX_REQUESTS, reflection.MAX_PARAMS)
        self.assertEqual(reflection.MAX_REQUESTS, 8)

    def test_authorization_required(self):
        with self.assertRaises(SystemExit):
            reflection.main(["http://127.0.0.1/?q=hello"])

    def test_real_marker_request_and_report(self):
        seen = []
        def fake_fetch(url, timeout, address=None):
            seen.append((url, address))
            marker = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["q"]
            return 200, "text/html", f"<p>{marker}</p>", False
        with patch.object(reflection, "fetch", side_effect=fake_fetch):
            self.assertEqual(reflection.main(["http://127.0.0.1/?q=old", "--authorized"]), 0)
        self.assertEqual(len(seen), 1)
        self.assertNotIn("old", seen[0][0])
        self.assertIn("MFORCE", seen[0][0])
        self.assertEqual(seen[0][1], "127.0.0.1")

    def test_run_never_exceeds_request_limit(self):
        calls = []
        def fake_fetch(url, timeout, address=None):
            calls.append(url)
            return 200, "text/plain", "", False
        names = [f"p{i}" for i in range(12)]
        with patch.object(reflection, "fetch", side_effect=fake_fetch):
            results, requests, reason = reflection.run("http://127.0.0.1/", names, [], 1, "127.0.0.1")
        self.assertEqual(len(calls), reflection.MAX_REQUESTS)
        self.assertEqual(requests, reflection.MAX_REQUESTS)
        self.assertIn("Request limit", reason)
        self.assertEqual(len(results), reflection.MAX_REQUESTS)

    def test_public_hosts_need_explicit_opt_in(self):
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("8.8.8.8", 443))]):
            with self.assertRaisesRegex(ValueError, "allow-public"):
                reflection.validate_url("https://example.org/?q=x", False)
            self.assertEqual(reflection.validate_url("https://example.org/?q=x", True)[2], "8.8.8.8")

    def test_link_local_and_shared_addresses(self):
        with self.assertRaisesRegex(ValueError, "link-local"):
            reflection.validate_url("http://169.254.169.254/latest/?q=1", False)
        with self.assertRaisesRegex(ValueError, "link-local"):
            reflection.validate_url("http://169.254.169.254/latest/?q=1", True)
        with self.assertRaisesRegex(ValueError, "allow-public"):
            reflection.validate_url("http://100.64.1.1/?q=1", False)
        self.assertEqual(reflection.validate_url("http://100.64.1.1/?q=1", True)[2], "100.64.1.1")

    def test_overlong_hostname_label_is_a_clean_error(self):
        p = subprocess.run([sys.executable, str(SECURITY / "reflection.py"),
                            "http://" + "a" * 64 + ".example/?q=1", "--authorized"],
                           capture_output=True, text=True, timeout=10)
        self.assertEqual(p.returncode, 2)
        self.assertIn("Reflection check stopped", p.stderr)
        self.assertNotIn("Traceback", p.stderr)


if __name__ == "__main__":
    unittest.main()
