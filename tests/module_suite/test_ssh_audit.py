"""Offline tests for the SSH Config Auditor (sec602, src/defensive/ssh_audit.py)."""
from __future__ import annotations

import contextlib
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

from src.defensive import ssh_audit  # noqa: E402

TOOL = ROOT / "src/defensive/ssh_audit.py"
WRAPPER = ROOT / "src/functions/sec602.sh"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
SECURE_SERVER = """\
# hardened
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
X11Forwarding no
MaxAuthTries 3
LoginGraceTime 30
AllowAgentForwarding no
AllowTcpForwarding no
Ciphers chacha20-poly1305@openssh.com,aes256-gcm@openssh.com
MACs hmac-sha2-512-etm@openssh.com,umac-128-etm@openssh.com
KexAlgorithms sntrup761x25519-sha512@openssh.com,curve25519-sha256
"""
REPORT_KEYS = {"blocks", "complete", "config", "defaults", "effective_config_note", "files",
               "findings", "ignored_duplicates", "includes_without_match", "limits", "mode",
               "skipped", "summary", "tool", "unparsed_lines"}
FINDING_KEYS = {"block", "file", "key", "line", "message", "recommendation", "rule",
                "severity", "source", "value"}


def run_main(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = ssh_audit.main(list(args))
        except SystemExit as exc:  # argparse usage errors
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.dir = Path(self._temp.name)

    def tearDown(self) -> None:
        self._temp.cleanup()

    def write(self, name: str, text: str | bytes) -> Path:
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, str):
            text = text.encode("utf-8")
        path.write_bytes(text)
        return path

    def report(self, text: str, *args: str, name: str = "sshd_config") -> tuple[int, dict]:
        path = self.write(name, text)
        code, out, err = run_main(str(path), "--json", *args)
        self.assertEqual(err, "")
        return code, json.loads(out)

    @staticmethod
    def rules(report: dict) -> dict[str, list[dict]]:
        result: dict[str, list[dict]] = {}
        for item in report["findings"]:
            result.setdefault(item["rule"], []).append(item)
        return result


class ParsingTests(Base):
    def test_tokenizer_handles_quotes_and_comments(self):
        self.assertEqual(ssh_audit.tokenize('a "b c" d # comment'), ["a", "b c", "d"])
        self.assertEqual(ssh_audit.tokenize('""'), [""])
        self.assertIsNone(ssh_audit.tokenize('"open'))
        self.assertEqual(ssh_audit.split_keyword("Key=value"), ("Key", "value"))
        self.assertEqual(ssh_audit.split_keyword("Key = value"), ("Key", "value"))
        self.assertEqual(ssh_audit.split_keyword("Key\tvalue"), ("Key", "value"))
        self.assertIsNone(ssh_audit.split_keyword("Key-x value"))
        self.assertIsNone(ssh_audit.split_keyword("1Key value"))

    def test_keywords_are_case_insensitive_and_equals_is_accepted(self):
        code, report = self.report("permitrootlogin=yes\nPASSWORDAUTHENTICATION  =  yes\n")
        rules = self.rules(report)
        self.assertEqual(code, 1)
        self.assertEqual(rules["permit_root_login"][0]["line"], 1)
        self.assertEqual(rules["permit_root_login"][0]["key"], "permitrootlogin")
        self.assertEqual(rules["password_authentication"][0]["source"], "config")

    def test_first_value_wins_and_repeats_are_listed(self):
        code, report = self.report("PermitRootLogin no\nPermitRootLogin yes\n"
                                   "PasswordAuthentication no\n")
        self.assertEqual(code, 0)
        self.assertNotIn("permit_root_login", self.rules(report))
        duplicates = report["ignored_duplicates"]
        self.assertEqual(duplicates["count"], 1)
        self.assertEqual(duplicates["items"][0]["line"], 2)
        self.assertEqual(duplicates["items"][0]["first_line"], 1)

    def test_trailing_comment_and_quotes(self):
        code, report = self.report('PermitRootLogin "yes" # bad\nPasswordAuthentication no\n')
        self.assertEqual(self.rules(report)["permit_root_login"][0]["value"], "yes")
        self.assertEqual(code, 1)

    def test_unparsed_lines_are_counted_not_fatal(self):
        _code, report = self.report('PasswordAuthentication no\nBad-line\nCiphers "open\n'
                                    "Ciphers\n")
        unparsed = report["unparsed_lines"]
        self.assertEqual(unparsed["count"], 3)
        self.assertEqual([item["line"] for item in unparsed["items"]], [2, 3, 4])
        self.assertEqual({item["reason"] for item in unparsed["items"]},
                         {"not a keyword line", "unbalanced quotes", "Ciphers without a value"})

    def test_crlf_and_blank_lines(self):
        code, report = self.report("\r\n# c\r\nPermitRootLogin yes\r\nPasswordAuthentication no\r\n")
        self.assertEqual(self.rules(report)["permit_root_login"][0]["line"], 3)
        self.assertEqual(code, 1)

    def test_parse_time(self):
        self.assertEqual(ssh_audit.parse_time("90"), 90)
        self.assertEqual(ssh_audit.parse_time("2m"), 120)
        self.assertEqual(ssh_audit.parse_time("1h30m"), 5400)
        self.assertEqual(ssh_audit.parse_time("10S"), 10)
        self.assertIsNone(ssh_audit.parse_time("m"))
        self.assertIsNone(ssh_audit.parse_time("5x"))
        self.assertIsNone(ssh_audit.parse_time(""))


