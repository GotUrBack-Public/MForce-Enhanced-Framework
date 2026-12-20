#!/usr/bin/env python3
"""Offline, bounded audit of file and directory permissions below a local root.

The walk never follows symlinks, never reads file contents (except the first
two bytes of world-writable files to recognise a ``#!`` script) and stops after
a configurable number of directory entries. Findings are graded
info < low < medium < high.
"""
from __future__ import annotations

import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.mforce.toolkit import (EXIT_ERROR, EXIT_ISSUES, EXIT_OK, bounded_int,  # noqa: E402
                                build_parser, emit, error, open_regular_file,
                                render_table)

try:  # pwd and grp are missing on some platforms; owner names are then omitted.
    import grp
    import pwd
except ImportError:  # pragma: no cover - depends on the platform
    grp = None  # type: ignore[assignment]
    pwd = None  # type: ignore[assignment]

TOOL = "permission_audit"
SCHEMA_VERSION = 1
DEFAULT_MAX_ENTRIES = 5000
MAX_ENTRIES_LIMIT = 50000
SEVERITIES = ("info", "low", "medium", "high")
RANK = {name: index for index, name in enumerate(SEVERITIES)}

SENSITIVE_NAMES = frozenset({"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", ".netrc",
                             ".pgpass", "credentials.json"})
SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".kdbx", ".ovpn")
SCRIPT_SUFFIXES = (".sh", ".bash", ".zsh", ".ksh", ".py", ".pl", ".rb", ".php", ".js",
                   ".lua", ".tcl", ".awk", ".fish")
SHARED_STORAGE_PREFIXES = ("/sdcard", "/storage/emulated", "/storage/self",
                           "/mnt/sdcard", "/mnt/user")
ANDROID_NOTE = ("Android shared storage (/sdcard, /storage/emulated) is served through a "
                "FUSE layer whose permission bits are synthetic and not meaningful; "
                "audit Termux's private home or other native filesystems instead.")

RULES = {
    "world_writable_file": "regular file is writable by everyone",
    "world_writable_executable": "executable file or script is writable by everyone",
    "world_writable_dir": "directory is writable by everyone without the sticky bit",
    "world_writable_dir_sticky": "directory is writable by everyone; sticky bit is set",
    "group_writable_file": "regular file is writable by its group",
    "setid_file": "file has the setuid and/or setgid bit",
    "sensitive_readable": "sensitive-looking file is readable by group or others",
    "symlink_outside_root": "symlink points outside the audited root (not followed)",
    "unmapped_owner": "owner or group has no account entry",
}


def display(value: object) -> str:
    """Return ``value`` as text without lone surrogates from undecodable names."""
    text = str(value)
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-8", "surrogateescape").decode("utf-8", "backslashreplace")


class OwnerCache:
    """Cache uid/gid lookups; ``available`` is False without pwd/grp."""

    def __init__(self) -> None:
        self.available = pwd is not None and grp is not None
        self._users: dict[int, str | None] = {}
        self._groups: dict[int, str | None] = {}

    def user(self, uid: int) -> str | None:
        if not self.available:
            return None
        if uid not in self._users:
            try:
                self._users[uid] = pwd.getpwuid(uid).pw_name  # type: ignore[union-attr]
            except (KeyError, OverflowError):
                self._users[uid] = None
        return self._users[uid]

    def group(self, gid: int) -> str | None:
        if not self.available:
            return None
        if gid not in self._groups:
            try:
                self._groups[gid] = grp.getgrgid(gid).gr_name  # type: ignore[union-attr]
            except (KeyError, OverflowError):
                self._groups[gid] = None
        return self._groups[gid]


def is_sensitive_name(name: str) -> bool:
    lowered = name.lower()
    return (lowered in SENSITIVE_NAMES or lowered.startswith(".env")
            or lowered.endswith(SENSITIVE_SUFFIXES))


