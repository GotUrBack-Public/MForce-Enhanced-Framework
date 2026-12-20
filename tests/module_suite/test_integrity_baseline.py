"""Offline tests for the Integrity Baseline module (fil802)."""
from __future__ import annotations

import contextlib
import copy
import hashlib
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

from src.files import integrity_baseline as ib  # noqa: E402

TOOL = ROOT / "src" / "files" / "integrity_baseline.py"
WRAPPER = ROOT / "src" / "functions" / "fil802.sh"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
BASELINE_KEYS = {"format", "format_version", "tool", "created_utc", "root", "include_mtime",
                 "limits", "counts", "skipped", "files"}
COMPARE_KEYS = {"action", "root", "baseline", "baseline_root", "baseline_created_utc",
                "mtime_compared", "limits", "added", "removed", "modified", "mode_changed",
                "mtime_changed", "unverified", "skipped", "counts", "differences", "complete",
                "matches_baseline"}


def run_main(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = ib.main([str(arg) for arg in argv])
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class BaselineTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.root = self.base / "site"
        self.root.mkdir()
        self.out = self.base / "baseline.json"
        self.write("index.html", "<h1>hello</h1>\n")
        self.write("css/site.css", "body{}\n")
        self.write("bin/run.sh", "#!/bin/sh\n", 0o755)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, data, mode=0o644):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, str):
            data = data.encode()
        path.write_bytes(data)
        path.chmod(mode)
        return path

    def create(self, *extra, output=None):
        return run_main("create", self.root, "--output", output or self.out, *extra)

    def load(self, path=None):
        return json.loads((path or self.out).read_text(encoding="utf-8"))

    def compare_json(self, baseline=None):
        code, out, err = run_main("compare", self.root, "--baseline", baseline or self.out,
                                  "--json")
        self.assertIn(code, (0, 1), err)
        return code, json.loads(out)