class ServerRuleTests(Base):
    def test_secure_configuration_has_no_medium_finding(self):
        code, report = self.report(SECURE_SERVER)
        self.assertEqual(code, 0)
        self.assertEqual(report["findings"], [])
        self.assertTrue(report["complete"])
        self.assertEqual(report["mode"], "server")

    def test_every_server_rule(self):
        text = """\
PermitRootLogin yes
PasswordAuthentication yes
ChallengeResponseAuthentication yes
PermitEmptyPasswords yes
Protocol 2,1
X11Forwarding yes
MaxAuthTries 7
LoginGraceTime 1h
PermitUserEnvironment yes
AllowAgentForwarding yes
AllowTcpForwarding local
Ciphers aes128-ctr,aes256-cbc,arcfour256,blowfish-cbc
MACs hmac-sha1,hmac-sha2-256
KexAlgorithms curve25519-sha256,diffie-hellman-group14-sha1
HostKeyAlgorithms ssh-ed25519,ssh-rsa
PubkeyAcceptedKeyTypes +ssh-dss
UsePrivilegeSeparation no
StrictModes no
"""
        code, report = self.report(text)
        rules = self.rules(report)
        expected = {
            "permit_root_login": "high", "password_authentication": "medium",
            "kbd_interactive_authentication": "medium", "permit_empty_passwords": "high",
            "protocol_1": "high", "x11_forwarding": "low", "max_auth_tries": "low",
            "login_grace_time": "low", "permit_user_environment": "medium",
            "agent_forwarding": "info", "tcp_forwarding": "info", "weak_ciphers": "medium",
            "weak_macs": "low", "weak_kex": "medium", "privilege_separation_off": "medium",
            "strict_modes_off": "medium"}
        for rule, severity in expected.items():
            with self.subTest(rule=rule):
                self.assertIn(rule, rules)
                self.assertEqual(rules[rule][0]["severity"], severity)
                self.assertTrue(rules[rule][0]["recommendation"])
        self.assertEqual(len(rules["weak_key_algorithms"]), 2)
        self.assertEqual(rules["weak_ciphers"][0]["value"], "aes256-cbc,arcfour256,blowfish-cbc")
        self.assertEqual(rules["kbd_interactive_authentication"][0]["key"],
                         "ChallengeResponseAuthentication")
        self.assertEqual(code, 1)
        self.assertEqual(report["summary"]["total"], len(report["findings"]))
        severities = [item["severity"] for item in report["findings"]]
        ranks = [ssh_audit.RANK[s] for s in severities]
        self.assertEqual(ranks, sorted(ranks, reverse=True))

    def test_accepted_values_are_not_reported(self):
        for value in ("prohibit-password", "without-password", "forced-commands-only", "no"):
            with self.subTest(value=value):
                _code, report = self.report(f"PermitRootLogin {value}\n"
                                            "PasswordAuthentication no\n")
                self.assertNotIn("permit_root_login", self.rules(report))
        _code, report = self.report("PasswordAuthentication no\nMaxAuthTries 6\n"
                                    "LoginGraceTime 2m\nProtocol 2\n")
        self.assertEqual(report["findings"], [])

    def test_login_grace_time_edge_values(self):
        _code, report = self.report("PasswordAuthentication no\nLoginGraceTime 0\n")
        self.assertIn("no limit", self.rules(report)["login_grace_time"][0]["message"])
        _code, report = self.report("PasswordAuthentication no\nLoginGraceTime 121\n")
        self.assertIn("login_grace_time", self.rules(report))
        _code, report = self.report("PasswordAuthentication no\nLoginGraceTime abc\n"
                                    "MaxAuthTries lots\n")
        invalid = self.rules(report)["invalid_value"]
        self.assertEqual({item["key"] for item in invalid}, {"LoginGraceTime", "MaxAuthTries"})
        self.assertTrue(all(item["severity"] == "info" for item in invalid))

    def test_permit_user_environment_pattern_is_low(self):
        _code, report = self.report("PasswordAuthentication no\nPermitUserEnvironment LANG,LC_*\n")
        self.assertEqual(self.rules(report)["permit_user_environment"][0]["severity"], "low")

    def test_weak_mac_severities_and_etm_variants(self):
        _code, report = self.report("PasswordAuthentication no\n"
                                    "MACs hmac-sha1-etm@openssh.com,umac-64-etm@openssh.com\n")
        self.assertEqual(report["findings"], [])
        _code, report = self.report("PasswordAuthentication no\nMACs hmac-md5-96,umac-64@openssh.com\n")
        finding = self.rules(report)["weak_macs"][0]
        self.assertEqual(finding["severity"], "medium")
        self.assertEqual(finding["value"], "hmac-md5-96,umac-64@openssh.com")
        _code, report = self.report("PasswordAuthentication no\nMACs umac-64@openssh.com\n")
        self.assertEqual(self.rules(report)["weak_macs"][0]["severity"], "low")

    def test_algorithm_list_prefixes_and_wildcards(self):
        _code, report = self.report("PasswordAuthentication no\nCiphers -*-cbc,3des-cbc\n"
                                    "KexAlgorithms -diffie-hellman-group1-sha1\n")
        self.assertEqual(report["findings"], [])
        _code, report = self.report("PasswordAuthentication no\nCiphers ^3des-cbc\n"
                                    "KexAlgorithms +diffie-hellman-group-exchange-sha1\n")
        self.assertEqual(set(self.rules(report)), {"weak_ciphers", "weak_kex"})
        _code, report = self.report("PasswordAuthentication no\nCiphers +*-cbc\n")
        value = self.rules(report)["weak_ciphers"][0]["value"]
        self.assertIn("aes128-cbc", value)
        self.assertNotIn("rijndael-cbc@lysator.liu.se", value)  # "*-cbc" needs the suffix
        self.assertNotIn("ctr", value)
        _code, report = self.report("PasswordAuthentication no\nCiphers +*cbc*\n")
        self.assertIn("rijndael-cbc@lysator.liu.se", self.rules(report)["weak_ciphers"][0]["value"])

    def test_defaults_are_reported_for_absent_keys(self):
        code, report = self.report("PermitRootLogin no\n")
        finding = self.rules(report)["password_authentication"][0]
        self.assertEqual(finding["source"], "default")
        self.assertIsNone(finding["line"])
        self.assertEqual(finding["value"], "yes (default)")
        self.assertEqual(code, 1)
        defaults = {item["key"]: item["default"] for item in report["defaults"]}
        self.assertEqual(defaults["PasswordAuthentication"], "yes")
        self.assertEqual(defaults["X11Forwarding"], "no")
        self.assertNotIn("PermitRootLogin", defaults)
        self.assertIn("sshd -T", report["effective_config_note"])
        self.assertIn("never runs", report["effective_config_note"])

    def test_kbd_interactive_default_only_with_pam(self):
        _code, report = self.report("PasswordAuthentication no\n")
        self.assertNotIn("kbd_interactive_authentication", self.rules(report))
        _code, report = self.report("PasswordAuthentication no\nUsePAM yes\n")
        finding = self.rules(report)["kbd_interactive_authentication"][0]
        self.assertEqual((finding["source"], finding["severity"]), ("default", "medium"))