def has_shebang(path: Path) -> bool:
    try:
        with open_regular_file(path) as handle:
            return handle.read(2) == b"#!"
    except (OSError, ValueError):
        return False


def is_executable_or_script(path: Path, name: str, mode: int) -> bool:
    if mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH):
        return True
    if name.lower().endswith(SCRIPT_SUFFIXES):
        return True
    return has_shebang(path)


def lexical_target(link: Path, target: str) -> str:
    base = target if os.path.isabs(target) else os.path.join(os.path.dirname(link), target)
    return os.path.normpath(base)


def inside(path: str, root: str) -> bool:
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def under_shared_storage(path: str) -> bool:
    return any(inside(path, prefix) for prefix in SHARED_STORAGE_PREFIXES)


class Auditor:
    def __init__(self, root: Path, max_entries: int) -> None:
        self.root = root
        self.root_abs = os.path.normpath(os.path.abspath(root))
        self.root_real = os.path.realpath(self.root_abs)
        self.max_entries = max_entries
        self.owners = OwnerCache()
        self.findings: list[dict[str, object]] = []
        self.stats = {"entries_examined": 0, "files": 0, "directories": 0, "symlinks": 0,
                      "special": 0, "unreadable": 0, "truncated": False}

    # -- findings -----------------------------------------------------------------
    def add(self, rule: str, severity: str, relative: str, info: os.stat_result,
            detail: str | None = None, **extra: object) -> None:
        uid, gid = info.st_uid, info.st_gid
        item: dict[str, object] = {
            "rule": rule, "severity": severity, "path": relative,
            "mode_octal": f"{stat.S_IMODE(info.st_mode):04o}",
            "mode_symbolic": stat.filemode(info.st_mode),
            "uid": uid, "gid": gid,
            "owner": self.owners.user(uid), "group": self.owners.group(gid),
            "detail": detail or RULES[rule],
        }
        item.update(extra)
        self.findings.append(item)

    def check(self, path: Path, relative: str, name: str, info: os.stat_result) -> None:
        mode = info.st_mode
        perms = stat.S_IMODE(mode)
        if stat.S_ISLNK(mode):
            self.stats["symlinks"] += 1
            try:
                target = os.readlink(path)
            except OSError:
                self.stats["unreadable"] += 1
                return
            resolved = lexical_target(Path(self.root_abs, relative), target)
            if not (inside(resolved, self.root_abs) or inside(resolved, self.root_real)):
                self.add("symlink_outside_root", "info", relative, info, target=target)
            return
        if stat.S_ISDIR(mode):
            self.stats["directories"] += 1
            if perms & stat.S_IWOTH:
                if perms & stat.S_ISVTX:
                    self.add("world_writable_dir_sticky", "info", relative, info)
                else:
                    self.add("world_writable_dir", "high", relative, info)
        elif stat.S_ISREG(mode):
            self.stats["files"] += 1
            world_writable = bool(perms & stat.S_IWOTH)
            if world_writable:
                if is_executable_or_script(path, name, perms):
                    self.add("world_writable_executable", "high", relative, info)
                else:
                    self.add("world_writable_file", "high", relative, info)
            elif perms & stat.S_IWGRP:
                self.add("group_writable_file", "low", relative, info)
            bits = [label for flag, label in ((stat.S_ISUID, "setuid"), (stat.S_ISGID, "setgid"))
                    if perms & flag]
            if bits:
                detail = f"file has the {'+'.join(bits)} bit"
                if world_writable:
                    detail += " and is writable by everyone"
                self.add("setid_file", "high" if world_writable else "medium", relative, info,
                         detail)
            if is_sensitive_name(name) and perms & (stat.S_IRGRP | stat.S_IROTH):
                readers = [label for flag, label in ((stat.S_IRGRP, "group"),
                                                     (stat.S_IROTH, "others")) if perms & flag]
                self.add("sensitive_readable", "high", relative, info,
                         f"sensitive-looking file is readable by {' and '.join(readers)}")
        else:
            self.stats["special"] += 1
            return
        if self.owners.available:
            missing = []
            if self.owners.user(info.st_uid) is None:
                missing.append(f"uid {info.st_uid}")
            if self.owners.group(info.st_gid) is None:
                missing.append(f"gid {info.st_gid}")
            if missing:
                self.add("unmapped_owner", "low", relative, info,
                         f"no account entry for {' and '.join(missing)}")

    # -- walk ---------------------------------------------------------------------
    def run(self) -> None:
        try:
            info = self.root.lstat()
        except FileNotFoundError:
            raise ValueError(f"target does not exist: {display(self.root)}") from None
        except OSError as exc:
            raise ValueError(f"target cannot be inspected: {display(self.root)}: "
                             f"{exc.strerror}") from None
        if stat.S_ISLNK(info.st_mode):
            raise ValueError(f"target must not be a symlink: {display(self.root)}")
        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            raise ValueError(f"target must be a directory or regular file: {display(self.root)}")
        if stat.S_ISREG(info.st_mode):
            self.check(self.root, self.root.name, self.root.name, info)
            return
        try:
            with os.scandir(self.root):
                pass
        except OSError as exc:
            raise ValueError(f"target directory is not readable: {display(self.root)}: "
                             f"{exc.strerror}") from None
        self.check(self.root, ".", self.root.name, info)
        seen = {(info.st_dev, info.st_ino)}
        pending: list[tuple[Path, str]] = [(self.root, "")]
        while pending:
            directory, prefix = pending.pop()
            try:
                with os.scandir(directory) as iterator:
                    entries = sorted(iterator, key=lambda item: item.name)
            except OSError:
                self.stats["unreadable"] += 1
                continue
            subdirs: list[tuple[Path, str]] = []
            for entry in entries:
                if self.stats["entries_examined"] >= self.max_entries:
                    self.stats["truncated"] = True
                    return
                self.stats["entries_examined"] += 1
                relative = prefix + entry.name
                path = Path(entry.path)
                try:
                    entry_info = entry.stat(follow_symlinks=False)
                except OSError:
                    self.stats["unreadable"] += 1
                    continue
                self.check(path, relative, entry.name, entry_info)
                if stat.S_ISDIR(entry_info.st_mode):
                    key = (entry_info.st_dev, entry_info.st_ino)
                    if key not in seen:
                        seen.add(key)
                        subdirs.append((path, relative + "/"))
            pending.extend(reversed(subdirs))


