"""Offline tests for the Auth Log Analyzer (log604, src/defensive/authlog_audit.py)."""
from __future__ import annotations

import contextlib
from datetime import datetime
import gzip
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

from src.defensive import authlog_audit  # noqa: E402

TOOL = ROOT / "src/defensive/authlog_audit.py"
WRAPPER = ROOT / "src/functions/log604.sh"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
SECRET = "Sup3rS3cretPassw0rd"
SAMPLE = f"""\
Mar  3 10:00:01 host sshd[100]: Invalid user admin from 203.0.113.5 port 4000
Mar  3 10:00:02 host sshd[100]: Failed password for invalid user admin from 203.0.113.5 port 4000 ssh2
Mar  3 10:00:03 host sshd[101]: Failed password for root from 203.0.113.5 port 4001 ssh2
Mar  3 10:00:04 host sshd[101]: message repeated 9 times: [ Failed password for root from 203.0.113.5 port 4001 ssh2]
Mar  3 10:00:05 host sshd[102]: error: maximum authentication attempts exceeded for root from 203.0.113.5 port 4001 ssh2 [preauth]
Mar  3 10:00:06 host sshd[103]: Invalid user oracle from 203.0.113.5 port 4002
Mar  3 10:01:00 host sshd[104]: Failed publickey for alice from 198.51.100.7 port 5000 ssh2
Mar  3 10:01:05 host sshd[104]: Accepted publickey for alice from 198.51.100.7 port 5000 ssh2: ED25519 SHA256:abc
Mar  3 10:02:00 host sshd[105]: Connection closed by authenticating user bob 192.0.2.1 port 6000 [preauth]
Mar  3 10:02:01 host sshd-session[106]: Disconnected from invalid user test 192.0.2.1 port 6001 [preauth]
Mar  3 10:02:02 host sshd[107]: Failed keyboard-interactive/pam for carol from 192.0.2.1 port 6002 ssh2
Mar  3 10:02:03 host sshd[107]: Failed none for invalid user guest from 192.0.2.1 port 6003 ssh2
Mar  3 10:02:04 host sshd[107]: pam_unix(sshd:auth): authentication failure; logname= uid=0 euid=0 tty=ssh ruser= rhost=192.0.2.1  user=carol
Mar  3 10:03:00 host sudo:    alice : TTY=pts/0 ; PWD=/home/alice ; USER=root ; COMMAND=/usr/bin/mysql -p{SECRET}
Mar  3 10:03:10 host sudo: pam_unix(sudo:auth): authentication failure; logname=bob uid=1001 euid=0 tty=/dev/pts/1 ruser=bob rhost=  user=bob
Mar  3 10:03:20 host sudo:      bob : 3 incorrect password attempts ; TTY=pts/1 ; PWD=/home/bob ; USER=root ; COMMAND=/bin/cat /etc/{SECRET}
Mar  3 10:03:30 host sudo:     dave : user NOT in sudoers ; TTY=pts/2 ; PWD=/home/dave ; USER=root ; COMMAND=/bin/sh
Mar  3 10:04:00 host su[200]: pam_unix(su:session): session opened for user root(uid=0) by alice(uid=1000)
Mar  3 10:04:10 host su[201]: FAILED SU (to root) dave on pts/2
Mar  3 10:05:00 host CRON[300]: pam_unix(cron:session): session opened for user root
this line has no log structure {SECRET}
"""
REPORT_KEYS = {"complete", "distinct", "events", "files", "files_ignored", "filter", "findings",
               "limits", "lines", "privacy_notice", "privileged_activity", "settings",
               "summary", "time_range", "tool", "top_source_ips", "top_target_users"}
FINDING_KEYS = {"failures", "ip", "message", "rule", "severity", "successes_after_failures",
                "users"}


