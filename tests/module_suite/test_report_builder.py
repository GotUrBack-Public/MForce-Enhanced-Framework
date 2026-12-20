"""Offline tests for the Report Builder (rpt703, src/utility/report_builder.py)."""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.utility import report_builder as rb  # noqa: E402

TOOL = ROOT / "src/utility/report_builder.py"
WRAPPER = ROOT / "src/functions/rpt703.sh"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
EPOCH = {"SOURCE_DATE_EPOCH": "86400"}
STAMP = "1970-01-02T00:00:00Z"
OFFLINE_ENV = {**os.environ, "TERM": "dumb", "SOURCE_DATE_EPOCH": "86400",
               "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
               "HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9"}
SAMPLE = {
    "checked_files": 3,
    "complete": False,
    "findings": [{"file": "a.txt", "line": 4, "rule": "aws_access_key_id"},
                 {"file": "b|c.txt", "line": 9, "rule": "github_token"}],
    "summary": {"by_severity": {"high": 1, "low": 0}, "tool": "sec601"},
    "skipped_large_files": [],
}


def run_main(*argv: str, stdin: bytes | None = None,
             environ: dict[str, str] | None = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    stream = io.BytesIO(stdin if stdin is not None else b"")
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = rb.main(list(argv), stdin=stream, environ=EPOCH if environ is None else environ)
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 2
    return code, out.getvalue(), err.getvalue()


class TempCase(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.dir = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def write_json(self, name: str, data: object) -> str:
        path = self.dir / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def write_raw(self, name: str, raw: bytes) -> str:
        path = self.dir / name
        path.write_bytes(raw)
        return str(path)


class MarkdownTests(TempCase):
    def test_default_format_is_markdown_with_metadata(self):
        source = self.write_json("secrets.json", SAMPLE)
        code, out, err = run_main(source)
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("# MForce Report\n"))
        self.assertIn(f"Generated: {STAMP} (UTC)", out)
        self.assertIn("secrets.json", out)
        self.assertNotIn(str(self.dir), out, "only file names, never folders, are shown")
        self.assertIn("| checked\\_files | 3 |", out)
        self.assertIn("### findings", out)
        self.assertIn("| file | line | rule |", out)
        self.assertIn("#### summary.by\\_severity", out)
        self.assertIn("Output complete", out)
        self.assertIn("Redaction off", out)

    def test_cells_escape_pipes_newlines_and_html(self):
        source = self.write_json("x.json", {"note": "a|b\nc", "html": "<img src=x onerror=1>",
                                            "md": "*bold* [link](http://e.invalid) `code`"})
        code, out, _ = run_main(source)
        self.assertEqual(code, 0)
        self.assertIn("| note | a\\|b<br>c |", out)
        self.assertIn("\\<img src=x onerror=1\\>", out)
        self.assertNotRegex(out, r"(?<!\\)<(?!br>)")
        self.assertIn("\\*bold\\* \\[link\\](http://e.invalid) \\`code\\`", out)
        for line in out.splitlines():
            if line.startswith("| note"):
                self.assertEqual(line.count("|") - line.count("\\|"), 3)

    def test_title_and_headings_are_escaped(self):
        source = self.write_json("t.json", {"k": 1})
        code, out, _ = run_main(source, "--title", "- <b>Report</b> | 1")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("# \\- \\<b\\>Report\\</b\\> \\| 1\n"))

    def test_control_characters_are_neutralised(self):
        source = self.write_json("c.json", {"k": "\x1b[31mred\x1b[0m\x07"})
        for fmt in ("markdown", "html", "text"):
            with self.subTest(fmt=fmt):
                code, out, _ = run_main(source, "--format", fmt)
                self.assertEqual(code, 0)
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\x07", out)
                self.assertIn("red", out)

    def test_top_level_list_scalar_and_empty_values(self):
        values = {"list.json": [1, "two", None, {"a": 1}], "scalar.json": 42,
                  "empty.json": {}, "emptylist.json": []}
        sources = [self.write_json(name, data) for name, data in values.items()]
        code, out, _ = run_main(*sources)
        self.assertEqual(code, 0)
        self.assertIn("| 3 | null |", out)
        self.assertIn('| 4 | {"a": 1} |', out)
        self.assertIn("| value | 42 |", out)
        self.assertIn("*(empty object)*", out)
        self.assertIn("*(empty list)*", out)


