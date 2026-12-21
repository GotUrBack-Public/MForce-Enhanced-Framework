"""Compatibility diagnostics catch drift without touching the real registry."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from src.mforce.diagnostics.checks import doctor
from src.mforce.reports.text import doctor_report
from src.mforce.security.policy import allowed, problem

ROOT = Path(__file__).resolve().parents[1]


class ModularDoctorTests(unittest.TestCase):
    def test_real_repository_passes_integrity_checks(self):
        report = doctor(ROOT)
        self.assertTrue(report["ok"], report["issues"])
        self.assertEqual(report["checked_modules"], len(json.loads((ROOT / "src/data/funcs.json").read_text())["functions"]))

    def test_mismatch_and_missing_wrapper_are_detected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "src/data"
            data.mkdir(parents=True)
            (data / "cats.json").write_text(json.dumps({"categories": [
                {"id": "net", "name": "Network", "enabled": True}]}))
            (data / "funcs.json").write_text(json.dumps({"functions": [
                {"id": "abc123", "entry": "abc123.sh", "name": "Example",
                 "category": "net", "enabled": True}]}))
            plugin = root / "src/plugins/net/abc123"
            plugin.mkdir(parents=True)
            (plugin / "manifest.json").write_text(json.dumps({
                "id": "abc123", "entry": "abc123.sh", "name": "Example",
                "category": "net", "enabled": True, "version": "1.0.0",
                "interface": "legacy-shell-v1", "permission": "passive-network",
                "description": "A local fixture for registry validation"}))
            report = doctor(root)
            self.assertFalse(report["ok"])
            self.assertIn("missing-legacy-file", {i["code"] for i in report["issues"]})
            content = json.loads((plugin / "manifest.json").read_text())
            content["enabled"] = False
            (plugin / "manifest.json").write_text(json.dumps(content))
            report = doctor(root)
            self.assertIn("registry-mismatch", {i["code"] for i in report["issues"]})

    def test_doctor_cli_machine_output(self):
        result = subprocess.run([sys.executable, "-m", "src.mforce", "doctor",
                                 "--json"], cwd=ROOT, capture_output=True,
                                text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue(json.loads(result.stdout)["ok"])


class RepositoryCopy:
    """Copy the registry, manifests and module files into a temporary root."""

    def __enter__(self):
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        for part in ("src/data", "src/plugins", "src/lib", "src/functions"):
            shutil.copytree(ROOT / part, self.root / part,
                            ignore=shutil.ignore_patterns("__pycache__"))
        return self.root

    def __exit__(self, *exc):
        self._temp.cleanup()


def codes(report):
    return {(i["code"], i["path"]) for i in report["issues"] if i["severity"] == "error"}


class DoctorFixtureTests(unittest.TestCase):
    def test_copy_is_clean(self):
        with RepositoryCopy() as root:
            report = doctor(root)
            self.assertTrue(report["ok"], report["issues"])

    def test_missing_library_script_is_error(self):
        with RepositoryCopy() as root:
            (root / "src/lib/dns211/dns211.sh").unlink()
            report = doctor(root)
            self.assertFalse(report["ok"])
            self.assertIn(("missing-legacy-file", "src/lib/dns211/dns211.sh"), codes(report))

    def test_invalid_configuration_is_error(self):
        cases = {
            "": "missing required setting 'enabled'",
            "# literal\\n escapes only\\n": "missing required setting 'enabled'",
            "enabled=true\nversion=1.0.0\nmode=terminal\nextra=1\n": "invalid module setting",
            "enabled=maybe\nversion=1.0.0\nmode=terminal\n": "invalid value for 'enabled'",
            "enabled=true\nmode=terminal\nversion=1.0.0\nmode=terminal\n": "duplicate setting",
        }
        for text, message in cases.items():
            with self.subTest(text=text), RepositoryCopy() as root:
                (root / "src/lib/tcp401/tcp401.conf").write_text(text, encoding="utf-8")
                report = doctor(root)
                self.assertFalse(report["ok"])
                issue = next(i for i in report["issues"] if i["code"] == "invalid-config")
                self.assertEqual(issue["path"], "src/lib/tcp401/tcp401.conf")
                self.assertIn(message, issue["message"])

    def test_configuration_must_match_manifest_and_metadata(self):
        with RepositoryCopy() as root:
            conf = root / "src/lib/hdr214/hdr214.conf"
            conf.write_text("enabled=false\nversion=2.0.0\nmode=terminal\n", encoding="utf-8")
            report = doctor(root)
            messages = [i["message"] for i in report["issues"] if i["code"] == "config-mismatch"]
            self.assertFalse(report["ok"])
            self.assertTrue(any("enabled=false" in m for m in messages), messages)
            self.assertTrue(any("manifest version 1.0.0" in m for m in messages), messages)
            self.assertTrue(any("metadata version 1.0.0" in m for m in messages), messages)

    def test_non_object_metadata_is_reported_not_raised(self):
        for content in ("[]", "42", '"text"', "null"):
            with self.subTest(content=content), RepositoryCopy() as root:
                (root / "src/lib/ipa212/ipa212.json").write_text(content, encoding="utf-8")
                report = doctor(root)
                self.assertFalse(report["ok"])
                self.assertIn(("invalid-metadata", "src/lib/ipa212/ipa212.json"), codes(report))
                json.dumps(report)
                doctor_report(report)

    def test_metadata_library_must_match_id(self):
        with RepositoryCopy() as root:
            path = root / "src/lib/tls213/tls213.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps({**data, "library": "dns211"}), encoding="utf-8")
            report = doctor(root)
            self.assertIn({"severity": "error", "code": "metadata-mismatch",
                           "path": "src/lib/tls213/tls213.json", "message": "library"},
                          report["issues"])

    def test_empty_help_and_non_object_registry(self):
        with RepositoryCopy() as root:
            (root / "src/lib/web311/web311.help").write_text(" \n", encoding="utf-8")
            (root / "src/data/cats.json").write_text("[]", encoding="utf-8")
            report = doctor(root)
            found = {i["code"] for i in report["issues"]}
            self.assertIn("empty-help", found)
            self.assertIn("invalid-registry", found)

    def test_cli_reports_fixture_failure_without_traceback(self):
        with RepositoryCopy() as root:
            (root / "src/lib/ipa212/ipa212.json").write_text("[]", encoding="utf-8")
            (root / "src/lib/xss402/xss402.conf").write_text(
                "# XSS Payload Lab\\n# only a comment\\n", encoding="utf-8")
            result = subprocess.run([sys.executable, "-m", "src.mforce", "--root", str(root),
                                     "doctor", "--json"], cwd=ROOT, capture_output=True,
                                    text=True, timeout=15)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            data = json.loads(result.stdout)
            self.assertIn(("invalid-config", "src/lib/xss402/xss402.conf"), codes(data))


class DoctorRuntimeTests(unittest.TestCase):
    def test_runtime_cli_reports_warnings_alongside_required_errors(self):
        with tempfile.TemporaryDirectory() as temp:
            bash = shutil.which("bash")
            if not bash:
                self.skipTest("bash is not installed")
            os.symlink(bash, Path(temp) / "bash")
            os.symlink(sys.executable, Path(temp) / "python3")
            for jq_present in (False, True):
                with self.subTest(jq_present=jq_present):
                    if jq_present:
                        # The doctor only checks that jq is executable.
                        os.symlink(sys.executable, Path(temp) / "jq")
                    result = subprocess.run(
                        [sys.executable, "-m", "src.mforce", "doctor", "--runtime", "--json"],
                        cwd=ROOT, env={**os.environ, "PATH": temp}, text=True,
                        capture_output=True, timeout=15)
                    self.assertEqual(result.returncode, 0 if jq_present else 1, result.stderr)
                    report = json.loads(result.stdout)
                    self.assertEqual(report["ok"], jq_present)
                    expected = {("warning", name) for name in ("stty", "tput", "ip")}
                    if not jq_present:
                        expected.add(("error", "jq"))
                    self.assertEqual({(i["severity"], i["path"]) for i in report["issues"]
                                      if i["code"] == "missing-command"}, expected)

    def test_missing_required_commands_fail_runtime_check(self):
        with tempfile.TemporaryDirectory() as temp:
            os.symlink(sys.executable, Path(temp) / "python3")
            report = doctor(ROOT, runtime=True, path=temp)
            self.assertFalse(report["ok"])
            missing = {i["path"] for i in report["issues"]
                       if i["code"] == "missing-command" and i["severity"] == "error"}
            self.assertEqual(missing, {"bash", "jq"})
            self.assertFalse(report["runtime"]["required"]["jq"])
            self.assertIn("jq=missing", doctor_report(report))

    def test_missing_recommended_command_is_only_a_warning(self):
        with tempfile.TemporaryDirectory() as temp:
            for name in ("bash", "jq", "python3"):
                found = shutil.which(name)
                if not found:
                    self.skipTest(f"{name} is not installed")
                os.symlink(found, Path(temp) / name)
            report = doctor(ROOT, runtime=True, path=temp)
            self.assertTrue(report["ok"], report["issues"])
            warned = {i["path"] for i in report["issues"] if i["severity"] == "warning"}
            self.assertEqual(warned, {"stty", "tput", "ip"})

    def test_default_report_says_runtime_was_not_checked(self):
        self.assertIn("--runtime", doctor_report(doctor(ROOT)))


class PermissionPolicyTests(unittest.TestCase):
    def test_real_manifests_follow_policy(self):
        for path in sorted((ROOT / "src/plugins").glob("*/*/manifest.json")):
            module = json.loads(path.read_text(encoding="utf-8"))
            with self.subTest(module=module["id"]):
                self.assertIsNone(problem(module))

    def test_frc386_is_local(self):
        manifest = json.loads((ROOT / "src/plugins/net/frc386/manifest.json").read_text())
        self.assertEqual(manifest["permission"], "local")
        self.assertNotIn("connectivity", manifest["description"].lower())

    def test_category_rules(self):
        self.assertEqual(allowed("upd"), {"maintenance"})
        self.assertNotIn("passive-network", allowed("offensive"))
        self.assertIn("local", allowed("net"))
        self.assertIn("unknown permission", problem({"category": "net", "permission": "root"}))
        self.assertIsNotNone(problem({"category": "offensive", "permission": "passive-network"}))
        self.assertIsNotNone(problem({"category": "net", "permission": "maintenance"}))
        self.assertIsNone(problem({"category": "util", "permission": "local"}))

    def test_doctor_flags_disallowed_permission(self):
        with RepositoryCopy() as root:
            path = root / "src/plugins/offensive/tcp401/manifest.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps({**data, "permission": "passive-network"}),
                            encoding="utf-8")
            report = doctor(root)
            self.assertIn(("permission-mismatch", "src/plugins/offensive/tcp401/manifest.json"),
                          codes(report))


if __name__ == "__main__":
    unittest.main()
