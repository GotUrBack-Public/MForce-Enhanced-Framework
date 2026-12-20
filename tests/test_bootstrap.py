"""Bootstrap helpers: dependency planning and safe self-repair."""
import os
import stat
import tempfile
import unittest
from pathlib import Path

from src.mforce.diagnostics import repair as repair_mod
from src.mforce.platform import dependencies


class DependencyPlanTests(unittest.TestCase):
    def test_inspect_groups(self):
        report = dependencies.inspect()
        self.assertEqual(set(report), {"required", "recommended", "optional", "external"})
        self.assertEqual(set(report["external"]), set(dependencies.EXTERNAL))

    def test_missing_required_detects_absence(self):
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(set(dependencies.missing_required(path=empty)),
                             set(dependencies.REQUIRED))

    def test_detect_manager_finds_fake_binary(self):
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp) / "apt-get"
            fake.write_text("#!/bin/sh\n")
            fake.chmod(0o755)
            self.assertEqual(dependencies.detect_manager(path=temp), "apt")
        with tempfile.TemporaryDirectory() as empty:
            self.assertIsNone(dependencies.detect_manager(path=empty))

    def test_install_plan_maps_packages(self):
        packages, command = dependencies.install_plan(["jq", "python3"], "apt")
        self.assertEqual(packages, ["jq", "python3"])
        self.assertEqual(command[:3], ["apt-get", "install", "-y"])
        self.assertEqual(dependencies.install_plan(["jq"], "pacman")[1][:2], ["pacman", "-S"])
        self.assertEqual(dependencies.install_plan(["unknowncmd"], "apt"), ([], []))

    def test_refresh_command_per_manager(self):
        self.assertEqual(dependencies.refresh_command("apt"), ["apt-get", "update"])
        self.assertEqual(dependencies.refresh_command("pacman"), ["pacman", "-Sy"])
        self.assertEqual(dependencies.refresh_command("nonsense"), [])

    def test_install_commands_refresh_then_install(self):
        commands = dependencies.install_commands(["jq"], "apt")
        self.assertEqual(commands, [["apt-get", "update"], ["apt-get", "install", "-y", "jq"]])

    def test_install_commands_sudo_prefix(self):
        commands = dependencies.install_commands(["jq"], "apt", use_sudo=True)
        self.assertTrue(all(cmd[0] == "sudo" for cmd in commands))
        self.assertEqual(commands[-1], ["sudo", "apt-get", "install", "-y", "jq"])

    def test_install_commands_empty_when_nothing_installable(self):
        self.assertEqual(dependencies.install_commands(["unknowncmd"], "apt"), [])
        self.assertEqual(dependencies.install_commands(["jq"], None), [])


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "src" / "functions").mkdir(parents=True)
        self.script = self.root / "src" / "functions" / "demo.sh"
        self.script.write_text("#!/usr/bin/env bash\necho hi\n")
        self.script.chmod(0o644)  # not executable
        self.nonscript = self.root / "src" / "functions" / "notes.sh"
        self.nonscript.write_text("no shebang here\n")
        self.nonscript.chmod(0o644)
        self._home = os.environ.get("MFORCE_HOME")
        os.environ["MFORCE_HOME"] = str(self.root / "state")

    def tearDown(self):
        if self._home is None:
            os.environ.pop("MFORCE_HOME", None)
        else:
            os.environ["MFORCE_HOME"] = self._home
        self.tmp.cleanup()

    def test_dry_run_changes_nothing(self):
        report = repair_mod.repair(self.root, dry_run=True)
        self.assertTrue(report["dry_run"])
        self.assertFalse(self.script.stat().st_mode & stat.S_IXUSR)
        actions = {item["action"] for item in report["fixed"]}
        self.assertIn("chmod+x", actions)

    def test_repair_sets_exec_bit_on_shebang_scripts_only(self):
        repair_mod.repair(self.root)
        self.assertTrue(self.script.stat().st_mode & stat.S_IXUSR)
        # a file without a shebang is left alone
        self.assertFalse(self.nonscript.stat().st_mode & stat.S_IXUSR)

    def test_repair_is_idempotent(self):
        repair_mod.repair(self.root)
        second = repair_mod.repair(self.root)
        chmods = [i for i in second["fixed"] if i["action"] == "chmod+x"]
        self.assertEqual(chmods, [])


if __name__ == "__main__":
    unittest.main()
