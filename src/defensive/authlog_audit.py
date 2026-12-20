#!/usr/bin/env python3
"""Offline analysis of authentication logs (sshd, sudo, su).

Reads syslog files (classic "Mon DD HH:MM:SS" or ISO timestamps), journalctl
JSON lines and journalctl export format, plain or gzip-compressed. Only
aggregated counts are reported: unparsed lines are counted, never printed, and
sudo command lines are never stored or printed because they may contain
secrets. IP addresses are never resolved and nothing is sent anywhere.

Classic syslog lines carry no year: the year of the log file's modification
time is assumed, and a date that would lie more than one day after that time
is moved to the previous year (logs that span New Year).

Exit codes: 0 = no medium or higher finding; 1 = brute-force candidates or a
successful login after failures were found; 2 = usage error or unreadable input.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import gzip
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.mforce.toolkit import (EXIT_ISSUES, EXIT_OK, bounded_int, build_parser,  # noqa: E402
                                emit, error, open_regular_file, render_table,
                                run_main)

DEFAULT_LOGS = ("/var/log/auth.log", "/var/log/secure")
MAX_FILES = 20
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_LINES = 2_000_000
MAX_LINE_BYTES = 16 * 1024
MAX_DISTINCT = 100_000
MAX_ACCEPTED_TRACKED = 100_000
MAX_NAME_LENGTH = 128
OTHER = "(other)"
PRIVACY_NOTICE = ("Authentication logs contain personal data (IP addresses and user names). "
                  "This report shows aggregated counts only; handle and share it accordingly.")
MONTHS = {name: index for index, name in enumerate(
    ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}

TAG = r"(?P<tag>[^\s\[:]+)(?:\[\d+\])?:[ ]?(?P<msg>.*)"
SYSLOG_RE = re.compile(r"(?P<mon>[A-Z][a-z]{2}) +(?P<day>\d{1,2}) (?P<h>\d{2}):(?P<m>\d{2})"
                       r":(?P<s>\d{2})(?:\.\d+)? +\S+ +" + TAG)
ISO_RE = re.compile(r"(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d{1,9})?"
                    r"(?:Z|[+-]\d{2}:?\d{2})?) +\S+ +" + TAG)
REPEATED_RE = re.compile(r"message repeated (?P<n>\d{1,9}) times: \[ ?(?P<msg>.*?) ?\]$")

FAILED_RE = re.compile(r"Failed (?P<method>\S+) for (?P<invalid>invalid user )?(?P<user>.*?) "
                       r"from (?P<ip>\S+) port \d+")
ACCEPTED_RE = re.compile(r"Accepted (?P<method>\S+) for (?P<user>.*?) from (?P<ip>\S+) port \d+")
INVALID_RE = re.compile(r"Invalid user (?P<user>.*?) from (?P<ip>\S+?)(?: port \d+)?\s*$")
CLOSED_RE = re.compile(r"(?:Connection closed by|Disconnected from) (?:authenticating|invalid) "
                       r"user (?P<user>.*?) (?P<ip>\S+) port \d+")
MAXAUTH_RE = re.compile(r"maximum authentication attempts exceeded for (?:invalid user )?"
                        r"(?P<user>.*?) from (?P<ip>\S+) port \d+")
PAM_FAIL_RE = re.compile(r"pam_unix\((?P<service>[^:)]+):auth\): authentication failure")
SUDO_FAIL_RE = re.compile(r"^\s*(?P<user>\S+) : (?:(?P<n>\d{1,9}) incorrect password attempts?"
                          r"|incorrect password attempt)")
SUDO_DENIED_RE = re.compile(r"^\s*(?P<user>\S+) : (?:command not allowed|user NOT in sudoers"
                            r"|user NOT authorized on host)")
SUDO_COMMAND_RE = re.compile(r"^\s*(?P<user>\S+) : .*\bCOMMAND=")
SU_PAM_SESSION_RE = re.compile(r"pam_unix\(su(?:-l)?:session\): session opened for user \S+? "
                               r"by (?P<user>\S*)")
SU_OK_RE = re.compile(r"^(?:Successful su for \S+ by (?P<user>\S+)"
                      r"|\(to \S+\) (?P<user2>\S+) on )")
SU_FAIL_RE = re.compile(r"^FAILED (?:SU|su) (?:\(to \S+\) (?P<user>\S+)|for \S+ by (?P<user2>\S+))")

FAILED_TYPES = {"password": "failed_password", "publickey": "failed_publickey",
                "keyboard-interactive/pam": "failed_keyboard_interactive",
                "keyboard-interactive": "failed_keyboard_interactive"}
ACCEPTED_TYPES = {"password": "accepted_password", "publickey": "accepted_publickey",
                  "keyboard-interactive/pam": "accepted_keyboard_interactive",
                  "keyboard-interactive": "accepted_keyboard_interactive"}
PRIVILEGE_FIELDS = ("sudo_commands", "sudo_auth_failures", "sudo_denied", "su_sessions",
                    "su_failures")


@dataclass
class SourceStats:
    failed: int = 0
    failed_invalid: int = 0
    invalid_user: int = 0
    accepted: int = 0

    @property
    def failures(self) -> int:
        # "Invalid user" lines without a matching "Failed ... for invalid user"
        # line (e.g. key-only probes) still count as one failed attempt each.
        return self.failed + max(0, self.invalid_user - self.failed_invalid)


@dataclass
class Analysis:
    since: datetime | None
    until: datetime | None
    lines: Counter = field(default_factory=Counter)
    events: Counter = field(default_factory=Counter)
    sources: dict[str, SourceStats] = field(default_factory=dict)
    users: dict[str, SourceStats] = field(default_factory=dict)
    privileged: dict[str, Counter] = field(default_factory=dict)
    first_failure: dict[str, tuple[datetime | None, int]] = field(default_factory=dict)
    accepted: list[tuple[str, str, datetime | None, int]] = field(default_factory=list)
    limits_reached: list[str] = field(default_factory=list)
    first_seen: datetime | None = None
    last_seen: datetime | None = None
    sequence: int = 0

    def limit(self, message: str) -> None:
        if message not in self.limits_reached:
            self.limits_reached.append(message)

    def bucket(self, table: dict, key: str, factory):
        if key not in table:
            if len(table) >= MAX_DISTINCT:
                self.limit(f"distinct value limit reached: more than {MAX_DISTINCT} source "
                           f"IPs or user names; the rest are counted as {OTHER}")
                key = OTHER
            if key not in table:
                table[key] = factory()
        return table[key]


def clean_name(value: str) -> str:
    value = value.strip() or "(empty)"
    return value if len(value) <= MAX_NAME_LENGTH else value[:MAX_NAME_LENGTH - 3] + "..."


def clean_source(value: str) -> str:
    value = value.strip("[]")
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return clean_name(value)  # a host name when sshd runs with UseDNS yes


def parse_iso(text: str) -> datetime | None:
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:[.,](\d{1,9}))?"
                         r"(Z|[+-]\d{2}:?\d{2})?", text)
    if not match:
        return None
    date, clock, fraction, zone = match.groups()
    value = f"{date}T{clock}"
    if fraction:
        value += "." + fraction[:6].ljust(6, "0")
    if zone:
        value += "+00:00" if zone == "Z" else (zone if ":" in zone else zone[:3] + ":" + zone[3:])
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        try:
            parsed = parsed.astimezone().replace(tzinfo=None)
        except (OverflowError, OSError, ValueError):
            return None
    return parsed


def syslog_time(match: re.Match, mtime: datetime) -> datetime | None:
    try:
        stamp = datetime(mtime.year, MONTHS[match["mon"]], int(match["day"]), int(match["h"]),
                         int(match["m"]), int(match["s"]))
    except (KeyError, ValueError):
        return None
    if stamp > mtime + timedelta(days=1):
        try:
            stamp = stamp.replace(year=stamp.year - 1)
        except ValueError:
            return None
    return stamp


def journal_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.isdigit() or len(value) > 20:
        return None
    try:
        return datetime.fromtimestamp(int(value) / 1_000_000)
    except (OverflowError, OSError, ValueError):
        return None


class Reader:
    """Read lines from one file under the shared byte and line budgets."""

    def __init__(self, analysis: Analysis, budget: dict[str, int]) -> None:
        self.analysis = analysis
        self.budget = budget

    def lines(self, handle):
        analysis = self.analysis
        while True:
            if self.budget["lines"] <= 0:
                analysis.limit(f"line limit reached: at most {MAX_LINES:,} lines are analysed")
                return
            if self.budget["bytes"] <= 0:
                analysis.limit("byte limit reached: at most 64 MiB of (decompressed) log data "
                               "are analysed")
                return
            chunk = handle.readline(min(MAX_LINE_BYTES + 1, self.budget["bytes"]))
            if not chunk:
                return
            self.budget["bytes"] -= len(chunk)
            if not chunk.endswith(b"\n") and len(chunk) > MAX_LINE_BYTES:
                while not chunk.endswith(b"\n") and self.budget["bytes"] > 0:
                    chunk = handle.readline(min(65536, self.budget["bytes"]))
                    if not chunk:
                        break
                    self.budget["bytes"] -= len(chunk)
                self.budget["lines"] -= 1
                analysis.lines["read"] += 1
                analysis.lines["overlong"] += 1
                continue
            if not chunk.endswith(b"\n") and self.budget["bytes"] <= 0:
                analysis.limit("byte limit reached: at most 64 MiB of (decompressed) log data "
                               "are analysed")
                return  # a line cut by the budget is not analysed
            self.budget["lines"] -= 1
            analysis.lines["read"] += 1
            yield chunk.decode("utf-8", errors="replace").rstrip("\r\n")


def records(reader: Reader, handle, mtime: datetime, info: dict):
    """Yield ``(timestamp, tag, message)``; ``None`` marks an unparsed line."""
    export = None
    entry: dict[str, str] = {}
    for line in reader.lines(handle):
        if export is None and line.strip():
            export = line.startswith(("__CURSOR=", "__REALTIME_TIMESTAMP="))
            info["format"] = "journal-export" if export else "text"
        if export:
            if line == "":
                if entry:
                    yield from export_entry(entry)
                    entry = {}
                continue
            key, sep, value = line.partition("=")
            if sep and key in ("MESSAGE", "SYSLOG_IDENTIFIER", "_COMM", "__REALTIME_TIMESTAMP",
                               "_SOURCE_REALTIME_TIMESTAMP"):
                entry[key] = value
            elif not sep:
                reader.analysis.lines["unparsed"] += 1  # binary-encoded field
            continue
        if not line.strip():
            reader.analysis.lines["blank"] += 1
            continue
        if line.startswith("{"):
            try:
                data = json.loads(line)
            except (ValueError, RecursionError):  # 3.11 raises RecursionError on deep nesting
                data = None
            if isinstance(data, dict) and isinstance(data.get("MESSAGE"), str):
                info["format"] = "journal-json"
                yield from export_entry({key: value for key, value in data.items()
                                         if isinstance(value, str)})
                continue
            yield None
            continue
        match = SYSLOG_RE.match(line)
        if match:
            info["year_assumed"] = mtime.year
            yield syslog_time(match, mtime), match["tag"], match["msg"]
            continue
        match = ISO_RE.match(line)
        if match:
            yield parse_iso(match["ts"]), match["tag"], match["msg"]
            continue
        yield None
    if export and entry:
        yield from export_entry(entry)


def export_entry(entry: dict[str, str]):
    if "MESSAGE" not in entry:
        yield None
        return
    stamp = journal_time(entry.get("_SOURCE_REALTIME_TIMESTAMP")
                         or entry.get("__REALTIME_TIMESTAMP"))
    tag = entry.get("SYSLOG_IDENTIFIER") or entry.get("_COMM") or ""
    yield stamp, tag, entry["MESSAGE"]


def classify(tag: str, message: str):
    """Return ``(event_type, details)`` or ``None`` for an unrelated message."""
    tag = tag.lower()
    if tag.startswith("sshd"):
        match = FAILED_RE.search(message)
        if match:
            return FAILED_TYPES.get(match["method"], "failed_other"), {
                "ip": match["ip"], "user": match["user"], "invalid": bool(match["invalid"])}
        match = ACCEPTED_RE.search(message)
        if match:
            return ACCEPTED_TYPES.get(match["method"], "accepted_other"), {
                "ip": match["ip"], "user": match["user"]}
        match = INVALID_RE.search(message)
        if match:
            return "invalid_user", {"ip": match["ip"], "user": match["user"]}
        match = MAXAUTH_RE.search(message)
        if match:
            return "max_auth_attempts_exceeded", {"ip": match["ip"]}
        match = CLOSED_RE.search(message)
        if match:
            return "closed_during_authentication", {"ip": match["ip"]}
        if PAM_FAIL_RE.search(message):
            return "pam_auth_failure", {}
        return None
    if tag == "sudo":
        match = SUDO_FAIL_RE.match(message)
        if match:
            return "sudo_auth_failure", {"priv_user": match["user"],
                                         "count": int(match["n"] or 1)}
        match = SUDO_DENIED_RE.match(message)
        if match:
            return "sudo_denied", {"priv_user": match["user"]}
        match = SUDO_COMMAND_RE.match(message)
        if match:
            # The command itself is never kept: it may contain passwords or tokens.
            return "sudo_command", {"priv_user": match["user"]}
        if PAM_FAIL_RE.search(message):
            return "pam_auth_failure", {}
        return None
    if tag in ("su", "su-l"):
        match = SU_PAM_SESSION_RE.search(message)
        if match:
            user = re.sub(r"\(uid=(\d+)\)$", "", match["user"]) or uid_label(match["user"])
            return "su_session", {"priv_user": user}
        match = SU_FAIL_RE.match(message)
        if match:
            return "su_failure", {"priv_user": match["user"] or match["user2"]}
        match = SU_OK_RE.match(message)
        if match:
            return "su_session", {"priv_user": match["user"] or match["user2"]}
        if PAM_FAIL_RE.search(message):
            return "pam_auth_failure", {}
    return None


def uid_label(text: str) -> str:
    match = re.search(r"uid=(\d+)", text)
    return f"uid {match.group(1)}" if match else "(unknown)"


def record_event(analysis: Analysis, kind: str, details: dict, stamp: datetime | None,
                 repeat: int) -> None:
    count = details.get("count", 1) * repeat if kind == "sudo_auth_failure" else repeat
    analysis.events[kind] += count
    analysis.sequence += 1
    if "ip" in details:
        ip = clean_source(details["ip"])
        source = analysis.bucket(analysis.sources, ip, SourceStats)
        ip = ip if ip in analysis.sources else OTHER
        user_name = clean_name(details["user"]) if "user" in details else None
        user = analysis.bucket(analysis.users, user_name, SourceStats) if user_name else None
        if kind.startswith("failed_"):
            source.failed += repeat
            if user:
                user.failed += repeat
            if details.get("invalid"):
                source.failed_invalid += repeat
                if user:
                    user.failed_invalid += repeat
        elif kind == "invalid_user":
            source.invalid_user += repeat
            if user:
                user.invalid_user += repeat
        elif kind.startswith("accepted_"):
            source.accepted += repeat
            if len(analysis.accepted) < MAX_ACCEPTED_TRACKED:
                analysis.accepted.append((ip, user_name or "", stamp, analysis.sequence))
            else:
                analysis.limit(f"more than {MAX_ACCEPTED_TRACKED} successful logins; later "
                               "ones are not checked for preceding failures")
        failure = kind.startswith("failed_") or kind == "invalid_user"
        if failure and ip not in analysis.first_failure:
            analysis.first_failure[ip] = (stamp, analysis.sequence)
        elif failure:
            known, sequence = analysis.first_failure[ip]
            if stamp is not None and known is not None and stamp < known:
                analysis.first_failure[ip] = (stamp, sequence)
    if "priv_user" in details:
        name = clean_name(details["priv_user"] or "(unknown)")
        counter = analysis.bucket(analysis.privileged, name, Counter)
        field_name = {"sudo_command": "sudo_commands", "sudo_auth_failure": "sudo_auth_failures",
                      "sudo_denied": "sudo_denied", "su_session": "su_sessions",
                      "su_failure": "su_failures"}[kind]
        counter[field_name] += count


def analyse_file(analysis: Analysis, path: Path, budget: dict[str, int]) -> dict:
    info: dict[str, object] = {"path": str(path), "compressed": False, "format": "text",
                               "year_assumed": None, "status": "complete"}
    start_lines, start_bytes = analysis.lines["read"], budget["bytes"]
    try:
        handle = open_regular_file(path)
    except (OSError, ValueError) as exc:
        info["status"] = f"error: {exc.strerror if isinstance(exc, OSError) else exc}"
        return info
    try:
        mtime = datetime.fromtimestamp(os.fstat(handle.fileno()).st_mtime)
        stream = handle
        if handle.peek(2)[:2] == b"\x1f\x8b":
            info["compressed"] = True
            stream = gzip.GzipFile(fileobj=handle, mode="rb")
        reader = Reader(analysis, budget)
        for item in records(reader, stream, mtime, info):
            if item is None:
                analysis.lines["unparsed"] += 1
                continue
            stamp, tag, message = item
            repeat = 1
            repeated = REPEATED_RE.match(message)
            if repeated:
                repeat, message = int(repeated["n"]), repeated["msg"]
            result = classify(tag, message)
            if result is None:
                analysis.lines["other"] += 1
                continue
            if analysis.since or analysis.until:
                if stamp is None:
                    analysis.lines["excluded_no_timestamp"] += 1
                    continue
                if ((analysis.since and stamp < analysis.since)
                        or (analysis.until and stamp > analysis.until)):
                    analysis.lines["excluded_by_time"] += 1
                    continue
            analysis.lines["events"] += 1
            if stamp is not None:
                if analysis.first_seen is None or stamp < analysis.first_seen:
                    analysis.first_seen = stamp
                if analysis.last_seen is None or stamp > analysis.last_seen:
                    analysis.last_seen = stamp
            record_event(analysis, result[0], result[1], stamp, repeat)
        if budget["lines"] <= 0 or budget["bytes"] <= 0:
            info["status"] = "truncated (limit reached)"
    except (OSError, EOFError, zlib.error, gzip.BadGzipFile) as exc:
        info["status"] = f"error: damaged or unreadable data ({type(exc).__name__})"
    finally:
        handle.close()
    info["lines"] = analysis.lines["read"] - start_lines
    info["bytes"] = start_bytes - budget["bytes"]
    return info


def find_default() -> Path:
    for candidate in DEFAULT_LOGS:
        if os.path.isfile(candidate) and os.access(candidate, os.R_OK):
            return Path(candidate)
    raise ValueError("no readable authentication log found (" + ", ".join(DEFAULT_LOGS)
                     + "); pass a file, e.g. one exported with "
                     "'journalctl -u ssh -o short-iso > ssh.log'")


def check_path(path: Path) -> None:
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        raise ValueError(f"log file not found: {path}") from None
    except OSError as exc:
        raise ValueError(f"cannot inspect {path}: {exc.strerror}") from None
    if stat.S_ISLNK(info.st_mode):
        raise ValueError(f"refusing to read a symlink: {path}; pass the target path")
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"not a regular file: {path}")


def stamp_text(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


def analyse(paths: list[Path], top: int = 10, threshold: int = 10,
            since: datetime | None = None, until: datetime | None = None,
            redact: bool = False) -> dict:
    if not paths:
        paths = [find_default()]
    ignored = paths[MAX_FILES:]
    paths = paths[:MAX_FILES]
    for path in paths:
        check_path(path)
    analysis = Analysis(since, until)
    if ignored:
        analysis.limit(f"file limit reached: at most {MAX_FILES} files are analysed; "
                       f"{len(ignored)} more were ignored")
    budget = {"bytes": MAX_TOTAL_BYTES, "lines": MAX_LINES}
    files = []
    for path in paths:
        if budget["bytes"] <= 0 or budget["lines"] <= 0:
            files.append({"path": str(path), "compressed": None, "format": None,
                          "year_assumed": None, "status": "not analysed (limit reached)",
                          "lines": 0, "bytes": 0})
            continue
        files.append(analyse_file(analysis, path, budget))
    return build_report(analysis, files, len(ignored), top, threshold, redact)


def build_report(analysis: Analysis, files: list[dict], ignored: int, top: int,
                 threshold: int, redact: bool) -> dict:
    ranked_ips = sorted(analysis.sources.items(), key=lambda kv: (-kv[1].failures, kv[0]))
    ranked_users = sorted(analysis.users.items(), key=lambda kv: (-kv[1].failures, kv[0]))
    ip_label = {ip: (f"ip-{index}" if redact and ip != OTHER else ip)
                for index, (ip, _stats) in enumerate(ranked_ips, 1)}
    user_names = sorted(set(analysis.users) | set(analysis.privileged)
                        | {user for _ip, user, _s, _q in analysis.accepted})
    user_order = [name for name, _stats in ranked_users]
    user_order += [name for name in user_names if name not in analysis.users]
    user_label = {name: (f"user-{index}" if redact and name not in (OTHER, "") else name)
                  for index, name in enumerate(user_order, 1)}

    top_ips = [{"ip": ip_label[ip], "failures": stats.failures, "failed_lines": stats.failed,
                "invalid_user": stats.invalid_user, "accepted": stats.accepted}
               for ip, stats in ranked_ips if stats.failures][:top]
    top_users = [{"user": user_label[name], "failures": stats.failures}
                 for name, stats in ranked_users if stats.failures][:top]
    privileged = sorted(analysis.privileged.items(),
                        key=lambda kv: (-sum(kv[1].values()), kv[0]))
    privileged_rows = [dict({"user": user_label[name]},
                            **{name_: counter.get(name_, 0) for name_ in PRIVILEGE_FIELDS})
                       for name, counter in privileged][:top]

    findings = []
    for ip, stats in ranked_ips:
        if ip != OTHER and stats.failures >= threshold:
            findings.append({
                "rule": "brute_force_candidate", "severity": "medium", "ip": ip_label[ip],
                "failures": stats.failures, "successes_after_failures": None, "users": [],
                "message": f"{stats.failures} failed attempts from one source "
                           f"(threshold {threshold})"})
    after: dict[str, dict] = {}
    for ip, user, stamp, sequence in analysis.accepted:
        first = analysis.first_failure.get(ip)
        if ip == OTHER or first is None:
            continue
        fail_stamp, fail_sequence = first
        if stamp is not None and fail_stamp is not None:
            later = stamp >= fail_stamp and sequence != fail_sequence
        else:
            later = sequence > fail_sequence
        if later:
            item = after.setdefault(ip, {"count": 0, "users": set()})
            item["count"] += 1
            item["users"].add(user)
    for ip in sorted(after, key=lambda key: (-after[key]["count"], key)):
        users = sorted(user_label.get(name, name) for name in after[ip]["users"])[:5]
        findings.append({
            "rule": "login_after_failures", "severity": "high", "ip": ip_label[ip],
            "failures": analysis.sources[ip].failures,
            "successes_after_failures": after[ip]["count"], "users": users,
            "message": "successful login from a source that failed before; verify that "
                       "this login was legitimate"})
    findings.sort(key=lambda item: (item["severity"] != "high", item["rule"],
                                    -item["failures"], item["ip"]))
    summary = {"high": 0, "medium": 0, "low": 0, "info": 0}
    for item in findings:
        summary[item["severity"]] += 1
    summary["total"] = len(findings)
    lines = {name: analysis.lines.get(name, 0) for name in (
        "read", "events", "other", "unparsed", "blank", "overlong", "excluded_by_time",
        "excluded_no_timestamp")}
    complete = not analysis.limits_reached and all(
        item["status"] == "complete" for item in files)
    return {
        "tool": "authlog_audit",
        "privacy_notice": PRIVACY_NOTICE,
        "files": files,
        "files_ignored": ignored,
        "limits": {"max_files": MAX_FILES, "max_total_bytes": MAX_TOTAL_BYTES,
                   "max_lines": MAX_LINES, "max_line_bytes": MAX_LINE_BYTES,
                   "max_distinct": MAX_DISTINCT, "reached": analysis.limits_reached},
        "lines": lines,
        "time_range": {"first": stamp_text(analysis.first_seen),
                       "last": stamp_text(analysis.last_seen)},
        "filter": {"since": stamp_text(analysis.since), "until": stamp_text(analysis.until)},
        "events": dict(sorted(analysis.events.items())),
        "distinct": {"source_ips": len(analysis.sources), "user_names": len(analysis.users)},
        "top_source_ips": top_ips,
        "top_target_users": top_users,
        "privileged_activity": privileged_rows,
        "findings": findings,
        "summary": summary,
        "settings": {"top": top, "threshold": threshold, "redact": redact},
        "complete": complete,
    }


def render(report: dict) -> list[str]:
    lines = ["MFORCE / AUTH LOG ANALYSIS - OFFLINE", f"Privacy: {report['privacy_notice']}"]
    for item in report["files"]:
        extra = []
        if item.get("compressed"):
            extra.append("gzip")
        if item.get("format") not in (None, "text"):
            extra.append(str(item["format"]))
        if item.get("year_assumed"):
            extra.append(f"year {item['year_assumed']} assumed")
        suffix = f" [{', '.join(extra)}]" if extra else ""
        lines.append(f"File: {item['path']}{suffix}: {item['lines']} line(s), {item['status']}")
    counts = report["lines"]
    lines.append(f"Lines: {counts['read']} read, {counts['events']} auth events, "
                 f"{counts['other']} other, {counts['unparsed']} unparsed (not shown), "
                 f"{counts['blank']} blank, {counts['overlong']} overlong")
    window = report["filter"]
    if window["since"] or window["until"]:
        lines.append(f"Time filter: {window['since'] or '-'} .. {window['until'] or '-'}; "
                     f"{counts['excluded_by_time']} event(s) outside, "
                     f"{counts['excluded_no_timestamp']} without a usable timestamp excluded")
    span = report["time_range"]
    if span["first"]:
        lines.append(f"Events between {span['first']} and {span['last']} (local time)")
    lines.append("")
    if report["events"]:
        lines.append("Events by type:")
        lines.extend(render_table(["EVENT", "COUNT"], sorted(
            report["events"].items(), key=lambda kv: (-kv[1], kv[0]))))
    else:
        lines.append("No authentication events found.")
    top = report["settings"]["top"]
    if report["top_source_ips"]:
        lines.append("")
        lines.append(f"Top {top} source IPs by failures:")
        lines.extend(render_table(["SOURCE", "FAILURES", "INVALID USER", "ACCEPTED"], [
            [item["ip"], item["failures"], item["invalid_user"], item["accepted"]]
            for item in report["top_source_ips"]]))
    if report["top_target_users"]:
        lines.append("")
        lines.append(f"Top {top} targeted user names:")
        lines.extend(render_table(["USER", "FAILURES"], [
            [item["user"], item["failures"]] for item in report["top_target_users"]]))
    if report["privileged_activity"]:
        lines.append("")
        lines.append("sudo / su activity per user (counts only; commands are never shown):")
        lines.extend(render_table(["USER", "SUDO CMDS", "SUDO AUTH FAIL", "SUDO DENIED",
                                   "SU SESSIONS", "SU FAIL"], [
            [item["user"]] + [item[name] for name in PRIVILEGE_FIELDS]
            for item in report["privileged_activity"]]))
    lines.append("")
    summary = report["summary"]
    lines.append(f"Findings: {summary['high']} high, {summary['medium']} medium")
    for item in report["findings"]:
        if item["rule"] == "login_after_failures":
            users = ", ".join(item["users"]) or "-"
            lines.append(f"  HIGH    login_after_failures: {item['ip']}: "
                         f"{item['successes_after_failures']} successful login(s) after "
                         f"{item['failures']} failure(s); user(s): {users}")
        else:
            lines.append(f"  MEDIUM  brute_force_candidate: {item['ip']}: "
                         f"{item['failures']} failures (threshold "
                         f"{report['settings']['threshold']})")
    if report["files_ignored"]:
        lines.append(f"WARNING: {report['files_ignored']} file(s) beyond the first "
                     f"{report['limits']['max_files']} were ignored.")
    for message in report["limits"]["reached"]:
        lines.append(f"WARNING: {message}")
    if not report["complete"]:
        lines.append("Coverage is incomplete; counts cover only the data read.")
    lines.append("No address was resolved and no data was sent anywhere.")
    return lines


DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?")


def parse_when(text: str, end: bool) -> datetime:
    match = DATE_RE.fullmatch(text.strip())
    if not match:
        raise ValueError(f"invalid date {text!r}: expected YYYY-MM-DD or "
                         "YYYY-MM-DDTHH:MM[:SS]")
    year, month, day, hour, minute, second = match.groups()
    try:
        value = datetime(int(year), int(month), int(day), int(hour or 0), int(minute or 0),
                         int(second or 0))
    except ValueError:
        raise ValueError(f"invalid date {text!r}") from None
    if end and hour is None:
        value = value.replace(hour=23, minute=59, second=59)
    elif end and second is None:
        value = value.replace(second=59)
    return value


def main(argv: list[str] | None = None) -> int:
    parser = build_parser(
        "Offline analysis of SSH, sudo and su authentication logs (aggregated counts only).",
        epilog=("Without FILE the first readable of /var/log/auth.log and /var/log/secure is "
                "used. Plain or .gz files; at most 20 files, 64 MiB decompressed data and "
                "2,000,000 lines. Classic syslog lines have no year: the year of the file's "
                "modification time is assumed.\nExit code 1 means brute-force candidates or a "
                "successful login after failures."),
        prog="authlog_audit.py")
    parser.add_argument("files", nargs="*", metavar="FILE", help="log files to analyse")
    parser.add_argument("--top", type=bounded_int(1, 1000), default=10,
                        help="rows in the top source/user tables (1-1000, default 10)")
    parser.add_argument("--threshold", type=bounded_int(1, 1_000_000), default=10,
                        help="failures per source that mark a brute-force candidate "
                             "(default 10)")
    parser.add_argument("--since", metavar="DATE",
                        help="only events at or after DATE (YYYY-MM-DD[THH:MM[:SS]], local time)")
    parser.add_argument("--until", metavar="DATE",
                        help="only events at or before DATE (a date alone includes the whole day)")
    parser.add_argument("--redact", action="store_true",
                        help="replace IP addresses and user names with ip-N / user-N labels")
    args = parser.parse_args(argv)
    try:
        since = parse_when(args.since, end=False) if args.since else None
        until = parse_when(args.until, end=True) if args.until else None
        if since and until and since > until:
            raise ValueError("--since is later than --until")
        report = analyse([Path(name).expanduser() for name in args.files], args.top,
                         args.threshold, since, until, args.redact)
    except (ValueError, OSError) as exc:
        return error(exc)
    emit(report, args.format, render)
    return EXIT_ISSUES if report["summary"]["high"] or report["summary"]["medium"] else EXIT_OK


if __name__ == "__main__":
    run_main(main)