class LimitTests(TempCase):
    def test_max_rows_truncation_is_reported(self):
        source = self.write_json("rows.json", {"items": [{"n": i} for i in range(30)]})
        code, out, _ = run_main(source, "--max-rows", "5")
        self.assertEqual(code, 0)
        self.assertIn("Showing the first 5 of 30 rows; 25 omitted", out)
        self.assertIn("| 4 |", out)
        self.assertNotIn("| 5 |", out)
        self.assertIn("Output shortened: 25 rows/keys omitted.", out)
        self.assertIn("up to 5 rows per table", out)

    def test_max_rows_bounds(self):
        source = self.write_json("rows.json", {"k": 1})
        for value in ("0", "5001", "-1", "abc", "1.5"):
            with self.subTest(value=value):
                code, _, err = run_main(source, "--max-rows", value)
                self.assertEqual(code, 2)
                self.assertIn("Error:", err)
        self.assertEqual(run_main(source, "--max-rows", "5000")[0], 0)

    def test_columns_cells_and_depth_are_bounded(self):
        wide = [{f"c{i:02d}": i for i in range(25)}]
        deep: dict = {"leaf": 1}
        for level in range(10):
            deep = {f"d{level}": deep}
        source = self.write_json("big.json", {"wide": wide, "long": "x" * 800, "deep": deep})
        code, out, _ = run_main(source)
        self.assertEqual(code, 0)
        self.assertIn("Showing 20 of 25 columns; 5 omitted", out)
        self.assertNotIn("c20", out)
        self.assertIn("x" * 497 + "...", out)
        self.assertNotIn("x" * 498, out)
        self.assertIn("Nesting deeper than 6 levels is shown as compact JSON.", out)
        self.assertIn("5 columns omitted", out)
        self.assertIn("1 long values shortened", out)

    def test_text_format_reports_its_narrower_cells(self):
        source = self.write_json("t.json", {"long": "y" * 120, "short": "ok"})
        code, out, _ = run_main(source, "--format", "text")
        self.assertEqual(code, 0)
        self.assertIn("Text tables shorten cells to 80 characters", out)
        self.assertIn("y" * 77 + "...", out)

    def test_oversized_input_is_refused(self):
        source = self.write_raw("huge.json", b'"' + b"a" * (5 * 1024 * 1024) + b'"')
        code, out, err = run_main(source)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("larger than the input limit of 5242880 bytes", err)
        with mock.patch.object(rb, "MAX_INPUT_BYTES", 8):
            code, _, err = run_main("-", stdin=b'{"key": "value"}')
        self.assertEqual(code, 2)
        self.assertIn("<stdin> is larger than the input limit of 8 bytes", err)

    def test_input_count_limit(self):
        source = self.write_json("one.json", {"k": 1})
        self.assertEqual(run_main(*[source] * 50)[0], 0)
        code, _, err = run_main(*[source] * 51)
        self.assertEqual(code, 2)
        self.assertIn("too many inputs: 51 given, maximum 50", err)

    def test_nesting_limit(self):
        raw = ("[" * 250 + "]" * 250).encode()
        code, _, err = run_main("-", stdin=raw)
        self.assertEqual(code, 2)
        self.assertIn("nesting is deeper than 200 levels", err)