class CreateTests(BaselineTestCase):
    def test_create_records_hash_size_mode_and_metadata(self):
        code, out, err = self.create()
        self.assertEqual(code, 0, err)
        self.assertIn("Recorded 3 files", out)
        data = self.load()
        self.assertEqual(set(data), BASELINE_KEYS)
        self.assertEqual(data["format"], "mforce-integrity-baseline")
        self.assertEqual(data["format_version"], 1)
        self.assertEqual(data["tool"], "integrity_baseline")
        self.assertRegex(data["created_utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(data["root"], str(self.root))
        self.assertFalse(data["include_mtime"])
        self.assertEqual(data["limits"], {"max_files": 10000, "max_file_bytes": 512 * 1024 * 1024,
                                          "max_entries": 200000})
        self.assertEqual(sorted(data["files"]), ["bin/run.sh", "css/site.css", "index.html"])
        record = data["files"]["index.html"]
        self.assertEqual(set(record), {"sha256", "size", "mode"})
        self.assertEqual(record["sha256"],
                         hashlib.sha256(b"<h1>hello</h1>\n").hexdigest())
        self.assertEqual(record["size"], 15)
        self.assertEqual(record["mode"], "0644")
        self.assertEqual(data["files"]["bin/run.sh"]["mode"], "0755")
        self.assertEqual(data["counts"]["files"], 3)
        self.assertEqual(data["counts"]["total_bytes"], 15 + 7 + 10)
        raw = self.out.read_text(encoding="utf-8")
        self.assertEqual(raw, json.dumps(data, indent=2, sort_keys=True) + "\n")
        self.assertNotIn("hello", raw)

    def test_baseline_file_has_mode_0600_and_no_temp_leftovers(self):
        old = os.umask(0)
        try:
            self.assertEqual(self.create()[0], 0)
        finally:
            os.umask(old)
        self.assertEqual(stat.S_IMODE(self.out.stat().st_mode), 0o600)
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), ["baseline.json", "site"])

    def test_refuses_overwrite_without_force(self):
        self.out.write_text("keep me", encoding="utf-8")
        code, out, err = self.create()
        self.assertEqual(code, 2)
        self.assertIn("Error: output already exists (use --force", err)
        self.assertEqual(self.out.read_text(encoding="utf-8"), "keep me")
        code, _, err = self.create("--force")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.load()["counts"]["files"], 3)
        self.assertEqual(stat.S_IMODE(self.out.stat().st_mode), 0o600)

    def test_force_replaces_symlink_itself_not_its_target(self):
        victim = self.base / "victim.txt"
        victim.write_text("original", encoding="utf-8")
        try:
            os.symlink(victim, self.out)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        self.assertEqual(self.create()[0], 2)
        self.assertEqual(self.create("--force")[0], 0)
        self.assertFalse(self.out.is_symlink())
        self.assertEqual(victim.read_text(encoding="utf-8"), "original")

    def test_output_errors(self):
        (self.base / "dir.json").mkdir()
        code, _, err = self.create("--force", output=self.base / "dir.json")
        self.assertEqual(code, 2)
        self.assertIn("output is a directory", err)
        code, _, err = self.create(output=self.base / "missing" / "b.json")
        self.assertEqual(code, 2)
        self.assertIn("output directory does not exist", err)

    def test_include_mtime(self):
        os.utime(self.root / "index.html", ns=(1_600_000_000_123_456_789,) * 2)
        self.assertEqual(self.create("--include-mtime")[0], 0)
        data = self.load()
        self.assertTrue(data["include_mtime"])
        self.assertEqual(data["files"]["index.html"]["mtime_ns"], 1_600_000_000_123_456_789)

    def test_baseline_inside_root_is_excluded(self):
        inside = self.root / "baseline.json"
        self.assertEqual(self.create(output=inside)[0], 0)
        self.assertNotIn("baseline.json", self.load(inside)["files"])
        self.assertEqual(self.create("--force", output=inside)[0], 0)
        self.assertNotIn("baseline.json", self.load(inside)["files"])
        code, report = self.compare_json(inside)
        self.assertEqual(code, 0)
        self.assertEqual(report["added"], [])

    def test_symlinks_are_not_followed(self):
        outside = self.base / "outside.txt"
        outside.write_text("secret", encoding="utf-8")
        try:
            os.symlink(outside, self.root / "link.txt")
            os.symlink(self.base, self.root / "loop", target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        self.assertEqual(self.create()[0], 0)
        data = self.load()
        self.assertNotIn("link.txt", data["files"])
        self.assertFalse(any(name.startswith("loop/") for name in data["files"]))
        self.assertEqual(data["counts"]["skipped_symlinks"], 2)

    def test_max_file_mib_skips_and_lists_large_files(self):
        self.write("big.bin", b"\0" * (1024 * 1024 + 1))
        self.write("exact.bin", b"\0" * (1024 * 1024))
        code, out, err = self.create("--max-file-mib", "1")
        self.assertEqual(code, 0, err)
        self.assertIn("WARNING: 1 file(s) over 1048576 bytes were NOT hashed", out)
        self.assertIn("large: big.bin", out)
        data = self.load()
        self.assertEqual(data["skipped"]["large"], ["big.bin"])
        self.assertIn("exact.bin", data["files"])
        self.assertEqual(data["limits"]["max_file_bytes"], 1024 * 1024)

    def test_file_growing_past_the_limit_while_hashing_is_skipped(self):
        path = self.write("grow.bin", b"x" * 10)
        self.assertIsNone(ib.hash_file(path, 5))
        self.assertEqual(ib.hash_file(path, 10)[1], 10)

    def test_max_files_truncates_and_warns(self):
        for index in range(5):
            self.write(f"many/f{index}.txt", str(index))
        code, out, err = self.create("--max-files", "4", "--json")
        self.assertEqual(code, 0, err)
        report = json.loads(out)
        self.assertTrue(report["counts"]["truncated"])
        self.assertFalse(report["complete"])
        self.assertEqual(report["counts"]["files"], 4)
        self.assertEqual(self.load()["limits"]["max_files"], 4)
        _, text, _ = self.create("--max-files", "4", "--force")
        self.assertIn("WARNING: baseline walk stopped at the limit of 4 files", text)

    def test_option_ranges_and_usage_errors(self):
        cases = [
            ["create", self.root, "--output", self.out, "--max-files", "0"],
            ["create", self.root, "--output", self.out, "--max-files", "100001"],
            ["create", self.root, "--output", self.out, "--max-file-mib", "0"],
            ["create", self.root, "--output", self.out, "--max-file-mib", "4097"],
            ["create", self.root],
            ["compare", self.root],
            ["show"],
            [],
            ["delete", self.root],
            ["create", self.root, "-o", self.out, "--json", "--format", "text"],
        ]
        for argv in cases:
            with self.subTest(argv=argv):
                code, out, err = run_main(*argv)
                self.assertEqual(code, 2)
                self.assertIn("Error: ", err)
                self.assertNotIn("Traceback", err)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.create("--max-files", "100000", "--max-file-mib", "4096")[0], 0)

    def test_invalid_roots(self):
        for root in (self.base / "missing", self.root / "index.html"):
            with self.subTest(root=root):
                code, _, err = run_main("create", root, "--output", self.out)
                self.assertEqual(code, 2)
                self.assertIn("Error: root", err)
        link = self.base / "alias"
        try:
            os.symlink(self.root, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            return
        code, _, err = run_main("create", link, "--output", self.out)
        self.assertEqual(code, 2)
        self.assertIn("not a symlink", err)
        self.assertFalse(self.out.exists())

    def test_create_json_report(self):
        code, out, _ = self.create("--json")
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertEqual(set(report), {"action", "output", "root", "created_utc",
                                       "include_mtime", "limits", "counts", "skipped",
                                       "complete"})
        self.assertTrue(report["complete"])
        self.assertEqual(out, json.dumps(report, indent=2, sort_keys=True) + "\n")


class CompareTests(BaselineTestCase):
    def test_unchanged_tree_exits_zero(self):
        self.create()
        code, out, err = run_main("compare", self.root, "--baseline", self.out)
        self.assertEqual(code, 0, err)
        self.assertIn("No differences from the baseline.", out)
        code, report = self.compare_json()
        self.assertEqual(code, 0)
        self.assertEqual(set(report), COMPARE_KEYS)
        self.assertEqual(report["differences"], 0)
        self.assertTrue(report["complete"])
        self.assertFalse(report["mtime_compared"])

    def test_detects_added_removed_modified_and_mode(self):
        self.create()
        self.write("index.html", "<h1>HELLO</h1>\n")            # same size, new hash
        self.write("css/site.css", "body{color:red}\n")         # new size
        (self.root / "bin/run.sh").chmod(0o777)
        self.write("new/extra.txt", "x")
        code, report = self.compare_json()
        self.assertEqual(code, 1)
        self.assertEqual(report["added"], ["new/extra.txt"])
        modified = {item["path"]: item for item in report["modified"]}
        self.assertEqual(modified["index.html"]["reasons"], ["sha256"])
        self.assertEqual(modified["css/site.css"]["reasons"], ["size", "sha256"])
        self.assertEqual(report["mode_changed"],
                         [{"path": "bin/run.sh", "old_mode": "0755", "new_mode": "0777"}])
        (self.root / "index.html").unlink()
        code, report = self.compare_json()
        self.assertEqual(report["removed"], ["index.html"])
        self.assertEqual(report["counts"]["removed"], 1)
        self.assertEqual(report["differences"], 4)
        code, out, _ = run_main("compare", self.root, "-b", self.out)
        self.assertEqual(code, 1)
        for word in ("added", "removed", "modified", "mode", "0755 -> 0777"):
            self.assertIn(word, out)

    def test_replacing_a_file_by_a_symlink_counts_as_removed(self):
        self.create()
        (self.root / "index.html").unlink()
        try:
            os.symlink(self.base / "baseline.json", self.root / "index.html")
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        code, report = self.compare_json()
        self.assertEqual(code, 1)
        self.assertEqual(report["removed"], ["index.html"])

    def test_mtime_only_compared_when_recorded(self):
        self.create()
        os.utime(self.root / "index.html", ns=(1_000_000_000,) * 2)
        code, report = self.compare_json()
        self.assertEqual(code, 0)
        self.assertEqual(report["mtime_changed"], [])
        self.create("--force", "--include-mtime")
        os.utime(self.root / "index.html", ns=(2_000_000_000,) * 2)
        code, report = self.compare_json()
        self.assertEqual(code, 1)
        self.assertTrue(report["mtime_compared"])
        self.assertEqual(report["mtime_changed"],
                         [{"path": "index.html", "old_mtime_ns": 1_000_000_000,
                           "new_mtime_ns": 2_000_000_000}])
        self.assertEqual(report["modified"], [])

    def test_file_grown_past_limit_is_modified_and_listed(self):
        self.write("data.bin", b"x" * 10)
        self.create("--max-file-mib", "1")
        self.write("data.bin", b"x" * (1024 * 1024 + 5))
        code, report = self.compare_json()
        self.assertEqual(code, 1)
        self.assertEqual(report["modified"][0]["path"], "data.bin")
        self.assertEqual(report["modified"][0]["reasons"], ["size"])
        self.assertEqual(report["skipped"]["large"], ["data.bin"])
        self.assertFalse(report["complete"])

    def test_large_file_skipped_in_baseline_is_not_reported_as_added(self):
        self.write("big.bin", b"x" * (1024 * 1024 + 1))
        self.create("--max-file-mib", "1")
        code, report = self.compare_json()
        self.assertEqual(code, 0)
        self.assertEqual(report["added"], [])
        self.assertEqual(report["skipped"]["baseline_large"], ["big.bin"])
        _, out, _ = run_main("compare", self.root, "-b", self.out)
        self.assertIn("the baseline itself skipped 1 large", out)

    def test_truncated_walk_marks_missing_files_unverified(self):
        self.create()
        data = self.load()
        for index in range(3):
            self.write(f"aaa/f{index}.txt", "x")
        # With room for three files the walk stops before bin/ and css/ are reached.
        data["limits"]["max_files"] = 3
        self.out.write_text(json.dumps(data), encoding="utf-8")
        code, report = self.compare_json()
        self.assertEqual(code, 1)
        self.assertTrue(report["counts"]["truncated"])
        self.assertTrue(report["unverified"])
        self.assertEqual({item["reason"] for item in report["unverified"]}, {"walk limit reached"})
        self.assertEqual(report["removed"], [])

    def test_unreadable_file_is_unverified(self):
        self.create()
        real = ib.hash_file

        def failing(path, limit):
            if path.name == "index.html":
                raise PermissionError(13, "Permission denied")
            return real(path, limit)

        with mock.patch.object(ib, "hash_file", side_effect=failing):
            code, report = self.compare_json()
        self.assertEqual(code, 1)
        self.assertEqual(report["unverified"], [{"path": "index.html", "reason": "unreadable"}])
        self.assertEqual(report["skipped"]["unreadable"], ["index.html"])
        self.assertFalse(report["complete"])

    def test_unreadable_folder_marks_its_files_unverified_not_removed(self):
        self.create()
        locked = self.root / "css"
        real = os.scandir

        def guarded(path):
            if Path(path) == locked:
                raise PermissionError(13, "Permission denied")
            return real(path)

        with mock.patch.object(ib.os, "scandir", side_effect=guarded), \
                mock.patch("src.mforce.toolkit.walker.os.scandir", side_effect=guarded):
            code, report = self.compare_json()
            _, text, _ = run_main("compare", self.root, "-b", self.out)
        self.assertEqual(code, 1)
        self.assertEqual(report["removed"], [])
        self.assertEqual(report["unverified"],
                         [{"path": "css/site.css", "reason": "folder unreadable"}])
        self.assertEqual(report["counts"]["unreadable"], 1)
        self.assertIn("unreadable folders are counted but not named", text)
        (self.root / "index.html").unlink()
        self.assertFalse(ib.blocked_by_unreadable_folder(self.root, "index.html"))
        self.assertFalse(ib.blocked_by_unreadable_folder(self.root, "missing/x.txt"))

    def test_new_unreadable_file_is_unverified_and_fails(self):
        self.create()
        self.write("dropped.bin", "payload")
        real = ib.hash_file

        def failing(path, limit):
            if path.name == "dropped.bin":
                raise PermissionError(13, "Permission denied")
            return real(path, limit)

        with mock.patch.object(ib, "hash_file", side_effect=failing):
            code, report = self.compare_json()
            _, text, _ = run_main("compare", self.root, "-b", self.out)
        self.assertEqual(code, 1)
        self.assertEqual(report["unverified"],
                         [{"path": "dropped.bin", "reason": "new, unreadable"}])
        self.assertFalse(report["matches_baseline"])
        self.assertNotIn("No differences from the baseline.", text)

    def test_new_unreadable_folder_makes_compare_fail(self):
        self.create()
        locked = self.root / "locked"
        self.write("locked/hidden.txt", "x")
        real = os.scandir

        def guarded(path):
            if Path(path) == locked:
                raise PermissionError(13, "Permission denied")
            return real(path)

        with mock.patch.object(ib.os, "scandir", side_effect=guarded), \
                mock.patch("src.mforce.toolkit.walker.os.scandir", side_effect=guarded):
            code, report = self.compare_json()
            text_code, text, _ = run_main("compare", self.root, "-b", self.out)
        self.assertEqual((code, text_code), (1, 1))
        self.assertEqual(report["differences"], 0)
        self.assertEqual(report["counts"]["unreadable"], 1)
        self.assertFalse(report["matches_baseline"])
        self.assertNotIn("No differences from the baseline.", text)
        self.assertIn("the comparison is incomplete", text)

    def test_long_skip_lists_are_previewed_in_text_and_complete_in_json(self):
        for index in range(25):
            self.write(f"big/{index:02}.bin", b"x" * (1024 * 1024 + 1))
        code, out, _ = self.create("--max-file-mib", "1")
        self.assertEqual(code, 0)
        self.assertIn("... and 5 more (see --json for the full list)", out)
        self.assertEqual(out.count("  large: "), 20)
        _, out, _ = self.create("--max-file-mib", "1", "--force", "--json")
        self.assertEqual(len(json.loads(out)["skipped"]["large"]), 25)

    def test_compare_errors(self):
        self.create()
        code, _, err = run_main("compare", self.base / "missing", "--baseline", self.out)
        self.assertEqual(code, 2)
        self.assertIn("Error: root does not exist", err)
        code, _, err = run_main("compare", self.root, "--baseline", self.base / "none.json")
        self.assertEqual(code, 2)
        self.assertIn("Error: baseline not found", err)

    def test_hostile_names_are_sanitized_in_text(self):
        self.create()
        self.write("evil\x1b]0;title\x07name", "x")
        code, out, _ = run_main("compare", self.root, "-b", self.out)
        self.assertEqual(code, 1)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\x07", out)
        self.assertIn("evilname", out)

    def test_undecodable_names_round_trip(self):
        try:
            raw = os.path.join(os.fsencode(self.root), b"bad\xffname")
            with open(raw, "wb") as handle:
                handle.write(b"x")
        except (OSError, ValueError) as exc:
            self.skipTest(f"filesystem rejects undecodable names: {exc}")
        self.assertEqual(self.create()[0], 0)
        code, report = self.compare_json()
        self.assertEqual(code, 0)
        code, out, _ = run_main("show", self.out, "--list")
        self.assertEqual(code, 0)
        self.assertIn("bad\\xffname", out)


class ValidationTests(BaselineTestCase):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.create("--include-mtime")[0], 0)
        self.good = self.load()

    def assert_rejected(self, data, message, raw=None):
        path = self.base / "bad.json"
        path.write_bytes(raw if raw is not None else json.dumps(data).encode())
        for argv in (["show", path], ["compare", self.root, "--baseline", path]):
            with self.subTest(argv=argv[0], message=message):
                code, out, err = run_main(*argv)
                self.assertEqual(code, 2, out)
                self.assertIn("Error: ", err)
                self.assertIn(message, err)
                self.assertNotIn("Traceback", err)

    def mutated(self, change):
        data = copy.deepcopy(self.good)
        change(data)
        return data

    def test_valid_baseline_passes(self):
        self.assertIs(ib.validate(copy.deepcopy(self.good))["format_version"], 1)

    def test_malformed_files(self):
        self.assert_rejected(None, "not valid JSON", b"{not json")
        self.assert_rejected(None, "not UTF-8", b"\xff\xfe{}")
        self.assert_rejected(None, "duplicate key", b'{"format": 1, "format": 2}')
        self.assert_rejected([], "top level must be an object")
        self.assert_rejected({}, "not an MForce integrity baseline")

    def test_wrong_version(self):
        for version in (2, 0, "1", True, None):
            with self.subTest(version=version):
                self.assert_rejected(self.mutated(lambda d: d.update(format_version=version)),
                                     "unsupported format_version")

    def test_structure_violations(self):
        first = sorted(self.good["files"])[0]
        cases = [
            (lambda d: d.pop("files"), "missing files"),
            (lambda d: d.update(extra=1), "unknown key(s) extra"),
            (lambda d: d.update(tool="other"), "tool must be"),
            (lambda d: d.update(created_utc="yesterday"), "created_utc"),
            (lambda d: d.update(root=""), "root must be"),
            (lambda d: d.update(include_mtime="yes"), "include_mtime"),
            (lambda d: d["limits"].update(max_files=0), "limits contain an invalid value"),
            (lambda d: d["limits"].pop("max_entries"), "limits is missing"),
            (lambda d: d["counts"].update(files=99), "counts.files does not match"),
            (lambda d: d["counts"].update(total_bytes=-1), "counts.total_bytes"),
            (lambda d: d["counts"].update(total_bytes=1), "counts.total_bytes does not match"),
            (lambda d: d["counts"].update(truncated=0), "counts.truncated"),
            (lambda d: d["skipped"].update(large=["../x"]), "skipped.large"),
            (lambda d: d["skipped"].update(large=["x"]), "counts.skipped_large does not match"),
            (lambda d: d.update(files=[]), "files must be an object"),
            (lambda d: d["files"][first].update(sha256="ABC"), "sha256"),
            (lambda d: d["files"][first].update(mode="755"), "mode must be four octal"),
            (lambda d: d["files"][first].update(size="3"), "size is invalid"),
            (lambda d: d["files"][first].pop("mtime_ns"), "is missing mtime_ns"),
            (lambda d: d["files"][first].update(owner="x"), "unknown key(s) owner"),
            (lambda d: d["files"].update({"../escape": d["files"].pop(first)}), "invalid relative"),
            (lambda d: d["files"].update({"/abs": d["files"].pop(first)}), "invalid relative"),
        ]
        for change, message in cases:
            self.assert_rejected(self.mutated(change), message)

    def test_oversized_baseline_is_refused(self):
        path = self.base / "huge.json"
        path.write_bytes(b" " * 64)
        with mock.patch.object(ib, "MAX_BASELINE_BYTES", 32):
            code, _, err = run_main("show", path)
        self.assertEqual(code, 2)
        self.assertIn("larger than 32 bytes", err)

    def test_directory_as_baseline_is_refused(self):
        code, _, err = run_main("show", self.root)
        self.assertEqual(code, 2)
        self.assertIn("baseline cannot be read", err)


