#!/usr/bin/env python3
"""Offline file integrity baseline: record SHA-256 hashes, then compare a tree.

Subcommands:
  create ROOT --output BASELINE.json [--force] [--include-mtime]
         [--max-files N] [--max-file-mib N]
  compare ROOT --baseline BASELINE.json
  show BASELINE.json [--list]

The walk never follows symlinks and is bounded; files skipped because of a
limit are always listed. The baseline file itself is excluded when it lies
inside ROOT. File contents are hashed, never printed or stored.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.mforce.toolkit import (EXIT_ERROR, EXIT_ISSUES, EXIT_OK, WalkStats,  # noqa: E402
                                bounded_int, build_parser, emit, error, open_regular_file,
                                read_bytes_limited, render_table, to_json, walk)

TOOL = "integrity_baseline"
FORMAT = "mforce-integrity-baseline"
FORMAT_VERSION = 1
MIB = 1024 * 1024
DEFAULT_MAX_FILES = 10000
MAX_FILES_LIMIT = 100000
DEFAULT_MAX_FILE_MIB = 512
MAX_FILE_MIB_LIMIT = 4096
MAX_ENTRIES = 200000
MAX_BASELINE_BYTES = 128 * MIB
CHUNK = MIB
LIST_PREVIEW = 20

TOP_KEYS = {"format", "format_version", "tool", "created_utc", "root", "include_mtime",
            "limits", "counts", "skipped", "files"}
LIMIT_KEYS = {"max_files", "max_file_bytes", "max_entries"}
COUNT_KEYS = {"files", "total_bytes", "skipped_large", "unreadable", "skipped_symlinks",
              "skipped_special", "truncated"}
SKIPPED_KEYS = {"large", "unreadable"}
SHA256 = re.compile(r"[0-9a-f]{64}")
MODE = re.compile(r"[0-7]{4}")
TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


class BaselineError(ValueError):
    """The baseline file is missing, malformed or of an unsupported version."""


def display(value: object) -> str:
    """Return ``value`` as text without lone surrogates from undecodable names."""
    text = str(value)
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")


def is_int(value: object, minimum: int = 0) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


# -- scanning ------------------------------------------------------------------------
def excluded_relative(root: Path, other: Path) -> str | None:
    """Return ``other`` relative to ``root`` (``/`` separators) when it lies inside."""
    try:
        root_real = os.path.realpath(root)
        other_real = os.path.join(os.path.realpath(other.parent), other.name)
    except OSError:
        return None
    relative = os.path.relpath(other_real, root_real)
    if relative == os.curdir or relative == os.pardir or relative.startswith(os.pardir + os.sep):
        return None
    return Path(relative).as_posix()


def hash_file(path: Path, max_bytes: int) -> tuple[str, int, os.stat_result] | None:
    """Return ``(sha256, size, stat)`` or ``None`` when the file exceeds ``max_bytes``."""
    digest = hashlib.sha256()
    size = 0
    with open_regular_file(path) as handle:
        info = os.fstat(handle.fileno())
        while True:
            chunk = handle.read(CHUNK)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                return None
            digest.update(chunk)
    return digest.hexdigest(), size, info


def scan(root: Path, max_files: int, max_file_bytes: int, include_mtime: bool,
         exclude: str | None) -> dict[str, object]:
    """Hash every regular file below ``root`` within the limits."""
    try:
        info = root.lstat()
    except FileNotFoundError:
        raise ValueError(f"root does not exist: {display(root)}") from None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"root must be a directory and not a symlink: {display(root)}")
    stats = WalkStats()
    files: dict[str, dict[str, object]] = {}
    large: dict[str, int] = {}
    unreadable: list[str] = []
    total = 0
    # Large files are yielded too (huge per-file bound) so they can be listed by name.
    for entry in walk(root, max_files=max_files, max_bytes_per_file=2 ** 62,
                      skip_dirs=frozenset(), stats=stats, max_entries=MAX_ENTRIES):
        if entry.relative == exclude:
            continue
        if entry.size > max_file_bytes:
            large[entry.relative] = entry.size
            continue
        try:
            result = hash_file(entry.path, max_file_bytes)
        except (OSError, ValueError):
            unreadable.append(entry.relative)
            continue
        if result is None:
            large[entry.relative] = max_file_bytes + 1
            continue
        digest, size, file_info = result
        record: dict[str, object] = {"sha256": digest, "size": size,
                                     "mode": f"{stat.S_IMODE(file_info.st_mode):04o}"}
        if include_mtime:
            record["mtime_ns"] = file_info.st_mtime_ns
        files[entry.relative] = record
        total += size
    return {"files": files, "large": large, "unreadable": sorted(unreadable),
            "total_bytes": total, "unreadable_entries": stats.unreadable,
            "skipped_symlinks": stats.skipped_symlinks,
            "skipped_special": stats.skipped_special, "truncated": stats.truncated}


# -- create --------------------------------------------------------------------------
def build_baseline(root_arg: str, max_files: int, max_file_bytes: int, include_mtime: bool,
                   output: Path) -> dict[str, object]:
    root = Path(root_arg).expanduser()
    result = scan(root, max_files, max_file_bytes, include_mtime,
                  excluded_relative(root, output))
    files = result["files"]
    return {
        "format": FORMAT, "format_version": FORMAT_VERSION, "tool": TOOL,
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "root": root_arg, "include_mtime": include_mtime,
        "limits": {"max_files": max_files, "max_file_bytes": max_file_bytes,
                   "max_entries": MAX_ENTRIES},
        "counts": {"files": len(files), "total_bytes": result["total_bytes"],
                   "skipped_large": len(result["large"]),
                   "unreadable": len(result["unreadable"]) + result["unreadable_entries"],
                   "skipped_symlinks": result["skipped_symlinks"],
                   "skipped_special": result["skipped_special"],
                   "truncated": result["truncated"]},
        "skipped": {"large": sorted(result["large"]), "unreadable": result["unreadable"]},
        "files": files,
    }


def write_atomic(output: Path, text: str, force: bool) -> None:
    """Write ``text`` to ``output`` via a 0600 temp file and ``os.replace``."""
    if os.path.lexists(output):
        if not force:
            raise ValueError(f"output already exists (use --force to replace): {display(output)}")
        if output.is_dir() and not output.is_symlink():
            raise ValueError(f"output is a directory: {display(output)}")
    parent = output.parent if str(output.parent) else Path(os.curdir)
    if not parent.is_dir():
        raise ValueError(f"output directory does not exist: {display(parent)}")
    descriptor, temp_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp",
                                             dir=parent)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, output)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def command_create(args: argparse.Namespace) -> int:
    output = Path(args.output).expanduser()
    if os.path.lexists(output) and not args.force:
        return error(f"output already exists (use --force to replace): {display(output)}")
    baseline = build_baseline(args.root, args.max_files, args.max_file_mib * MIB,
                              args.include_mtime, output)
    write_atomic(output, to_json(baseline) + "\n", args.force)
    report = {"action": "create", "output": args.output, "root": args.root,
              "created_utc": baseline["created_utc"], "include_mtime": args.include_mtime,
              "limits": baseline["limits"], "counts": baseline["counts"],
              "skipped": baseline["skipped"],
              "complete": is_complete(baseline["counts"])}
    emit(report, args.format, render_create)
    return EXIT_OK


def is_complete(counts: dict) -> bool:
    return not (counts["skipped_large"] or counts["unreadable"] or counts["truncated"])


def more(names: list[str]) -> list[str]:
    hidden = len(names) - LIST_PREVIEW
    return [f"  ... and {hidden} more (see --json for the full list)"] if hidden > 0 else []


def limit_warnings(counts: dict, limits: dict, skipped: dict, label: str) -> list[str]:
    lines = []
    if counts["truncated"]:
        lines.append(f"WARNING: {label} walk stopped at the limit of {limits['max_files']} "
                     f"files / {limits['max_entries']} entries; later files were NOT recorded.")
    if counts["skipped_large"]:
        lines.append(f"WARNING: {counts['skipped_large']} file(s) over "
                     f"{limits['max_file_bytes']} bytes were NOT hashed:")
        lines.extend(f"  large: {display(name)}" for name in skipped["large"][:LIST_PREVIEW])
        lines.extend(more(skipped["large"]))
    if counts["unreadable"]:
        listed = skipped["unreadable"]
        suffix = "" if len(listed) == counts["unreadable"] else (
            "; unreadable folders are counted but not named")
        lines.append(f"WARNING: {counts['unreadable']} file(s) or folder(s) could not be read"
                     f"{suffix}{':' if listed else ''}")
        lines.extend(f"  unreadable: {display(name)}" for name in listed[:LIST_PREVIEW])
        lines.extend(more(listed))
    return lines


def render_create(report: dict) -> list[str]:
    counts = report["counts"]
    lines = ["MFORCE / INTEGRITY BASELINE - CREATE (OFFLINE)",
             f"Root: {display(report['root'])}",
             f"Baseline written: {display(report['output'])} (mode 0600)",
             f"Recorded {counts['files']} files, {counts['total_bytes']} bytes; "
             f"mtime {'recorded' if report['include_mtime'] else 'not recorded'}",
             f"Limits: {report['limits']['max_files']} files, "
             f"{report['limits']['max_file_bytes']} bytes per file; symlinks are not followed "
             f"({counts['skipped_symlinks']} skipped)"]
    lines.extend(limit_warnings(counts, report["limits"], report["skipped"], "baseline"))
    return lines


# -- load and validate ---------------------------------------------------------------
def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise BaselineError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _valid_relative(name: object) -> bool:
    if not isinstance(name, str) or not name or "\x00" in name or name.startswith("/"):
        return False
    return all(part not in ("", ".", "..") for part in name.split("/"))


def _exact_keys(value: object, keys: set[str], where: str) -> dict:
    if not isinstance(value, dict):
        raise BaselineError(f"{where} must be an object")
    missing, extra = keys - set(value), set(value) - keys
    if missing:
        raise BaselineError(f"{where} is missing {', '.join(sorted(missing))}")
    if extra:
        raise BaselineError(f"{where} has unknown key(s) {', '.join(sorted(extra))}")
    return value


def validate(data: object) -> dict:
    """Check the structure strictly; raise ``BaselineError`` with a readable reason."""
    if not isinstance(data, dict):
        raise BaselineError("top level must be an object")
    if data.get("format") != FORMAT:
        raise BaselineError(f"not an MForce integrity baseline (format must be {FORMAT!r})")
    version = data.get("format_version")
    if version != FORMAT_VERSION or isinstance(version, bool):
        raise BaselineError(f"unsupported format_version {version!r}; "
                            f"this tool reads version {FORMAT_VERSION}")
    _exact_keys(data, TOP_KEYS, "baseline")
    if data["tool"] != TOOL:
        raise BaselineError(f"tool must be {TOOL!r}")
    if not isinstance(data["created_utc"], str) or not TIMESTAMP.fullmatch(data["created_utc"]):
        raise BaselineError("created_utc must look like YYYY-MM-DDTHH:MM:SSZ")
    if not isinstance(data["root"], str) or not data["root"]:
        raise BaselineError("root must be a non-empty string")
    if not isinstance(data["include_mtime"], bool):
        raise BaselineError("include_mtime must be true or false")
    limits = _exact_keys(data["limits"], LIMIT_KEYS, "limits")
    if not (is_int(limits["max_files"], 1) and limits["max_files"] <= MAX_FILES_LIMIT
            and is_int(limits["max_file_bytes"], 1)
            and limits["max_file_bytes"] <= MAX_FILE_MIB_LIMIT * MIB
            and is_int(limits["max_entries"], 1) and limits["max_entries"] <= MAX_ENTRIES):
        raise BaselineError("limits contain an invalid value")
    counts = _exact_keys(data["counts"], COUNT_KEYS, "counts")
    for key in COUNT_KEYS - {"truncated"}:
        if not is_int(counts[key]):
            raise BaselineError(f"counts.{key} must be a non-negative integer")
    if not isinstance(counts["truncated"], bool):
        raise BaselineError("counts.truncated must be true or false")
    skipped = _exact_keys(data["skipped"], SKIPPED_KEYS, "skipped")
    for key in SKIPPED_KEYS:
        if not isinstance(skipped[key], list) or not all(map(_valid_relative, skipped[key])):
            raise BaselineError(f"skipped.{key} must be a list of relative paths")
    if len(skipped["large"]) != counts["skipped_large"]:
        raise BaselineError("counts.skipped_large does not match skipped.large")
    if len(skipped["unreadable"]) > counts["unreadable"]:
        raise BaselineError("counts.unreadable is smaller than skipped.unreadable")
    files = data["files"]
    if not isinstance(files, dict):
        raise BaselineError("files must be an object")
    if len(files) != counts["files"]:
        raise BaselineError("counts.files does not match the number of file records")
    if len(files) > limits["max_files"]:
        raise BaselineError("more file records than limits.max_files")
    record_keys = {"sha256", "size", "mode"} | ({"mtime_ns"} if data["include_mtime"] else set())
    total = 0
    for name, record in files.items():
        if not _valid_relative(name):
            raise BaselineError(f"invalid relative path in files: {display(name)!r}")
        where = f"files[{display(name)!r}]"
        _exact_keys(record, record_keys, where)
        if not isinstance(record["sha256"], str) or not SHA256.fullmatch(record["sha256"]):
            raise BaselineError(f"{where}.sha256 must be 64 lowercase hex digits")
        if not is_int(record["size"]) or record["size"] > limits["max_file_bytes"]:
            raise BaselineError(f"{where}.size is invalid")
        if not isinstance(record["mode"], str) or not MODE.fullmatch(record["mode"]):
            raise BaselineError(f"{where}.mode must be four octal digits")
        if data["include_mtime"] and not is_int(record["mtime_ns"]):
            raise BaselineError(f"{where}.mtime_ns must be a non-negative integer")
        total += record["size"]
    if total != counts["total_bytes"]:
        raise BaselineError("counts.total_bytes does not match the file records")
    return data


def load_baseline(path: Path) -> dict:
    try:
        raw = read_bytes_limited(path, MAX_BASELINE_BYTES + 1)
    except FileNotFoundError:
        raise BaselineError(f"baseline not found: {display(path)}") from None
    except (OSError, ValueError) as exc:
        raise BaselineError(f"baseline cannot be read: {display(path)}: {exc}") from None
    if len(raw) > MAX_BASELINE_BYTES:
        raise BaselineError(f"baseline is larger than {MAX_BASELINE_BYTES} bytes")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except UnicodeDecodeError:
        raise BaselineError("baseline is not UTF-8 text") from None
    except (json.JSONDecodeError, RecursionError) as exc:
        raise BaselineError(f"baseline is not valid JSON: {exc}") from None
    try:
        return validate(data)
    except BaselineError as exc:
        raise BaselineError(f"malformed baseline {display(path)}: {exc}") from None


# -- compare -------------------------------------------------------------------------
def blocked_by_unreadable_folder(root: Path, relative: str) -> bool:
    """Return True when a folder on the way to ``relative`` exists but cannot be listed.

    Ancestors are checked from the top with ``lstat``; the check stops at the first
    component that is missing, a symlink or not a directory, so no link is followed.
    """
    current = root
    for part in relative.split("/")[:-1]:
        current = current / part
        try:
            info = current.lstat()
        except OSError:
            return False
        if not stat.S_ISDIR(info.st_mode):
            return False
        try:
            with os.scandir(current):
                pass
        except OSError:
            return True
    return False


def compare(root_arg: str, baseline_path: Path) -> dict[str, object]:
    baseline = load_baseline(baseline_path)
    root = Path(root_arg).expanduser()
    limits = baseline["limits"]
    current = scan(root, limits["max_files"], limits["max_file_bytes"],
                   baseline["include_mtime"], excluded_relative(root, baseline_path))
    old, new = baseline["files"], current["files"]
    old_skipped = set(baseline["skipped"]["large"]) | set(baseline["skipped"]["unreadable"])
    now_large, now_unreadable = current["large"], set(current["unreadable"])
    added, removed, modified, mode_changed, mtime_changed, unverified = [], [], [], [], [], []
    for name in sorted(set(old) | set(new) | set(now_large) | now_unreadable):
        before, after = old.get(name), new.get(name)
        if before is None:
            if name in old_skipped:
                continue  # the baseline could not verify it either; noted separately
            if after is not None or name in now_large:
                added.append(name)
            elif name in now_unreadable:
                # A new file the auditor cannot read must not pass as "no differences".
                unverified.append({"path": name, "reason": "new, unreadable"})
            continue
        if after is None:
            if name in now_large:
                modified.append({"path": name, "reasons": ["size"],
                                 "old_size": before["size"], "new_size": now_large[name],
                                 "note": "now larger than the per-file limit; not hashed"})
            elif name in now_unreadable:
                unverified.append({"path": name, "reason": "unreadable"})
            elif current["truncated"]:
                unverified.append({"path": name, "reason": "walk limit reached"})
            elif current["unreadable_entries"] and blocked_by_unreadable_folder(root, name):
                unverified.append({"path": name, "reason": "folder unreadable"})
            else:
                removed.append(name)
            continue
        reasons = [key for key in ("size", "sha256") if before[key] != after[key]]
        if reasons:
            modified.append({"path": name, "reasons": reasons,
                             "old_size": before["size"], "new_size": after["size"]})
        if before["mode"] != after["mode"]:
            mode_changed.append({"path": name, "old_mode": before["mode"],
                                 "new_mode": after["mode"]})
        if baseline["include_mtime"] and before["mtime_ns"] != after["mtime_ns"]:
            mtime_changed.append({"path": name, "old_mtime_ns": before["mtime_ns"],
                                  "new_mtime_ns": after["mtime_ns"]})
    counts = {"files_checked": len(new), "added": len(added), "removed": len(removed),
              "modified": len(modified), "mode_changed": len(mode_changed),
              "mtime_changed": len(mtime_changed), "unverified": len(unverified),
              "skipped_large": len(now_large),
              "unreadable": len(now_unreadable) + current["unreadable_entries"],
              "skipped_symlinks": current["skipped_symlinks"],
              "skipped_special": current["skipped_special"],
              "truncated": current["truncated"]}
    differences = sum(counts[key] for key in ("added", "removed", "modified", "mode_changed",
                                              "mtime_changed", "unverified"))
    # Unreadable files or folders, or a truncated walk, may hide new files: such a
    # comparison cannot confirm that the tree matches the baseline.
    unconfirmed = bool(counts["unreadable"] or counts["truncated"])
    return {
        "action": "compare", "root": root_arg, "baseline": str(baseline_path),
        "baseline_root": baseline["root"], "baseline_created_utc": baseline["created_utc"],
        "mtime_compared": baseline["include_mtime"], "limits": limits,
        "added": added, "removed": removed, "modified": modified,
        "mode_changed": mode_changed, "mtime_changed": mtime_changed,
        "unverified": unverified,
        "skipped": {"large": sorted(now_large), "unreadable": sorted(now_unreadable),
                    "baseline_large": baseline["skipped"]["large"],
                    "baseline_unreadable": baseline["skipped"]["unreadable"]},
        "counts": counts, "differences": differences,
        "complete": not (counts["skipped_large"] or counts["unreadable"]
                         or counts["truncated"]),
        "matches_baseline": not (differences or unconfirmed),
    }


def render_compare(report: dict) -> list[str]:
    counts = report["counts"]
    lines = ["MFORCE / INTEGRITY BASELINE - COMPARE (OFFLINE)",
             f"Root: {display(report['root'])}",
             f"Baseline: {display(report['baseline'])} (created {report['baseline_created_utc']}, "
             f"root {display(report['baseline_root'])})",
             f"Checked {counts['files_checked']} files; mtime "
             f"{'compared' if report['mtime_compared'] else 'not recorded, not compared'}",
             f"Added {counts['added']}, removed {counts['removed']}, modified "
             f"{counts['modified']}, mode changed {counts['mode_changed']}, mtime changed "
             f"{counts['mtime_changed']}, unverified {counts['unverified']}"]
    rows = [["added", name, ""] for name in report["added"]]
    rows += [["removed", name, ""] for name in report["removed"]]
    rows += [["modified", item["path"],
              ",".join(item["reasons"]) + f" ({item['old_size']} -> {item['new_size']} bytes)"]
             for item in report["modified"]]
    rows += [["mode", item["path"], f"{item['old_mode']} -> {item['new_mode']}"]
             for item in report["mode_changed"]]
    rows += [["mtime", item["path"], "modification time differs"]
             for item in report["mtime_changed"]]
    rows += [["unverified", item["path"], item["reason"]] for item in report["unverified"]]
    if rows:
        lines.append("")
        lines.extend(render_table(["Change", "Path", "Detail"],
                                  [[kind, display(path), detail] for kind, path, detail in rows],
                                  max_col_width=80))
    elif report["matches_baseline"]:
        lines.append("No differences from the baseline.")
    else:
        lines.append("No differences found in the files that could be read, but the "
                     "comparison is incomplete: files in unreadable folders or past the "
                     "walk limit were not checked (see the warnings below).")
    limits = report["limits"]
    lines.extend(limit_warnings(counts, limits, report["skipped"], "current"))
    if report["skipped"]["baseline_large"] or report["skipped"]["baseline_unreadable"]:
        lines.append(f"Note: the baseline itself skipped "
                     f"{len(report['skipped']['baseline_large'])} large and "
                     f"{len(report['skipped']['baseline_unreadable'])} unreadable file(s); "
                     "those paths were not verified.")
    return lines


def command_compare(args: argparse.Namespace) -> int:
    report = compare(args.root, Path(args.baseline).expanduser())
    emit(report, args.format, render_compare)
    return EXIT_OK if report["matches_baseline"] else EXIT_ISSUES


# -- show ----------------------------------------------------------------------------
def command_show(args: argparse.Namespace) -> int:
    baseline = load_baseline(Path(args.baseline).expanduser())
    report = {"action": "show", "baseline": args.baseline,
              "format_version": baseline["format_version"], "tool": baseline["tool"],
              "created_utc": baseline["created_utc"], "root": baseline["root"],
              "include_mtime": baseline["include_mtime"], "limits": baseline["limits"],
              "counts": baseline["counts"], "skipped": baseline["skipped"],
              "complete": is_complete(baseline["counts"])}
    if args.list:
        report["files"] = [{"path": name, **record}
                           for name, record in sorted(baseline["files"].items())]
    emit(report, args.format, render_show)
    return EXIT_OK


def render_show(report: dict) -> list[str]:
    counts, limits = report["counts"], report["limits"]
    lines = ["MFORCE / INTEGRITY BASELINE - SHOW",
             f"Baseline: {display(report['baseline'])}",
             f"Format version {report['format_version']}, created {report['created_utc']}",
             f"Root as given: {display(report['root'])}",
             f"Files: {counts['files']}, total {counts['total_bytes']} bytes; mtime "
             f"{'recorded' if report['include_mtime'] else 'not recorded'}",
             f"Limits: {limits['max_files']} files, {limits['max_file_bytes']} bytes per file, "
             f"{limits['max_entries']} entries"]
    lines.extend(limit_warnings(counts, limits, report["skipped"], "baseline"))
    if "files" in report:
        lines.append("")
        lines.extend(render_table(["Mode", "Size", "SHA-256", "Path"],
                                  [[item["mode"], item["size"], item["sha256"],
                                    display(item["path"])] for item in report["files"]],
                                  max_col_width=80))
    return lines


# -- command line --------------------------------------------------------------------
def _install_error(parser: argparse.ArgumentParser) -> None:
    def fail(message: str) -> None:
        parser.print_usage(sys.stderr)
        error(message)
        raise SystemExit(EXIT_ERROR)
    parser.error = fail  # type: ignore[method-assign]


def _add_format(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--format", choices=("text", "json"), default=argparse.SUPPRESS,
                       help="output format (default: text)")
    group.add_argument("--json", action="store_const", const="json", dest="format",
                       default=argparse.SUPPRESS, help="alias for --format json")


def make_parser() -> argparse.ArgumentParser:
    parser = build_parser(
        "Record and verify SHA-256 integrity baselines of local directory trees.",
        "Examples:\n"
        "  integrity_baseline.py create ./site --output ~/site-baseline.json\n"
        "  integrity_baseline.py compare ./site --baseline ~/site-baseline.json\n"
        "  integrity_baseline.py show ~/site-baseline.json --list",
        prog="integrity_baseline.py")
    _install_error(parser)
    commands = parser.add_subparsers(dest="command", metavar="COMMAND",
                                     parser_class=argparse.ArgumentParser)
    commands.required = True
    create = commands.add_parser("create", help="hash a tree and write a baseline file")
    create.add_argument("root", help="local directory to record")
    create.add_argument("--output", "-o", required=True, help="baseline JSON file to write")
    create.add_argument("--force", action="store_true", help="replace an existing output file")
    create.add_argument("--include-mtime", action="store_true",
                        help="also record modification times (compared later)")
    create.add_argument("--max-files", type=bounded_int(1, MAX_FILES_LIMIT),
                        default=DEFAULT_MAX_FILES, metavar="N",
                        help=f"maximum files examined, 1..{MAX_FILES_LIMIT} "
                             f"(default {DEFAULT_MAX_FILES})")
    create.add_argument("--max-file-mib", type=bounded_int(1, MAX_FILE_MIB_LIMIT),
                        default=DEFAULT_MAX_FILE_MIB, metavar="MIB",
                        help=f"largest file hashed in MiB, 1..{MAX_FILE_MIB_LIMIT} "
                             f"(default {DEFAULT_MAX_FILE_MIB})")
    compare_parser = commands.add_parser("compare", help="compare a tree with a baseline")
    compare_parser.add_argument("root", help="local directory to verify")
    compare_parser.add_argument("--baseline", "-b", required=True, help="baseline JSON file")
    show = commands.add_parser("show", help="summarize a baseline file")
    show.add_argument("baseline", help="baseline JSON file")
    show.add_argument("--list", action="store_true", help="list every recorded file")
    for sub in (create, compare_parser, show):
        _add_format(sub)
        _install_error(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    if getattr(args, "format", None) is None:
        args.format = "text"
    handlers = {"create": command_create, "compare": command_compare, "show": command_show}
    try:
        return handlers[args.command](args)
    except (ValueError, OSError) as exc:
        return error(exc)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except BrokenPipeError:
        raise SystemExit(EXIT_ERROR) from None