def run_main(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = authlog_audit.main(list(args))
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.dir = Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()

    def write(self, name: str, text: str | bytes, mtime: datetime | None = None) -> Path:
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
        when = (mtime or datetime(2026, 6, 1, 12, 0, 0)).timestamp()
        os.utime(path, (when, when))
        return path

    def report(self, *args: str) -> tuple[int, dict]:
        code, out, err = run_main(*args, "--json")
        self.assertEqual(err, "")
        return code, json.loads(out)

    @staticmethod
    def by_ip(report: dict) -> dict[str, dict]:
        return {item["ip"]: item for item in report["top_source_ips"]}


class SampleTests(Base):
    def setUp(self) -> None:
        super().setUp()
        self.log = self.write("auth.log", SAMPLE)

    def test_event_totals(self):
        code, report = self.report(str(self.log))
        self.assertEqual(code, 1)
        self.assertEqual(report["events"], {
            "accepted_publickey": 1, "closed_during_authentication": 2,
            "failed_keyboard_interactive": 1, "failed_other": 1, "failed_password": 11,
            "failed_publickey": 1, "invalid_user": 2, "max_auth_attempts_exceeded": 1,
            "pam_auth_failure": 2, "su_failure": 1, "su_session": 1, "sudo_auth_failure": 3,
            "sudo_command": 1, "sudo_denied": 1})
        lines = report["lines"]
        self.assertEqual(lines["read"], 21)
        self.assertEqual(lines["events"], 19)
        self.assertEqual(lines["other"], 1)
        self.assertEqual(lines["unparsed"], 1)
        self.assertTrue(report["complete"])
        self.assertEqual(report["files"][0]["year_assumed"], 2026)
        # The time range covers authentication events only (not the CRON line).
        self.assertEqual(report["time_range"], {"first": "2026-03-03T10:00:01",
                                                "last": "2026-03-03T10:04:10"})

    def test_failures_per_source_and_user(self):
        _code, report = self.report(str(self.log))
        ips = self.by_ip(report)
        # 11 Failed lines + one Invalid user line without a Failed line (oracle).
        self.assertEqual(ips["203.0.113.5"]["failures"], 12)
        self.assertEqual(ips["203.0.113.5"]["invalid_user"], 2)
        self.assertEqual(ips["192.0.2.1"]["failures"], 2)
        self.assertEqual(ips["198.51.100.7"]["accepted"], 1)
        self.assertEqual(report["top_source_ips"][0]["ip"], "203.0.113.5")
        users = {item["user"]: item["failures"] for item in report["top_target_users"]}
        self.assertEqual(users, {"root": 10, "admin": 1, "oracle": 1, "alice": 1, "carol": 1,
                                 "guest": 1})
        self.assertEqual(report["top_target_users"][0]["user"], "root")

    def test_findings(self):
        _code, report = self.report(str(self.log))
        self.assertEqual([(item["rule"], item["severity"], item["ip"])
                          for item in report["findings"]],
                         [("login_after_failures", "high", "198.51.100.7"),
                          ("brute_force_candidate", "medium", "203.0.113.5")])
        self.assertEqual(report["findings"][0]["users"], ["alice"])
        self.assertEqual(report["findings"][0]["successes_after_failures"], 1)
        self.assertEqual(report["summary"], {"high": 1, "medium": 1, "low": 0, "info": 0,
                                             "total": 2})

    def test_privileged_activity_counts_only(self):
        _code, report = self.report(str(self.log))
        rows = {item["user"]: item for item in report["privileged_activity"]}
        self.assertEqual(rows["alice"]["sudo_commands"], 1)
        self.assertEqual(rows["alice"]["su_sessions"], 1)
        self.assertEqual(rows["bob"]["sudo_auth_failures"], 3)
        self.assertEqual(rows["dave"]["sudo_denied"], 1)
        self.assertEqual(rows["dave"]["su_failures"], 1)

    def test_secrets_and_unparsed_lines_are_never_printed(self):
        _code, text, _err = run_main(str(self.log))
        _code, data, _err = run_main(str(self.log), "--json")
        for output in (text, data):
            self.assertNotIn(SECRET, output)
            self.assertNotIn("COMMAND", output)
            self.assertNotIn("/usr/bin/mysql", output)
            self.assertNotIn("no log structure", output)
        self.assertIn("commands are never shown", text)
        self.assertIn("Privacy: Authentication logs contain personal data", text)

    def test_threshold_boundary(self):
        _code, report = self.report(str(self.log), "--threshold", "12")
        self.assertIn("brute_force_candidate", {item["rule"] for item in report["findings"]})
        _code, report = self.report(str(self.log), "--threshold", "13")
        self.assertNotIn("brute_force_candidate", {item["rule"] for item in report["findings"]})
        _code, report = self.report(str(self.log), "--threshold", "2")
        candidates = [item["ip"] for item in report["findings"]
                      if item["rule"] == "brute_force_candidate"]
        self.assertEqual(candidates, ["203.0.113.5", "192.0.2.1"])
        self.assertEqual(report["settings"]["threshold"], 2)

    def test_top_limits_rows(self):
        _code, report = self.report(str(self.log), "--top", "1")
        self.assertEqual(len(report["top_source_ips"]), 1)
        self.assertEqual(len(report["top_target_users"]), 1)
        self.assertEqual(len(report["privileged_activity"]), 1)
        code, out, _err = run_main(str(self.log), "--top", "2")
        self.assertIn("Top 2 source IPs by failures:", out)
        self.assertEqual(code, 1)

    def test_redact_hides_addresses_and_names(self):
        code, out, _err = run_main(str(self.log), "--redact")
        _code, data, _err = run_main(str(self.log), "--redact", "--json")
        self.assertEqual(code, 1)
        for output in (out, data):
            for value in ("203.0.113.5", "198.51.100.7", "192.0.2.1", "alice", "root", "bob",
                          "dave", "admin", "oracle"):
                self.assertNotIn(value, output)
        report = json.loads(data)
        self.assertEqual(report["top_source_ips"][0]["ip"], "ip-1")
        self.assertEqual(report["top_target_users"][0]["user"], "user-1")
        self.assertTrue(report["settings"]["redact"])
        high = report["findings"][0]
        self.assertTrue(high["ip"].startswith("ip-"))
        self.assertTrue(all(user.startswith("user-") for user in high["users"]))

    def test_json_schema_and_determinism(self):
        _code, first, _err = run_main(str(self.log), "--json")
        _code, second, _err = run_main(str(self.log), "--format", "json")
        self.assertEqual(first, second)
        report = json.loads(first)
        self.assertEqual(set(report), REPORT_KEYS)
        self.assertEqual(report["tool"], "authlog_audit")
        self.assertEqual(set(report["lines"]), {"read", "events", "other", "unparsed", "blank",
                                                "overlong", "excluded_by_time",
                                                "excluded_no_timestamp"})
        self.assertEqual(set(report["limits"]), {"max_files", "max_total_bytes", "max_lines",
                                                 "max_line_bytes", "max_distinct", "reached"})
        self.assertEqual(report["limits"]["max_lines"], 2_000_000)
        self.assertEqual(report["limits"]["max_total_bytes"], 64 * 1024 * 1024)
        for item in report["findings"]:
            self.assertEqual(set(item), FINDING_KEYS)
        self.assertEqual(set(report["top_source_ips"][0]),
                         {"ip", "failures", "failed_lines", "invalid_user", "accepted"})
        self.assertEqual(set(report["privileged_activity"][0]),
                         {"user", *authlog_audit.PRIVILEGE_FIELDS})
        self.assertEqual(set(report["files"][0]), {"path", "compressed", "format",
                                                   "year_assumed", "status", "lines", "bytes"})


class LoginAfterFailureTests(Base):
    def test_success_before_failure_is_not_reported(self):
        log = self.write("a.log",
                         "Mar  3 10:00:00 h sshd[1]: Accepted password for eve from 192.0.2.9 port 1 ssh2\n"
                         "Mar  3 10:00:05 h sshd[2]: Failed password for eve from 192.0.2.9 port 2 ssh2\n")
        code, report = self.report(str(log))
        self.assertEqual(code, 0)
        self.assertEqual(report["findings"], [])

    def test_timestamps_decide_across_files(self):
        newer = self.write("auth.log",
                           "Mar  4 09:00:00 h sshd[1]: Accepted password for eve from 192.0.2.9 port 1 ssh2\n")
        older = self.write("auth.log.1",
                           "Mar  3 09:00:00 h sshd[2]: Failed password for eve from 192.0.2.9 port 2 ssh2\n")
        _code, report = self.report(str(newer), str(older))
        self.assertEqual([item["rule"] for item in report["findings"]], ["login_after_failures"])

    def test_reading_order_without_timestamps(self):
        log = self.write("a.log",
                         "Feb 30 10:00:00 h sshd[1]: Failed password for eve from 192.0.2.9 port 1 ssh2\n"
                         "Feb 30 10:00:01 h sshd[2]: Accepted password for eve from 192.0.2.9 port 2 ssh2\n")
        code, report = self.report(str(log))
        self.assertEqual(code, 1)
        self.assertEqual(report["findings"][0]["rule"], "login_after_failures")
        self.assertIsNone(report["time_range"]["first"])

    def test_invalid_user_counts_as_failure_marker(self):
        log = self.write("a.log",
                         "Mar  3 10:00:00 h sshd[1]: Invalid user eve from 192.0.2.9 port 1\n"
                         "Mar  3 10:00:01 h sshd[2]: Accepted password for frank from 192.0.2.9 port 2 ssh2\n")
        _code, report = self.report(str(log))
        self.assertEqual(report["findings"][0]["users"], ["frank"])


class FormatTests(Base):
    def test_iso_syslog_and_ipv6(self):
        log = self.write("iso.log",
                         "2026-03-03T10:00:00.123456789 host sshd[1]: Failed password for root from "
                         "2001:DB8:0:0::1 port 22 ssh2\n"
                         "2026-03-03 10:00:01Z host sshd[1]: Failed password for root from "
                         "[2001:db8::1] port 22 ssh2\n"
                         "2026-03-03T10:00:02+0100 host sshd[1]: Failed password for root from "
                         "host.example.net port 22 ssh2\n")
        _code, report = self.report(str(log), "--threshold", "2")
        ips = self.by_ip(report)
        self.assertEqual(ips["2001:db8::1"]["failures"], 2)
        self.assertEqual(ips["host.example.net"]["failures"], 1)
        self.assertIsNone(report["files"][0]["year_assumed"])
        self.assertEqual(report["lines"]["events"], 3)
        self.assertIsNotNone(authlog_audit.parse_iso("2026-03-03T10:00:00Z"))
        self.assertIsNone(authlog_audit.parse_iso("2026-13-03T10:00:00"))

    def test_journal_json_lines(self):
        stamp = str(int(datetime(2026, 3, 3, 10, 0, 0).timestamp() * 1_000_000))
        lines = [json.dumps({"__REALTIME_TIMESTAMP": stamp, "SYSLOG_IDENTIFIER": "sshd",
                             "MESSAGE": "Failed password for root from 192.0.2.3 port 1 ssh2"}),
                 json.dumps({"_COMM": "sshd", "MESSAGE": [1, 2, 3]}),
                 "{not json"]
        log = self.write("journal.json", "\n".join(lines) + "\n")
        _code, report = self.report(str(log))
        self.assertEqual(report["events"], {"failed_password": 1})
        self.assertEqual(report["lines"]["unparsed"], 2)
        self.assertEqual(report["files"][0]["format"], "journal-json")
        self.assertEqual(report["time_range"]["first"], "2026-03-03T10:00:00")

    def test_journal_export_format(self):
        stamp = str(int(datetime(2026, 3, 3, 10, 0, 0).timestamp() * 1_000_000))
        text = (f"__CURSOR=s=1\n__REALTIME_TIMESTAMP={stamp}\nSYSLOG_IDENTIFIER=sshd\n"
                "MESSAGE=Invalid user zed from 192.0.2.4 port 9\n_PID=10\n\n"
                "__CURSOR=s=2\n_COMM=sudo\n"
                "MESSAGE=   amy : TTY=pts/0 ; PWD=/ ; USER=root ; COMMAND=/bin/true\n\n"
                "__CURSOR=s=3\nSYSLOG_IDENTIFIER=sshd\n")
        log = self.write("journal.export", text)
        _code, report = self.report(str(log))
        self.assertEqual(report["events"], {"invalid_user": 1, "sudo_command": 1})
        self.assertEqual(report["files"][0]["format"], "journal-export")
        self.assertEqual(report["lines"]["unparsed"], 1)  # the entry without MESSAGE

    def test_gzip_and_damaged_gzip(self):
        data = gzip.compress(SAMPLE.encode("utf-8"))
        good = self.write("auth.log.2.gz", data)
        _code, report = self.report(str(good))
        self.assertTrue(report["files"][0]["compressed"])
        self.assertEqual(report["events"]["failed_password"], 11)
        self.assertGreater(report["files"][0]["bytes"], len(data))
        damaged = self.write("auth.log.3.gz", data[: len(data) // 2])
        code, report = self.report(str(damaged), str(good))
        self.assertIn("error: damaged", report["files"][0]["status"])
        self.assertEqual(report["files"][1]["status"], "complete")
        self.assertFalse(report["complete"])
        self.assertEqual(code, 1)

    def test_year_inference_across_new_year(self):
        log = self.write("auth.log",
                         "Dec 31 23:59:00 h sshd[1]: Failed password for a from 192.0.2.5 port 1 ssh2\n"
                         "Jan  1 00:01:00 h sshd[1]: Failed password for a from 192.0.2.5 port 2 ssh2\n",
                         mtime=datetime(2026, 1, 2, 8, 0, 0))
        _code, report = self.report(str(log))
        self.assertEqual(report["time_range"], {"first": "2025-12-31T23:59:00",
                                                "last": "2026-01-01T00:01:00"})
        self.assertEqual(report["files"][0]["year_assumed"], 2026)

    def test_hostile_names_are_sanitized_in_text(self):
        log = self.write("auth.log",
                         "Mar  3 10:00:00 h sshd[1]: Invalid user \x1b]0;pwn\x07x\x1b[2J from "
                         "192.0.2.6 port 1\n")
        _code, out, _err = run_main(str(log))
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\x07", out)
        long_user = "u" * 400
        log = self.write("long.log", f"Mar  3 10:00:00 h sshd[1]: Invalid user {long_user} from "
                                     "192.0.2.6 port 1\n")
        _code, report = self.report(str(log))
        self.assertEqual(len(report["top_target_users"][0]["user"]), authlog_audit.MAX_NAME_LENGTH)

    def test_blank_and_empty_files(self):
        log = self.write("empty.log", "")
        code, report = self.report(str(log))
        self.assertEqual(code, 0)
        self.assertEqual(report["events"], {})
        log = self.write("blank.log", "\n\n  \n")
        _code, report = self.report(str(log))
        self.assertEqual(report["lines"]["blank"], 3)
        _code, out, _err = run_main(str(log))
        self.assertIn("No authentication events found.", out)


class TimeFilterTests(Base):
    def setUp(self) -> None:
        super().setUp()
        self.log = self.write("auth.log",
                              "2026-01-01T10:00:00 h sshd[1]: Failed password for a from 192.0.2.7 port 1 ssh2\n"
                              "2026-01-02T10:00:00 h sshd[1]: Failed password for a from 192.0.2.7 port 1 ssh2\n"
                              "2026-01-03T10:00:00 h sshd[1]: Failed password for a from 192.0.2.7 port 1 ssh2\n"
                              "Feb 30 10:00:00 h sshd[1]: Failed password for a from 192.0.2.7 port 1 ssh2\n")

    def test_since_and_until(self):
        _code, report = self.report(str(self.log), "--since", "2026-01-02", "--until", "2026-01-02")
        self.assertEqual(report["events"], {"failed_password": 1})
        self.assertEqual(report["lines"]["excluded_by_time"], 2)
        self.assertEqual(report["lines"]["excluded_no_timestamp"], 1)
        self.assertEqual(report["filter"], {"since": "2026-01-02T00:00:00",
                                            "until": "2026-01-02T23:59:59"})
        _code, report = self.report(str(self.log), "--since", "2026-01-02T10:00:01")
        self.assertEqual(report["events"], {"failed_password": 1})
        _code, report = self.report(str(self.log), "--until", "2026-01-01T10:00")
        self.assertEqual(report["events"], {"failed_password": 1})
        code, out, _err = run_main(str(self.log), "--since", "2026-01-02")
        self.assertIn("Time filter: 2026-01-02T00:00:00 .. -", out)
        self.assertEqual(code, 0)

    def test_without_filter_untimed_events_count(self):
        _code, report = self.report(str(self.log))
        self.assertEqual(report["events"], {"failed_password": 4})

    def test_invalid_dates(self):
        for args in (["--since", "yesterday"], ["--until", "2026-02-30"],
                     ["--since", "2026-01-03", "--until", "2026-01-01"]):
            with self.subTest(args=args):
                code, out, err = run_main(str(self.log), *args)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertTrue(err.startswith("Error: "), err)


class LimitTests(Base):
    def test_line_limit(self):
        log = self.write("auth.log", SAMPLE)
        with mock.patch.object(authlog_audit, "MAX_LINES", 2):
            _code, report = self.report(str(log))
            code, out, _err = run_main(str(log))
        self.assertEqual(report["lines"]["read"], 2)
        self.assertEqual(report["events"], {"failed_password": 1, "invalid_user": 1})
        self.assertFalse(report["complete"])
        self.assertEqual(report["files"][0]["status"], "truncated (limit reached)")
        self.assertIn("WARNING: line limit reached", out)
        self.assertIn("Coverage is incomplete", out)
        self.assertEqual(code, 0)

    def test_byte_limit_and_following_files(self):
        first = self.write("a.log", SAMPLE)
        second = self.write("b.log", SAMPLE)
        with mock.patch.object(authlog_audit, "MAX_TOTAL_BYTES", 300):
            _code, report = self.report(str(first), str(second))
        self.assertLessEqual(report["files"][0]["bytes"], 300)
        self.assertEqual(report["files"][1]["status"], "not analysed (limit reached)")
        self.assertTrue(any("byte limit" in item for item in report["limits"]["reached"]))
        self.assertFalse(report["complete"])

    def test_file_limit(self):
        paths = [str(self.write(f"{index}.log", SAMPLE)) for index in range(3)]
        with mock.patch.object(authlog_audit, "MAX_FILES", 2):
            _code, report = self.report(*paths)
            _code, out, _err = run_main(*paths)
        self.assertEqual(len(report["files"]), 2)
        self.assertEqual(report["files_ignored"], 1)
        self.assertIn("WARNING: 1 file(s) beyond the first 2 were ignored.", out)

    def test_overlong_lines(self):
        log = self.write("auth.log", "x" * 300 + "\n" + "y" * 50 + "\n"
                         "Mar  3 10:00:00 h sshd[1]: Invalid user a from 192.0.2.8 port 1\n")
        with mock.patch.object(authlog_audit, "MAX_LINE_BYTES", 100):
            _code, report = self.report(str(log))
        self.assertEqual(report["lines"]["overlong"], 1)
        self.assertEqual(report["lines"]["unparsed"], 1)
        self.assertEqual(report["events"], {"invalid_user": 1})

    def test_distinct_limit(self):
        lines = "".join(f"Mar  3 10:00:0{index} h sshd[1]: Failed password for u{index} from "
                        f"192.0.2.{index} port 1 ssh2\n" for index in range(5))
        log = self.write("auth.log", lines)
        with mock.patch.object(authlog_audit, "MAX_DISTINCT", 2):
            _code, report = self.report(str(log), "--threshold", "1")
        ips = self.by_ip(report)
        self.assertEqual(ips[authlog_audit.OTHER]["failures"], 3)
        self.assertEqual(report["distinct"]["source_ips"], 3)
        self.assertTrue(any("distinct value limit" in item for item in report["limits"]["reached"]))
        # The aggregated "(other)" bucket is never a brute-force candidate on its own.
        self.assertNotIn(authlog_audit.OTHER, [item["ip"] for item in report["findings"]])


class InputErrorTests(Base):
    def test_default_log_selection(self):
        log = self.write("secure", SAMPLE)
        with mock.patch.object(authlog_audit, "DEFAULT_LOGS", (str(self.dir / "auth.log"), str(log))):
            code, report = self.report()
        self.assertEqual(report["files"][0]["path"], str(log))
        self.assertEqual(code, 1)
        with mock.patch.object(authlog_audit, "DEFAULT_LOGS", (str(self.dir / "none"),)):
            code, out, err = run_main()
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("Error: no readable authentication log found", err)

    def test_bad_paths_exit_2_without_traceback(self):
        target = self.write("real.log", SAMPLE)
        (self.dir / "link.log").symlink_to(target)
        cases = {str(self.dir / "missing.log"): "log file not found",
                 str(self.dir / "link.log"): "refusing to read a symlink",
                 str(self.dir): "not a regular file"}
        for path, message in cases.items():
            with self.subTest(path=path):
                result = subprocess.run([sys.executable, str(TOOL), path], capture_output=True,
                                        text=True, stdin=subprocess.DEVNULL, timeout=30)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.startswith("Error: "), result.stderr)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_bad_options(self):
        log = str(self.write("a.log", SAMPLE))
        for args in (["--top", "0"], ["--top", "1001"], ["--threshold", "abc"],
                     ["--threshold", "-1"], ["--json", "--format", "text"], ["--bogus"]):
            with self.subTest(args=args):
                code, _out, err = run_main(log, *args)
                self.assertEqual(code, 2)
                self.assertIn("usage:", err)

    def test_unreadable_file_is_reported(self):
        log = self.write("a.log", SAMPLE)
        with mock.patch.object(authlog_audit, "open_regular_file",
                               side_effect=PermissionError(13, "Permission denied")):
            code, report = self.report(str(log))
        self.assertEqual(report["files"][0]["status"], "error: Permission denied")
        self.assertFalse(report["complete"])
        self.assertEqual(code, 0)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperTests(Base):
    def run_wrapper(self, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "TERM": "dumb"}
        return subprocess.run(["bash", str(WRAPPER), *args], cwd=ROOT, capture_output=True,
                              text=True, stdin=subprocess.DEVNULL, timeout=30, env=env)

    def test_help(self):
        help_text = (ROOT / "src/lib/log604/log604.help").read_text(encoding="utf-8")
        for flag in ("--help", "-h"):
            result = self.run_wrapper(flag)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(help_text.strip(), result.stdout)

    def test_non_interactive_run(self):
        log = self.write("auth.log", SAMPLE)
        result = self.run_wrapper(str(log), "--json", "--redact")
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["summary"]["total"], 2)
        clean = self.write("clean.log", "Mar  3 10:00:00 h sshd[1]: Accepted publickey for a "
                                        "from 192.0.2.1 port 1 ssh2\n")
        result = self.run_wrapper(str(clean))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("accepted_publickey", result.stdout)
        self.assertNotIn("Press Enter", result.stdout)

    def test_interactive_mode_without_input_ends(self):
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("Auth Log Analyzer", result.stdout)
        self.assertNotIn("Press Enter", result.stdout)

    def test_module_files_are_consistent(self):
        lib = ROOT / "src/lib/log604"
        metadata = json.loads((lib / "log604.json").read_text(encoding="utf-8"))
        manifest = json.loads((ROOT / "src/plugins/defensive/log604/manifest.json")
                              .read_text(encoding="utf-8"))
        for key in ("id", "name", "category", "entry", "enabled", "version"):
            self.assertEqual(metadata[key], manifest[key])
        self.assertEqual(manifest["permission"], "local")
        self.assertIn("enabled=true\nversion=1.0.0\nmode=terminal\n",
                      (lib / "log604.conf").read_text(encoding="utf-8"))
        for path in (lib / "log604.sh", WRAPPER):
            self.assertTrue(os.access(path, os.X_OK), path)


if __name__ == "__main__":
    unittest.main()