class ShowTests(BaselineTestCase):
    def test_show_summary_and_list(self):
        self.create("--include-mtime")
        code, out, err = run_main("show", self.out)
        self.assertEqual(code, 0, err)
        self.assertIn("Format version 1", out)
        self.assertIn("Files: 3, total 32 bytes; mtime recorded", out)
        self.assertNotIn("index.html", out)
        code, listed, _ = run_main("show", self.out, "--list")
        self.assertEqual(code, 0)
        self.assertIn("index.html", listed)
        self.assertIn(self.load()["files"]["index.html"]["sha256"], listed)

    def test_show_json_schema(self):
        self.create()
        code, out, _ = run_main("show", self.out, "--json")
        self.assertEqual(code, 0)
        report = json.loads(out)
        keys = {"action", "baseline", "format_version", "tool", "created_utc", "root",
                "include_mtime", "limits", "counts", "skipped", "complete"}
        self.assertEqual(set(report), keys)
        code, out, _ = run_main("--json", "show", self.out, "--list")
        listed = json.loads(out)
        self.assertEqual(set(listed), keys | {"files"})
        self.assertEqual([item["path"] for item in listed["files"]],
                         ["bin/run.sh", "css/site.css", "index.html"])
        self.assertEqual(set(listed["files"][0]), {"path", "sha256", "size", "mode"})
        self.assertEqual(run_main("show", self.out, "--format", "json")[1],
                         run_main("show", self.out, "--json")[1])

    def test_script_runs_as_subprocess(self):
        result = subprocess.run([sys.executable, str(TOOL), "create", str(self.root),
                                 "--output", str(self.out), "--json"], cwd=self.base,
                                stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                timeout=60, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["counts"]["files"], 3)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperTests(BaselineTestCase):
    def run_wrapper(self, *args, stdin=subprocess.DEVNULL, data=None):
        env = {**os.environ, "TERM": "dumb"}
        kwargs = {"input": data} if data is not None else {"stdin": stdin}
        return subprocess.run(["bash", str(WRAPPER), *map(str, args)], cwd=ROOT,
                              capture_output=True, text=True, timeout=60, env=env,
                              check=False, **kwargs)

    def test_help_prints_help_file(self):
        result = self.run_wrapper("-h")
        self.assertEqual(result.returncode, 0, result.stderr)
        help_text = (ROOT / "src/lib/fil802/fil802.help").read_text(encoding="utf-8")
        self.assertIn(help_text.strip(), result.stdout)
        for option in ("--output", "--force", "--include-mtime", "--max-files",
                       "--max-file-mib", "--baseline", "--list", "--json", "--format"):
            self.assertIn(option, help_text)

    def test_non_interactive_create_and_compare(self):
        result = self.run_wrapper("create", self.root, "--output", self.out)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_wrapper("compare", self.root, "--baseline", self.out, "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["differences"], 0)
        self.write("added.txt", "x")
        self.assertEqual(self.run_wrapper("compare", self.root, "-b", self.out).returncode, 1)

    def test_interactive_mode_without_input_exits_without_waiting(self):
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Press Enter", result.stdout)

    def test_interactive_prompt_flow(self):
        result = self.run_wrapper(data=f"1\n{self.root}\n{self.out}\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.out.exists())
        result = self.run_wrapper(data=f"2\n{self.root}\n{self.out}\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_wrapper(data=f"3\n{self.out}\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Files: 3", result.stdout)
        result = self.run_wrapper(data="7\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Error: choose 1, 2 or 3.", result.stderr)


if __name__ == "__main__":
    unittest.main()
