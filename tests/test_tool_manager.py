"""Tests for the external tool catalog and safe argv-based process adapter."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ToolManagerTests(unittest.TestCase):
    def run_bash(self, code, env=None):
        return subprocess.run(
            ["bash", "-c", code], cwd=ROOT, text=True,
            capture_output=True, env={**os.environ, **(env or {})}, timeout=8,
        )

    def test_empty_catalog_loads(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Path(temp) / "empty.json"
            catalog.write_text(json.dumps({"schema_version": 1, "tools": []}))
            result = self.run_bash(
                'source src/core/runtime.sh && source src/core/tool_manager.lib && '
                'mf_tools_load "' + str(catalog) + '" && printf "%s" "${#MF_TOOL_IDS[@]}"'
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "0")

    def test_malformed_catalog_is_rejected_before_replacing_loaded_tools(self):
        tool = {"id": "local_date", "name": "Date", "command": "date", "category": "local",
                "description": "Show local time", "enabled": True, "packages": {"apt": ["coreutils"]}}
        cases = {
            "wrong version": {"schema_version": 2, "tools": [tool]},
            "object instead of list": {"tools": tool},
            "duplicate ID": {"tools": [tool, tool]},
            "missing command": {"tools": [{k: v for k, v in tool.items() if k != "command"}]},
        }
        for key, value in (("id", "A"), ("id", "ok\n"), ("command", "date\n"),
                           ("enabled", "false"), ("name", "x" * 81),
                           ("description", "two\nlines"), ("packages", False),
                           ("packages", None), ("packages", {"apt": "coreutils"}),
                           ("packages", {"apt": [42]}), ("packages", {"apt": ["coreutils\n"]})):
            cases[f"{key}={value!r}"] = {"tools": [{**tool, key: value}]}
        with tempfile.TemporaryDirectory() as temp:
            catalog = Path(temp) / "catalog.json"
            for name, broken in cases.items():
                with self.subTest(name=name):
                    catalog.write_text(json.dumps({"schema_version": 1, **broken}))
                    result = self.run_bash(
                        'source src/core/runtime.sh && source src/core/tool_manager.lib || exit 2; '
                        'MF_TOOL_IDS=(previous); mf_tools_load "$CATALOG" && exit 3; '
                        'printf "%s" "${MF_TOOL_IDS[*]}"', {"CATALOG": str(catalog)})
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("Invalid", result.stderr)
                    self.assertEqual(result.stdout, "previous")

    def test_empty_description_preserves_enabled_and_package_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Path(temp) / "catalog.json"
            catalog.write_text(json.dumps({"schema_version": 1, "tools": [{
                "id": "local_date", "name": "Date", "command": "date", "category": "local",
                "description": "", "enabled": True
            }]}))
            result = self.run_bash(
                'source src/core/runtime.sh && source src/core/tool_manager.lib && '
                'mf_tools_load "$CATALOG" && printf "%s|%s|%s" '
                '"${MF_TOOL_DESCRIPTIONS[0]}" "${MF_TOOL_ENABLED[0]}" "${MF_TOOL_PACKAGES[0]}"',
                {"CATALOG": str(catalog)})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "|true|{}")

    def test_catalog_rejects_shell_syntax_in_command(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Path(temp) / "catalog.json"
            catalog.write_text(json.dumps({"schema_version": 1, "tools": [{
                "id": "bad_tool", "name": "Bad", "command": "nmap;touch /tmp/pwned",
                "category": "test", "description": "invalid command", "enabled": True
            }]}))
            result = self.run_bash(
                'source src/core/runtime.sh && source src/core/tool_manager.lib && '
                f'mf_tools_validate "{catalog}"'
            )
            self.assertNotEqual(result.returncode, 0)

    def test_catalog_loads_package_mappings_for_all_supported_systems(self):
        result = self.run_bash(
            'source src/core/runtime.sh && source src/core/tool_manager.lib && '
            'mf_tools_load && printf "%s\\n" "${MF_TOOL_PACKAGES[0]}"'
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        packages = json.loads(result.stdout)
        for manager in ("termux", "apt", "dnf", "zypper", "pacman", "apk"):
            self.assertEqual(packages[manager], ["nmap"])

    def test_catalog_rejects_shell_syntax_in_package_names(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Path(temp) / "catalog.json"
            catalog.write_text(json.dumps({"schema_version": 1, "tools": [{
                "id": "bad_tool", "name": "Bad", "command": "badtool",
                "category": "test", "description": "bad package", "enabled": True,
                "packages": {"apt": ["nmap;touch /tmp/pwned"]}
            }]}))
            result = self.run_bash(
                f'source src/core/runtime.sh && source src/core/tool_manager.lib && mf_tools_validate "{catalog}"'
            )
            self.assertNotEqual(result.returncode, 0)
    def test_registered_command_runs_without_shell_interpretation(self):
        with tempfile.TemporaryDirectory() as temp:
            bin_dir = Path(temp) / "bin"
            bin_dir.mkdir()
            marker = Path(temp) / "marker"
            executable = bin_dir / "mf-test-tool"
            executable.write_text('#!/bin/sh\nprintf "%s" "$1"\n')
            executable.chmod(0o755)
            catalog = Path(temp) / "catalog.json"
            catalog.write_text(json.dumps({"schema_version": 1, "tools": [{
                "id": "test_tool", "name": "Test", "command": "mf-test-tool",
                "category": "test", "description": "test adapter", "enabled": True
            }]}))
            result = self.run_bash(
                f'source src/core/runtime.sh && source src/core/tool_manager.lib && '
                f'mf_tools_load "{catalog}" && mf_tool_run test_tool "literal;touch {marker}"',
                {"PATH": f"{bin_dir}:{os.environ.get('PATH', '')}"},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, f"literal;touch {marker}")
            self.assertFalse(marker.exists())

    def test_disabled_tool_does_not_run(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Path(temp) / "catalog.json"
            catalog.write_text(json.dumps({"schema_version": 1, "tools": [{
                "id": "off_tool", "name": "Off", "command": "true",
                "category": "test", "description": "disabled", "enabled": False
            }]}))
            result = self.run_bash(
                f'source src/core/runtime.sh && source src/core/tool_manager.lib && '
                f'mf_tools_load "{catalog}" && mf_tool_run off_tool'
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("disabled", result.stderr)

    def test_unknown_tool_does_not_run(self):
        result = self.run_bash(
            'source src/core/runtime.sh && source src/core/tool_manager.lib && '
            'mf_tools_load && mf_tool_run not_registered'
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not registered", result.stderr)


    def fake_path(self, temp):
        """Fake package managers that only log; tests never touch real packages."""
        bin_dir = Path(temp) / "bin"
        bin_dir.mkdir()
        log = Path(temp) / "calls.log"
        logger = f'#!/bin/sh\nprintf "%s %s\\n" "${{0##*/}}" "$*" >> "{log}"\n'
        for name in ("apt-get", "dnf", "zypper", "pacman", "apk", "pkg"):
            (bin_dir / name).write_text(logger + 'exit "${MF_FAKE_STATUS:-0}"\n')
        (bin_dir / "dpkg-query").write_text("#!/bin/sh\nexit 1\n")
        (bin_dir / "sudo").write_text(logger + 'exec "$@"\n')
        for item in bin_dir.iterdir():
            item.chmod(0o755)
        env = {"PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}", "PREFIX": "",
               "MF_AUTO_INSTALL_DEPENDENCIES": "0"}
        return env, log

    def test_missing_package_json_defaults_to_empty_object(self):
        # Regression: "${MF_TOOL_PACKAGES[$i]:-{}}" appended a stray "}".
        with tempfile.TemporaryDirectory() as temp:
            env, _ = self.fake_path(temp)
            result = self.run_bash(
                'source src/core/runtime.sh && source src/core/tool_manager.lib && mf_tools_load && '
                'mf_tools_dependency_packages apt && printf "%s|" "${MF_DEP_PACKAGES[@]}" && '
                'MF_TOOL_PACKAGES[0]="" && mf_tools_dependency_packages apt && '
                'printf "%s\\n" "${#MF_DEP_PACKAGES[@]}"', env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(result.stdout, "nmap|0\n")

    def test_dependency_plan_is_built_without_running_commands(self):
        expected = {
            "apt": ["apt-get update", "apt-get install -y nmap"],
            "dnf": ["dnf install -y nmap"],
            "zypper": ["zypper --non-interactive refresh", "zypper --non-interactive install nmap"],
            "pacman": ["pacman -Syu --noconfirm --needed nmap"],
            "apk": ["apk update", "apk add nmap"],
            "termux": ["pkg update -y", "pkg upgrade -y", "pkg install -y nmap"],
        }
        for manager, lines in expected.items():
            with self.subTest(manager=manager):
                with tempfile.TemporaryDirectory() as temp:
                    env, log = self.fake_path(temp)
                    result = self.run_bash(
                        'source src/core/runtime.sh && source src/core/tool_manager.lib && mf_tools_load && '
                        f'mf_tool_package_manager() {{ printf {manager}; }} && '
                        'mf_package_is_installed() { return 1; } && '
                        'mf_tools_dependency_plan && mf_tools_dependency_plan_lines', env)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    plan = [line.removeprefix("sudo ") for line in result.stdout.splitlines()]
                    self.assertEqual(plan, lines)
                    self.assertFalse(log.exists(), "planning must not run package commands")

    def test_installed_packages_are_upgraded_not_reinstalled(self):
        with tempfile.TemporaryDirectory() as temp:
            env, _ = self.fake_path(temp)
            result = self.run_bash(
                'source src/core/runtime.sh && source src/core/tool_manager.lib && mf_tools_load && '
                'mf_tool_package_manager() { printf apt; } && mf_package_is_installed() { return 0; } && '
                'mf_tools_dependency_plan && mf_tools_dependency_plan_lines', env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("apt-get install -y --only-upgrade nmap", result.stdout)

    def test_sync_runs_plan_in_order_and_stops_at_first_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            env, log = self.fake_path(temp)
            code = ('source src/core/runtime.sh && source src/core/tool_manager.lib && mf_tools_load && '
                    'mf_tool_package_manager() { printf apt; } && mf_tools_sync_dependencies')
            result = self.run_bash(code, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            calls = [line.removeprefix("sudo ") for line in log.read_text().splitlines()
                     if not line.startswith("sudo ")]
            self.assertEqual(calls, ["apt-get update", "apt-get install -y nmap"])
            log.unlink()
            result = self.run_bash(code, {**env, "MF_FAKE_STATUS": "100"})
            self.assertEqual(result.returncode, 100)
            calls = [line for line in log.read_text().splitlines() if not line.startswith("sudo ")]
            self.assertEqual(calls, ["apt-get update"])

    def test_plan_arguments_are_never_evaluated(self):
        with tempfile.TemporaryDirectory() as temp:
            env, log = self.fake_path(temp)
            marker = Path(temp) / "marker"
            result = self.run_bash(
                'source src/core/runtime.sh && source src/core/tool_manager.lib && '
                f'MF_DEP_PLAN=(apt-get "install;touch {marker}" "$MF_DEP_STEP_END") && '
                'mf_tools_run_plan && mf_tools_dependency_plan_lines', env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(marker.exists())
            self.assertIn(f"apt-get install\\;touch\\ {marker}", result.stdout)
            self.assertIn(f"install;touch {marker}", log.read_text())

    def test_auto_install_is_opt_in(self):
        for value, expected in (("", 1), ("0", 1), ("yes", 1), ("1", 0)):
            with self.subTest(value=value):
                result = self.run_bash(
                    'source src/core/runtime.sh && source src/core/tool_manager.lib && '
                    'mf_tools_auto_install_enabled', {"MF_AUTO_INSTALL_DEPENDENCIES": value})
                self.assertEqual(result.returncode, expected)

    def test_missing_count_detects_absent_executables(self):
        with tempfile.TemporaryDirectory() as temp:
            catalog = Path(temp) / "catalog.json"
            catalog.write_text(json.dumps({"schema_version": 1, "tools": [
                {"id": "present", "name": "Present", "command": "bash", "category": "test",
                 "description": "on PATH", "enabled": True},
                {"id": "absent", "name": "Absent", "command": "mf-no-such-program", "category": "test",
                 "description": "missing", "enabled": True},
                {"id": "off", "name": "Off", "command": "mf-no-such-program", "category": "test",
                 "description": "disabled", "enabled": False},
            ]}))
            result = self.run_bash(
                'source src/core/runtime.sh && source src/core/tool_manager.lib && '
                f'mf_tools_load "{catalog}" && mf_tools_missing_count')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "1")

if __name__ == "__main__":
    unittest.main(verbosity=2)