def audit(root: str, max_entries: int = DEFAULT_MAX_ENTRIES,
          min_severity: str = "low") -> dict[str, object]:
    """Audit ``root`` and return a JSON-ready report."""
    if min_severity not in RANK:
        raise ValueError(f"unknown severity: {min_severity}")
    auditor = Auditor(Path(root).expanduser(), max_entries)
    auditor.run()
    findings = sorted(auditor.findings,
                      key=lambda f: (-RANK[str(f["severity"])], str(f["path"]), str(f["rule"])))
    counts = {name: 0 for name in SEVERITIES}
    for item in findings:
        counts[str(item["severity"])] += 1
    shown = [f for f in findings if RANK[str(f["severity"])] >= RANK[min_severity]]
    warnings = []
    if auditor.stats["truncated"]:
        warnings.append(f"stopped after examining {max_entries} entries (--max-files); "
                        "the rest of the tree was NOT audited")
    if auditor.stats["unreadable"]:
        warnings.append(f"unreadable entries: {auditor.stats['unreadable']}; "
                        "they were NOT audited")
    shared = (under_shared_storage(auditor.root_abs)
              or under_shared_storage(auditor.root_real))
    if shared:
        warnings.append("target is on Android shared storage; permission bits there "
                        "are not meaningful")
    notes = [ANDROID_NOTE, "Symlinks are never followed; their targets are judged "
             "from the link text only."]
    if not auditor.owners.available:
        notes.append("Owner and group names are unavailable on this platform; "
                     "unmapped_owner checks were not run.")
    return {
        "tool": TOOL, "schema_version": SCHEMA_VERSION, "root": root,
        "limits": {"max_files": max_entries},
        "min_severity": min_severity,
        "stats": auditor.stats,
        "counts": counts,
        "reported": len(shown),
        "hidden_below_min_severity": len(findings) - len(shown),
        "findings": shown,
        "complete": not (auditor.stats["truncated"] or auditor.stats["unreadable"]),
        "owner_lookup": auditor.owners.available,
        "shared_storage": shared,
        "warnings": warnings,
        "notes": notes,
    }


