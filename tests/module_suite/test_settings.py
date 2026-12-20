"""Offline tests for cfg901 (MForce Settings), src/core/settings.lib and the launcher hook."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.settings import preferences  # noqa: E402
from src.settings.preferences import SettingsError, load_schema, settings_path  # noqa: E402

TOOL = ROOT / "src/settings/preferences.py"
WRAPPER = ROOT / "src/functions/cfg901.sh"
LIBRARY = ROOT / "src/core/settings.lib"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
EXPECTED_KEYS = ["reduced_motion", "no_color", "ascii_ui", "auto_install_dependencies",
                 "database_logging", "default_output"]
EXPECTED_ENV = {"reduced_motion": "MF_UI_REDUCED_MOTION", "no_color": "MF_UI_NO_COLOR",
                "ascii_ui": "MF_UI_ASCII", "auto_install_dependencies":
                "MF_AUTO_INSTALL_DEPENDENCIES", "database_logging": "MF_DB_ENABLE"}
ENV_NAMES = sorted(EXPECTED_ENV.values())
ENV_LINE = re.compile(r"^MF_[A-Z_]+=[01]$")


def clean_env(home: Path, **extra: str) -> dict[str, str]:
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("MF_", "MFORCE_", "XDG_"))}
    env.update({"HOME": str(home), "TERM": "dumb", "LC_ALL": "C.UTF-8"})
    env.update(extra)
    return env


class SettingsCase(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._temp.name)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.file = self.tmp / "conf" / "mforce" / "settings.json"

    def tearDown(self) -> None:
        self._temp.cleanup()

    def env(self, **extra: str) -> dict[str, str]:
        return clean_env(self.home, MFORCE_SETTINGS_FILE=str(self.file), **extra)

    def run_tool(self, *args: str, env: dict[str, str] | None = None,
                 umask: int | None = None) -> subprocess.CompletedProcess[str]:
        preexec = (lambda: os.umask(umask)) if umask is not None else None
        return subprocess.run([sys.executable, str(TOOL), *args], capture_output=True,
                              text=True, timeout=30, env=env or self.env(),
                              stdin=subprocess.DEVNULL, preexec_fn=preexec, check=False)

    def run_json(self, *args: str, expected: int = 0) -> dict:
        result = self.run_tool(*args, "--json")
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout)

    def write_file(self, data: bytes | str, mode: int = 0o600) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_bytes(data.encode() if isinstance(data, str) else data)
        self.file.chmod(mode)

    def assert_clean_error(self, result: subprocess.CompletedProcess[str],
                           pattern: str = "") -> None:
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertRegex(result.stderr, r"^Error: ")
        self.assertNotIn("Traceback", result.stderr)
        if pattern:
            self.assertRegex(result.stderr, pattern)


class SchemaTests(unittest.TestCase):
    def write_schema(self, directory: Path, document: object) -> Path:
        path = directory / "schema.json"
        path.write_text(json.dumps(document), encoding="utf-8")
        return path

    def base(self) -> dict:
        return {"type": "object", "additionalProperties": False, "properties": {
            "flag": {"type": "boolean", "default": False, "description": "A flag.",
                     "x-mforce-env": "MF_TEST_FLAG"},
            "mode": {"type": "string", "enum": ["a", "b"], "default": "a",
                     "description": "A mode."}}}

    def test_shipped_schema_defines_the_documented_keys(self):
        schema = load_schema()
        self.assertEqual(list(schema), EXPECTED_KEYS)
        for key in EXPECTED_KEYS[:-1]:
            self.assertEqual(schema[key].type, "boolean")
            self.assertIs(schema[key].default, False)
            self.assertEqual(schema[key].env, EXPECTED_ENV[key])
        output = schema["default_output"]
        self.assertEqual((output.type, output.default, output.enum, output.env),
                         ("string", "text", ("text", "json"), None))
        document = json.loads((ROOT / "src/settings/schema/settings.schema.json").read_text())
        self.assertEqual(document["$schema"], "https://json-schema.org/draft/2020-12/schema")

    def test_custom_schema_and_free_string(self):
        with tempfile.TemporaryDirectory() as tmp:
            document = self.base()
            document["properties"]["label"] = {"type": "string", "default": "x",
                                               "description": "Free text."}
            schema = load_schema(self.write_schema(Path(tmp), document))
        self.assertEqual(list(schema), ["flag", "mode", "label"])
        label = schema["label"]
        self.assertIsNone(label.allowed())
        self.assertEqual(label.parse("hello world"), "hello world")
        with self.assertRaisesRegex(SettingsError, "longer than 256"):
            label.parse("x" * 257)
        with self.assertRaisesRegex(SettingsError, "control characters"):
            label.parse("bad\x1b[31m")
        self.assertEqual(schema["mode"].allowed(), ["a", "b"])
        self.assertEqual(schema["flag"].allowed(), [False, True])

    def test_invalid_schemas_are_rejected(self):
        def change(fn):
            document = self.base()
            fn(document)
            return document

        def prop(name, **values):
            return lambda d: d["properties"][name].update(values)

        cases = {
            "unsupported keyword 'minimum'": change(prop("flag", minimum=1)),
            "type must be one of": change(prop("flag", type="integer")),
            "default is required": change(lambda d: d["properties"]["flag"].pop("default")),
            "default expected boolean": change(prop("flag", default="no")),
            "default expected one of": change(prop("mode", default="c")),
            "description must be": change(prop("flag", description=" ")),
            "x-mforce-env must be": change(prop("mode", **{"x-mforce-env": "MF_MODE"})),
            "x-mforce-env must be a name": change(prop("flag", **{"x-mforce-env": "PATH"})),
            "used twice": change(lambda d: d["properties"].update(
                {"other": {"type": "boolean", "default": True, "description": "x",
                           "x-mforce-env": "MF_TEST_FLAG"}})),
            "enum must be": change(prop("mode", enum=["a", "a"])),
            "enum must be a": change(prop("mode", enum=["a\tb"])),
            "enum must be a non": change(prop("flag", enum=["x"])),
            "additionalProperties must be false": change(
                lambda d: d.update(additionalProperties=True)),
            "properties must be a non-empty": change(lambda d: d.update(properties={})),
            "unsupported keyword 'patternProperties'": change(
                lambda d: d.update(patternProperties={})),
            "key 'Bad-Key' must match": change(lambda d: d["properties"].update(
                {"Bad-Key": {"type": "boolean", "default": False, "description": "x"}})),
            "top level must be an object schema": [],
        }
        with tempfile.TemporaryDirectory() as tmp:
            for message, document in cases.items():
                with self.subTest(message=message):
                    with self.assertRaisesRegex(SettingsError, re.escape(message)):
                        load_schema(self.write_schema(Path(tmp), document))
            broken = Path(tmp) / "broken.json"
            broken.write_text('{"type": "object", "type": "object"}')
            with self.assertRaisesRegex(SettingsError, "duplicate key"):
                load_schema(broken)
            with self.assertRaisesRegex(SettingsError, "cannot read settings schema"):
                load_schema(Path(tmp) / "missing.json")
            large = Path(tmp) / "large.json"
            large.write_text(" " * (preferences.MAX_SCHEMA_BYTES + 1))
            with self.assertRaisesRegex(SettingsError, "larger than"):
                load_schema(large)


class PathTests(unittest.TestCase):
    def test_explicit_file_wins(self):
        self.assertEqual(settings_path({"MFORCE_SETTINGS_FILE": "/x/s.json", "HOME": "/h"}),
                         Path("/x/s.json"))

    def test_relative_explicit_file_is_resolved_against_cwd(self):
        self.assertEqual(settings_path({"MFORCE_SETTINGS_FILE": "rel/s.json"}),
                         Path.cwd() / "rel/s.json")

    def test_explicit_directory_is_rejected(self):
        with self.assertRaisesRegex(SettingsError, "must name a file"):
            settings_path({"MFORCE_SETTINGS_FILE": "/x/"})

    def test_xdg_config_home_and_home_fallback(self):
        self.assertEqual(settings_path({"XDG_CONFIG_HOME": "/cfg", "HOME": "/h"}),
                         Path("/cfg/mforce/settings.json"))
        self.assertEqual(settings_path({"XDG_CONFIG_HOME": "relative", "HOME": "/h"}),
                         Path("/h/.config/mforce/settings.json"))
        self.assertEqual(settings_path({"XDG_CONFIG_HOME": "", "HOME": "/h"}),
                         Path("/h/.config/mforce/settings.json"))

    def test_missing_home_is_an_error(self):
        for environ in ({}, {"HOME": ""}, {"HOME": "relative"}):
            with self.subTest(environ=environ):
                with self.assertRaisesRegex(SettingsError, "HOME is not an absolute path"):
                    settings_path(environ)


class CommandTests(SettingsCase):
    def test_show_defaults_text(self):
        result = self.run_tool("show")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"MForce settings: {self.file}", result.stdout)
        self.assertIn("not created yet", result.stdout)
        for number, key in enumerate(EXPECTED_KEYS, 1):
            self.assertRegex(result.stdout, rf"(?m)^{number}\s+{key}\s+\S+\s+\S+\s+default\s")
        self.assertFalse(self.file.exists())

    def test_show_json_schema_is_stable(self):
        report = self.run_json("show")
        self.assertEqual(sorted(report), ["command", "file_exists", "path", "settings"])
        self.assertEqual(report["command"], "show")
        self.assertEqual(report["path"], str(self.file))
        self.assertIs(report["file_exists"], False)
        self.assertEqual([item["key"] for item in report["settings"]], EXPECTED_KEYS)
        for item in report["settings"]:
            self.assertEqual(sorted(item), ["allowed", "default", "description", "env", "key",
                                            "source", "type", "value"])
            self.assertEqual(item["env"], EXPECTED_ENV.get(item["key"]))
        self.assertEqual(report["settings"][-1]["allowed"], ["text", "json"])
        result = self.run_tool("show", "--json")
        self.assertEqual(result.stdout,
                         json.dumps(json.loads(result.stdout), indent=2, sort_keys=True) + "\n")

    def test_format_option_positions(self):
        self.assertEqual(json.loads(self.run_tool("--json", "path").stdout)["command"], "path")
        self.assertEqual(json.loads(self.run_tool("path", "--format", "json").stdout)["exists"],
                         False)
        self.assertEqual(self.run_tool("path", "--format", "text").stdout.strip(), str(self.file))
        self.assert_clean_error(self.run_tool("path", "--json", "--format", "text"),
                                "not allowed with")

    def test_set_parses_booleans_strictly(self):
        words = {"true": True, "yes": True, "1": True, "on": True, "ON": True, "Yes": True,
                 "false": False, "no": False, "0": False, "off": False, "FALSE": False}
        for word, expected in words.items():
            with self.subTest(word=word):
                report = self.run_json("set", "ascii_ui", word)
                self.assertIs(report["value"], expected)
                self.assertIs(json.loads(self.file.read_text())["ascii_ui"], expected)
        for word in ("maybe", "", "2", "tru e", " true", "y", "enabled", "\u0131"):
            with self.subTest(word=word):
                result = self.run_tool("set", "ascii_ui", word)
                self.assert_clean_error(result, "invalid value for ascii_ui")

    def test_set_enum_is_exact(self):
        self.assertEqual(self.run_json("set", "default_output", "json")["value"], "json")
        self.assertEqual(self.run_json("get", "default_output")["value"], "json")
        for value in ("JSON", "xml", ""):
            with self.subTest(value=value):
                self.assert_clean_error(self.run_tool("set", "default_output", value),
                                        "expected one of text, json")

    def test_set_creates_private_directory_and_file_atomically(self):
        result = self.run_tool("set", "no_color", "on", umask=0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Saved: no_color = true (was false)", result.stdout)
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.file.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.file.parent.parent.stat().st_mode), 0o700)
        self.assertEqual(sorted(p.name for p in self.file.parent.iterdir()), ["settings.json"])
        self.assertEqual(self.file.read_text(), '{\n  "no_color": true\n}\n')

    def test_set_tightens_mode_of_existing_file(self):
        self.write_file('{"no_color": false}', mode=0o644)
        report = self.run_json("set", "no_color", "on")
        self.assertTrue(report["changed"])
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)

    def test_set_same_value_reports_unchanged(self):
        self.run_json("set", "reduced_motion", "true")
        before = self.file.stat().st_ino
        report = self.run_json("set", "reduced_motion", "yes")
        self.assertEqual(sorted(report), ["changed", "command", "key", "path", "previous",
                                          "value"])
        self.assertIs(report["changed"], False)
        self.assertEqual(self.file.stat().st_ino, before)
        self.assertIn("Unchanged", self.run_tool("set", "reduced_motion", "1").stdout)

    def test_set_default_value_is_stored_explicitly(self):
        report = self.run_json("set", "database_logging", "off")
        self.assertTrue(report["changed"])
        self.assertEqual(self.run_json("get", "database_logging")["source"], "file")

    def test_get_text_and_json(self):
        self.assertEqual(self.run_tool("get", "default_output").stdout, "text\n")
        self.run_json("set", "no_color", "on")
        self.assertEqual(self.run_tool("get", "no_color").stdout, "true\n")
        report = self.run_json("get", "no_color")
        self.assertEqual(report, {"command": "get", "default": False, "key": "no_color",
                                  "path": str(self.file), "source": "file", "value": True})

    def test_unknown_keys_are_clean_errors(self):
        for args in (("get", "colour"), ("set", "colour", "on"), ("reset", "colour"),
                     ("get", "\x1b[31mred")):
            with self.subTest(args=args):
                result = self.run_tool(*args)
                self.assert_clean_error(result, "unknown setting")
                self.assertNotIn("\x1b", result.stderr)
                self.assertEqual(result.stdout, "")

    def test_usage_errors(self):
        self.assert_clean_error(self.run_tool(), "required: COMMAND")
        self.assert_clean_error(self.run_tool("bogus"), "invalid choice")
        self.assert_clean_error(self.run_tool("set", "no_color"), "required")
        self.assert_clean_error(self.run_tool("get", "a", "b"), "unrecognized arguments")
        self.assert_clean_error(self.run_tool("reset"), "exactly one of KEY or --all")
        self.assert_clean_error(self.run_tool("reset", "no_color", "--all"),
                                "exactly one of KEY or --all")

    def test_help_exits_zero(self):
        for args in (("--help",), ("set", "--help"), ("reset", "--help")):
            with self.subTest(args=args):
                result = self.run_tool(*args)
                self.assertEqual(result.returncode, 0)
                self.assertIn("usage: cfg901.sh", result.stdout)

    def test_reset_key_and_all(self):
        self.run_json("set", "no_color", "on")
        self.run_json("set", "ascii_ui", "on")
        report = self.run_json("reset", "no_color")
        self.assertEqual(report, {"changed": True, "command": "reset",
                                  "defaults": {"no_color": False}, "file_removed": False,
                                  "keys": ["no_color"], "path": str(self.file)})
        self.assertEqual(json.loads(self.file.read_text()), {"ascii_ui": True})
        self.assertIn("already uses its default", self.run_tool("reset", "no_color").stdout)
        report = self.run_json("reset", "--all")
        self.assertTrue(report["file_removed"])
        self.assertEqual(report["keys"], EXPECTED_KEYS)
        self.assertFalse(self.file.exists())
        result = self.run_tool("reset", "--all")
        self.assertEqual(result.returncode, 0)
        self.assertIn("No settings file", result.stdout)
        self.assertIs(self.run_json("reset", "ascii_ui")["changed"], False)
        self.assertFalse(self.file.exists())

    def test_path_command(self):
        self.assertEqual(self.run_tool("path").stdout, f"{self.file}\n")
        self.run_json("set", "no_color", "on")
        self.assertEqual(self.run_json("path"), {"command": "path", "exists": True,
                                                 "path": str(self.file)})

    def test_xdg_config_home_location(self):
        env = clean_env(self.home, XDG_CONFIG_HOME=str(self.tmp / "xdg"))
        result = self.run_tool("set", "no_color", "on", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.tmp / "xdg/mforce/settings.json").is_file())
        env = clean_env(self.home)
        self.assertEqual(self.run_tool("path", env=env).stdout.strip(),
                         str(self.home / ".config/mforce/settings.json"))

    def test_missing_home_is_clean_error(self):
        env = clean_env(self.home)
        env.pop("HOME")
        self.assert_clean_error(self.run_tool("show", env=env), "HOME is not an absolute")

    def test_export_env_without_a_locatable_file_prints_defaults(self):
        for home in (None, "relative"):
            env = clean_env(self.home)
            env.pop("HOME")
            if home is not None:
                env["HOME"] = home
            result = self.run_tool("export-env", env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines(),
                             [f"{EXPECTED_ENV[k]}=0" for k in EXPECTED_KEYS[:-1]])
            self.assertIn("using the defaults", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def test_export_env_lines(self):
        result = self.run_tool("export-env")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines, [f"{EXPECTED_ENV[k]}=0" for k in EXPECTED_KEYS[:-1]])
        self.run_json("set", "database_logging", "on")
        self.run_json("set", "default_output", "json")
        lines = self.run_tool("export-env").stdout.splitlines()
        self.assertTrue(all(ENV_LINE.match(line) for line in lines))
        self.assertIn("MF_DB_ENABLE=1", lines)
        self.assertEqual(len(lines), 5)
        report = self.run_json("export-env")
        self.assertEqual(sorted(report["variables"]), ENV_NAMES)
        self.assertEqual(report["variables"]["MF_DB_ENABLE"], "1")

    def test_symlinked_directory_is_refused_for_writes(self):
        real = self.tmp / "real"
        real.mkdir()
        self.file.parent.parent.mkdir(parents=True)
        self.file.parent.symlink_to(real, target_is_directory=True)
        result = self.run_tool("set", "no_color", "on")
        self.assert_clean_error(result, "symlinked directory")
        self.assertEqual(list(real.iterdir()), [])

    def test_parent_that_is_a_file_is_clean_error(self):
        self.file.parent.parent.mkdir(parents=True)
        self.file.parent.write_text("not a directory")
        self.assert_clean_error(self.run_tool("set", "no_color", "on"))
        self.assert_clean_error(self.run_tool("show"))


class InvalidFileTests(SettingsCase):
    CASES = {
        "corrupt": ("{bad", "not valid JSON"),
        "empty": ("", "not valid JSON"),
        "array": ("[]", "top level must be a JSON object, got array"),
        "unknown": ('{"colour": true}', "unknown key 'colour'"),
        "wrong_type": ('{"no_color": "true"}', "no_color: expected boolean, got string"),
        "enum": ('{"default_output": "xml"}', "default_output: expected one of text, json"),
        "duplicate": ('{"no_color": true, "no_color": false}', "duplicate key 'no_color'"),
        "nan": ('{"no_color": NaN}', "NaN is not allowed"),
        "bom": ('\ufeff{}', "not valid JSON"),
        "utf8": (b'{"no_color": "\xff"}', "not valid UTF-8"),
        "deep": ("[" * 60000, "not valid JSON"),
        "large": ('{"no_color": true}' + " " * (64 * 1024), "larger than the limit of 65536"),
    }

    def test_validate_reports_each_problem(self):
        for name, (content, message) in self.CASES.items():
            with self.subTest(case=name):
                self.write_file(content)
                report = self.run_json("validate", expected=1)
                self.assertIs(report["valid"], False)
                self.assertTrue(any(message in issue for issue in report["issues"]),
                                report["issues"])
                text = self.run_tool("validate")
                self.assertEqual(text.returncode, 1)
                self.assertTrue(text.stdout.startswith(f"Invalid: {self.file}"))
                self.assertNotIn("Traceback", text.stderr)

    def test_commands_refuse_an_invalid_file(self):
        self.write_file('{"no_color": true, "colour": 1}')
        before = self.file.read_bytes()
        for args in (("show",), ("get", "no_color"), ("export-env",), ("set", "ascii_ui", "on"),
                     ("reset", "no_color"), ("reset", "--all")):
            with self.subTest(args=args):
                result = self.run_tool(*args)
                self.assert_clean_error(result, "is invalid: unknown key 'colour'")
                self.assertEqual(result.stdout, "")
        self.assertIn("--force", self.run_tool("set", "ascii_ui", "on").stderr)
        self.assertEqual(self.file.read_bytes(), before)

    def test_force_keeps_valid_entries(self):
        self.write_file('{"no_color": true, "colour": 1, "ascii_ui": "x"}')
        report = self.run_json("set", "reduced_motion", "on", "--force")
        self.assertTrue(report["changed"])
        self.assertEqual(json.loads(self.file.read_text()),
                         {"no_color": True, "reduced_motion": True})
        self.write_file('{"no_color": true, "colour": 1}')
        report = self.run_json("set", "no_color", "on", "--force")
        self.assertTrue(report["changed"])
        self.assertEqual(json.loads(self.file.read_text()), {"no_color": True})
        self.write_file('{"no_color": true, "colour": 1}')
        self.assertTrue(self.run_json("reset", "ascii_ui", "--force")["changed"])
        self.assertEqual(json.loads(self.file.read_text()), {"no_color": True})
        self.write_file("{corrupt")
        self.assertTrue(self.run_json("reset", "--all", "--force")["file_removed"])
        self.assertFalse(self.file.exists())

    def test_symlinked_file_is_never_followed(self):
        target = self.tmp / "target.json"
        target.write_text('{"no_color": true}')
        target.chmod(0o600)
        self.file.parent.mkdir(parents=True)
        self.file.symlink_to(target)
        report = self.run_json("validate", expected=1)
        self.assertIn("symlink", report["issues"][0])
        self.assert_clean_error(self.run_tool("export-env"), "symlink")
        self.assertTrue(self.run_json("reset", "--all", "--force")["file_removed"])
        self.assertFalse(os.path.lexists(self.file))
        self.assertEqual(target.read_text(), '{"no_color": true}')

    def test_directory_at_settings_path(self):
        self.file.mkdir(parents=True)
        report = self.run_json("validate", expected=1)
        self.assertIn("not a regular file", report["issues"][0])
        self.assert_clean_error(self.run_tool("show"))

    def test_group_writable_file_is_invalid(self):
        self.write_file('{"auto_install_dependencies": true}', mode=0o664)
        report = self.run_json("validate", expected=1)
        self.assertIn("writable by group or others", report["issues"][0])
        self.assertIn("chmod 600", report["issues"][0])
        result = self.run_tool("export-env")
        self.assert_clean_error(result)
        self.assertEqual(result.stdout, "")

    def test_issue_list_is_bounded_and_reported(self):
        document = {f"key_{index:03d}": True for index in range(60)}
        self.write_file(json.dumps(document))
        report = self.run_json("validate", expected=1)
        self.assertEqual(report["issue_count"], 60)
        self.assertEqual(len(report["issues"]), 50)
        self.assertIs(report["issues_truncated"], True)
        self.assertEqual(report["max_reported_issues"], 50)
        text = self.run_tool("validate").stdout
        self.assertIn("10 more problems not shown (limit 50)", text)

    def test_validate_valid_and_missing(self):
        report = self.run_json("validate")
        self.assertEqual(report, {"command": "validate", "exists": False, "issue_count": 0,
                                  "issues": [], "issues_truncated": False, "keys_set": [],
                                  "max_file_bytes": 65536, "max_reported_issues": 50,
                                  "path": str(self.file), "valid": True})
        self.assertIn("defaults in use", self.run_tool("validate").stdout)
        self.write_file('{"no_color": true}')
        self.assertEqual(self.run_json("validate")["keys_set"], ["no_color"])
        self.assertIn("(1 key set)", self.run_tool("validate").stdout)

    def test_escape_sequences_in_file_are_sanitized(self):
        self.write_file(json.dumps({"\x1b]0;owned\x07\x1b[31mred": True}))
        result = self.run_tool("validate")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("\x1b", result.stdout)
        self.assertNotIn("\x07", result.stdout)
        result = self.run_tool("show")
        self.assertNotIn("\x1b", result.stderr)


@unittest.skipUnless(shutil.which("bash"), "bash is required")
class SettingsLibraryTests(SettingsCase):
    def apply(self, env: dict[str, str], prefix: str = "") -> subprocess.CompletedProcess[str]:
        script = (f'{prefix}source "{LIBRARY}" || exit 9; mf_settings_apply; status=$?; '
                  'env | LC_ALL=C sort | grep "^MF_" || :; exit "$status"')
        return subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                              timeout=30, env=env, cwd=self.tmp, stdin=subprocess.DEVNULL,
                              check=False)

    def exported(self, result: subprocess.CompletedProcess[str]) -> dict[str, str]:
        self.assertEqual(result.returncode, 0, result.stderr)
        return dict(line.split("=", 1) for line in result.stdout.splitlines())

    def fake_python(self, body: str) -> dict[str, str]:
        directory = self.tmp / "fakebin"
        directory.mkdir(exist_ok=True)
        fake = directory / "python3"
        fake.write_text("#!/bin/sh\n" + body)
        fake.chmod(0o755)
        return self.env(PATH=f"{directory}{os.pathsep}{os.environ['PATH']}")

    def test_applies_settings_file(self):
        self.run_json("set", "database_logging", "on")
        self.run_json("set", "no_color", "yes")
        values = self.exported(self.apply(self.env()))
        self.assertEqual(values, {"MF_AUTO_INSTALL_DEPENDENCIES": "0", "MF_DB_ENABLE": "1",
                                  "MF_UI_ASCII": "0", "MF_UI_NO_COLOR": "1",
                                  "MF_UI_REDUCED_MOTION": "0"})

    def test_explicit_environment_wins(self):
        self.run_json("set", "database_logging", "on")
        self.run_json("set", "auto_install_dependencies", "on")
        self.run_json("set", "ascii_ui", "on")
        values = self.exported(self.apply(self.env(MF_DB_ENABLE="0",
                                                   MF_AUTO_INSTALL_DEPENDENCIES="")))
        self.assertEqual(values["MF_DB_ENABLE"], "0")
        self.assertEqual(values["MF_AUTO_INSTALL_DEPENDENCIES"], "")
        self.assertEqual(values["MF_UI_ASCII"], "1")
        # A plain shell variable that is set but not exported also wins.
        result = self.apply(self.env(), prefix="MF_UI_ASCII=0; ")
        self.assertNotIn("MF_UI_ASCII=1", result.stdout)

    def test_corrupt_file_exports_nothing(self):
        self.write_file("{corrupt")
        result = self.apply(self.env())
        self.assertEqual(self.exported(result), {})
        self.assertIn("settings file is invalid or unreadable; using defaults", result.stderr)
        self.assertEqual(self.run_tool("export-env").stdout, "")

    def test_malicious_output_is_rejected(self):
        marker = self.tmp / "pwned"
        lines = [
            f"MF_DB_ENABLE=1; touch {marker}",
            f"$(touch {marker})",
            f"MF_UI_ASCII=`touch {marker}`",
            "MF_DB_READY=1",
            "MF_ROOT=1",
            "PATH=/nonexistent",
            "MF_UI_ASCII=2",
            "MF_UI_ASCII=1 ",
            " MF_UI_ASCII=1",
            "MF_UI_NO_COLOR=1\r",
            "mf_ui_ascii=1",
            "MF_UI_REDUCED_MOTION=1",
        ]
        body = "".join(f"printf '%s\\n' '{line}'\n" for line in lines)
        result = self.apply(self.fake_python(body))
        self.assertEqual(self.exported(result), {"MF_UI_REDUCED_MOTION": "1"})
        self.assertFalse(marker.exists())

    def test_output_is_bounded(self):
        body = ("i=0; while [ $i -lt 40 ]; do echo MF_UI_ASCII_X=1; i=$((i+1)); done\n"
                "echo MF_UI_ASCII=1\n")
        self.assertEqual(self.exported(self.apply(self.fake_python(body))), {})
        body = "head -c 100000 /dev/zero | tr '\\0' 'x'; echo; echo MF_UI_ASCII=1\n"
        self.assertEqual(self.exported(self.apply(self.fake_python(body))), {})

    def test_unset_or_relative_home_does_not_warn(self):
        for home in (None, "relative"):
            env = self.env()
            env.pop("HOME", None)
            env.pop("XDG_CONFIG_HOME", None)
            env.pop("MFORCE_SETTINGS_FILE", None)
            if home is not None:
                env["HOME"] = home
            result = self.apply(env)
            self.assertEqual(self.exported(result)["MF_DB_ENABLE"], "0")
            self.assertNotIn("invalid or unreadable", result.stderr)

    def test_is_set_check_avoids_bash_42_only_syntax(self):
        code = [line for line in LIBRARY.read_text(encoding="utf-8").splitlines()
                if not line.lstrip().startswith("#")]
        self.assertFalse(any("[[ -v" in line for line in code))

    def test_failing_tool_exports_nothing_and_warns(self):
        result = self.apply(self.fake_python("echo MF_UI_ASCII=1\nexit 2\n"))
        self.assertEqual(self.exported(result), {})
        self.assertIn("using defaults", result.stderr)

    def test_missing_python_is_ignored(self):
        directory = self.tmp / "onlybash"
        directory.mkdir()
        (directory / "bash").symlink_to(shutil.which("bash"))
        env = self.env(PATH=str(directory))
        result = subprocess.run([str(directory / "bash"), "-c",
                                 f'source "{LIBRARY}"; mf_settings_apply; echo "rc=$?"; '
                                 'echo "db=${MF_DB_ENABLE-unset}"'],
                                capture_output=True, text=True, timeout=30, env=env,
                                check=False)
        self.assertEqual(result.stdout, "rc=0\ndb=unset\n", result.stderr)

    def test_no_eval_in_library(self):
        text = LIBRARY.read_text(encoding="utf-8")
        code = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
        self.assertFalse(any(re.search(r"\beval\b", line) for line in code))
        self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))


class LauncherTests(unittest.TestCase):
    def test_launcher_applies_settings_before_database_start(self):
        text = (ROOT / "xrm742.sh").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("#!/usr/bin/env bash\n"))
        source = text.index('source "$ROOT_DIR/src/core/settings.lib" || exit 1')
        apply = text.index("\nmf_settings_apply\n")
        start = text.index("\nmf_db_start\n")
        self.assertLess(text.index("src/core/mariadb.sh"), source)
        self.assertLess(source, apply)
        self.assertLess(apply, start)

    @unittest.skipUnless(HAVE_SHELL, "bash and jq are required for launcher tests")
    def test_launcher_honours_settings_and_explicit_environment(self):
        """End to end in a temporary copy: auto_install_dependencies reaches the
        tool manager through xrm742.sh, and an explicit variable overrides it."""
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "repo"
            shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns(
                ".git", "__pycache__", "node_modules", "logo.png", "tmp*"))
            auth = root / "src/auth/ath.json"
            auth.write_text(json.dumps({**json.loads(auth.read_text()), "enabled": False}))
            fakebin = base / "fakebin"
            fakebin.mkdir()
            log = base / "fake.log"
            logger = f'#!/bin/sh\nprintf "%s %s\\n" "${{0##*/}}" "$*" >> "{log}"\n'
            for name in ("apt-get", "dnf", "zypper", "pacman", "apk", "pkg", "rpm"):
                (fakebin / name).write_text(logger)
            (fakebin / "sudo").write_text(logger + 'exec "$@"\n')
            (fakebin / "dpkg-query").write_text("#!/bin/sh\nexit 1\n")
            for path in fakebin.iterdir():
                path.chmod(0o755)
            settings = base / "settings.json"
            settings.write_text('{"auto_install_dependencies": true}\n')
            settings.chmod(0o600)
            (base / "home").mkdir()
            env = clean_env(base / "home", MFORCE_SETTINGS_FILE=str(settings), PREFIX="",
                            TMPDIR=str(base), TERM="xterm",
                            PATH=f"{fakebin}{os.pathsep}{os.environ['PATH']}")

            def launch(**extra: str) -> subprocess.CompletedProcess[str]:
                if log.exists():
                    log.unlink()
                return subprocess.run(["bash", "xrm742.sh"], cwd=root, input="",
                                      capture_output=True, text=True, timeout=60,
                                      env={**env, **extra}, start_new_session=True,
                                      check=False)

            result = launch()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("TOOL MANAGER", result.stdout)
            self.assertIn("apt-get", log.read_text() if log.exists() else "")
            result = launch(MF_AUTO_INSTALL_DEPENDENCIES="0")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(log.exists() and log.read_text())

    @unittest.skipUnless(shutil.which("bash"), "bash is required")
    def test_shell_syntax(self):
        for path in (LIBRARY, ROOT / "xrm742.sh", WRAPPER, ROOT / "src/lib/cfg901/cfg901.sh"):
            with self.subTest(path=path.name):
                result = subprocess.run(["bash", "-n", str(path)], capture_output=True,
                                        text=True, timeout=10, check=False)
                self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperTests(SettingsCase):
    def run_wrapper(self, *args: str, stdin: str | None = None
                    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["bash", str(WRAPPER), *args], cwd=ROOT, capture_output=True,
                              text=True, timeout=30, env=self.env(),
                              input=stdin, stdin=None if stdin is not None else
                              subprocess.DEVNULL, check=False)

    def test_files_are_executable(self):
        for path in (WRAPPER, ROOT / "src/lib/cfg901/cfg901.sh"):
            with self.subTest(path=path.name):
                self.assertTrue(os.access(path, os.X_OK))
                self.assertTrue(path.read_text().startswith("#!/usr/bin/env bash\n"))

    def test_help(self):
        for flag in ("--help", "-h"):
            result = self.run_wrapper(flag)
            self.assertEqual(result.returncode, 0, result.stderr)
            help_text = (ROOT / "src/lib/cfg901/cfg901.help").read_text(encoding="utf-8")
            self.assertIn(help_text.strip(), result.stdout)

    def test_non_interactive_run_without_arguments(self):
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("reduced_motion", result.stdout)
        self.assertNotIn("Press Enter", result.stdout + result.stderr)
        self.assertFalse(self.file.exists())

    def test_arguments_are_passed_to_the_tool(self):
        result = self.run_wrapper("set", "no_color", "on", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIs(json.loads(result.stdout)["value"], True)
        self.assertEqual(self.run_wrapper("get", "no_color").stdout, "true\n")
        self.assertEqual(self.run_wrapper("bogus").returncode, 2)

    def test_interactive_toggle_with_confirmation(self):
        result = self.run_wrapper(stdin="1\ny\n2\nn\n6\nyes\n9\nabc\n\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Saved: reduced_motion = true (was false)", result.stdout)
        self.assertIn("Unchanged.", result.stdout)
        self.assertIn("Saved: default_output = json (was text)", result.stdout)
        self.assertIn("No setting with number 9", result.stdout)
        self.assertIn("Please enter a number", result.stdout)
        self.assertEqual(json.loads(self.file.read_text()),
                         {"default_output": "json", "reduced_motion": True})
        self.run_wrapper(stdin="1\ny\nq\n")
        self.assertIs(json.loads(self.file.read_text())["reduced_motion"], False)

    def test_interactive_invalid_file(self):
        self.write_file("{corrupt")
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 2)
        self.assertIn("Error: settings file", result.stderr)
        self.assertTrue(self.file.exists())
        result = self.run_wrapper(stdin="n\n")
        self.assertEqual(result.returncode, 2)
        self.assertTrue(self.file.exists())
        result = self.run_wrapper(stdin="y\n\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.file.exists())


if __name__ == "__main__":
    unittest.main()