class BlockTests(Base):
    def test_match_blocks_are_reported_separately(self):
        text = ("PasswordAuthentication no\nMatch User alice Address 10.0.0.0/8\n"
                "  PasswordAuthentication yes\n  PermitRootLogin yes\nMatch all\n"
                "  X11Forwarding yes\n")
        code, report = self.report(text)
        labels = [block["block"] for block in report["blocks"]]
        self.assertEqual(labels, ["global", "Match User alice Address 10.0.0.0/8", "Match all"])
        self.assertEqual(report["blocks"][1]["criteria"], "User alice Address 10.0.0.0/8")
        self.assertEqual(report["blocks"][1]["settings"], 2)
        rules = self.rules(report)
        self.assertEqual(rules["password_authentication"][0]["block"],
                         "Match User alice Address 10.0.0.0/8")
        self.assertEqual(rules["x11_forwarding"][0]["block"], "Match all")
        self.assertEqual(code, 1)
        defaults = {item["key"] for item in report["defaults"]}
        self.assertIn("PermitRootLogin", defaults)  # not set in the global section

    def test_match_without_criteria_is_unparsed(self):
        _code, report = self.report("PasswordAuthentication no\nMatch\n")
        self.assertEqual(report["unparsed_lines"]["count"], 1)
        self.assertEqual(len(report["blocks"]), 1)