def render(report: dict) -> list[str]:
    stats = report["stats"]
    lines = ["MFORCE / FILE PERMISSION AUDIT - OFFLINE",
             f"Root: {display(report['root'])}",
             f"Examined {stats['entries_examined']} of at most {report['limits']['max_files']} "
             f"entries: {stats['files']} files, {stats['directories']} directories, "
             f"{stats['symlinks']} symlinks, {stats['special']} special",
             "Findings: " + ", ".join(f"{name} {report['counts'][name]}"
                                      for name in reversed(SEVERITIES))]
    if report["findings"]:
        rows = []
        for item in report["findings"]:
            owner = item["owner"] if item["owner"] is not None else item["uid"]
            group = item["group"] if item["group"] is not None else item["gid"]
            rows.append([item["severity"], item["rule"],
                         f"{item['mode_octal']} {item['mode_symbolic']}",
                         display(f"{owner}:{group}"), display(item["path"])])
        lines.append("")
        lines.extend(render_table(["Severity", "Rule", "Mode", "Owner", "Path"], rows, 80))
        lines.append("")
        lines.append("Details:")
        for item in report["findings"]:
            text = f"  {display(item['path'])}: {item['detail']}"
            if "target" in item:
                text += f" -> {display(item['target'])}"
            lines.append(text)
    else:
        lines.append(f"No findings at or above '{report['min_severity']}'.")
    if report["hidden_below_min_severity"]:
        lines.append(f"{report['hidden_below_min_severity']} finding(s) below "
                     f"'{report['min_severity']}' hidden (use --min-severity info to show).")
    for warning in report["warnings"]:
        lines.append(f"WARNING: {warning}")
    for note in report["notes"]:
        lines.append(f"Note: {note}")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = build_parser(
        "Audit local file and directory permissions without following symlinks.",
        "Examples:\n"
        "  permission_audit.py ~/project\n"
        "  permission_audit.py ~/project --min-severity info --max-files 20000 --json",
        prog="permission_audit.py")
    parser.add_argument("root", help="local directory (or single file) to audit")
    parser.add_argument("--max-files", type=bounded_int(1, MAX_ENTRIES_LIMIT),
                        default=DEFAULT_MAX_ENTRIES, metavar="N",
                        help=f"maximum directory entries examined, 1..{MAX_ENTRIES_LIMIT} "
                             f"(default {DEFAULT_MAX_ENTRIES})")
    parser.add_argument("--min-severity", choices=SEVERITIES, default="low",
                        help="lowest severity to report and to count for exit code 1 "
                             "(default low)")

    def usage_error(message: str) -> None:
        parser.print_usage(sys.stderr)
        error(message)
        raise SystemExit(EXIT_ERROR)

    parser.error = usage_error  # type: ignore[method-assign]
    args = parser.parse_args(argv)
    try:
        report = audit(args.root, args.max_files, args.min_severity)
    except (ValueError, OSError) as exc:
        return error(exc)
    emit(report, args.format, render)
    return EXIT_ISSUES if report["reported"] else EXIT_OK


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except BrokenPipeError:
        raise SystemExit(EXIT_ERROR) from None
