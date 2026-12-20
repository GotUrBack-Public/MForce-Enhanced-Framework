"""Guard against tool scripts that shadow Python standard library modules.

Tools run as ``python3 src/<area>/<tool>.py``, which puts the tool's own
directory first on ``sys.path``. A file there named like a standard library
module (for example ``inspect.py``) replaces that module for every library
the tool imports, which breaks on Python versions whose standard library
starts to depend on it.
"""
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class StdlibShadowingTests(unittest.TestCase):
    def tracked_python_files(self):
        result = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "--", "*.py"],
                                capture_output=True, check=True)
        return [Path(p.decode()) for p in result.stdout.split(b"\0") if p]

    def test_no_python_file_is_named_like_a_stdlib_module(self):
        stdlib = set(sys.stdlib_module_names)
        offenders = [str(path) for path in self.tracked_python_files()
                     if path.stem in stdlib and path.stem != "__main__"]
        self.assertEqual(offenders, [], "rename these files: they shadow the standard library")

    def test_every_tool_script_shows_help(self):
        scripts = [path for path in self.tracked_python_files()
                   if path.parts[:2] in {("src", "osint"), ("src", "offensive"),
                                         ("src", "defensive"), ("src", "utility"),
                                         ("src", "files"), ("src", "settings"), ("src", "update")}
                   and len(path.parts) == 3]
        self.assertGreater(len(scripts), 10)
        for script in scripts:
            with self.subTest(script=str(script)):
                result = subprocess.run([sys.executable, str(ROOT / script), "--help"],
                                        capture_output=True, text=True, timeout=20,
                                        stdin=subprocess.DEVNULL, cwd=ROOT)
                self.assertEqual(result.returncode, 0, result.stderr[-2000:])
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
