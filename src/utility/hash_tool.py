#!/usr/bin/env python3
"""Hash Toolkit (hsh701): offline file hashing and checksum verification.

Hashes files and directories (at most 500 files of up to 256 MiB each by
default, read in chunks, symlinks never followed), verifies GNU coreutils and
BSD-style checksum lists, compares one file with an expected digest in
constant time and writes GNU-format checksum lists that --verify reads back.
No network access is used.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import hashlib
import hmac
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.mforce.toolkit import (EXIT_ISSUES, EXIT_OK, WalkStats,  # noqa: E402
                                bounded_int, build_parser, emit, error,
                                open_regular_file, read_bytes_limited, render_table,
                                sanitize, walk,
                                run_main)

TOOL_ID = "hsh701"
SCHEMA_VERSION = 1
ALGORITHMS = ("sha256", "sha512", "sha3_256", "blake2b", "sha1", "md5")
LEGACY = frozenset({"sha1", "md5"})
LEGACY_NOTE = "legacy: not collision resistant"
DIGEST_HEX_LENGTH = {"sha256": 64, "sha512": 128, "sha3_256": 64, "blake2b": 128,
                     "sha1": 40, "md5": 32}
# Hex length -> algorithm used when neither --algorithm nor a BSD tag says so.
LENGTH_GUESS = {32: "md5", 40: "sha1", 64: "sha256", 128: "sha512"}
AMBIGUOUS_LENGTHS = {64: "sha3_256", 128: "blake2b"}
BSD_TAGS = {"sha256": "SHA256", "sha512": "SHA512", "sha3_256": "SHA3-256",
            "blake2b": "BLAKE2b", "sha1": "SHA1", "md5": "MD5"}
TAG_LOOKUP = {"SHA256": "sha256", "SHA-256": "sha256", "SHA512": "sha512",
              "SHA-512": "sha512", "SHA3-256": "sha3_256", "SHA3_256": "sha3_256",
              "BLAKE2B": "blake2b", "BLAKE2B-512": "blake2b", "SHA1": "sha1",
              "SHA-1": "sha1", "MD5": "md5"}
DEFAULT_MAX_FILES = 500
MAX_FILES_LIMIT = 100_000
DEFAULT_MAX_FILE_MIB = 256
MAX_FILE_MIB_LIMIT = 4096
MIB = 1024 * 1024
CHUNK_SIZE = MIB
CHECKSUM_FILE_MAX_BYTES = 16 * MIB
LIST_LIMIT = 20
STATUSES = ("OK", "MISMATCH", "MISSING", "UNREADABLE")
HEX_RE = re.compile(r"[0-9A-Fa-f]+")
GNU_LINE = re.compile(r"(?P<hex>[0-9A-Fa-f]+) (?P<mode>[ *])(?P<name>.+)", re.DOTALL)
BSD_LINE = re.compile(r"(?P<tag>[A-Za-z0-9_-]+) \((?P<name>.+)\) = (?P<hex>[0-9A-Fa-f]+)",
                      re.DOTALL)

EPILOG = """examples:
  hash_tool.py notes.txt
  hash_tool.py --algorithm sha512 ./project
  hash_tool.py --checksums ./project > SHA256SUMS
  hash_tool.py --verify SHA256SUMS
  hash_tool.py --expect 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824 hello.txt

