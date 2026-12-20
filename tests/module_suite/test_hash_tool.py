"""Offline tests for the Hash Toolkit (hsh701, src/utility/hash_tool.py)."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.mforce.toolkit import to_json  # noqa: E402
from src.utility import hash_tool  # noqa: E402

TOOL = ROOT / "src/utility/hash_tool.py"
WRAPPER = ROOT / "src/functions/hsh701.sh"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
OFFLINE_ENV = {**os.environ, "TERM": "dumb", "http_proxy": "http://127.0.0.1:9",
               "https_proxy": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9",
               "HTTPS_PROXY": "http://127.0.0.1:9", "no_proxy": "", "NO_PROXY": ""}
HELLO_SHA256 = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"
HASH_KEYS = {"algorithm", "algorithm_note", "complete", "files", "limits", "mode",
             "schema_version", "stats", "tool", "truncated", "unreadable_files"}
VERIFY_KEYS = {"algorithms", "all_ok", "checksum_file", "counts", "entries",
               "invalid_line_count", "invalid_lines", "legacy_algorithms",
               "length_ambiguity", "limits", "mode", "not_checked", "schema_version",
               "tool", "truncated", "allow_outside"}
EXPECT_KEYS = {"algorithm", "algorithm_note", "algorithm_source", "digest", "limits",
               "match", "mode", "path", "schema_version", "size", "tool"}


def run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(TOOL), *args], cwd=cwd, capture_output=True,
                          text=True, timeout=60, env=OFFLINE_ENV, stdin=subprocess.DEVNULL,
                          check=False)


def run_json(*args: str, cwd: Path | None = None) -> tuple[int, dict]:
    result = run(*args, "--json", cwd=cwd)
    return result.returncode, json.loads(result.stdout)


def call(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = hash_tool.main(list(args))
    return code, out.getvalue(), err.getvalue()


def write(path: Path, data: bytes | str = b"hello") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)
    return path


class TempDirTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.dir = Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()


class HashModeTests(TempDirTest):
    def test_single_file_sha256_default(self):
        target = write(self.dir / "hello.txt")
        result = run(str(target))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(HELLO_SHA256, result.stdout)
        self.assertIn("Algorithm: sha256", result.stdout)
        self.assertIn("Limits: at most 500 files, 256 MiB per file", result.stdout)
        self.assertNotIn("legacy", result.stdout)

    def test_every_algorithm_matches_hashlib(self):
        target = write(self.dir / "data.bin", bytes(range(256)) * 10)
        for algorithm in hash_tool.ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                code, report = run_json("--algorithm", algorithm, str(target))
                self.assertEqual(code, 0)
                expected = hashlib.new(algorithm, target.read_bytes()).hexdigest()
                self.assertEqual(report["files"][0]["digest"], expected)
                self.assertEqual(len(expected), hash_tool.DIGEST_HEX_LENGTH[algorithm])

    def test_legacy_algorithms_are_labelled(self):
        target = write(self.dir / "a")
        for algorithm in ("md5", "sha1"):
            with self.subTest(algorithm=algorithm):
                result = run("-a", algorithm, str(target))
                self.assertIn("legacy: not collision resistant", result.stdout)
                _code, report = run_json("-a", algorithm, str(target))
                self.assertEqual(report["algorithm_note"], "legacy: not collision resistant")
        _code, report = run_json(str(target))
        self.assertIsNone(report["algorithm_note"])

    def test_directory_walk_sorted_nested_and_symlinks_skipped(self):
        write(self.dir / "d/b.txt", "b")
        write(self.dir / "d/a.txt", "a")
        write(self.dir / "d/sub/c.txt", "c")
        os.symlink("a.txt", self.dir / "d/link")
        os.symlink(self.dir, self.dir / "d/sub/loop")
        code, report = run_json("d", cwd=self.dir)
        self.assertEqual(code, 0)
        self.assertEqual([f["path"] for f in report["files"]],
                         ["d/a.txt", "d/b.txt", "d/sub/c.txt"])
        self.assertEqual(report["stats"]["skipped_symlinks"], 2)
        self.assertTrue(report["complete"])
        self.assertEqual(set(report), HASH_KEYS)
        self.assertEqual(set(report["files"][0]), {"digest", "path", "size"})
        self.assertEqual(report["limits"], {"max_files": 500, "max_file_bytes": 256 * 1024 ** 2})
        text = run("d", cwd=self.dir).stdout
        self.assertIn("Note: 2 symlink(s) were not followed.", text)

    def test_json_output_is_deterministic(self):
        write(self.dir / "d/x", "1")
        write(self.dir / "d/y", "2")
        first = run("d", "--json", cwd=self.dir).stdout
        second = run("--format", "json", "d", cwd=self.dir).stdout
        self.assertEqual(first, second)
        self.assertEqual(first, to_json(json.loads(first)) + "\n")
        keys = list(json.loads(first))
        self.assertEqual(keys, sorted(keys))

    def test_empty_directory_and_empty_file(self):
        (self.dir / "empty").mkdir()
        code, report = run_json(str(self.dir / "empty"))
        self.assertEqual((code, report["files"], report["complete"]), (0, [], True))
        target = write(self.dir / "zero", b"")
        code, report = run_json(str(target))
        self.assertEqual(report["files"][0]["digest"], hashlib.sha256(b"").hexdigest())
        self.assertEqual(report["files"][0]["size"], 0)

    def test_max_files_limit_truncates_and_reports(self):
        for name in "abc":
            write(self.dir / "d" / name, name)
        result = run("--max-files", "2", "d", cwd=self.dir)
        self.assertEqual(result.returncode, 1)
        self.assertIn("WARNING: stopped at the 2-file limit", result.stdout)
        code, report = run_json("--max-files", "2", "d", cwd=self.dir)
        self.assertEqual((code, len(report["files"]), report["truncated"]), (1, 2, True))
        self.assertFalse(report["complete"])
        code, report = run_json("--max-files", "3", "d", cwd=self.dir)
        self.assertEqual((code, report["truncated"]), (0, False))

    def test_max_files_budget_spans_all_paths(self):
        write(self.dir / "one", "1")
        write(self.dir / "two", "2")
        (self.dir / "empty").mkdir()
        code, report = run_json("--max-files", "1", "one", "empty", cwd=self.dir)
        self.assertEqual((code, report["truncated"]), (0, False))
        code, report = run_json("--max-files", "1", "one", "two", cwd=self.dir)
        self.assertEqual((code, report["truncated"], len(report["files"])), (1, True, 1))

    def test_per_file_size_limit(self):
        write(self.dir / "d/big", b"x" * (1024 * 1024 + 1))
        write(self.dir / "d/small", b"x")
        result = run("--max-file-mib", "1", "d", cwd=self.dir)
        self.assertEqual(result.returncode, 1)
        self.assertIn("larger than 1 MiB were skipped", result.stdout)
        code, report = run_json("--max-file-mib", "1", "d", cwd=self.dir)
        self.assertEqual(report["stats"]["skipped_large"], 1)
        self.assertEqual([f["path"] for f in report["files"]], ["d/small"])

    def test_file_growing_past_limit_while_reading_is_skipped(self):
        target = write(self.dir / "f", b"abc")
        with self.assertRaises(hash_tool.FileTooLarge):
            hash_tool.hash_file(target, "sha256", 2)
        with mock.patch.object(hash_tool, "hash_file", side_effect=hash_tool.FileTooLarge):
            report = hash_tool.hash_targets([str(target)], "sha256", 10, 100)
        self.assertEqual(report["stats"]["skipped_large"], 1)
        self.assertFalse(report["complete"])

    def test_unreadable_file_is_reported(self):
        target = write(self.dir / "secret")
        with mock.patch.object(hash_tool, "hash_file",
                               side_effect=PermissionError(13, "Permission denied")):
            report = hash_tool.hash_targets([str(target)], "sha256", 10, 100)
        self.assertEqual(report["unreadable_files"],
                         [{"path": str(target), "reason": "Permission denied"}])
        self.assertEqual(report["stats"]["unreadable"], 1)
        self.assertIn("unreadable:", "\n".join(hash_tool.render_hash(report)))

    def test_unreadable_folder_after_the_file_budget_is_reported_not_fatal(self):
        first = write(self.dir / "a", "hello")
        locked = self.dir / "locked"
        locked.mkdir()
        real = hash_tool.walk

        def guarded(root, *args, **kwargs):
            if Path(root) == locked:
                raise ValueError(f"target directory is not readable: {root}: Permission denied")
            return real(root, *args, **kwargs)

        with mock.patch.object(hash_tool, "walk", side_effect=guarded):
            report = hash_tool.hash_targets([str(first), str(locked)], "sha256", 1, 100)
        self.assertEqual([item["digest"] for item in report["files"]], [HELLO_SHA256])
        self.assertEqual(report["unreadable_files"][0]["path"], str(locked))
        self.assertFalse(report["complete"])

    def test_unreadable_subfolders_are_counted_and_said_to_be_unnamed(self):
        report = {"limits": {"max_files": 5, "max_file_bytes": hash_tool.MIB},
                  "truncated": False, "unreadable_files": [{"path": "d/f", "reason": "x"}],
                  "stats": {"skipped_large": 0, "unreadable": 2, "unreadable_unnamed": 1,
                            "skipped_symlinks": 0, "skipped_special": 0, "skipped_dirs": 0}}
        text = "\n".join(hash_tool.hash_warnings(report))
        self.assertIn("2 file(s) or folder(s) could not be read; unreadable folders inside "
                      "a walk are counted but not named:", text)

    def test_path_vanishing_after_validation_is_reported(self):
        report = hash_tool.hash_targets([str(self.dir / "gone")], "sha256", 10, 100)
        self.assertEqual(report["unreadable_files"][0]["path"], str(self.dir / "gone"))
        self.assertFalse(report["complete"])

    def test_hash_file_refuses_symlink_and_reads_in_chunks(self):
        target = write(self.dir / "f", b"y" * (hash_tool.CHUNK_SIZE * 2 + 5))
        digest, size = hash_tool.hash_file(target, "sha256", 10 * hash_tool.MIB)
        self.assertEqual((digest, size), (hashlib.sha256(target.read_bytes()).hexdigest(),
                                          target.stat().st_size))
        os.symlink(target, self.dir / "ln")
        with self.assertRaises((ValueError, OSError)):
            hash_tool.hash_file(self.dir / "ln", "sha256", 100)

    def test_terminal_escapes_in_names_are_sanitized(self):
        write(self.dir / "d" / "evil\x1b[31mname", "x")
        result = run("d", cwd=self.dir)
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("\x1b", result.stdout)
        self.assertIn("evilname", result.stdout)


class UsageErrorTests(TempDirTest):
    def assert_usage_error(self, *args: str, message: str | None = None):
        result = run(*args, cwd=self.dir)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        if message:
            self.assertIn(message, result.stderr)
        return result

    def test_errors_exit_two_without_traceback(self):
        write(self.dir / "f")
        os.symlink("f", self.dir / "ln")
        self.assert_usage_error(message="Error: give at least one PATH")
        self.assert_usage_error("missing", message="Error: path does not exist: missing")
        self.assert_usage_error("ln", message="symlink")
        self.assert_usage_error("--tag", "f", message="--tag requires --checksums")
        self.assert_usage_error("--checksums", "--json", "f", message="cannot be combined")
        self.assert_usage_error("--verify", "f", "f", message="--verify takes no PATH")
        self.assert_usage_error("--max-files", "0", "f")
        self.assert_usage_error("--max-file-mib", "-1", "f")
        self.assert_usage_error("--algorithm", "crc32", "f")
        self.assert_usage_error("--verify", "x", "--expect", "ab", "f")

    def test_special_file_argument_is_rejected(self):
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo not available")
        os.mkfifo(self.dir / "pipe")
        self.assert_usage_error("pipe", message="regular file or directory")


class ChecksumListTests(TempDirTest):
    def make_tree(self) -> None:
        write(self.dir / "proj/a.txt", "alpha")
        write(self.dir / "proj/sub/b b.txt", "beta")

    def test_gnu_list_round_trip(self):
        self.make_tree()
        result = run("--checksums", "proj", cwd=self.dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines, [
            f"{hashlib.sha256(b'alpha').hexdigest()}  proj/a.txt",
            f"{hashlib.sha256(b'beta').hexdigest()}  proj/sub/b b.txt"])
        (self.dir / "SUMS").write_text(result.stdout)
        code, report = run_json("--verify", "SUMS", cwd=self.dir)
        self.assertEqual((code, report["counts"]["OK"]), (0, 2))
        self.assertTrue(report["all_ok"])

    def test_bsd_tag_round_trip_for_every_algorithm(self):
        self.make_tree()
        for algorithm in hash_tool.ALGORITHMS:
            with self.subTest(algorithm=algorithm):
                result = run("--checksums", "--tag", "-a", algorithm, "proj", cwd=self.dir)
                self.assertTrue(result.stdout.startswith(hash_tool.BSD_TAGS[algorithm] + " ("))
                (self.dir / "TAGS").write_text(result.stdout)
                code, report = run_json("--verify", "TAGS", cwd=self.dir)
                self.assertEqual(code, 0)
                self.assertEqual({e["algorithm_source"] for e in report["entries"]}, {"tag"})
                self.assertEqual(report["algorithms"], [algorithm])

    def test_legacy_note_goes_to_stderr_with_checksums(self):
        self.make_tree()
        result = run("--checksums", "-a", "md5", "proj", cwd=self.dir)
        self.assertIn("legacy: not collision resistant", result.stderr)
        self.assertNotIn("legacy", result.stdout)

    def test_names_with_backslash_and_newline_are_escaped_and_verified(self):
        write(self.dir / "proj/back\\slash", "1")
        write(self.dir / "proj/new\nline", "2")
        result = run("--checksums", "proj", cwd=self.dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 2)
        self.assertTrue(all(line.startswith("\\") for line in result.stdout.splitlines()))
        (self.dir / "SUMS").write_text(result.stdout)
        code, report = run_json("--verify", "SUMS", cwd=self.dir)
        self.assertEqual((code, report["counts"]["OK"]), (0, 2))

    def test_names_with_control_characters_are_not_listed(self):
        write(self.dir / "proj/ok", "1")
        write(self.dir / "proj/bad\x1bname", "2")
        result = run("--checksums", "proj", cwd=self.dir)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(len(result.stdout.splitlines()), 1)
        self.assertNotIn("\x1b", result.stdout + result.stderr)
        self.assertIn("were NOT listed", result.stderr)

    def test_verify_resolves_paths_relative_to_checksum_file(self):
        self.make_tree()
        listing = run("--checksums", "a.txt", "sub", cwd=self.dir / "proj").stdout
        (self.dir / "proj/SUMS").write_text(listing)
        elsewhere = self.dir / "elsewhere"
        elsewhere.mkdir()
        code, report = run_json("--verify", str(self.dir / "proj/SUMS"), cwd=elsewhere)
        self.assertEqual((code, report["counts"]["OK"]), (0, 2))


class VerifyTests(TempDirTest):
    def sums(self, text: str, name: str = "SUMS") -> str:
        (self.dir / name).write_text(text)
        return name

    def test_statuses_ok_mismatch_missing_unreadable(self):
        write(self.dir / "good", "hello")
        write(self.dir / "changed", "new")
        os.symlink("good", self.dir / "link")
        (self.dir / "folder").mkdir()
        digest = HELLO_SHA256
        name = self.sums(f"{digest}  good\n{digest} *changed\n{digest}  gone\n"
                         f"{digest}  link\n{digest}  folder\n{digest}  gone/child\n")
        result = run("--verify", name, cwd=self.dir)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Summary: 1 OK, 1 MISMATCH, 2 MISSING, 2 UNREADABLE", result.stdout)
        self.assertIn("verification FAILED", result.stdout)
        code, report = run_json("--verify", name, cwd=self.dir)
        statuses = [(e["path"], e["status"], e["reason"]) for e in report["entries"]]
        self.assertEqual(statuses, [
            ("good", "OK", None), ("changed", "MISMATCH", None), ("gone", "MISSING", None),
            ("link", "UNREADABLE", "symlink not followed"),
            ("folder", "UNREADABLE", "not a regular file"),
            ("gone/child", "MISSING", None)])
        self.assertEqual(set(report), VERIFY_KEYS)
        self.assertEqual(set(report["entries"][0]),
                         {"algorithm", "algorithm_source", "line", "path", "reason", "status"})
        self.assertFalse(report["all_ok"])

    def test_entries_outside_the_list_folder_need_allow_outside(self):
        (self.dir / "lists").mkdir()
        outside = write(self.dir / "outside.txt", "hello")
        name = self.sums(f"{HELLO_SHA256}  ../outside.txt\n{HELLO_SHA256}  {outside}\n"
                         f"{HELLO_SHA256}  ../../../../../../etc/hostname\n",
                         name="lists/SUMS")
        result = run("--verify", name, cwd=self.dir)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Summary: 0 OK, 0 MISMATCH, 0 MISSING, 3 UNREADABLE", result.stdout)
        self.assertIn("--allow-outside", result.stdout)
        code, report = run_json("--verify", name, cwd=self.dir)
        self.assertEqual({e["reason"] for e in report["entries"]}, {hash_tool.OUTSIDE_REASON})
        self.assertFalse(report["allow_outside"])
        code, report = run_json("--verify", name, "--allow-outside", cwd=self.dir)
        self.assertEqual([e["status"] for e in report["entries"][:2]], ["OK", "OK"])
        self.assertTrue(report["allow_outside"])
        result = run("--allow-outside", str(outside))
        self.assertEqual(result.returncode, 2)
        self.assertIn("--allow-outside requires --verify", result.stderr)

    def test_absolute_and_dotdot_entries_inside_the_list_folder_are_checked(self):
        inner = write(self.dir / "proj/a.txt", "hello")
        (self.dir / "proj/sub").mkdir()
        name = self.sums(f"{HELLO_SHA256}  {inner}\n{HELLO_SHA256}  sub/../a.txt\n",
                         name="proj/SUMS")
        code, report = run_json("--verify", name, cwd=self.dir)
        self.assertEqual(code, 0, report)
        self.assertEqual([e["status"] for e in report["entries"]], ["OK", "OK"])

    def test_dotdot_through_a_symlinked_folder_cannot_escape(self):
        write(self.dir / "secret/a.txt", "hello")
        (self.dir / "secret/inner").mkdir()
        (self.dir / "proj/deep").mkdir(parents=True)
        # Followed by the OS, deep/up/../a.txt would be secret/a.txt.
        os.symlink("../../secret/inner", self.dir / "proj/deep/up")
        self.assertEqual((self.dir / "proj/deep/up/../a.txt").read_text(), "hello")
        name = self.sums(f"{HELLO_SHA256}  deep/up/../a.txt\n", name="proj/SUMS")
        code, report = run_json("--verify", name, cwd=self.dir)
        # Lexically deep/up/../a.txt is deep/a.txt, which does not exist; the
        # symlinked "up" must not be used to reach ../secret/a.txt.
        self.assertEqual((code, report["entries"][0]["status"]), (1, "MISSING"))

    def test_symlinked_folder_in_an_entry_is_not_followed(self):
        write(self.dir / "secret/s", "hello")
        (self.dir / "d").mkdir()
        os.symlink("../secret", self.dir / "d/link")
        name = self.sums(f"{HELLO_SHA256}  d/link/s\n{HELLO_SHA256}  d/nofolder/s\n")
        code, report = run_json("--verify", name, cwd=self.dir)
        self.assertEqual(code, 1)
        self.assertEqual([(e["status"], e["reason"]) for e in report["entries"]],
                         [("UNREADABLE", hash_tool.LINKED_FOLDER_REASON), ("MISSING", None)])

    def test_oversized_entry_is_unreadable(self):
        write(self.dir / "big", b"z" * (1024 * 1024 + 1))
        name = self.sums(f"{HELLO_SHA256}  big\n")
        code, report = run_json("--verify", name, "--max-file-mib", "1", cwd=self.dir)
        self.assertEqual(code, 1)
        self.assertEqual(report["entries"][0]["status"], "UNREADABLE")
        self.assertIn("1 MiB limit", report["entries"][0]["reason"])

    def test_uppercase_hex_crlf_comments_and_blank_lines(self):
        write(self.dir / "good", "hello")
        name = self.sums(f"# comment\r\n\r\n{HELLO_SHA256.upper()}  good\r\n")
        code, report = run_json("--verify", name, cwd=self.dir)
        self.assertEqual((code, report["counts"]["OK"], report["invalid_line_count"]),
                         (0, 1, 0))
        self.assertEqual(report["entries"][0]["line"], 3)

    def test_algorithm_inferred_from_length(self):
        write(self.dir / "good", "hello")
        lines = "".join(f"{hashlib.new(a, b'hello').hexdigest()}  good\n"
                        for a in ("md5", "sha1", "sha256", "sha512"))
        code, report = run_json("--verify", self.sums(lines), cwd=self.dir)
        self.assertEqual(code, 0)
        self.assertEqual([e["algorithm"] for e in report["entries"]],
                         ["md5", "sha1", "sha256", "sha512"])
        self.assertEqual({e["algorithm_source"] for e in report["entries"]}, {"length"})
        self.assertEqual(report["legacy_algorithms"], ["md5", "sha1"])
        self.assertEqual(report["length_ambiguity"], ["blake2b", "sha3_256"])
        text = run("--verify", "SUMS", cwd=self.dir).stdout
        self.assertIn("Note: md5 is legacy: not collision resistant.", text)

    def test_explicit_algorithm_for_ambiguous_lengths(self):
        write(self.dir / "good", "hello")
        line = f"{hashlib.sha3_256(b'hello').hexdigest()}  good\n"
        code, _report = run_json("--verify", self.sums(line), cwd=self.dir)
        self.assertEqual(code, 1)  # inferred sha256 does not match
        code, report = run_json("--verify", "SUMS", "-a", "sha3_256", cwd=self.dir)
        self.assertEqual((code, report["entries"][0]["algorithm_source"]), (0, "option"))

    def test_invalid_lines_are_reported_and_fail(self):
        write(self.dir / "good", "hello")
        name = self.sums(f"{HELLO_SHA256}  good\nnot a checksum\n"
                         f"{'ab' * 10}  good\nCRC32 (good) = abcd\n"
                         f"MD5 (good) = {hashlib.md5(b'hello').hexdigest()}\n"
                         f"\\{HELLO_SHA256}  bad\\qescape\n")
        result = run("--verify", name, "-a", "sha256", cwd=self.dir)
        self.assertEqual(result.returncode, 1)
        self.assertIn("5 line(s) improperly formatted", result.stdout)
        code, report = run_json("--verify", name, "-a", "sha256", cwd=self.dir)
        self.assertEqual(report["counts"]["OK"], 1)
        self.assertEqual([item["line"] for item in report["invalid_lines"]], [2, 3, 4, 5, 6])
        reasons = {item["line"]: item["reason"] for item in report["invalid_lines"]}
        self.assertIn("conflicts with --algorithm", reasons[5])
        self.assertIn("unsupported algorithm tag", reasons[4])
        self.assertIn("invalid escape", reasons[6])

    def test_bsd_names_with_parentheses_and_spaces(self):
        write(self.dir / "odd (1) = x.txt", "hello")
        name = self.sums(f"SHA256 (odd (1) = x.txt) = {HELLO_SHA256}\n")
        code, report = run_json("--verify", name, cwd=self.dir)
        self.assertEqual((code, report["entries"][0]["path"]), (0, "odd (1) = x.txt"))

    def test_entry_limit_is_reported(self):
        for index in range(3):
            write(self.dir / f"f{index}", "hello")
        name = self.sums("".join(f"{HELLO_SHA256}  f{i}\n" for i in range(3)))
        result = run("--verify", name, "--max-files", "2", cwd=self.dir)
        self.assertEqual(result.returncode, 1)
        self.assertIn("only the first 2 entries were checked; 1 entries were NOT checked",
                      result.stdout)
        code, report = run_json("--verify", name, "--max-files", "2", cwd=self.dir)
        self.assertEqual((report["truncated"], report["not_checked"], len(report["entries"])),
                         (True, 1, 2))

    def test_checksum_file_errors(self):
        self.sums("# only comments\n\n", "EMPTY")
        write(self.dir / "real", "x")
        os.symlink("real", self.dir / "SUMLINK")
        for args, message in ((("--verify", "EMPTY"), "no checksum lines"),
                              (("--verify", "nothere"), "does not exist"),
                              (("--verify", "SUMLINK"), "symlink"),
                              (("--verify", "."), "regular file")):
            with self.subTest(args=args):
                result = run(*args, cwd=self.dir)
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)
                self.assertTrue(result.stderr.startswith("Error: "))

    def test_oversized_checksum_file_is_refused(self):
        self.sums("x")
        with mock.patch.object(hash_tool, "CHECKSUM_FILE_MAX_BYTES", 0):
            code, _out, err = call("--verify", str(self.dir / "SUMS"))
        self.assertEqual(code, 2)
        self.assertIn("checksum file is larger than", err)

    def test_parse_helpers(self):
        self.assertEqual(hash_tool.gnu_unescape("a\\\\b\\nc\\r"), "a\\b\nc\r")
        self.assertIsNone(hash_tool.gnu_unescape("trailing\\"))
        self.assertEqual(hash_tool.gnu_escape("plain"), ("plain", False))
        self.assertEqual(hash_tool.gnu_escape("a\\b\n"), ("a\\\\b\\n", True))
        entries, invalid = hash_tool.parse_checksum_text(f"{HELLO_SHA256}  *star", None)
        self.assertEqual((entries[0].name, invalid), ("*star", []))


class ExpectTests(TempDirTest):
    def test_match_mismatch_and_case(self):
        target = write(self.dir / "hello.txt")
        result = run("--expect", HELLO_SHA256, str(target))
        self.assertEqual(result.returncode, 0)
        self.assertIn("MATCH", result.stdout)
        self.assertIn("inferred from digest length", result.stdout)
        self.assertEqual(run("--expect", HELLO_SHA256.upper(), str(target)).returncode, 0)
        result = run("--expect", "0" * 64, str(target))
        self.assertEqual(result.returncode, 1)
        self.assertIn("MISMATCH", result.stdout)
        code, report = run_json("--expect", hashlib.md5(b"hello").hexdigest(), str(target))
        self.assertEqual((code, report["algorithm"], report["algorithm_source"]),
                         (0, "md5", "length"))
        self.assertEqual(report["algorithm_note"], "legacy: not collision resistant")
        self.assertEqual(set(report), EXPECT_KEYS)

    def test_uses_constant_time_comparison(self):
        target = write(self.dir / "hello.txt")
        with mock.patch.object(hash_tool.hmac, "compare_digest",
                               wraps=hash_tool.hmac.compare_digest) as spy:
            code, _out, _err = call("--expect", HELLO_SHA256, str(target))
        self.assertEqual(code, 0)
        spy.assert_called_once()

    def test_expect_usage_errors(self):
        target = write(self.dir / "hello.txt")
        write(self.dir / "other.txt")
        cases = [
            (("--expect", "xyz", str(target)), "hexadecimal"),
            (("--expect", "ab" * 10, str(target)), "cannot infer"),
            (("--expect", "ab" * 16, "-a", "sha256", str(target)), "sha256 produces 64"),
            (("--expect", HELLO_SHA256, str(self.dir)), "exactly one regular file"),
            (("--expect", HELLO_SHA256, str(target), str(self.dir / "other.txt")),
             "exactly one regular file"),
        ]
        for args, message in cases:
            with self.subTest(args=args):
                result = run(*args)
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)

    def test_expect_respects_size_limit(self):
        target = write(self.dir / "big", b"q" * (1024 * 1024 + 1))
        result = run("--expect", HELLO_SHA256, "--max-file-mib", "1", str(target))
        self.assertEqual(result.returncode, 2)
        self.assertIn("1 MiB limit", result.stderr)


class HelpTests(unittest.TestCase):
    def test_python_help(self):
        result = run("--help")
        self.assertEqual(result.returncode, 0)
        for option in ("--algorithm", "--verify", "--expect", "--checksums", "--tag",
                       "--max-files", "--max-file-mib", "--json"):
            self.assertIn(option, result.stdout)

    def test_module_help_documents_every_option(self):
        text = (ROOT / "src/lib/hsh701/hsh701.help").read_text(encoding="utf-8")
        self.assertTrue(text.splitlines()[0].startswith("Hash Toolkit"))
        for option in ("--algorithm", "--verify", "--expect", "--checksums", "--tag",
                       "--max-files", "--max-file-mib", "--json", "Exit codes:"):
            self.assertIn(option, text)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperTests(TempDirTest):
    def wrapper(self, *args: str, stdin=subprocess.DEVNULL, input_text=None):
        return subprocess.run(["bash", str(WRAPPER), *args], cwd=ROOT, capture_output=True,
                              text=True, timeout=60, env=OFFLINE_ENV,
                              stdin=None if input_text is not None else stdin,
                              input=input_text, check=False)

    def test_help_exits_zero(self):
        for flag in ("--help", "-h"):
            result = self.wrapper(flag)
            self.assertEqual(result.returncode, 0, result.stderr)
            help_text = (ROOT / "src/lib/hsh701/hsh701.help").read_text(encoding="utf-8")
            self.assertIn(help_text.strip(), result.stdout)

    def test_non_interactive_run(self):
        target = write(self.dir / "hello.txt")
        result = self.wrapper("--json", str(target))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["files"][0]["digest"], HELLO_SHA256)
        self.assertEqual(self.wrapper(str(self.dir / "missing")).returncode, 2)

    def test_interactive_flow_without_terminal(self):
        target = write(self.dir / "hello.txt")
        result = self.wrapper(input_text=f"{target}\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(HELLO_SHA256, result.stdout)
        self.assertNotIn("Press Enter", result.stdout + result.stderr)
        result = self.wrapper()
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Press Enter", result.stdout + result.stderr)

    def test_scripts_are_executable(self):
        for path in (WRAPPER, ROOT / "src/lib/hsh701/hsh701.sh"):
            self.assertTrue(os.access(path, os.X_OK), path)


if __name__ == "__main__":
    unittest.main()