class IncludeTests(Base):
    def test_glob_include_relative_to_main_directory(self):
        self.write("conf.d/10-root.conf", "PermitRootLogin yes\n")
        self.write("conf.d/20-pass.conf", "PasswordAuthentication no\n")
        self.write("conf.d/ignored.txt", "StrictModes no\n")
        code, report = self.report("Include conf.d/*.conf\nPermitRootLogin no\n")
        self.assertEqual(len(report["files"]), 3)
        finding = self.rules(report)["permit_root_login"][0]
        self.assertTrue(finding["file"].endswith("10-root.conf"))
        self.assertEqual(report["ignored_duplicates"]["count"], 1)
        self.assertNotIn("strict_modes_off", self.rules(report))
        self.assertEqual(code, 1)
        self.assertTrue(report["files"][1]["included_from"].endswith("sshd_config:1"))

    def test_multiple_and_absolute_include_paths(self):
        first = self.write("a.conf", "PasswordAuthentication no\n")
        self.write("b.conf", "StrictModes no\n")
        _code, report = self.report(f"Include {first} b.conf\n")
        self.assertEqual(len(report["files"]), 3)
        self.assertIn("strict_modes_off", self.rules(report))

    def test_include_without_match_is_noted(self):
        code, report = self.report("Include missing/*.conf none.conf\nPasswordAuthentication no\n")
        self.assertEqual(code, 0)
        self.assertEqual([item["pattern"] for item in report["includes_without_match"]],
                         ["missing/*.conf", "none.conf"])
        self.assertTrue(report["complete"])

    def test_include_loop_is_skipped(self):
        self.write("loop.conf", "Include sshd_config\nInclude loop.conf\n")
        _code, report = self.report("Include loop.conf\nPasswordAuthentication no\n")
        reasons = sorted(item["reason"] for item in report["skipped"])
        self.assertEqual(reasons, ["include loop", "include loop"])
        self.assertEqual(len(report["files"]), 2)
        self.assertFalse(report["complete"])

    def test_same_file_twice_is_skipped(self):
        self.write("x.conf", "StrictModes no\n")
        _code, report = self.report("Include x.conf\nInclude x.conf\nPasswordAuthentication no\n")
        self.assertEqual([item["reason"] for item in report["skipped"]], ["already included"])
        self.assertEqual(len(self.rules(report)["strict_modes_off"]), 1)

    def test_include_depth_limit(self):
        for level in range(1, 12):
            self.write(f"level{level}.conf", f"Include level{level + 1}.conf\n")
        _code, report = self.report("Include level1.conf\nPasswordAuthentication no\n")
        self.assertEqual(max(item["depth"] for item in report["files"]), 8)
        self.assertEqual(len(report["files"]), 9)
        self.assertTrue(any("depth" in item for item in report["limits"]["reached"]))
        self.assertIn("include depth limit (8) reached",
                      [item["reason"] for item in report["skipped"]])
        self.assertFalse(report["complete"])

    def test_file_limit(self):
        for index in range(70):
            self.write(f"many/{index:03d}.conf", "# empty\n")
        code, out, _err = run_main(str(self.write("sshd_config",
                                                  "Include many/*.conf\n"
                                                  "PasswordAuthentication no\n")))
        self.assertEqual(code, 0)
        self.assertIn("WARNING: file limit reached: at most 64 files", out)
        _code, report = self.report("Include many/*.conf\nPasswordAuthentication no\n")
        self.assertEqual(len(report["files"]), 64)
        self.assertEqual(len(report["skipped"]), 7)
        self.assertFalse(report["complete"])

    def test_include_context_is_restored(self):
        self.write("match.conf", "Match User bob\n  X11Forwarding yes\n")
        _code, report = self.report("Include match.conf\nPermitRootLogin yes\n"
                                    "PasswordAuthentication no\n")
        rules = self.rules(report)
        self.assertEqual(rules["permit_root_login"][0]["block"], "global")
        self.assertEqual(rules["x11_forwarding"][0]["block"], "Match User bob")

    def test_include_inside_match_belongs_to_the_block(self):
        self.write("inner.conf", "PermitRootLogin yes\n")
        _code, report = self.report("PasswordAuthentication no\nMatch Group admins\n"
                                    "  Include inner.conf\n")
        self.assertEqual(self.rules(report)["permit_root_login"][0]["block"],
                         "Match Group admins")

    def test_symlinked_and_large_included_files_are_skipped(self):
        target = self.write("real.conf", "PermitRootLogin yes\n")
        (self.dir / "link.conf").symlink_to(target)
        self.write("big.conf", b"#" * (ssh_audit.MAX_FILE_BYTES + 1))
        _code, report = self.report("Include link.conf big.conf\nPasswordAuthentication no\n")
        reasons = {Path(item["path"]).name: item["reason"] for item in report["skipped"]}
        self.assertEqual(reasons, {"link.conf": "symlink not followed",
                                   "big.conf": "larger than 1 MiB"})
        self.assertNotIn("permit_root_login", self.rules(report))
        self.assertFalse(report["complete"])

    def test_directory_include_is_skipped(self):
        (self.dir / "adir").mkdir()
        _code, report = self.report("Include adir\nPasswordAuthentication no\n")
        self.assertEqual(report["skipped"][0]["reason"], "not a regular file")