--verify: exit 1 when any entry is MISMATCH, MISSING or UNREADABLE, when a
line is improperly formatted, or when the list has more entries than
--max-files. Hash mode: exit 1 when a file was skipped as too large, could
not be read, or the --max-files limit stopped the walk."""


class FileTooLarge(Exception):
    """Raised when a file is (or grows) larger than the per-file limit."""


@dataclass
class ChecksumEntry:
    line: int
    name: str
    digest: str
    algorithm: str
    source: str


def display(value: str) -> str:
    """Return ``value`` with undecodable filename bytes shown as U+FFFD."""
    return value.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def new_hash(algorithm: str):
    if algorithm in LEGACY:
        return hashlib.new(algorithm, usedforsecurity=False)
    return hashlib.new(algorithm)


def hash_file(path: str | os.PathLike[str], algorithm: str, max_bytes: int) -> tuple[str, int]:
    """Return ``(hexdigest, size)`` reading in chunks; never follows a final symlink."""
    digest = new_hash(algorithm)
    total = 0
    with open_regular_file(path) as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise FileTooLarge(path)
            digest.update(chunk)
    return digest.hexdigest(), total


def mib_text(max_bytes: int) -> str:
    return f"{max_bytes // MIB} MiB"


def limits(max_files: int, max_bytes: int) -> dict[str, int]:
    return {"max_files": max_files, "max_file_bytes": max_bytes}


def algorithm_note(algorithm: str) -> str | None:
    return LEGACY_NOTE if algorithm in LEGACY else None


# --------------------------------------------------------------------------- targets
def validate_targets(paths: Iterable[str]) -> None:
    """Every PATH must exist and be a regular file or directory, not a symlink."""
    for raw in paths:
        try:
            info = os.lstat(raw)
        except FileNotFoundError:
            raise ValueError(f"path does not exist: {display(raw)}") from None
        except OSError as exc:
            raise ValueError(f"path cannot be inspected: {display(raw)}: {exc.strerror}") from None
        if stat.S_ISLNK(info.st_mode):
            raise ValueError(f"path is a symlink and is not followed: {display(raw)}")
        if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
            raise ValueError(f"path must be a regular file or directory: {display(raw)}")


def hash_targets(paths: list[str], algorithm: str, max_files: int,
                 max_bytes: int) -> dict[str, Any]:
    """Hash every regular file below ``paths`` within the global file budget."""
    files: list[dict[str, Any]] = []
    unreadable: list[dict[str, str]] = []
    stats = WalkStats()
    examined = 0  # files handed out by the walker; this is the --max-files budget
    for raw in paths:
        remaining = max_files - examined
        if remaining == 0:
            # Only report truncation when another file actually exists.
            try:
                more = next(walk(raw, 1, max_bytes, frozenset(), WalkStats()), None)
            except ValueError as exc:
                unreadable.append({"path": display(raw), "reason": str(exc)})
                continue
            if more is not None:
                stats.truncated = True
                break
            continue
        local = WalkStats()
        try:
            is_dir = stat.S_ISDIR(os.lstat(raw).st_mode)
        except OSError as exc:
            unreadable.append({"path": display(raw), "reason": exc.strerror or "vanished"})
            continue
        try:
            for entry in walk(raw, remaining, max_bytes, frozenset(), local):
                examined += 1
                shown = os.path.join(raw, entry.relative) if is_dir else raw
                try:
                    digest, size = hash_file(entry.path, algorithm, max_bytes)
                except FileTooLarge:
                    local.skipped_large += 1
                    continue
                except (OSError, ValueError) as exc:
                    reason = getattr(exc, "strerror", None) or str(exc)
                    unreadable.append({"path": display(shown), "reason": str(reason)})
                    continue
                files.append({"path": display(shown), "raw_path": shown,
                              "size": size, "digest": digest})
        except ValueError as exc:
            unreadable.append({"path": display(raw), "reason": str(exc)})
        for field in ("directories", "skipped_large", "skipped_symlinks",
                      "skipped_special", "skipped_dirs", "unreadable"):
            setattr(stats, field, getattr(stats, field) + getattr(local, field))
        if local.truncated:
            stats.truncated = True
            break
    counts = stats.as_dict()
    counts["files"] = len(files)
    counts["unreadable"] = stats.unreadable + len(unreadable)
    counts["unreadable_unnamed"] = stats.unreadable  # folders below a PATH, counted only
    complete = not (stats.truncated or stats.skipped_large or counts["unreadable"])
    return {
        "tool": TOOL_ID, "schema_version": SCHEMA_VERSION, "mode": "hash",
        "algorithm": algorithm, "algorithm_note": algorithm_note(algorithm),
        "files": files, "unreadable_files": unreadable[:LIST_LIMIT],
        "stats": counts, "truncated": stats.truncated, "complete": complete,
        "limits": limits(max_files, max_bytes),
    }


def public_files(report: dict[str, Any]) -> dict[str, Any]:
    """Drop internal fields before JSON output."""
    out = dict(report)
    out["files"] = [{k: v for k, v in item.items() if k != "raw_path"}
                    for item in report["files"]]
    return out


def hash_warnings(report: Mapping[str, Any]) -> list[str]:
    stats = report["stats"]
    lim = report["limits"]
    lines = []
    if report["truncated"]:
        lines.append(f"WARNING: stopped at the {lim['max_files']}-file limit; "
                     "further files were NOT hashed (raise --max-files or hash a smaller folder).")
    if stats["skipped_large"]:
        lines.append(f"WARNING: {stats['skipped_large']} file(s) larger than "
                     f"{mib_text(lim['max_file_bytes'])} were skipped and NOT hashed.")
    if stats["unreadable"]:
        listed = report["unreadable_files"]
        suffix = ""
        if stats["unreadable"] > len(listed):
            suffix = ("; unreadable folders inside a walk are counted but not named"
                      if stats["unreadable_unnamed"] else "; only the first entries are named")
        lines.append(f"WARNING: {stats['unreadable']} file(s) or folder(s) could not be read"
                     f"{suffix}{':' if listed else ''}")
        for item in listed:
            lines.append(f"  unreadable: {item['path']} ({item['reason']})")
    if stats["skipped_symlinks"]:
        lines.append(f"Note: {stats['skipped_symlinks']} symlink(s) were not followed.")
    if stats["skipped_special"]:
        lines.append(f"Note: {stats['skipped_special']} special file(s) (FIFO, socket, device) "
                     "were skipped.")
    if stats["skipped_dirs"]:
        lines.append(f"Note: {stats['skipped_dirs']} directory loop(s) were skipped.")
    return lines


def render_hash(report: Mapping[str, Any]) -> list[str]:
    algorithm = report["algorithm"]
    lim = report["limits"]
    lines = ["MFORCE / HASH TOOLKIT — OFFLINE"]
    label = f"Algorithm: {algorithm}"
    if report["algorithm_note"]:
        label += f" ({report['algorithm_note']})"
    lines.append(label)
    lines.append(f"Limits: at most {lim['max_files']} files, "
                 f"{mib_text(lim['max_file_bytes'])} per file; symlinks are not followed.")
    rows = [(item["digest"], item["size"], item["path"]) for item in report["files"]]
    if rows:
        lines.extend(render_table([algorithm.upper(), "BYTES", "PATH"], rows, max_col_width=200))
    lines.append(f"Hashed {len(report['files'])} file(s).")
    lines.extend(hash_warnings(report))
    return lines


# --------------------------------------------------------------------- checksum lists
def gnu_escape(name: str) -> tuple[str, bool]:
    if any(char in name for char in "\\\n\r"):
        return name.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r"), True
    return name, False


def gnu_unescape(name: str) -> str | None:
    out = []
    index = 0
    while index < len(name):
        char = name[index]
        if char == "\\":
            if index + 1 >= len(name):
                return None
            nxt = name[index + 1]
            mapped = {"\\": "\\", "n": "\n", "r": "\r"}.get(nxt)
            if mapped is None:
                return None
            out.append(mapped)
            index += 2
            continue
        out.append(char)
        index += 1
    return "".join(out)


def is_printable_name(text: str) -> bool:
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return sanitize(text) == text


def checksum_lines(report: Mapping[str, Any], tag: bool) -> tuple[list[str], list[str]]:
    """Return ``(lines, unsafe_paths)``; unsafe names cannot be written safely."""
    lines, unsafe = [], []
    algorithm = report["algorithm"]
    for item in report["files"]:
        name, escaped = gnu_escape(item["raw_path"])
        if not is_printable_name(name):
            unsafe.append(item["path"])
            continue
        prefix = "\\" if escaped else ""
        if tag:
            lines.append(f"{prefix}{BSD_TAGS[algorithm]} ({name}) = {item['digest']}")
        else:
            lines.append(f"{prefix}{item['digest']}  {name}")
    return lines, unsafe


def infer_from_length(length: int) -> str | None:
    return LENGTH_GUESS.get(length)


def parse_checksum_text(text: str, algorithm: str | None
                        ) -> tuple[list[ChecksumEntry], list[dict[str, Any]]]:
    """Parse GNU (``hex  name`` / ``hex *name``) and BSD (``TAG (name) = hex``) lines."""
    entries: list[ChecksumEntry] = []
    invalid: list[dict[str, Any]] = []
    for number, line in enumerate(text.split("\n"), 1):
        if line.endswith("\r"):
            line = line[:-1]
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        escaped = line.startswith("\\")
        body = line[1:] if escaped else line
        bsd = BSD_LINE.fullmatch(body)
        gnu = None if bsd else GNU_LINE.fullmatch(body)
        if bsd:
            tag_algorithm = TAG_LOOKUP.get(bsd.group("tag").upper())
            if tag_algorithm is None:
                invalid.append({"line": number, "reason": "unsupported algorithm tag"})
                continue
            if algorithm and algorithm != tag_algorithm:
                invalid.append({"line": number,
                                "reason": f"tag {tag_algorithm} conflicts with --algorithm"})
                continue
            chosen, source = tag_algorithm, "tag"
            digest, name = bsd.group("hex"), bsd.group("name")
        elif gnu:
            digest, name = gnu.group("hex"), gnu.group("name")
            if algorithm:
                chosen, source = algorithm, "option"
            else:
                guessed = infer_from_length(len(digest))
                if guessed is None:
                    invalid.append({"line": number,
                                    "reason": "digest length matches no supported algorithm"})
                    continue
                chosen, source = guessed, "length"
        else:
            invalid.append({"line": number, "reason": "not a GNU or BSD checksum line"})
            continue
        if len(digest) != DIGEST_HEX_LENGTH[chosen]:
            invalid.append({"line": number,
                            "reason": f"digest length does not match {chosen}"})
            continue
        if escaped:
            unescaped = gnu_unescape(name)
            if unescaped is None:
                invalid.append({"line": number, "reason": "invalid escape in file name"})
                continue
            name = unescaped
        entries.append(ChecksumEntry(number, name, digest.lower(), chosen, source))
    return entries, invalid


OUTSIDE_REASON = "outside the checksum list's folder (use --allow-outside)"
LINKED_FOLDER_REASON = "a folder in the path is a symlink; not followed"


def inside_path(base: str, name: str) -> str | None:
    """Return ``name`` as a normalized path relative to ``base`` if it stays inside.

    Absolute entries below the list's folder (as ``--checksums /abs/dir`` writes
    them) count as inside. The check is lexical; the caller then opens exactly
    the normalized path, so ``a/../b`` cannot escape through a symlinked ``a``.
    """
    root = os.path.abspath(base)
    target = os.path.normpath(os.path.join(root, name))
    if target == root:
        return None  # the folder itself is not a file entry
    prefix = root if root.endswith(os.sep) else root + os.sep
    if not target.startswith(prefix):
        return None
    return target[len(prefix):]


def parent_problem(start: str, name: str) -> tuple[str, str | None] | None:
    """Check the folders of an entry, below ``start``, without following symlinks.

    Each folder named in the entry itself (not the list's own folder) is
    inspected with ``lstat``; a symlinked folder is refused, a missing one makes
    the entry MISSING. Returns ``None`` when every folder is a real directory.
    """
    current = os.sep if os.path.isabs(name) else start
    parts = [part for part in name.split("/") if part not in ("", ".")]
    for part in parts[:-1]:
        current = os.path.join(current, part)
        try:
            info = os.lstat(current)
        except (FileNotFoundError, NotADirectoryError):
            return "MISSING", None
        except OSError as exc:
            return "UNREADABLE", exc.strerror or "cannot be inspected"
        if stat.S_ISLNK(info.st_mode):
            return "UNREADABLE", LINKED_FOLDER_REASON
        if not stat.S_ISDIR(info.st_mode):
            return "MISSING", None
    return None


def check_entry(entry: ChecksumEntry, base: str, max_bytes: int,
                allow_outside: bool = False) -> tuple[str, str | None]:
    relative = inside_path(base, entry.name)
    if relative is not None:
        problem = parent_problem(base, relative)
        target = os.path.join(base, relative)
    elif allow_outside:
        problem = parent_problem(base, entry.name)
        target = entry.name if os.path.isabs(entry.name) else os.path.join(base, entry.name)
    else:
        # Not even inspected: a downloaded list must not probe files elsewhere.
        return "UNREADABLE", OUTSIDE_REASON
    if problem is not None:
        return problem
    try:
        info = os.lstat(target)
    except (FileNotFoundError, NotADirectoryError):
        return "MISSING", None
    except OSError as exc:
        return "UNREADABLE", exc.strerror or "cannot be inspected"
    if stat.S_ISLNK(info.st_mode):
        return "UNREADABLE", "symlink not followed"
    if stat.S_ISDIR(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return "UNREADABLE", "not a regular file"
    if info.st_size > max_bytes:
        return "UNREADABLE", f"larger than the {mib_text(max_bytes)} limit"
    try:
        actual, _size = hash_file(target, entry.algorithm, max_bytes)
    except FileTooLarge:
        return "UNREADABLE", f"larger than the {mib_text(max_bytes)} limit"
    except ValueError as exc:
        return "UNREADABLE", str(exc)
    except OSError as exc:
        return "UNREADABLE", exc.strerror or "read error"
    if hmac.compare_digest(actual.encode("ascii"), entry.digest.encode("ascii")):
        return "OK", None
    return "MISMATCH", None


def verify_checksums(checksum_file: str, algorithm: str | None, max_files: int,
                     max_bytes: int, allow_outside: bool = False) -> dict[str, Any]:
    try:
        info = os.lstat(checksum_file)
    except FileNotFoundError:
        raise ValueError(f"checksum file does not exist: {display(checksum_file)}") from None
    except OSError as exc:
        raise ValueError(f"checksum file cannot be inspected: {exc.strerror}") from None
    if stat.S_ISLNK(info.st_mode):
        raise ValueError("checksum file is a symlink and is not followed")
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("checksum file must be a regular file")
    try:
        data = read_bytes_limited(checksum_file, CHECKSUM_FILE_MAX_BYTES + 1)
    except OSError as exc:
        raise ValueError(f"checksum file cannot be read: {exc.strerror}") from None
    if len(data) > CHECKSUM_FILE_MAX_BYTES:
        raise ValueError(f"checksum file is larger than {mib_text(CHECKSUM_FILE_MAX_BYTES)}")
    text = data.decode("utf-8", "surrogateescape")
    entries, invalid = parse_checksum_text(text, algorithm)
    if not entries and not invalid:
        raise ValueError("checksum file contains no checksum lines")
    truncated = len(entries) > max_files
    not_checked = max(len(entries) - max_files, 0)
    entries = entries[:max_files]
    base = os.path.dirname(checksum_file) or "."
    results = []
    counts = {status: 0 for status in STATUSES}
    for entry in entries:
        status, reason = check_entry(entry, base, max_bytes, allow_outside)
        counts[status] += 1
        results.append({"line": entry.line, "path": display(entry.name),
                        "algorithm": entry.algorithm, "algorithm_source": entry.source,
                        "status": status, "reason": reason})
    used = sorted({entry.algorithm for entry in entries})
    ambiguous = sorted({AMBIGUOUS_LENGTHS[DIGEST_HEX_LENGTH[entry.algorithm]]
                        for entry in entries if entry.source == "length"
                        and DIGEST_HEX_LENGTH[entry.algorithm] in AMBIGUOUS_LENGTHS})
    ok = (counts["OK"] == len(results) and not invalid and not truncated)
    return {
        "tool": TOOL_ID, "schema_version": SCHEMA_VERSION, "mode": "verify",
        "checksum_file": display(checksum_file), "entries": results, "counts": counts,
        "invalid_lines": invalid[:LIST_LIMIT], "invalid_line_count": len(invalid),
        "algorithms": used, "legacy_algorithms": [name for name in used if name in LEGACY],
        "length_ambiguity": ambiguous, "truncated": truncated,
        "not_checked": not_checked, "all_ok": ok, "allow_outside": allow_outside,
        "limits": limits(max_files, max_bytes),
    }


def render_verify(report: Mapping[str, Any]) -> list[str]:
    lines = ["MFORCE / HASH TOOLKIT — CHECKSUM VERIFICATION (OFFLINE)",
             f"Checksum file: {report['checksum_file']}"]
    rows = [(item["status"], item["algorithm"], item["path"], item["reason"] or "")
            for item in report["entries"]]
    if rows:
        lines.extend(render_table(["STATUS", "ALGORITHM", "PATH", "NOTE"], rows,
                                  max_col_width=200))
    counts = report["counts"]
    lines.append("Summary: " + ", ".join(f"{counts[s]} {s}" for s in STATUSES))
    if report["invalid_line_count"]:
        numbers = ", ".join(str(item["line"]) for item in report["invalid_lines"])
        more = " ..." if report["invalid_line_count"] > len(report["invalid_lines"]) else ""
        lines.append(f"WARNING: {report['invalid_line_count']} line(s) improperly formatted "
                     f"and NOT checked (line {numbers}{more}).")
    if report["truncated"]:
        lines.append(f"WARNING: only the first {report['limits']['max_files']} entries were "
                     f"checked; {report['not_checked']} entries were NOT checked "
                     "(raise --max-files).")
    for name in report["legacy_algorithms"]:
        lines.append(f"Note: {name} is {LEGACY_NOTE}.")
    for name in report["length_ambiguity"]:
        lines.append(f"Note: algorithm inferred from digest length; {name} digests have the "
                     "same length, pass --algorithm for them.")
    outside = sum(1 for item in report["entries"] if item["reason"] == OUTSIDE_REASON)
    if outside:
        lines.append(f"Note: {outside} entr{'y' if outside == 1 else 'ies'} outside the list's "
                     "folder were NOT checked; pass --allow-outside if you trust the list.")
    lines.append("Result: all entries OK." if report["all_ok"]
                 else "Result: verification FAILED or incomplete.")
    return lines


# --------------------------------------------------------------------------- --expect
def expect_digest(path: str, expected: str, algorithm: str | None,
                  max_bytes: int) -> dict[str, Any]:
    cleaned = expected.strip()
    if not HEX_RE.fullmatch(cleaned):
        raise ValueError("--expect must be a hexadecimal digest")
    source = "option"
    if algorithm is None:
        algorithm = infer_from_length(len(cleaned))
        source = "length"
        if algorithm is None:
            raise ValueError(f"cannot infer the algorithm from a {len(cleaned)}-digit digest; "
                             "pass --algorithm")
    elif len(cleaned) != DIGEST_HEX_LENGTH[algorithm]:
        raise ValueError(f"--expect has {len(cleaned)} hex digits but {algorithm} produces "
                         f"{DIGEST_HEX_LENGTH[algorithm]}")
    if not os.path.isfile(path) or os.path.islink(path):
        raise ValueError("--expect needs exactly one regular file")
    try:
        actual, size = hash_file(path, algorithm, max_bytes)
    except FileTooLarge:
        raise ValueError(f"file is larger than the {mib_text(max_bytes)} limit") from None
    except OSError as exc:
        raise ValueError(f"file cannot be read: {exc.strerror}") from None
    match = hmac.compare_digest(actual.encode("ascii"), cleaned.lower().encode("ascii"))
    return {"tool": TOOL_ID, "schema_version": SCHEMA_VERSION, "mode": "expect",
            "path": display(path), "size": size, "algorithm": algorithm,
            "algorithm_source": source, "algorithm_note": algorithm_note(algorithm),
            "digest": actual, "match": match,
            "limits": {"max_file_bytes": max_bytes}}


def render_expect(report: Mapping[str, Any]) -> list[str]:
    label = report["algorithm"]
    if report["algorithm_source"] == "length":
        label += " (inferred from digest length)"
    if report["algorithm_note"]:
        label += f" ({report['algorithm_note']})"
    return ["MFORCE / HASH TOOLKIT — EXPECTED DIGEST (OFFLINE)",
            f"Algorithm: {label}",
            f"{'MATCH' if report['match'] else 'MISMATCH'}  {report['path']}",
            f"Actual digest: {report['digest']}"]


# ------------------------------------------------------------------------------ CLI
def build_cli():
    parser = build_parser(
        "Hash files and folders, verify checksum lists and compare one file with an "
        "expected digest. Offline; symlinks are never followed.", epilog=EPILOG,
        prog="hash_tool.py")
    parser.add_argument("paths", nargs="*", metavar="PATH",
                        help="files or folders to hash")
    parser.add_argument("--algorithm", "-a", choices=ALGORITHMS, default=None,
                        help="hash algorithm (default: sha256; with --verify/--expect "
                             "inferred from a BSD tag or the digest length when omitted)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", metavar="CHECKSUM_FILE",
                      help="verify a GNU or BSD checksum list; paths are relative to its folder")
    parser.add_argument("--allow-outside", action="store_true",
                        help="with --verify: also check entries outside the checksum "
                             "list's folder (refused by default)")
    mode.add_argument("--expect", metavar="HEX",
                      help="compare a single file with this digest (constant-time)")
    mode.add_argument("--checksums", action="store_true",
                      help="print a GNU-format checksum list to stdout that --verify reads back")
    parser.add_argument("--tag", action="store_true",
                        help="with --checksums: write BSD-style lines (SHA256 (path) = hex)")
    parser.add_argument("--max-files", type=bounded_int(1, MAX_FILES_LIMIT),
                        default=DEFAULT_MAX_FILES,
                        help=f"maximum files to hash or entries to verify "
                             f"(default {DEFAULT_MAX_FILES}, at most {MAX_FILES_LIMIT})")
    parser.add_argument("--max-file-mib", type=bounded_int(1, MAX_FILE_MIB_LIMIT),
                        default=DEFAULT_MAX_FILE_MIB,
                        help=f"maximum size per file in MiB (default {DEFAULT_MAX_FILE_MIB}, "
                             f"at most {MAX_FILE_MIB_LIMIT})")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_cli()
    args = parser.parse_args(argv)
    max_bytes = args.max_file_mib * MIB
    try:
        if args.tag and not args.checksums:
            raise ValueError("--tag requires --checksums")
        if args.checksums and args.format == "json":
            raise ValueError("--checksums writes a checksum list; it cannot be combined "
                             "with --json")
        if args.verify is not None:
            if args.paths:
                raise ValueError("--verify takes no PATH arguments")
            report = verify_checksums(args.verify, args.algorithm, args.max_files, max_bytes,
                                      args.allow_outside)
            emit(report, args.format, render_verify)
            return EXIT_OK if report["all_ok"] else EXIT_ISSUES
        if args.allow_outside:
            raise ValueError("--allow-outside requires --verify")
        if not args.paths:
            raise ValueError("give at least one PATH, --verify CHECKSUM_FILE or --help")
        validate_targets(args.paths)
        if args.expect is not None:
            if len(args.paths) != 1:
                raise ValueError("--expect needs exactly one regular file")
            report = expect_digest(args.paths[0], args.expect, args.algorithm, max_bytes)
            emit(report, args.format, render_expect)
            return EXIT_OK if report["match"] else EXIT_ISSUES
        algorithm = args.algorithm or "sha256"
        report = hash_targets(args.paths, algorithm, args.max_files, max_bytes)
    except ValueError as exc:
        return error(exc)
    if args.checksums:
        lines, unsafe = checksum_lines(report, args.tag)
        emit(report, "text", lambda _report: lines)
        notes = hash_warnings(report)
        if report["algorithm_note"]:
            notes.insert(0, f"Note: {algorithm} is {LEGACY_NOTE}.")
        if unsafe:
            notes.append(f"WARNING: {len(unsafe)} file(s) with control characters or "
                         "undecodable bytes in the name were NOT listed:")
            notes.extend(f"  not listed: {name}" for name in unsafe[:LIST_LIMIT])
        for note in notes:
            sys.stderr.write(sanitize(note) + "\n")
        return EXIT_OK if report["complete"] and not unsafe else EXIT_ISSUES
    emit(public_files(report), args.format, render_hash)
    return EXIT_OK if report["complete"] else EXIT_ISSUES


if __name__ == "__main__":
    run_main(main)