class HtmlTests(TempCase):
    def test_html_is_self_contained_and_escaped(self):
        source = self.write_json('a"b.json', {"x": "<script>alert(1)</script>",
                                              "q": "\"onmouseover='1'", "rows": [{"a": "<b>"}]})
        code, out, err = run_main(source, "--format", "html", "--title", "<T> & \"q\"")
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("<!DOCTYPE html>"))
        self.assertIn('<meta http-equiv="Content-Security-Policy" content="default-src '
                      "'none'; style-src 'unsafe-inline'\">", out)
        self.assertNotIn("<script", out.lower())
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", out)
        self.assertIn("&quot;onmouseover=&#x27;1&#x27;", out)
        self.assertIn("<title>&lt;T&gt; &amp; &quot;q&quot;</title>", out)
        self.assertIn("a&quot;b.json", out)
        self.assertIn("<td>&lt;b&gt;</td>", out)
        self.assertIn(STAMP, out)
        lowered = out.lower()
        for marker in ("src=", "href=", "<link", "@import", "url(", "<iframe", "<object"):
            self.assertNotIn(marker, lowered)
        self.assertNotIn("${", out)

    def test_template_file_contract(self):
        template = rb.TEMPLATE_PATH.read_text(encoding="utf-8")
        for name in ("title", "generated_at", "sources", "notes", "body"):
            self.assertIn("${" + name + "}", template)
        self.assertNotIn("<script", template.lower())
        self.assertNotIn("http://", template)
        self.assertNotIn("https://", template)

    def test_missing_template_is_a_clean_error(self):
        source = self.write_json("a.json", {"k": 1})
        with mock.patch.object(rb, "TEMPLATE_PATH", self.dir / "missing.html"):
            code, out, err = run_main(source, "--format", "html")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("HTML template is not readable", err)


class JsonBundleTests(TempCase):
    BUNDLE_KEYS = {"schema", "title", "generated_at", "offline", "redacted", "redactions",
                   "limits", "sources"}

    def test_bundle_schema_is_stable_and_sorted(self):
        first = self.write_json("first.json", SAMPLE)
        code, out, _ = run_main(first, "-", "--format", "json", "--title", "T",
                                stdin=b'{"b": 2, "a": 1}')
        self.assertEqual(code, 0)
        bundle = json.loads(out)
        self.assertEqual(set(bundle), self.BUNDLE_KEYS)
        self.assertEqual(bundle["schema"], "mforce.report-bundle/1")
        self.assertEqual(bundle["generated_at"], STAMP)
        self.assertEqual(bundle["title"], "T")
        self.assertEqual(set(bundle["redactions"]), {"email", "hex", "ipv4", "ipv6", "token"})
        self.assertEqual(bundle["limits"], {"max_inputs": 50, "max_input_bytes": 5242880})
        self.assertEqual([s["name"] for s in bundle["sources"]], ["first.json", "<stdin>"])
        self.assertEqual(set(bundle["sources"][0]), {"index", "name", "bytes", "data"})
        self.assertEqual(bundle["sources"][0]["data"], SAMPLE)
        self.assertEqual(out, json.dumps(bundle, indent=2, sort_keys=True) + "\n")
        self.assertEqual(run_main(first, "-", "--format", "json", "--title", "T",
                                  stdin=b'{"b": 2, "a": 1}')[1], out)

    def test_json_alias_and_conflict(self):
        source = self.write_json("a.json", {"k": 1})
        self.assertEqual(run_main(source, "--json")[1], run_main(source, "--format", "json")[1])
        code, _, err = run_main(source, "--json", "--format", "html")
        self.assertEqual(code, 2)
        self.assertIn("Error:", err)


