"""Offline tests for the File Permission Auditor (fil801)."""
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

from src.files import permission_audit as audit_mod  # noqa: E402

TOOL = ROOT / "src" / "files" / "permission_audit.py"
WRAPPER = ROOT / "src" / "functions" / "fil801.sh"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
REPORT_KEYS = {"tool", "schema_version", "root", "limits", "min_severity", "stats", "counts",
               "reported", "hidden_below_min_severity", "findings", "complete",
               "owner_lookup", "shared_storage", "warnings", "notes"}
FINDING_KEYS = {"rule", "severity", "path", "mode_octal", "mode_symbolic", "uid", "gid",
                "owner", "group", "detail"}


def run_main(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = audit_mod.main(list(argv))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class AuditTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.root = self.base / "tree"
        self.root.mkdir()
        self.root.chmod(0o755)

    def tearDown(self):
        for path in self.root.rglob("*"):
            if path.is_dir() and not path.is_symlink():
                path.chmod(0o755)
        self._tmp.cleanup()

    def make(self, name, mode, data="x\n"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")
        path.chmod(mode)
        return path

    def report(self, min_severity="info", max_entries=audit_mod.DEFAULT_MAX_ENTRIES, root=None):
        return audit_mod.audit(str(root or self.root), max_entries, min_severity)

    def rules(self, report):
        return {(f["path"], f["rule"], f["severity"]) for f in report["findings"]}


class RuleTests(AuditTestCase):
    def test_clean_tree_has_no_findings(self):
        self.make("readme.txt", 0o644)
        self.make("bin/tool.sh", 0o755)
        (self.root / "sub").mkdir()
        report = self.report()
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["counts"], {"info": 0, "low": 0, "medium": 0, "high": 0})
        self.assertTrue(report["complete"])
        self.assertEqual(report["stats"]["files"], 2)

    def test_world_writable_file_and_executables(self):
        self.make("data.txt", 0o666)
        self.make("run.bin", 0o777)
        self.make("noexec.py", 0o666)
        self.make("shebang", 0o666, "#!/bin/sh\necho hi\n")
        found = self.rules(self.report())
        self.assertIn(("data.txt", "world_writable_file", "high"), found)
        self.assertIn(("run.bin", "world_writable_executable", "high"), found)
        self.assertIn(("noexec.py", "world_writable_executable", "high"), found)
        self.assertIn(("shebang", "world_writable_executable", "high"), found)
        self.assertNotIn(("run.bin", "world_writable_file", "high"), found)

    def test_world_writable_directories_with_and_without_sticky_bit(self):
        (self.root / "open").mkdir()
        (self.root / "open").chmod(0o777)
        (self.root / "shared").mkdir()
        (self.root / "shared").chmod(0o1777)
        found = self.rules(self.report())
        self.assertIn(("open", "world_writable_dir", "high"), found)
        self.assertIn(("shared", "world_writable_dir_sticky", "info"), found)
        self.assertNotIn(("shared", "world_writable_dir", "high"), found)

    def test_root_directory_itself_is_checked(self):
        self.root.chmod(0o777)
        found = self.rules(self.report())
        self.assertIn((".", "world_writable_dir", "high"), found)

    def test_group_writable_file_is_low_and_not_duplicated(self):
        self.make("group.txt", 0o664)
        self.make("everyone.txt", 0o666)
        found = self.rules(self.report())
        self.assertIn(("group.txt", "group_writable_file", "low"), found)
        self.assertNotIn(("everyone.txt", "group_writable_file", "low"), found)

    def test_setuid_and_setgid_files(self):
        suid = self.make("suid", 0o4755)
        if not stat.S_IMODE(suid.stat().st_mode) & stat.S_ISUID:
            self.skipTest("filesystem ignores the setuid bit")
        self.make("sgid", 0o2755)
        both = self.make("both-ww", 0o6777)
        report = self.report()
        found = self.rules(report)
        self.assertIn(("suid", "setid_file", "medium"), found)
        self.assertIn(("sgid", "setid_file", "medium"), found)
        if stat.S_IMODE(both.stat().st_mode) & stat.S_IWOTH:
            self.assertIn(("both-ww", "setid_file", "high"), found)
            detail = next(f["detail"] for f in report["findings"]
                          if f["path"] == "both-ww" and f["rule"] == "setid_file")
            self.assertIn("setuid+setgid", detail)
            self.assertIn("writable by everyone", detail)
        item = next(f for f in report["findings"] if f["path"] == "suid")
        self.assertEqual(item["mode_octal"], "4755")
        self.assertEqual(item["mode_symbolic"], "-rwsr-xr-x")

    def test_sensitive_names_readable_by_group_or_others(self):
        names = ["id_rsa", "id_ed25519", "id_ecdsa", "server.pem", "tls.KEY", "cert.p12",
                 "cert.pfx", "vault.kdbx", ".env", ".env.local", ".netrc", ".pgpass",
                 "credentials.json", "vpn.ovpn"]
        for name in names:
            self.make(name, 0o644)
        self.make("private/id_rsa", 0o600)
        self.make("id_rsa.pub", 0o644)
        self.make("notes.txt", 0o644)
        self.make("group-only.key", 0o640)
        report = self.report()
        sensitive = {f["path"] for f in report["findings"] if f["rule"] == "sensitive_readable"}
        self.assertEqual(sensitive, set(names) | {"group-only.key"})
        group_only = next(f for f in report["findings"] if f["path"] == "group-only.key")
        self.assertEqual(group_only["detail"], "sensitive-looking file is readable by group")
        self.assertTrue(all(f["severity"] == "high" for f in report["findings"]
                            if f["rule"] == "sensitive_readable"))

    def test_symlinks_are_reported_when_outside_and_never_followed(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "secret.key").write_text("k")
        (outside / "secret.key").chmod(0o666)
        self.make("inside.txt", 0o644)
        try:
            os.symlink(outside / "secret.key", self.root / "abs-out")
            os.symlink("../outside", self.root / "rel-out")
            os.symlink("inside.txt", self.root / "in-rel")
            os.symlink(self.root / "inside.txt", self.root / "in-abs")
            os.symlink("sub/../inside.txt", self.root / "in-dotdot")
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        report = self.report()
        outward = {f["path"]: f for f in report["findings"] if f["rule"] == "symlink_outside_root"}
        self.assertEqual(set(outward), {"abs-out", "rel-out"})
        self.assertEqual(outward["rel-out"]["target"], "../outside")
        self.assertEqual(outward["abs-out"]["severity"], "info")
        self.assertFalse(any("secret" in f["path"] for f in report["findings"]))
        self.assertEqual(report["stats"]["symlinks"], 5)

    def test_symlink_inside_via_real_path_of_root(self):
        alias = self.base / "alias"
        try:
            os.symlink(self.root, alias, target_is_directory=True)
            os.symlink(self.root.resolve() / "f", self.root / "real-abs")
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.report(root=alias)
        self.assertEqual(self.report()["findings"], [])

    def test_unmapped_owner_uses_account_lookup(self):
        self.make("orphan.txt", 0o644)
        with mock.patch.object(audit_mod.OwnerCache, "user", return_value=None), \
                mock.patch.object(audit_mod.OwnerCache, "group", return_value="staff"):
            report = self.report()
        orphan = [f for f in report["findings"] if f["rule"] == "unmapped_owner"]
        self.assertEqual({f["path"] for f in orphan}, {".", "orphan.txt"})
        self.assertTrue(all(f["severity"] == "low" for f in orphan))
        self.assertIn("uid", orphan[0]["detail"])

    def test_owner_lookup_unavailable_is_reported_in_notes(self):
        self.make("a.txt", 0o644)
        with mock.patch.object(audit_mod, "pwd", None):
            report = self.report()
        self.assertFalse(report["owner_lookup"])
        self.assertEqual(report["findings"], [])
        self.assertTrue(any("unmapped_owner checks were not run" in n for n in report["notes"]))

    def test_owner_names_are_reported_when_resolvable(self):
        self.make("w.txt", 0o666)
        item = self.report()["findings"][0]
        if audit_mod.pwd is not None:
            try:
                expected = audit_mod.pwd.getpwuid(os.getuid()).pw_name
            except KeyError:
                expected = None
            self.assertEqual(item["owner"], expected)
        self.assertEqual(item["uid"], os.lstat(self.root / "w.txt").st_uid)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires mkfifo")
    def test_special_files_are_counted_not_opened(self):
        fifo = self.root / "pipe"
        os.mkfifo(fifo)
        fifo.chmod(0o666)
        report = self.report()
        self.assertEqual(report["stats"]["special"], 1)
        self.assertEqual(report["findings"], [])

    def test_single_file_root(self):
        target = self.make("solo.txt", 0o666)
        report = self.report(root=target)
        self.assertEqual(self.rules(report), {("solo.txt", "world_writable_file", "high")})


class FilterAndLimitTests(AuditTestCase):
    def test_min_severity_filters_findings_but_counts_all(self):
        self.make("g.txt", 0o664)
        (self.root / "t").mkdir()
        (self.root / "t").chmod(0o1777)
        self.make("w.txt", 0o666)
        report = self.report("high")
        self.assertEqual([f["path"] for f in report["findings"]], ["w.txt"])
        self.assertEqual(report["counts"], {"info": 1, "low": 1, "medium": 0, "high": 1})
        self.assertEqual(report["hidden_below_min_severity"], 2)
        info = self.report("info")
        self.assertEqual(info["reported"], 3)
        self.assertEqual([f["severity"] for f in info["findings"]], ["high", "low", "info"])
        with self.assertRaises(ValueError):
            self.report("critical")

    def test_exit_code_follows_min_severity(self):
        (self.root / "t").mkdir()
        (self.root / "t").chmod(0o1777)
        code, out, _ = run_main(str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("1 finding(s) below 'low' hidden", out)
        code, out, _ = run_main(str(self.root), "--min-severity", "info")
        self.assertEqual(code, 1)
        self.assertIn("world_writable_dir_sticky", out)
        self.make("w.txt", 0o666)
        self.assertEqual(run_main(str(self.root), "--min-severity", "medium")[0], 1)
        self.assertEqual(run_main(str(self.root), "--min-severity", "high")[0], 1)

    def test_max_files_bounds_the_walk_and_warns(self):
        for index in range(10):
            self.make(f"f{index}.txt", 0o666)
        report = self.report(max_entries=4)
        self.assertTrue(report["stats"]["truncated"])
        self.assertFalse(report["complete"])
        self.assertEqual(report["stats"]["entries_examined"], 4)
        self.assertEqual(len(report["findings"]), 4)
        self.assertEqual(report["limits"], {"max_files": 4})
        self.assertTrue(any("--max-files" in w for w in report["warnings"]))
        code, out, _ = run_main(str(self.root), "--max-files", "4")
        self.assertEqual(code, 1)
        self.assertIn("WARNING: stopped after examining 4 entries", out)
        exact = self.report(max_entries=10)
        self.assertFalse(exact["stats"]["truncated"])

    def test_max_files_option_range(self):
        for value in ("0", "50001", "-1", "abc", "1.5"):
            with self.subTest(value=value):
                code, out, err = run_main(str(self.root), "--max-files", value)
                self.assertEqual(code, 2)
                self.assertIn("Error: argument --max-files", err)
                self.assertNotIn("Traceback", err)
        self.assertEqual(run_main(str(self.root), "--max-files", "50000")[0], 0)
        self.assertEqual(run_main(str(self.root), "--max-files", "1")[0], 0)

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0,
                     "permission bits do not restrict root")
    def test_unreadable_directory_is_reported(self):
        locked = self.root / "locked"
        locked.mkdir()
        (locked / "x").write_text("x")
        locked.chmod(0)
        report = self.report()
        self.assertEqual(report["stats"]["unreadable"], 1)
        self.assertFalse(report["complete"])

    def test_scandir_failure_below_root_is_reported(self):
        locked = self.root / "locked"
        locked.mkdir()
        real = os.scandir

        def guarded(path):
            if Path(path) == locked:
                raise PermissionError(13, "Permission denied")
            return real(path)

        with mock.patch.object(audit_mod.os, "scandir", side_effect=guarded):
            report = self.report()
        self.assertEqual(report["stats"]["unreadable"], 1)
        self.assertFalse(report["complete"])
        self.assertTrue(any("NOT audited" in w for w in report["warnings"]))

    def test_shared_storage_detection(self):
        self.assertTrue(audit_mod.under_shared_storage("/sdcard/Download"))
        self.assertTrue(audit_mod.under_shared_storage("/storage/emulated/0"))
        self.assertFalse(audit_mod.under_shared_storage("/sdcardx"))
        self.assertFalse(audit_mod.under_shared_storage("/data/data/com.termux/files/home"))
        report = self.report()
        self.assertFalse(report["shared_storage"])
        self.assertTrue(any("FUSE" in note for note in report["notes"]))
        with mock.patch.object(audit_mod, "under_shared_storage", return_value=True):
            flagged = self.report()
        self.assertTrue(flagged["shared_storage"])
        self.assertTrue(any("not meaningful" in w for w in flagged["warnings"]))


class OutputTests(AuditTestCase):
    def test_json_schema_is_stable_and_sorted(self):
        self.make("w.txt", 0o666)
        code, out, _ = run_main(str(self.root), "--json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(set(data), REPORT_KEYS)
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["tool"], "permission_audit")
        self.assertEqual(set(data["stats"]), {"entries_examined", "files", "directories",
                                              "symlinks", "special", "unreadable", "truncated"})
        self.assertEqual(set(data["findings"][0]), FINDING_KEYS)
        self.assertEqual(out, json.dumps(data, indent=2, sort_keys=True, ensure_ascii=True) + "\n")
        self.assertEqual(run_main(str(self.root), "--format", "json")[1], out)

    def test_text_output_sanitizes_hostile_names(self):
        self.make("evil\x1b[31mname\rx", 0o666)
        code, out, _ = run_main(str(self.root), "--format", "text")
        self.assertEqual(code, 1)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\r", out)
        self.assertIn("evilname\\x0dx", out)
        self.assertIn("0666 -rw-rw-rw-", out)

    def test_undecodable_names_do_not_crash_text_output(self):
        try:
            raw = os.path.join(os.fsencode(self.root), b"bad\xffname")
            with open(raw, "wb") as handle:
                handle.write(b"x")
            os.chmod(raw, 0o666)
        except (OSError, ValueError) as exc:
            self.skipTest(f"filesystem rejects undecodable names: {exc}")
        code, out, _ = run_main(str(self.root))
        self.assertEqual(code, 1)
        self.assertIn("bad\\xffname", out)
        json.loads(run_main(str(self.root), "--json")[1])

    def test_errors_are_clean(self):
        cases = [
            [str(self.base / "missing")],
            [],
            [str(self.root), "--min-severity", "critical"],
            [str(self.root), "--json", "--format", "text"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                code, out, err = run_main(*argv)
                self.assertEqual(code, 2)
                self.assertIn("Error: ", err)
                self.assertNotIn("Traceback", err)
                self.assertEqual(out, "")
        link = self.base / "link"
        try:
            os.symlink(self.root, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            return
        code, _, err = run_main(str(link))
        self.assertEqual(code, 2)
        self.assertIn("must not be a symlink", err)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires mkfifo")
    def test_special_root_is_refused(self):
        fifo = self.base / "pipe"
        os.mkfifo(fifo)
        code, _, err = run_main(str(fifo))
        self.assertEqual(code, 2)
        self.assertIn("directory or regular file", err)

    def test_script_runs_as_subprocess(self):
        self.make("w.txt", 0o666)
        result = subprocess.run([sys.executable, str(TOOL), str(self.root), "--json"],
                                cwd=self.base, stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["counts"]["high"], 1)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperTests(AuditTestCase):
    def run_wrapper(self, *args):
        env = {**os.environ, "TERM": "dumb"}
        return subprocess.run(["bash", str(WRAPPER), *args], cwd=ROOT,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=60, env=env, check=False)

    def test_help_prints_help_file(self):
        result = self.run_wrapper("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        help_text = (ROOT / "src/lib/fil801/fil801.help").read_text(encoding="utf-8")
        self.assertIn(help_text.strip(), result.stdout)
        for option in ("--max-files", "--min-severity", "--json", "--format"):
            self.assertIn(option, help_text)

    def test_non_interactive_run(self):
        self.make("w.txt", 0o666)
        result = self.run_wrapper(str(self.root), "--json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["findings"][0]["path"], "w.txt")
        clean = self.run_wrapper(str(self.root), "--min-severity", "high")
        self.assertEqual(clean.returncode, 1)
        self.assertEqual(self.run_wrapper(str(self.base / "missing")).returncode, 2)

    def test_interactive_mode_without_input_exits_without_waiting(self):
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Press Enter", result.stdout)

    def test_interactive_prompt_flow(self):
        self.make("w.txt", 0o666)
        result = subprocess.run(["bash", str(WRAPPER)], cwd=ROOT, input=f"{self.root}\nhigh\n",
                                capture_output=True, text=True, timeout=60,
                                env={**os.environ, "TERM": "dumb"}, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("world_writable_file", result.stdout)
        self.assertNotIn("Press Enter", result.stdout)


if __name__ == "__main__":
    unittest.main()
