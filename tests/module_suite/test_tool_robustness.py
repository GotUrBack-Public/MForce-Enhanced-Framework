"""Cross-tool regression tests for hostile input and output conditions.

Covers lone UTF-16 surrogates from JSON escapes (strict UTF-8 output must not
crash), closed output pipes (no BrokenPipeError traceback), deeply nested JSON
(Python 3.11 raises RecursionError) and the interactive wrappers' handling of
whitespace and paths that start with ``-``.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.mforce.toolkit import sanitize  # noqa: E402

HASH_TOOL = ROOT / "src/utility/hash_tool.py"
ENCODING_TOOL = ROOT / "src/utility/encoding_tool.py"
REPORT_BUILDER = ROOT / "src/utility/report_builder.py"
SSH_AUDIT = ROOT / "src/defensive/ssh_audit.py"
DEPENDENCY_AUDIT = ROOT / "src/defensive/dependency_audit.py"
AUTHLOG_AUDIT = ROOT / "src/defensive/authlog_audit.py"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
# Strict UTF-8 output, as on a default Linux or Termux terminal.
ENV = {**os.environ, "TERM": "dumb", "LC_ALL": "C.UTF-8", "PYTHONIOENCODING": "utf-8",
       "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
       "HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9"}
SURROGATE = "\\ud800"  # a JSON escape for a lone high surrogate


def interpreters() -> list[str]:
    """The running interpreter plus python3.10/3.11 when installed (3.10+ is supported)."""
    found = [sys.executable]
    for name in ("python3.10", "python3.11"):
        path = shutil.which(name)
        if path and os.path.realpath(path) != os.path.realpath(sys.executable):
            found.append(path)
    return found


def run(*args: object, python: str = sys.executable, cwd: Path | None = None,
        input_text: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([python, *map(str, args)], capture_output=True, text=True,
                          timeout=120, env=ENV, cwd=cwd, input=input_text,
                          stdin=subprocess.DEVNULL if input_text is None else None,
                          check=False)


class TempDirTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.dir = Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()

    def write(self, name: str, text: str) -> Path:
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path


class SurrogateTests(TempDirTest):
    def test_sanitize_escapes_lone_surrogates(self):
        self.assertEqual(sanitize("a\ud800b\udfff"), "a\\ud800b\\udfff")
        self.assertEqual(sanitize("x\udc80").encode("utf-8"), b"x\\udc80")

    def test_dependency_audit_text_output(self):
        self.write("q/package.json", '{"dependencies":{"a' + SURROGATE + '":"*"}}')
        result = run(DEPENDENCY_AUDIT, self.dir / "q")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("a\\ud800", result.stdout)

    def test_authlog_audit_text_output(self):
        line = ('{"MESSAGE":"Failed password for r' + SURROGATE + 'oot from 192.0.2.7 '
                'port 22 ssh2","SYSLOG_IDENTIFIER":"sshd",'
                '"__REALTIME_TIMESTAMP":"1700000000000000"}\n')
        log = self.write("j.log", line)
        result = run(AUTHLOG_AUDIT, log)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertIn("r\\ud800oot", result.stdout)

    def test_report_builder_output_file(self):
        source = self.write("sur.json", '{"a":"' + SURROGATE + 'x"}')
        for fmt, name in (("markdown", "out.md"), ("html", "out.html"), ("text", "out.txt")):
            result = run(REPORT_BUILDER, source, "--format", fmt, "--output", self.dir / name)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("ud800", (self.dir / name).read_text(encoding="utf-8"))
        result = run(REPORT_BUILDER, source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ud800", result.stdout)


class BrokenPipeTests(TempDirTest):
    def piped(self, *args: object) -> subprocess.CompletedProcess:
        """Run a tool with stdout closed after the first line (like ``| head -1``)."""
        process = subprocess.Popen([sys.executable, *map(str, args)], stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=ENV,
                                   cwd=self.dir)
        process.stdout.readline()
        process.stdout.close()
        stderr = process.stderr.read().decode("utf-8", "replace")
        process.stderr.close()
        return subprocess.CompletedProcess(args, process.wait(timeout=120), "", stderr)

    def test_no_traceback_when_the_reader_goes_away(self):
        for index in range(300):
            self.write(f"tree/f{index:03d}.txt", "x")
        self.write("tree/requirements.txt", "".join(f"pkg{i}\n" for i in range(300)))
        self.write("a.log", "".join(
            f"Jan  1 00:00:{i % 60:02d} host sshd[1]: Failed password for root from "
            f"192.0.2.{i % 200} port 22 ssh2\n" for i in range(400)))
        self.write("sshd_config", "".join(f"# comment {i}\n" for i in range(50))
                   + "PermitRootLogin yes\nPasswordAuthentication yes\n")
        cases = [(HASH_TOOL, self.dir / "tree"),
                 (SSH_AUDIT, self.dir / "sshd_config"),
                 (DEPENDENCY_AUDIT, self.dir / "tree"),
                 (AUTHLOG_AUDIT, self.dir / "a.log"),
                 (ENCODING_TOOL, "identify", "aGVsbG8gd29ybGQ=")]
        for case in cases:
            with self.subTest(tool=case[0].name):
                result = self.piped(*case)
                self.assertNotIn("Traceback", result.stderr)
                self.assertNotIn("BrokenPipeError", result.stderr)
                self.assertIn(result.returncode, (0, 1, 2))


class DeepJsonTests(TempDirTest):
    def test_deeply_nested_json_log_line_is_unparsed_not_a_crash(self):
        log = self.write("deep.json", '{"MESSAGE":' + "[" * 5000 + "]" * 5000 + "}\n")
        for python in interpreters():
            with self.subTest(python=python):
                result = run(AUTHLOG_AUDIT, log, python=python)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("RecursionError", result.stderr)

    def test_deeply_nested_dockerfile_add_is_not_a_crash(self):
        self.write("dk/Dockerfile", "FROM scratch\nADD " + "[" * 5000 + "]" * 5000 + " /x\n")
        for python in interpreters():
            with self.subTest(python=python):
                result = run(DEPENDENCY_AUDIT, self.dir / "dk", python=python)
                self.assertIn(result.returncode, (0, 1), result.stderr)
                self.assertNotIn("RecursionError", result.stderr)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for the wrappers")
class InteractiveWrapperTests(TempDirTest):
    def wrapper(self, module: str, input_text: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(ROOT / "src/functions" / f"{module}.sh")],
                              cwd=self.dir, capture_output=True, text=True, timeout=120,
                              env=ENV, input=input_text, check=False)

    def test_enc702_keeps_surrounding_spaces(self):
        result = self.wrapper("enc702", "1\nbase64\n  hi  \n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("ICBoaSAg", result.stdout)
        self.assertNotIn("\x1b", result.stdout)

    def test_hsh701_keeps_surrounding_spaces_and_prints_no_escapes(self):
        self.write("  spaced  ", "hello")
        result = self.wrapper("hsh701", "  spaced  \n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824",
                      result.stdout)
        self.assertNotIn("\x1b", result.stdout)

    def test_paths_starting_with_a_dash(self):
        self.write("-proj/requirements.txt", "requests==2.31.0\n")
        for module, answers in (("sec603", "-proj\n"), ("fil801", "-proj\nlow\n")):
            with self.subTest(module=module):
                result = self.wrapper(module, answers)
                self.assertNotIn("arguments are required", result.stderr)
                self.assertIn("-proj", result.stdout)
                self.assertNotIn("\x1b", result.stdout)
        result = self.wrapper("fil802", "1\n-proj\n-base.json\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.dir / "-base.json").is_file())
        result = self.wrapper("fil802", "2\n-proj\n-base.json\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No differences from the baseline.", result.stdout)
        result = self.wrapper("fil802", "3\n-base.json\n")
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