class ClientTests(Base):
    def client(self, text: str) -> tuple[int, dict]:
        return self.report(text, "--client", name="config")

    def test_client_rules_and_host_blocks(self):
        text = """\
Host *
  ForwardAgent yes
  StrictHostKeyChecking no
Host lab.example
  StrictHostKeyChecking off
  ForwardAgent yes
  UserKnownHostsFile /dev/null
  PasswordAuthentication yes
  Ciphers +aes128-cbc
  HostKeyAlgorithms +ssh-rsa
"""
        code, report = self.client(text)
        self.assertEqual(code, 1)
        self.assertEqual(report["mode"], "client")
        rules = self.rules(report)
        strict = {item["block"]: item["severity"] for item in rules["strict_host_key_checking_off"]}
        self.assertEqual(strict, {"Host *": "high", "Host lab.example": "medium"})
        agent = {item["block"]: item["severity"] for item in rules["forward_agent"]}
        self.assertEqual(agent, {"Host *": "medium", "Host lab.example": "info"})
        self.assertEqual(rules["known_hosts_dev_null"][0]["severity"], "high")
        self.assertEqual(rules["password_authentication"][0]["severity"], "info")
        self.assertIn("weak_ciphers", rules)
        self.assertIn("weak_key_algorithms", rules)
        blocks = {block["block"]: block["all_hosts"] for block in report["blocks"]}
        self.assertEqual(blocks, {"global": True, "Host *": True, "Host lab.example": False})
        self.assertIn("ssh -G", report["effective_config_note"])

    def test_global_section_and_match_all_count_as_all_hosts(self):
        code, report = self.client("StrictHostKeyChecking no\nMatch all\n  ForwardAgent yes\n"
                                   "Match host *.internal\n  ForwardAgent yes\n")
        rules = self.rules(report)
        self.assertEqual(rules["strict_host_key_checking_off"][0]["severity"], "high")
        agent = {item["block"]: item["severity"] for item in rules["forward_agent"]}
        self.assertEqual(agent, {"Match all": "medium", "Match host *.internal": "info"})
        self.assertEqual(code, 1)

    def test_safe_client_configuration(self):
        code, report = self.client("Host *\n  StrictHostKeyChecking accept-new\n"
                                   "  ForwardAgent no\n")
        self.assertEqual(code, 0)
        self.assertEqual(report["findings"], [])
        defaults = {item["key"] for item in report["defaults"]}
        self.assertIn("StrictHostKeyChecking", defaults)  # only set inside a Host block

    def test_client_default_path_uses_home(self):
        home = self.dir / "home"
        self.write("home/.ssh/config", "Host *\n  StrictHostKeyChecking no\n")
        with mock.patch.dict(os.environ, {"HOME": str(home)}):
            code, out, _err = run_main("--client", "--json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["config"], str(home / ".ssh" / "config"))
        with mock.patch.dict(os.environ, {"HOME": str(self.dir / "nohome")}):
            code, out, err = run_main("--client")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("Error: no SSH client configuration found", err)


class ServerDefaultPathTests(Base):
    def test_termux_prefix_is_checked_first(self):
        self.write("usr/etc/ssh/sshd_config", SECURE_SERVER)
        with mock.patch.dict(os.environ, {"PREFIX": str(self.dir / "usr")}):
            code, out, _err = run_main("--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["config"], str(self.dir / "usr/etc/ssh/sshd_config"))

    def test_no_default_configuration(self):
        with mock.patch.dict(os.environ, {"PREFIX": str(self.dir / "none")}), \
                mock.patch.object(ssh_audit.os.path, "lexists",
                                  side_effect=lambda p: False):
            code, _out, err = run_main()
        self.assertEqual(code, 2)
        self.assertIn("no sshd_config found", err)


class ErrorAndOutputTests(Base):
    def test_errors_exit_2_without_traceback(self):
        target = self.write("real", SECURE_SERVER)
        (self.dir / "link").symlink_to(target)
        big = self.write("big", b"#" * (ssh_audit.MAX_FILE_BYTES + 1))
        cases = {str(self.dir / "missing"): "configuration file not found",
                 str(self.dir / "link"): "symlink not followed",
                 str(self.dir): "not a regular file",
                 str(big): "larger than 1 MiB"}
        for path, message in cases.items():
            with self.subTest(path=path):
                result = subprocess.run([sys.executable, str(TOOL), path], capture_output=True,
                                        text=True, stdin=subprocess.DEVNULL, timeout=30)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr.startswith("Error: "), result.stderr)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_usage_errors(self):
        for args in (["--bogus"], ["--json", "--format", "text"], ["a", "b"]):
            with self.subTest(args=args):
                code, _out, err = run_main(*args)
                self.assertEqual(code, 2)
                self.assertIn("usage:", err)

    def test_json_schema_and_determinism(self):
        self.write("conf.d/a.conf", "StrictModes no\n")
        path = self.write("sshd_config", "Include conf.d/*.conf\nPermitRootLogin yes\n"
                                         "Match User x\n  X11Forwarding yes\n")
        _code, first, _ = run_main(str(path), "--json")
        _code, second, _ = run_main(str(path), "--format", "json")
        self.assertEqual(first, second)
        report = json.loads(first)
        self.assertEqual(set(report), REPORT_KEYS)
        self.assertEqual(report["tool"], "ssh_audit")
        self.assertEqual(set(report["summary"]), {"high", "medium", "low", "info", "total"})
        self.assertEqual(set(report["limits"]), {"max_file_bytes", "max_files",
                                                 "max_include_depth", "max_listed", "reached"})
        self.assertEqual(report["limits"]["max_files"], 64)
        for item in report["findings"]:
            self.assertEqual(set(item), FINDING_KEYS)
            self.assertIn(item["severity"], ssh_audit.SEVERITIES)
        for block in report["blocks"]:
            self.assertEqual(set(block), {"all_hosts", "block", "criteria", "file", "kind",
                                          "line", "settings"})
        self.assertEqual(list(json.loads(first)), sorted(json.loads(first)))

    def test_text_output_is_sanitized_and_complete(self):
        path = self.write("sshd_config", "PermitRootLogin yes\n"
                          "Match User \x1b[31mevil\x1b]0;title\x07\n  X11Forwarding yes\n")
        code, out, _err = run_main(str(path))
        self.assertEqual(code, 1)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\x07", out)
        self.assertIn("MFORCE / SSH CONFIG AUDIT (server) - OFFLINE", out)
        self.assertIn("Recommendations:", out)
        self.assertIn("Not set in the global section", out)
        self.assertIn("sshd -T", out)
        self.assertIn("(OpenSSH default)", out)

    def test_long_values_are_clipped(self):
        long_value = "x" * 500
        _code, report = self.report(f"PasswordAuthentication no\nPermitUserEnvironment {long_value}\n")
        value = self.rules(report)["permit_user_environment"][0]["value"]
        self.assertEqual(len(value), ssh_audit.MAX_VALUE_LENGTH)
        self.assertTrue(value.endswith("..."))

    def test_unparsed_listing_is_bounded(self):
        _code, report = self.report("PasswordAuthentication no\n" + "!bad\n" * 80)
        self.assertEqual(report["unparsed_lines"]["count"], 80)
        self.assertEqual(len(report["unparsed_lines"]["items"]), ssh_audit.MAX_LISTED)


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperTests(Base):
    def run_wrapper(self, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "TERM": "dumb"}
        return subprocess.run(["bash", str(WRAPPER), *args], cwd=ROOT, capture_output=True,
                               text=True, stdin=subprocess.DEVNULL, timeout=30, env=env)

    def test_help(self):
        help_text = (ROOT / "src/lib/sec602/sec602.help").read_text(encoding="utf-8")
        for flag in ("--help", "-h"):
            result = self.run_wrapper(flag)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(help_text.strip(), result.stdout)

    def test_non_interactive_run(self):
        path = self.write("sshd_config", SECURE_SERVER)
        result = self.run_wrapper(str(path), "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["findings"], [])
        path = self.write("bad_config", "PermitRootLogin yes\n")
        result = self.run_wrapper(str(path))
        self.assertEqual(result.returncode, 1)
        self.assertIn("permit_root_login", result.stdout)
        self.assertNotIn("Press Enter", result.stdout)

    def test_interactive_mode_without_input_ends(self):
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("SSH Config Auditor", result.stdout)
        self.assertNotIn("Press Enter", result.stdout)

    def test_module_files_are_consistent(self):
        lib = ROOT / "src/lib/sec602"
        metadata = json.loads((lib / "sec602.json").read_text(encoding="utf-8"))
        manifest = json.loads((ROOT / "src/plugins/defensive/sec602/manifest.json")
                              .read_text(encoding="utf-8"))
        for key in ("id", "name", "category", "entry", "enabled", "version"):
            self.assertEqual(metadata[key], manifest[key])
        self.assertEqual(manifest["permission"], "local")
        self.assertIn("enabled=true\nversion=1.0.0\nmode=terminal\n",
                      (lib / "sec602.conf").read_text(encoding="utf-8"))
        for path in (lib / "sec602.sh", WRAPPER):
            self.assertTrue(os.access(path, os.X_OK), path)


if __name__ == "__main__":
    unittest.main()
