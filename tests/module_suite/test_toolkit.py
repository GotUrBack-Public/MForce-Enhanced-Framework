"""Offline unit tests for the shared src.mforce.toolkit helpers."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.mforce.toolkit import (EXIT_ERROR, EXIT_ISSUES, EXIT_OK, WalkStats,
                                bounded_int, build_parser, collect, emit, error,
                                open_regular_file, parse_positive_int, read_bytes_limited,
                                read_text_limited, render_table, sanitize, to_json, walk)


def write(path: Path, data: bytes | str = "x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode()
    path.write_bytes(data)
    return path


class SanitizeTests(unittest.TestCase):
    def test_removes_csi_colour_and_cursor_sequences(self):
        self.assertEqual(sanitize("\x1b[31mred\x1b[0m \x1b[2J\x1b[1;1Hdone"), "red done")
        self.assertEqual(sanitize("a\x9b31mb"), "ab")

    def test_removes_osc_title_and_hyperlink_sequences(self):
        self.assertEqual(sanitize("\x1b]0;owned\x07title"), "title")
        self.assertEqual(sanitize("\x1b]8;;http://example.invalid\x1b\\link\x1b]8;;\x1b\\"), "link")
        self.assertEqual(sanitize("\x1bPq#0;2;0;0;0\x1b\\after"), "after")

    def test_removes_lone_and_two_byte_escapes(self):
        self.assertEqual(sanitize("reset\x1bc!"), "reset!")
        self.assertEqual(sanitize("tail\x1b"), "tail")

    def test_escapes_remaining_controls_visibly(self):
        self.assertEqual(sanitize("a\rb\x00c\x07d\x7fe"), "a\\x0db\\x00c\\x07d\\x7fe")
        self.assertEqual(sanitize("line1\nline2"), "line1\\x0aline2")
        self.assertEqual(sanitize("line1\nline2", allow_newlines=True), "line1\nline2")
        self.assertEqual(sanitize("col\tcol"), "col\tcol")
        self.assertEqual(sanitize("\x85next"), "\\x85next")

    def test_escapes_bidi_overrides_and_line_separators(self):
        self.assertEqual(sanitize("file\u202egpj.exe"), "file\\u202egpj.exe")
        self.assertEqual(sanitize("a\u2028b\u2066c"), "a\\u2028b\\u2066c")

    def test_keeps_printable_unicode_and_converts_non_strings(self):
        self.assertEqual(sanitize("Grüße ✓ 日本"), "Grüße ✓ 日本")
        self.assertEqual(sanitize(42), "42")
        self.assertEqual(sanitize(Path("a/b")), "a/b")

    def test_truncates_to_max_length(self):
        self.assertEqual(sanitize("abcdefghij", max_length=6), "abc...")
        self.assertEqual(sanitize("abcdefghij", max_length=2), "..")
        self.assertEqual(sanitize("abc", max_length=6), "abc")
        self.assertEqual(sanitize("\x1b[31mabc\x1b[0m", max_length=3), "abc")


class JsonOutputTests(unittest.TestCase):
    def test_json_is_deterministic_sorted_and_ascii(self):
        first = {"b": 1, "a": {"z": [3, 2], "y": "é"}, "c": {3, 1, 2}}
        second = {"c": {2, 3, 1}, "a": {"y": "é", "z": [3, 2]}, "b": 1}
        self.assertEqual(to_json(first), to_json(second))
        text = to_json(first)
        self.assertTrue(text.isascii())
        self.assertIn("\\u00e9", text)
        self.assertLess(text.index('"a"'), text.index('"b"'))
        self.assertEqual(json.loads(text)["c"], [1, 2, 3])

    def test_json_converts_paths_and_rejects_unsupported_values(self):
        self.assertEqual(json.loads(to_json({"p": Path("x") / "y"})), {"p": "x/y"})
        with self.assertRaises(TypeError):
            to_json({"raw": b"secret"})
        with self.assertRaises(TypeError):
            to_json({"obj": object()})
        with self.assertRaises(ValueError):
            to_json({"n": float("nan")})

    def test_json_keeps_control_characters_escaped(self):
        text = to_json({"name": "\x1b[31mx"})
        self.assertNotIn("\x1b", text)
        self.assertEqual(json.loads(text)["name"], "\x1b[31mx")


UNTRUSTED_REPORT = {"title": "Report", "items": ["\x1b]0;pwn\x07safe", "evil\rline"]}


class EmitTests(unittest.TestCase):

    @staticmethod
    def render_lines(report):
        yield report["title"]
        yield from report["items"]

    def test_emit_json_mode_ignores_renderer(self):
        stream = io.StringIO()
        emit(UNTRUSTED_REPORT, "json", lambda report: self.fail("renderer called"), stream)
        self.assertEqual(json.loads(stream.getvalue()), UNTRUSTED_REPORT)
        self.assertTrue(stream.getvalue().endswith("}\n"))

    def test_emit_text_mode_sanitizes_every_line(self):
        stream = io.StringIO()
        emit(UNTRUSTED_REPORT, "text", self.render_lines, stream)
        self.assertEqual(stream.getvalue(), "Report\nsafe\nevil\\x0dline\n")
        self.assertNotIn("\x1b", stream.getvalue())

    def test_emit_text_mode_accepts_string_renderer(self):
        stream = io.StringIO()
        emit({}, "text", lambda report: "one\ntwo\x1b[2K\n", stream)
        self.assertEqual(stream.getvalue(), "one\ntwo\n")
        empty = io.StringIO()
        emit({}, "text", lambda report: "", empty)
        self.assertEqual(empty.getvalue(), "")

    def test_emit_defaults_to_stdout_and_rejects_unknown_format(self):
        captured = io.StringIO()
        with contextlib.redirect_stdout(captured):
            emit({"a": 1}, "json", str)
        self.assertEqual(json.loads(captured.getvalue()), {"a": 1})
        with self.assertRaises(ValueError):
            emit({}, "yaml", str, io.StringIO())


class TableTests(unittest.TestCase):
    def test_columns_are_aligned_and_numbers_right_aligned(self):
        lines = render_table(["Name", "Size"], [["a.txt", 5], ["long-name.bin", 12345]])
        self.assertEqual(lines, [
            "Name           Size",
            "-------------  -----",
            "a.txt              5",
            "long-name.bin  12345",
        ])

    def test_cells_are_sanitized_truncated_and_padded(self):
        lines = render_table(["A", "B", "C"], [["\x1b[31mred", None], ["x" * 50, True, 1.5]],
                             max_col_width=10)
        self.assertEqual(lines[2].split(), ["red", "-"])
        self.assertIn("xxxxxxx...", lines[3])
        self.assertIn("True", lines[3])
        self.assertTrue(all("\x1b" not in line for line in lines))
        self.assertEqual(lines[1], "-" * 10 + "  ----  ---")
        self.assertTrue(lines[3].endswith("True  1.5"))

    def test_empty_table_and_invalid_shapes(self):
        self.assertEqual(render_table(["Only"], []), ["Only", "----"])
        with self.assertRaises(ValueError):
            render_table([], [])
        with self.assertRaises(ValueError):
            render_table(["A"], [["1", "2"]])
        with self.assertRaises(ValueError):
            render_table(["A"], [], max_col_width=3)


class ErrorTests(unittest.TestCase):
    def test_error_prints_sanitized_message_and_returns_two(self):
        stream = io.StringIO()
        self.assertEqual(error("bad \x1b[31mpath\n", stream), 2)
        self.assertEqual(stream.getvalue(), "Error: bad path\\x0a\n")

    def test_error_defaults_to_stderr(self):
        captured = io.StringIO()
        with contextlib.redirect_stderr(captured):
            code = error(ValueError("missing target"))
        self.assertEqual(code, EXIT_ERROR)
        self.assertEqual(captured.getvalue(), "Error: missing target\n")


class CliTests(unittest.TestCase):
    def test_exit_code_constants(self):
        self.assertEqual((EXIT_OK, EXIT_ISSUES, EXIT_ERROR), (0, 1, 2))

    def test_format_options_and_json_alias(self):
        parser = build_parser("Demo tool", "Example: demo --json")
        self.assertEqual(parser.parse_args([]).format, "text")
        self.assertEqual(parser.parse_args(["--format", "json"]).format, "json")
        self.assertEqual(parser.parse_args(["--format", "text"]).format, "text")
        self.assertEqual(parser.parse_args(["--json"]).format, "json")
        help_text = parser.format_help()
        self.assertIn("Example: demo --json", help_text)
        self.assertIn("Exit codes: 0", help_text)

    def test_invalid_or_conflicting_format_is_usage_error(self):
        parser = build_parser("Demo tool")
        for argv in (["--format", "xml"], ["--json", "--format", "text"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    parser.parse_args(argv)
                self.assertEqual(raised.exception.code, 2)

    def test_parse_positive_int_range_checks(self):
        self.assertEqual(parse_positive_int("1"), 1)
        self.assertEqual(parse_positive_int("250", maximum=250), 250)
        self.assertEqual(parse_positive_int("0", minimum=0), 0)
        for value in ("0", "-1", "+5", " 5", "5 ", "1_000", "1.5", "", "abc", "\u0661", "9" * 19):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                parse_positive_int(value)
        with self.assertRaises(argparse.ArgumentTypeError) as raised:
            parse_positive_int("251", maximum=250)
        self.assertIn("1..250", str(raised.exception))
        with self.assertRaises(ValueError):
            parse_positive_int("5", minimum=10, maximum=1)

    def test_bounded_int_as_argparse_type(self):
        parser = build_parser("Demo tool")
        parser.add_argument("--max-files", type=bounded_int(1, 100), default=10)
        self.assertEqual(parser.parse_args(["--max-files", "100"]).max_files, 100)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
            parser.parse_args(["--max-files", "101"])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("1..100", stderr.getvalue())
        with self.assertRaises(ValueError):
            bounded_int(-1)


class WalkTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "tree"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def rel(self, entries):
        return [entry.relative for entry in entries]

    def test_sorted_deterministic_order_and_relative_paths(self):
        for name in ("b.txt", "a.txt", "sub/z.txt", "sub/deep/y.txt", "c/x.txt"):
            write(self.root / name)
        entries, stats = collect(self.root)
        self.assertEqual(self.rel(entries),
                         ["a.txt", "b.txt", "c/x.txt", "sub/z.txt", "sub/deep/y.txt"])
        self.assertEqual(entries[0].path, self.root / "a.txt")
        self.assertEqual(entries[0].size, 1)
        self.assertEqual(stats.files, 5)
        self.assertFalse(stats.truncated)
        self.assertEqual(self.rel(collect(self.root)[0]), self.rel(entries))

    def test_default_skip_dirs_are_pruned_at_any_depth(self):
        write(self.root / "keep.py")
        for skipped in (".git/config", "node_modules/pkg/index.js", "__pycache__/m.pyc",
                        ".venv/bin/python", "sub/node_modules/x.js"):
            write(self.root / skipped)
        entries, stats = collect(self.root)
        self.assertEqual(self.rel(entries), ["keep.py"])
        self.assertEqual(stats.skipped_dirs, 5)
        custom, _ = collect(self.root, skip_dirs={"sub"})
        self.assertIn(".git/config", self.rel(custom))
        self.assertNotIn("sub/node_modules/x.js", self.rel(custom))

    def test_symlinks_are_never_followed_including_loops(self):
        outside = write(Path(self.tmp.name) / "outside" / "secret.txt")
        write(self.root / "real.txt")
        try:
            os.symlink(outside, self.root / "file-link.txt")
            os.symlink(outside.parent, self.root / "dir-link", target_is_directory=True)
            os.symlink(self.root, self.root / "loop", target_is_directory=True)
            os.symlink(self.root / "missing", self.root / "dangling")
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        entries, stats = collect(self.root)
        self.assertEqual(self.rel(entries), ["real.txt"])
        self.assertEqual(stats.skipped_symlinks, 4)
        self.assertFalse(stats.truncated)

    def test_symlinked_root_is_rejected(self):
        link = Path(self.tmp.name) / "root-link"
        try:
            os.symlink(self.root, link, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        with self.assertRaisesRegex(ValueError, "symlink"):
            list(walk(link))

    def test_large_files_are_skipped_and_counted(self):
        write(self.root / "small.txt", b"x" * 10)
        write(self.root / "exact.txt", b"x" * 64)
        write(self.root / "large.bin", b"x" * 65)
        entries, stats = collect(self.root, max_bytes_per_file=64)
        self.assertEqual(self.rel(entries), ["exact.txt", "small.txt"])
        self.assertEqual(stats.skipped_large, 1)
        empty_ok, stats_zero = collect(self.root, max_bytes_per_file=0)
        self.assertEqual(empty_ok, [])
        self.assertEqual(stats_zero.skipped_large, 3)

    def test_max_files_truncates_only_when_more_files_exist(self):
        for index in range(5):
            write(self.root / f"f{index}.txt")
        entries, stats = collect(self.root, max_files=3)
        self.assertEqual(self.rel(entries), ["f0.txt", "f1.txt", "f2.txt"])
        self.assertTrue(stats.truncated)
        exact, exact_stats = collect(self.root, max_files=5)
        self.assertEqual(len(exact), 5)
        self.assertFalse(exact_stats.truncated)

    def test_large_and_skipped_files_do_not_use_the_file_budget(self):
        write(self.root / "a-large.bin", b"x" * 100)
        write(self.root / "b.txt")
        entries, stats = collect(self.root, max_files=1, max_bytes_per_file=10)
        self.assertEqual(self.rel(entries), ["b.txt"])
        self.assertFalse(stats.truncated)

    def test_max_entries_bounds_the_walk(self):
        for index in range(20):
            write(self.root / f"big{index:02}.bin", b"x" * 20)
        entries, stats = collect(self.root, max_bytes_per_file=1, max_entries=5)
        self.assertEqual(entries, [])
        self.assertEqual(stats.skipped_large, 5)
        self.assertTrue(stats.truncated)

    def test_stats_object_is_filled_while_iterating(self):
        write(self.root / "a.txt")
        stats = WalkStats()
        iterator = walk(self.root, stats=stats)
        self.assertEqual(stats.files, 0)
        self.assertEqual(next(iterator).relative, "a.txt")
        self.assertEqual(stats.files, 1)
        self.assertEqual(list(iterator), [])
        data = stats.as_dict()
        self.assertEqual(json.loads(to_json(data))["files"], 1)
        self.assertEqual(set(data), {"files", "directories", "skipped_large", "skipped_symlinks",
                                     "skipped_special", "skipped_dirs", "unreadable", "truncated"})

    def test_missing_root_and_invalid_limits_raise_value_error(self):
        with self.assertRaisesRegex(ValueError, "does not exist"):
            list(walk(self.root / "missing"))
        for kwargs in ({"max_files": 0}, {"max_bytes_per_file": -1}, {"max_files": True},
                       {"max_entries": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                list(walk(self.root, **kwargs))

    def test_regular_file_root_is_yielded_alone(self):
        target = write(self.root / "single.txt", "hello")
        entries, stats = collect(target)
        self.assertEqual([(e.relative, e.size) for e in entries], [("single.txt", 5)])
        self.assertEqual(stats.files, 1)
        skipped, skipped_stats = collect(target, max_bytes_per_file=2)
        self.assertEqual(skipped, [])
        self.assertEqual(skipped_stats.skipped_large, 1)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires mkfifo")
    def test_special_files_are_skipped_and_rejected_as_root(self):
        fifo = self.root / "pipe"
        os.mkfifo(fifo)
        write(self.root / "a.txt")
        entries, stats = collect(self.root)
        self.assertEqual(self.rel(entries), ["a.txt"])
        self.assertEqual(stats.skipped_special, 1)
        with self.assertRaisesRegex(ValueError, "regular file or directory"):
            list(walk(fifo))

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0,
                     "permission bits do not restrict root")
    def test_unreadable_subdirectory_is_counted_not_fatal(self):
        locked = self.root / "locked"
        write(locked / "hidden.txt")
        write(self.root / "open.txt")
        locked.chmod(0)
        try:
            entries, stats = collect(self.root)
        finally:
            locked.chmod(0o700)
        self.assertEqual(self.rel(entries), ["open.txt"])
        self.assertEqual(stats.unreadable, 1)

    def test_scandir_failure_below_root_is_counted_not_fatal(self):
        locked = self.root / "locked"
        write(locked / "hidden.txt")
        write(self.root / "open.txt")
        real_scandir = os.scandir

        def guarded(path):
            if Path(path) == locked:
                raise PermissionError(13, "Permission denied")
            return real_scandir(path)

        with mock.patch("src.mforce.toolkit.walker.os.scandir", side_effect=guarded):
            entries, stats = collect(self.root)
            with self.assertRaisesRegex(ValueError, "not readable"):
                list(walk(locked))
        self.assertEqual(self.rel(entries), ["open.txt"])
        self.assertEqual(stats.unreadable, 1)
        self.assertEqual(stats.directories, 2)


class ReadLimitedTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_are_bounded(self):
        path = write(self.dir / "data.txt", b"0123456789")
        self.assertEqual(read_bytes_limited(path, 4), b"0123")
        self.assertEqual(read_text_limited(path, 100), "0123456789")
        self.assertEqual(read_text_limited(path, 0), "")
        with self.assertRaises(ValueError):
            read_bytes_limited(path, -1)

    def test_invalid_and_cut_utf8_is_replaced(self):
        path = write(self.dir / "bad.txt", b"ok\xff\xfe " + "ü".encode())
        self.assertEqual(read_text_limited(path, 100), "ok\ufffd\ufffd ü")
        self.assertEqual(read_text_limited(path, 6), "ok\ufffd\ufffd \ufffd")

    def test_symlinks_directories_and_fifos_are_refused(self):
        target = write(self.dir / "target.txt", "secret")
        link = self.dir / "link.txt"
        try:
            os.symlink(target, link)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"symlinks unavailable: {exc}")
        with self.assertRaisesRegex(ValueError, "symlink"):
            read_text_limited(link, 10)
        with self.assertRaises((ValueError, OSError)):
            read_text_limited(self.dir, 10)
        if hasattr(os, "mkfifo"):
            fifo = self.dir / "fifo"
            os.mkfifo(fifo)
            with self.assertRaisesRegex(ValueError, "regular file"):
                read_text_limited(fifo, 10)

    def test_open_regular_file_returns_blocking_binary_handle(self):
        path = write(self.dir / "chunks.bin", b"a" * 10)
        with open_regular_file(path) as handle:
            self.assertEqual(handle.read(3), b"aaa")
            if hasattr(os, "get_blocking"):
                self.assertTrue(os.get_blocking(handle.fileno()))
        with self.assertRaises(FileNotFoundError):
            open_regular_file(self.dir / "missing")


class ImportPatternTests(unittest.TestCase):
    def test_script_style_import_works_from_any_working_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            tool_dir = Path(tmp) / "repo" / "src" / "utility"
            tool_dir.mkdir(parents=True)
            script = tool_dir / "probe_tool.py"
            script.write_text(
                "import sys\nfrom pathlib import Path\n"
                f"sys.path.insert(0, {str(ROOT)!r})\n"
                "from src.mforce.toolkit import build_parser, emit, EXIT_ISSUES\n"
                "args = build_parser('probe').parse_args(sys.argv[1:])\n"
                "emit({'ok': True}, args.format, lambda r: ['ok'])\n"
                "sys.exit(EXIT_ISSUES)\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(script), "--json"], cwd=tmp,
                                    capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"ok": True})

    def test_documented_parents_index_resolves_to_repository_root(self):
        tool = ROOT / "src" / "utility" / "hash_tool.py"
        self.assertEqual(tool.resolve().parents[2], ROOT)
        code = ("import sys; from pathlib import Path; "
                f"sys.path.insert(0, str(Path({str(tool)!r}).resolve().parents[2])); "
                "import src.mforce.toolkit as t; print(Path(t.__file__).resolve())")
        result = subprocess.run([sys.executable, "-I", "-c", code], cwd="/",
                                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(result.stdout.strip()),
                         ROOT / "src" / "mforce" / "toolkit" / "__init__.py")


if __name__ == "__main__":
    unittest.main()
