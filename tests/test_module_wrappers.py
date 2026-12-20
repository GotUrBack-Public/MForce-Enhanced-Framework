"""Every enabled module must answer --help through its public wrapper.

The cases are generated from src/data/funcs.json, so modules registered later
are covered without editing this file. ``--help`` is handled inside
``mf_module_resources`` before any back-end runs, so no network is used; the
proxy variables point at a closed loopback port as an extra guard.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from src.mforce.compat.config import ConfigError, parse_text

ROOT = Path(__file__).resolve().parents[1]
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
OFFLINE_ENV = {
    **os.environ,
    "TERM": "dumb",
    "http_proxy": "http://127.0.0.1:9",
    "https_proxy": "http://127.0.0.1:9",
    "HTTP_PROXY": "http://127.0.0.1:9",
    "HTTPS_PROXY": "http://127.0.0.1:9",
    "no_proxy": "",
    "NO_PROXY": "",
}
VALID_CONF = "# fixture\nenabled=true\nversion=1.0.0\nmode=terminal\n"


def enabled_modules(root=ROOT):
    registry = json.loads((root / "src/data/funcs.json").read_text(encoding="utf-8"))
    return [m for m in registry["functions"] if m.get("enabled") is True]


def run_wrapper(root, entry, *args):
    return subprocess.run(["bash", str(root / "src/functions" / entry), *args],
                          cwd=root, stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=20, env=OFFLINE_ENV, check=False)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperHelpTests(unittest.TestCase):
    def test_registry_has_enabled_modules(self):
        self.assertGreater(len(enabled_modules()), 0)

    def test_every_enabled_wrapper_prints_help(self):
        for module in enabled_modules():
            for flag in ("--help", "-h"):
                with self.subTest(module=module["id"], flag=flag):
                    result = run_wrapper(ROOT, module["entry"], flag)
                    self.assertEqual(result.returncode, 0,
                                     f"{module['entry']} {flag}: {result.stderr}")
                    self.assertTrue(result.stdout.strip(), f"{module['entry']}: empty help")
                    self.assertNotIn("ERROR", result.stderr)
                    help_text = (ROOT / "src/lib" / module["id"] / f"{module['id']}.help"
                                 ).read_text(encoding="utf-8")
                    self.assertIn(help_text.strip(), result.stdout)


class ConfigParserTests(unittest.TestCase):
    def test_valid_configuration(self):
        self.assertEqual(parse_text(VALID_CONF),
                         {"enabled": True, "version": "1.0.0", "mode": "terminal"})
        self.assertFalse(parse_text("enabled=false\nversion=2.10.3\nmode=terminal")["enabled"])

    def test_every_module_configuration_parses(self):
        for module in enabled_modules():
            path = ROOT / "src/lib" / module["id"] / f"{module['id']}.conf"
            with self.subTest(module=module["id"]):
                self.assertTrue(parse_text(path.read_text(encoding="utf-8"))["enabled"])

    def test_rejected_configurations(self):
        cases = {
            "": "missing required setting 'enabled'",
            "# only a comment\\n# literal escapes\\n": "missing required setting 'enabled'",
            "enabled=true\nversion=1.0.0\n": "missing required setting 'mode'",
            "enabled=yes\nversion=1.0.0\nmode=terminal\n": "invalid value for 'enabled'",
            "enabled=true\nversion=1.0\nmode=terminal\n": "invalid value for 'version'",
            "enabled=true\nversion=1.0.0\nmode=gui\n": "invalid value for 'mode'",
            "enabled=true\nenabled=true\nversion=1.0.0\nmode=terminal\n": "duplicate setting",
            "enabled=true\nversion=1.0.0\nmode=terminal\ncolor=red\n": "invalid module setting",
            "enabled = true\nversion=1.0.0\nmode=terminal\n": "invalid module setting",
            "enabled=true\nversion=1.0.0\nmode=terminal\nbogus\n": "not key=value",
            "enabled=true\r\nversion=1.0.0\r\nmode=terminal\r\n": "carriage return",
        }
        for text, message in cases.items():
            with self.subTest(text=text):
                with self.assertRaisesRegex(ConfigError, message):
                    parse_text(text)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for runtime tests")
class RuntimeConfigErrorTests(unittest.TestCase):
    """mf_module_resources must explain every rejection on stderr."""

    MODULE = "dns211"
    ENTRY = "dns211.sh"

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        for name in [f"classes{i}.lib" for i in range(1, 6)]:
            shutil.copy2(ROOT / name, self.root / name)
        (self.root / "cfg").mkdir()
        shutil.copy2(ROOT / "cfg/zrk391.json", self.root / "cfg/zrk391.json")
        shutil.copytree(ROOT / "src/core", self.root / "src/core")
        shutil.copytree(ROOT / "src/lib" / self.MODULE, self.root / "src/lib" / self.MODULE)
        (self.root / "src/functions").mkdir(parents=True)
        shutil.copy2(ROOT / "src/functions" / self.ENTRY, self.root / "src/functions" / self.ENTRY)
        self.lib = self.root / "src/lib" / self.MODULE

    def tearDown(self):
        self._temp.cleanup()

    def write_conf(self, text):
        (self.lib / f"{self.MODULE}.conf").write_bytes(text.encode("utf-8"))

    def assert_rejected(self, message):
        result = run_wrapper(self.root, self.ENTRY, "--help")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertEqual(result.stdout, "")
        self.assertRegex(result.stderr, r"^ERROR: ")
        self.assertIn(self.MODULE, result.stderr)
        self.assertIn(message, result.stderr)
        return result

    def test_valid_fixture_prints_help(self):
        self.write_conf(VALID_CONF)
        result = run_wrapper(self.root, self.ENTRY, "--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip())

    def test_each_invalid_configuration_is_reported(self):
        cases = {
            "": "missing required setting 'enabled'",
            "# comment\\n# with literal escapes\\n": "missing required setting 'enabled'",
            "enabled=true\nversion=1.0.0\n": "missing required setting 'mode'",
            "enabled=yes\nversion=1.0.0\nmode=terminal\n": "invalid value for 'enabled'",
            "enabled=true\nversion=v1\nmode=terminal\n": "invalid value for 'version'",
            "enabled=true\nversion=1.0.0\nmode=gui\n": "invalid value for 'mode'",
            "enabled=true\nversion=1.0.0\nversion=1.0.0\nmode=terminal\n": "duplicate setting 'version'",
            "enabled=true\nversion=1.0.0\nmode=terminal\ncolor=red\n": "Invalid module setting: color",
            "enabled=true\nversion=1.0.0\nmode=terminal\nbogus\n": "not key=value",
            "enabled=true\r\nversion=1.0.0\nmode=terminal\n": "carriage return",
        }
        for text, message in cases.items():
            with self.subTest(text=text):
                self.write_conf(text)
                self.assert_rejected(message)
                with self.assertRaises(ConfigError):
                    parse_text(text)

    def test_metadata_mismatches_are_reported(self):
        self.write_conf(VALID_CONF.replace("1.0.0", "9.9.9"))
        self.assert_rejected("metadata version '1.0.0'")
        self.write_conf(VALID_CONF)
        metadata_path = self.lib / f"{self.MODULE}.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        for field in ("id", "library"):
            with self.subTest(field=field):
                metadata_path.write_text(json.dumps({**metadata, field: "abc999"}),
                                         encoding="utf-8")
                self.assert_rejected(f"metadata {field} 'abc999'")

    def test_disabled_configuration_still_shows_help_but_does_not_run(self):
        self.write_conf(VALID_CONF.replace("enabled=true", "enabled=false"))
        self.assertEqual(run_wrapper(self.root, self.ENTRY, "--help").returncode, 0)
        # The temporary copy holds no Python back-end, so even a regression
        # that skipped the disabled check could not send a request.
        result = run_wrapper(self.root, self.ENTRY, "localhost")
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR: Module disabled: dns211", result.stderr)


if __name__ == "__main__":
    unittest.main()