class RedactionTests(TempCase):
    DATA = {
        "owner": "Contact alice.smith@example.org now",
        "host": "10.20.30.40", "v6": "fe80::1%eth0", "mapped": "::ffff:192.0.2.1",
        "sha": "0123456789abcdef0123456789abcdef01234567",
        "token": "token=Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MEFCQ0RFRg==",
        "path": "src/mforce/toolkit/walker_registry_integrity_tests.py",
        "version": "Python 3.11", "time": "12:30:45", "words": "the quick brown fox",
        "10.0.0.1": {"seen": True},
    }

    def test_redaction_masks_values_and_keys(self):
        source = self.write_json("r.json", self.DATA)
        code, out, _ = run_main(source, "--redact", "--format", "json")
        self.assertEqual(code, 0)
        bundle = json.loads(out)
        data = bundle["sources"][0]["data"]
        self.assertEqual(data["owner"], "Contact [redacted-email] now")
        self.assertEqual(data["host"], "[redacted-ipv4]")
        self.assertEqual(data["v6"], "[redacted-ipv6]")
        self.assertEqual(data["mapped"], "[redacted-ipv6]")
        self.assertEqual(data["sha"], "[redacted-hex]")
        self.assertEqual(data["token"], "token=[redacted-token]")
        self.assertIn("[redacted-ipv4]", data)
        for kept in ("path", "version", "time", "words"):
            self.assertEqual(data[kept], self.DATA[kept])
        self.assertTrue(bundle["redacted"])
        self.assertEqual(bundle["redactions"], {"email": 1, "hex": 1, "ipv4": 2, "ipv6": 2,
                                                "token": 1})
        for secret in ("alice.smith", "10.20.30.40", "fe80::1", "Zm9vYmFy", "0123456789abcdef"):
            self.assertNotIn(secret, out)

    def test_redaction_applies_to_every_format(self):
        source = self.write_json("r.json", self.DATA)
        for fmt in ("markdown", "html", "text"):
            with self.subTest(fmt=fmt):
                code, out, _ = run_main(source, "--redact", "--format", fmt)
                self.assertEqual(code, 0)
                self.assertNotIn("alice.smith@example.org", out)
                self.assertNotIn("10.20.30.40", out)
                self.assertIn("Redaction on (best effort, review before sharing)", out)

    def test_without_redact_values_are_unchanged(self):
        source = self.write_json("r.json", self.DATA)
        bundle = json.loads(run_main(source, "--json")[1])
        self.assertEqual(bundle["sources"][0]["data"], self.DATA)
        self.assertFalse(bundle["redacted"])

    def test_token_heuristic(self):
        self.assertTrue(rb.looks_like_token("ghp" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7"))
        self.assertTrue(rb.looks_like_token("q8w7e6r5t4y3u2i1o0p9a8s7d6f5g4h3j2k1"))
        self.assertFalse(rb.looks_like_token("a" * 40))
        self.assertFalse(rb.looks_like_token("home/user/projects/mforce/src/utility"))
        self.assertFalse(rb.looks_like_token("short1A"))


class InputErrorTests(TempCase):
    def assert_error(self, *argv: str, message: str, stdin: bytes | None = None):
        code, out, err = run_main(*argv, stdin=stdin)
        self.assertEqual(code, 2, err)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("Error: ") or "\nError: " in err, err)
        self.assertIn(message, err)
        self.assertNotIn("Traceback", err)

    def test_bad_inputs(self):
        self.assert_error(str(self.dir / "nope.json"), message="input file does not exist")
        self.assert_error(self.write_raw("bad.json", b"{oops"), message="is not valid JSON (line 1")
        self.assert_error(self.write_raw("nan.json", b"[NaN]"), message="NaN is not allowed")
        self.assert_error(self.write_raw("empty.json", b"  \n"), message="is empty")
        self.assert_error(self.write_raw("latin.json", b'"\xff"'), message="is not valid UTF-8")
        self.assert_error(str(self.dir), message="not a regular file")
        self.assert_error("-", "-", message="may be given only once", stdin=b"{}")

    def test_symlinked_input_is_refused(self):
        target = self.write_json("real.json", {"k": 1})
        link = self.dir / "link.json"
        link.symlink_to(target)
        self.assert_error(str(link), message="symlink")

    def test_bad_options(self):
        source = self.write_json("a.json", {"k": 1})
        self.assert_error(source, "--title", "   ", message="--title must not be empty")
        self.assert_error(source, "--title", "t" * 201, message="longer than 200 characters")
        self.assert_error(source, "--force", message="--force only applies together with --output")
        self.assert_error(source, "--format", "pdf", message="invalid choice")
        self.assert_error(message="the following arguments are required")
        code, _, err = run_main(source, environ={"SOURCE_DATE_EPOCH": "yesterday"})
        self.assertEqual(code, 2)
        self.assertIn("SOURCE_DATE_EPOCH must be a whole number", err)

    def test_utf8_bom_is_accepted(self):
        source = self.write_raw("bom.json", b'\xef\xbb\xbf{"k": "v"}')
        self.assertEqual(run_main(source)[0], 0)

    def test_subprocess_errors_have_no_traceback(self):
        bad = self.write_raw("bad.json", b"[1,")
        result = subprocess.run([sys.executable, str(TOOL), bad], capture_output=True,
                                text=True, timeout=30, stdin=subprocess.DEVNULL, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertTrue(result.stderr.startswith("Error: "), result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class OutputFileTests(TempCase):
    def test_output_written_with_mode_0600(self):
        source = self.write_json("a.json", SAMPLE)
        target = self.dir / "report.md"
        code, out, _ = run_main(source, "--output", str(target))
        self.assertEqual(code, 0)
        self.assertIn("Wrote markdown report to", out)
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertTrue(target.read_text(encoding="utf-8").startswith("# MForce Report"))

    def test_existing_file_needs_force(self):
        source = self.write_json("a.json", SAMPLE)
        target = self.dir / "report.html"
        target.write_text("keep", encoding="utf-8")
        target.chmod(0o644)
        code, _, err = run_main(source, "--format", "html", "--output", str(target))
        self.assertEqual(code, 2)
        self.assertIn("already exists", err)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep")
        code, _, _ = run_main(source, "--format", "html", "--output", str(target), "--force")
        self.assertEqual(code, 0)
        self.assertTrue(target.read_text(encoding="utf-8").startswith("<!DOCTYPE html>"))
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["a.json", "report.html"])

    def test_symlink_and_special_targets_are_refused(self):
        source = self.write_json("a.json", SAMPLE)
        victim = self.dir / "victim.txt"
        victim.write_text("original", encoding="utf-8")
        link = self.dir / "link.md"
        link.symlink_to(victim)
        for extra in ([], ["--force"]):
            with self.subTest(extra=extra):
                code, _, err = run_main(source, "--output", str(link), *extra)
                self.assertEqual(code, 2)
                self.assertEqual(victim.read_text(encoding="utf-8"), "original")
        self.assertIn("symlink", err)
        code, _, err = run_main(source, "--output", str(self.dir), "--force")
        self.assertEqual(code, 2)
        self.assertIn("not a regular file", err)
        code, _, err = run_main(source, "--output", str(self.dir / "missing" / "r.md"))
        self.assertEqual(code, 2)
        self.assertIn("output directory does not exist", err)

    def test_every_format_can_be_written(self):
        source = self.write_json("a.json", SAMPLE)
        for fmt in rb.FORMATS:
            with self.subTest(fmt=fmt):
                target = self.dir / f"out.{fmt}"
                code, printed, _ = run_main(source, "--format", fmt, "--output", str(target))
                self.assertEqual(code, 0)
                self.assertEqual(target.read_text(encoding="utf-8"), run_main(source, "--format",
                                                                              fmt)[1])
                self.assertIn(f"Wrote {fmt} report", printed)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperTests(TempCase):
    def run_wrapper(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(WRAPPER), *args], cwd=ROOT, env=OFFLINE_ENV,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=60, check=False)

    def test_help(self):
        result = self.run_wrapper("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        help_text = (ROOT / "src/lib/rpt703/rpt703.help").read_text(encoding="utf-8")
        self.assertIn(help_text.strip(), result.stdout)
        self.assertEqual(self.run_wrapper("-h").returncode, 0)

    def test_non_interactive_run(self):
        source = self.write_json("scan.json", SAMPLE)
        result = self.run_wrapper(source, "--format", "text", "--title", "Wrapper")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("Wrapper\n======="))
        self.assertIn(STAMP, result.stdout)

    def test_interactive_flow_without_terminal(self):
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 2)
        self.assertIn("No input file given", result.stdout)
        self.assertNotIn("Press Enter", result.stdout)


if __name__ == "__main__":
    unittest.main()
