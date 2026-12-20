#!/usr/bin/env python3
"""Offline audit of OpenSSH server (sshd_config) and client (ssh_config) files.

The files are parsed the way OpenSSH reads them: keywords are case-insensitive,
"Key value" and "Key=value" are both accepted, the first value of a keyword
wins, and Include directives (with glob patterns) are followed up to a depth of
8 and at most 64 files. Match and Host blocks are reported separately with
their criteria. Nothing is executed and nothing is sent over the network; the
effective server configuration is only shown by "sshd -T", which this tool
never runs.

Exit codes: 0 = no medium or higher finding; 1 = at least one medium or high
finding; 2 = usage error or the main configuration file could not be read.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import fnmatch
import glob
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.mforce.toolkit import (EXIT_ISSUES, EXIT_OK, build_parser,  # noqa: E402
                                emit, error, open_regular_file, render_table,
                                run_main)

MAX_FILE_BYTES = 1024 * 1024
MAX_FILES = 64
MAX_INCLUDE_DEPTH = 8
MAX_LISTED = 50
MAX_VALUE_LENGTH = 200
SEVERITIES = ("info", "low", "medium", "high")
RANK = {name: index for index, name in enumerate(SEVERITIES)}
EFFECTIVE_NOTE = {
    "server": ("The effective server configuration (defaults, Match evaluation and "
               "compiled-in options) is shown by 'sshd -T' run as root; this tool only "
               "reads files and never runs it."),
    "client": ("The effective client configuration for a host is shown by "
               "'ssh -G <host>'; this tool only reads files and never runs it."),
}

# Old keyword names that OpenSSH still accepts as aliases.
ALIASES = {
    "challengeresponseauthentication": "kbdinteractiveauthentication",
    "pubkeyacceptedkeytypes": "pubkeyacceptedalgorithms",
    "hostbasedacceptedkeytypes": "hostbasedacceptedalgorithms",
}
DISPLAY = {
    "permitrootlogin": "PermitRootLogin",
    "passwordauthentication": "PasswordAuthentication",
    "kbdinteractiveauthentication": "KbdInteractiveAuthentication",
    "permitemptypasswords": "PermitEmptyPasswords",
    "protocol": "Protocol",
    "x11forwarding": "X11Forwarding",
    "maxauthtries": "MaxAuthTries",
    "logingracetime": "LoginGraceTime",
    "permituserenvironment": "PermitUserEnvironment",
    "allowagentforwarding": "AllowAgentForwarding",
    "allowtcpforwarding": "AllowTcpForwarding",
    "ciphers": "Ciphers",
    "macs": "MACs",
    "kexalgorithms": "KexAlgorithms",
    "hostkeyalgorithms": "HostKeyAlgorithms",
    "pubkeyacceptedalgorithms": "PubkeyAcceptedAlgorithms",
    "hostbasedacceptedalgorithms": "HostbasedAcceptedAlgorithms",
    "casignaturealgorithms": "CASignatureAlgorithms",
    "useprivilegeseparation": "UsePrivilegeSeparation",
    "strictmodes": "StrictModes",
    "usepam": "UsePAM",
    "pubkeyauthentication": "PubkeyAuthentication",
    "stricthostkeychecking": "StrictHostKeyChecking",
    "userknownhostsfile": "UserKnownHostsFile",
    "forwardagent": "ForwardAgent",
}
# Upstream OpenSSH defaults for security-relevant keywords (portable 9.x).
SERVER_DEFAULTS = {
    "permitrootlogin": "prohibit-password",
    "passwordauthentication": "yes",
    "kbdinteractiveauthentication": "yes",
    "permitemptypasswords": "no",
    "x11forwarding": "no",
    "maxauthtries": "6",
    "logingracetime": "120",
    "permituserenvironment": "no",
    "allowagentforwarding": "yes",
    "allowtcpforwarding": "yes",
    "strictmodes": "yes",
    "usepam": "no",
    "pubkeyauthentication": "yes",
    "ciphers": "built-in list (no CBC, 3DES, arcfour or blowfish)",
    "macs": "built-in list (no MD5 or truncated SHA-1)",
    "kexalgorithms": "built-in list (no SHA-1 key exchange)",
    "pubkeyacceptedalgorithms": "built-in list (no ssh-rsa SHA-1 or ssh-dss)",
}
CLIENT_DEFAULTS = {
    "stricthostkeychecking": "ask",
    "userknownhostsfile": "~/.ssh/known_hosts ~/.ssh/known_hosts2",
    "forwardagent": "no",
    "passwordauthentication": "yes",
    "ciphers": "built-in list (no CBC, 3DES, arcfour or blowfish)",
    "macs": "built-in list (no MD5 or truncated SHA-1)",
    "kexalgorithms": "built-in list (no SHA-1 key exchange)",
    "hostkeyalgorithms": "built-in list (no ssh-rsa SHA-1 or ssh-dss)",
}

KNOWN_CIPHERS = ("3des-cbc", "aes128-cbc", "aes192-cbc", "aes256-cbc", "aes128-ctr",
                 "aes192-ctr", "aes256-ctr", "aes128-gcm@openssh.com",
                 "aes256-gcm@openssh.com", "arcfour", "arcfour128", "arcfour256",
                 "blowfish-cbc", "cast128-cbc", "chacha20-poly1305@openssh.com",
                 "rijndael-cbc@lysator.liu.se")
KNOWN_MACS = ("hmac-md5", "hmac-md5-96", "hmac-md5-etm@openssh.com",
              "hmac-md5-96-etm@openssh.com", "hmac-sha1", "hmac-sha1-96",
              "hmac-sha1-etm@openssh.com", "hmac-sha1-96-etm@openssh.com",
              "hmac-sha2-256", "hmac-sha2-512", "hmac-sha2-256-etm@openssh.com",
              "hmac-sha2-512-etm@openssh.com", "umac-64@openssh.com",
              "umac-128@openssh.com", "umac-64-etm@openssh.com",
              "umac-128-etm@openssh.com")
WEAK_KEX = ("diffie-hellman-group1-sha1", "diffie-hellman-group14-sha1",
            "diffie-hellman-group-exchange-sha1")
KNOWN_KEX = WEAK_KEX + ("curve25519-sha256", "curve25519-sha256@libssh.org",
                        "diffie-hellman-group14-sha256", "diffie-hellman-group16-sha512",
                        "diffie-hellman-group18-sha512",
                        "diffie-hellman-group-exchange-sha256", "ecdh-sha2-nistp256",
                        "ecdh-sha2-nistp384", "ecdh-sha2-nistp521",
                        "sntrup761x25519-sha512@openssh.com", "mlkem768x25519-sha256")
WEAK_KEY_ALGORITHMS = ("ssh-dss", "ssh-rsa", "ssh-dss-cert-v01@openssh.com",
                       "ssh-rsa-cert-v01@openssh.com")
KNOWN_KEY_ALGORITHMS = WEAK_KEY_ALGORITHMS + (
    "ssh-ed25519", "rsa-sha2-256", "rsa-sha2-512", "ecdsa-sha2-nistp256",
    "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521", "sk-ssh-ed25519@openssh.com",
    "ssh-ed25519-cert-v01@openssh.com", "rsa-sha2-256-cert-v01@openssh.com",
    "rsa-sha2-512-cert-v01@openssh.com")
ALGORITHM_KEYS = ("ciphers", "macs", "kexalgorithms", "hostkeyalgorithms",
                  "pubkeyacceptedalgorithms", "hostbasedacceptedalgorithms",
                  "casignaturealgorithms")


def cipher_severity(name: str) -> str | None:
    if name.endswith("-cbc") or "-cbc@" in name or name.startswith(("3des", "arcfour", "blowfish")):
        return "medium"
    return None


def mac_severity(name: str) -> str | None:
    if name.startswith(("hmac-md5", "hmac-sha1-96")):
        return "medium"
    if name in ("hmac-sha1", "umac-64@openssh.com"):
        return "low"
    return None


def kex_severity(name: str) -> str | None:
    return "medium" if name in WEAK_KEX else None


def key_severity(name: str) -> str | None:
    return "medium" if name in WEAK_KEY_ALGORITHMS else None


ALGORITHM_RULES = {
    "ciphers": ("weak_ciphers", cipher_severity, KNOWN_CIPHERS,
                ("Remove CBC, 3DES, arcfour and blowfish ciphers; keep "
                 "chacha20-poly1305@openssh.com, aes*-gcm@openssh.com and aes*-ctr.")),
    "macs": ("weak_macs", mac_severity, KNOWN_MACS,
             ("Remove MD5, truncated SHA-1 and non-ETM SHA-1/UMAC-64 MACs; prefer "
              "hmac-sha2-*-etm@openssh.com and umac-128-etm@openssh.com.")),
    "kexalgorithms": ("weak_kex", kex_severity, KNOWN_KEX,
                      ("Remove SHA-1 key exchange; prefer sntrup761x25519-sha512, "
                       "curve25519-sha256 and diffie-hellman-group16/18 with SHA-2.")),
}
for _key in ("hostkeyalgorithms", "pubkeyacceptedalgorithms", "hostbasedacceptedalgorithms",
             "casignaturealgorithms"):
    ALGORITHM_RULES[_key] = (
        "weak_key_algorithms", key_severity, KNOWN_KEY_ALGORITHMS,
        ("Remove ssh-dss and ssh-rsa (SHA-1 signatures); use ssh-ed25519, ecdsa-sha2-* "
         "or rsa-sha2-256/512."))


@dataclass
class Setting:
    keyword: str
    tokens: list[str]
    file: str
    line: int


@dataclass
class Block:
    kind: str  # global, match or host
    criteria: str
    file: str | None
    line: int | None
    all_hosts: bool
    settings: dict[str, Setting] = field(default_factory=dict)

    @property
    def label(self) -> str:
        if self.kind == "global":
            return "global"
        return f"{'Match' if self.kind == 'match' else 'Host'} {self.criteria}".rstrip()


def tokenize(text: str) -> list[str] | None:
    """Split arguments like OpenSSH: whitespace, double quotes, '#' comments."""
    tokens: list[str] = []
    current: list[str] = []
    quoted = False
    started = False
    for char in text:
        if quoted:
            if char == '"':
                quoted = False
            else:
                current.append(char)
        elif char == '"':
            quoted = True
            started = True
        elif char in " \t":
            if started or current:
                tokens.append("".join(current))
                current, started = [], False
        elif char == "#" and not current and not started:
            break
        else:
            current.append(char)
    if quoted:
        return None
    if started or current:
        tokens.append("".join(current))
    return tokens


def split_keyword(line: str) -> tuple[str, str] | None:
    """Return ``(keyword, rest)`` for ``Key value`` or ``Key=value`` lines."""
    index = 0
    while index < len(line) and (line[index].isascii() and line[index].isalnum()):
        index += 1
    keyword = line[:index]
    if not keyword or not keyword[0].isalpha():
        return None
    rest = line[index:]
    stripped = rest.lstrip(" \t")
    if stripped.startswith("="):
        stripped = stripped[1:].lstrip(" \t")
    elif rest and stripped == rest:
        return None  # keyword directly followed by another character
    return keyword, stripped


class ConfigParser:
    def __init__(self, mode: str, base_dir: Path) -> None:
        self.mode = mode
        self.base_dir = base_dir
        self.blocks = [Block("global", "", None, None, True)]
        self.files: list[dict[str, object]] = []
        self.skipped: list[dict[str, object]] = []
        self.limits_reached: list[str] = []
        self.duplicates: list[dict[str, object]] = []
        self.duplicate_count = 0
        self.unparsed: list[dict[str, object]] = []
        self.unparsed_count = 0
        self.include_notes: list[dict[str, object]] = []
        self._seen: set[tuple[int, int]] = set()
        self._active: set[tuple[int, int]] = set()

    def _limit(self, message: str) -> None:
        if message not in self.limits_reached:
            self.limits_reached.append(message)

    def _skip(self, path: str, reason: str, origin: tuple[str, int] | None) -> None:
        entry: dict[str, object] = {"path": path, "reason": reason}
        if origin:
            entry["included_from"] = f"{origin[0]}:{origin[1]}"
        self.skipped.append(entry)

    def _unparsed(self, file: str, line: int, reason: str) -> None:
        self.unparsed_count += 1
        if len(self.unparsed) < MAX_LISTED:
            self.unparsed.append({"file": file, "line": line, "reason": reason})

    def parse_main(self, path: Path) -> None:
        self.parse_file(path, 0, self.blocks[0], None, main=True)

    def parse_file(self, path: Path, depth: int, block: Block,
                   origin: tuple[str, int] | None, main: bool = False) -> None:
        name = str(path)
        if len(self.files) >= MAX_FILES:
            self._limit(f"file limit reached: at most {MAX_FILES} files are parsed")
            self._skip(name, f"file limit ({MAX_FILES}) reached", origin)
            return
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            if main:
                raise ValueError(f"configuration file not found: {name}") from None
            self._skip(name, "not found", origin)
            return
        except OSError as exc:
            if main:
                raise ValueError(f"cannot inspect {name}: {exc.strerror}") from None
            self._skip(name, f"cannot inspect: {exc.strerror}", origin)
            return
        problem = None
        if stat.S_ISLNK(info.st_mode):
            problem = "symlink not followed"
        elif not stat.S_ISREG(info.st_mode):
            problem = "not a regular file"
        elif (info.st_dev, info.st_ino) in self._active:
            problem = "include loop"
        elif (info.st_dev, info.st_ino) in self._seen:
            problem = "already included"
        elif info.st_size > MAX_FILE_BYTES:
            problem = "larger than 1 MiB"
        if problem:
            if main:
                raise ValueError(f"{name}: {problem}")
            self._skip(name, problem, origin)
            return
        try:
            with open_regular_file(path) as handle:
                data = handle.read(MAX_FILE_BYTES + 1)
        except (OSError, ValueError) as exc:
            reason = exc.strerror if isinstance(exc, OSError) and exc.strerror else str(exc)
            if main:
                raise ValueError(f"cannot read {name}: {reason}") from None
            self._skip(name, f"unreadable: {reason}", origin)
            return
        if len(data) > MAX_FILE_BYTES:
            if main:
                raise ValueError(f"{name}: larger than 1 MiB")
            self._skip(name, "larger than 1 MiB", origin)
            return
        key = (info.st_dev, info.st_ino)
        self._seen.add(key)
        self._active.add(key)
        lines = data.decode("utf-8", errors="replace").split("\n")
        record: dict[str, object] = {"path": name, "depth": depth, "lines": len(lines)}
        if origin:
            record["included_from"] = f"{origin[0]}:{origin[1]}"
        self.files.append(record)
        try:
            current = block
            for number, raw in enumerate(lines, 1):
                current = self._line(raw, name, number, depth, current)
        finally:
            self._active.discard(key)

    def _line(self, raw: str, file: str, number: int, depth: int, block: Block) -> Block:
        line = raw.rstrip("\r").strip(" \t\f\v")
        if not line or line.startswith("#"):
            return block
        parts = split_keyword(line)
        if parts is None:
            self._unparsed(file, number, "not a keyword line")
            return block
        keyword, rest = parts
        tokens = tokenize(rest)
        if tokens is None:
            self._unparsed(file, number, "unbalanced quotes")
            return block
        lowered = keyword.lower()
        if lowered == "include":
            if not tokens:
                self._unparsed(file, number, "Include without a path")
            else:
                self._include(tokens, file, number, depth, block)
            return block
        if lowered == "match" or (lowered == "host" and self.mode == "client"):
            if not tokens:
                self._unparsed(file, number, f"{keyword} without criteria")
                return block
            kind = "match" if lowered == "match" else "host"
            new = Block(kind, " ".join(tokens), file, number, self._all_hosts(kind, tokens))
            self.blocks.append(new)
            return new
        if not tokens:
            self._unparsed(file, number, f"{keyword} without a value")
            return block
        canonical = ALIASES.get(lowered, lowered)
        if canonical in block.settings:
            self.duplicate_count += 1
            first = block.settings[canonical]
            if len(self.duplicates) < MAX_LISTED:
                self.duplicates.append({
                    "key": keyword, "file": file, "line": number, "block": block.label,
                    "first_file": first.file, "first_line": first.line})
        else:
            block.settings[canonical] = Setting(keyword, tokens, file, number)
        return block

    @staticmethod
    def _all_hosts(kind: str, tokens: list[str]) -> bool:
        lowered = [token.lower() for token in tokens]
        if kind == "host":
            return "*" in lowered
        if all(token in ("all", "canonical", "final") for token in lowered):
            return "all" in lowered
        return lowered == ["host", "*"]

    def _include(self, patterns: list[str], file: str, number: int, depth: int,
                 block: Block) -> None:
        origin = (file, number)
        for pattern in patterns:
            expanded = os.path.expanduser(pattern)
            if not os.path.isabs(expanded):
                expanded = str(self.base_dir / expanded)
            if glob.has_magic(expanded):
                matches = sorted(glob.glob(expanded))
            else:
                matches = [expanded] if os.path.lexists(expanded) else []
            if not matches:
                if len(self.include_notes) < MAX_LISTED:
                    self.include_notes.append({"file": file, "line": number,
                                               "pattern": pattern, "matches": 0})
                continue
            for match in matches:
                if depth + 1 > MAX_INCLUDE_DEPTH:
                    self._limit(f"include depth limit reached: at most {MAX_INCLUDE_DEPTH} "
                                "nested Include levels are followed")
                    self._skip(match, f"include depth limit ({MAX_INCLUDE_DEPTH}) reached",
                               origin)
                    continue
                self.parse_file(Path(match), depth + 1, block, origin)


def clip(text: str) -> str:
    return text if len(text) <= MAX_VALUE_LENGTH else text[:MAX_VALUE_LENGTH - 3] + "..."


class Auditor:
    def __init__(self, parser: ConfigParser, main_file: str) -> None:
        self.parser = parser
        self.main_file = main_file
        self.findings: list[dict[str, object]] = []

    def add(self, rule: str, severity: str, block: Block, key: str, value: str,
            message: str, recommendation: str, setting: Setting | None) -> None:
        self.findings.append({
            "rule": rule, "severity": severity, "block": block.label,
            "key": DISPLAY.get(key, key) if setting is None else setting.keyword,
            "value": clip(value), "message": message, "recommendation": recommendation,
            "file": setting.file if setting else self.main_file,
            "line": setting.line if setting else None,
            "source": "config" if setting else "default",
        })

    @staticmethod
    def first(setting: Setting) -> str:
        return setting.tokens[0]

    def algorithms(self, block: Block) -> None:
        for key in ALGORITHM_KEYS:
            setting = block.settings.get(key)
            if setting is None:
                continue
            rule, judge, known, recommendation = ALGORITHM_RULES[key]
            value = self.first(setting)
            if value.startswith("-"):
                continue  # removing algorithms from the default list never weakens it
            weak: dict[str, str] = {}
            for item in value.lstrip("+^").split(","):
                item = item.strip().lower()
                if not item:
                    continue
                if "*" in item or "?" in item:
                    for name in known:
                        if fnmatch.fnmatchcase(name, item) and judge(name):
                            weak[name] = judge(name)  # type: ignore[assignment]
                elif judge(item):
                    weak[item] = judge(item)  # type: ignore[assignment]
            if weak:
                severity = max(weak.values(), key=RANK.__getitem__)
                names = ",".join(sorted(weak))
                self.add(rule, severity, block, key, names,
                         f"{setting.keyword} enables weak algorithms: {names}",
                         recommendation, setting)

    # -- server rules ------------------------------------------------------
    def server_block(self, block: Block) -> None:
        get = block.settings.get

        def yes(key: str) -> Setting | None:
            setting = get(key)
            return setting if setting and self.first(setting).lower() == "yes" else None

        setting = get("permitrootlogin")
        if setting and self.first(setting).lower() == "yes":
            self.add("permit_root_login", "high", block, "permitrootlogin", "yes",
                     "root may log in with a password",
                     "Set 'PermitRootLogin no' (or 'prohibit-password' for key-only root).",
                     setting)
        if (setting := yes("passwordauthentication")):
            self.add("password_authentication", "medium", block, "passwordauthentication",
                     "yes", "password logins are allowed (brute-force target)",
                     "Use keys and set 'PasswordAuthentication no'.", setting)
        if (setting := yes("kbdinteractiveauthentication")):
            self.add("kbd_interactive_authentication", "medium", block,
                     "kbdinteractiveauthentication", "yes",
                     "keyboard-interactive (usually PAM password) logins are allowed",
                     f"Set '{setting.keyword} no' unless a second factor needs it.", setting)
        if (setting := yes("permitemptypasswords")):
            self.add("permit_empty_passwords", "high", block, "permitemptypasswords", "yes",
                     "accounts with empty passwords may log in",
                     "Set 'PermitEmptyPasswords no'.", setting)
        setting = get("protocol")
        if setting and "1" in [part.strip() for part in self.first(setting).split(",")]:
            self.add("protocol_1", "high", block, "protocol", self.first(setting),
                     "SSH protocol 1 is requested (broken; removed from OpenSSH 7.4+)",
                     "Remove the Protocol line; only protocol 2 is supported.", setting)
        if (setting := yes("x11forwarding")):
            self.add("x11_forwarding", "low", block, "x11forwarding", "yes",
                     "X11 forwarding is enabled", "Set 'X11Forwarding no' if unused.", setting)
        setting = get("maxauthtries")
        if setting:
            value = self.first(setting)
            if not value.isdigit():
                self.add("invalid_value", "info", block, "maxauthtries", value,
                         "MaxAuthTries is not a number; sshd will refuse to start",
                         "Use a whole number such as 3.", setting)
            elif int(value) > 6:
                self.add("max_auth_tries", "low", block, "maxauthtries", value,
                         "more than 6 authentication attempts per connection",
                         "Set 'MaxAuthTries 3' to 6.", setting)
        setting = get("logingracetime")
        if setting:
            value = self.first(setting)
            seconds = parse_time(value)
            if seconds is None:
                self.add("invalid_value", "info", block, "logingracetime", value,
                         "LoginGraceTime is not a valid time value",
                         "Use seconds or a time like 1m.", setting)
            elif seconds == 0 or seconds > 120:
                text = "no limit" if seconds == 0 else f"{seconds} seconds"
                self.add("login_grace_time", "low", block, "logingracetime", value,
                         f"unauthenticated connections may stay open ({text})",
                         "Set 'LoginGraceTime 30' to 60.", setting)
        setting = get("permituserenvironment")
        if setting and self.first(setting).lower() != "no":
            value = self.first(setting)
            severity = "medium" if value.lower() == "yes" else "low"
            self.add("permit_user_environment", severity, block, "permituserenvironment",
                     value, "users may set environment variables (e.g. LD_PRELOAD) at login",
                     "Set 'PermitUserEnvironment no'.", setting)
        if (setting := yes("allowagentforwarding")):
            self.add("agent_forwarding", "info", block, "allowagentforwarding", "yes",
                     "agent forwarding is allowed",
                     "Set 'AllowAgentForwarding no' if users do not need it.", setting)
        setting = get("allowtcpforwarding")
        if setting and self.first(setting).lower() in ("yes", "all", "local", "remote"):
            self.add("tcp_forwarding", "info", block, "allowtcpforwarding",
                     self.first(setting), "TCP port forwarding is allowed",
                     "Set 'AllowTcpForwarding no' if tunnels are not needed.", setting)
        self.algorithms(block)
        setting = get("useprivilegeseparation")
        if setting and self.first(setting).lower() == "no":
            self.add("privilege_separation_off", "medium", block, "useprivilegeseparation",
                     "no", "privilege separation is disabled (option obsolete since 7.5)",
                     "Remove the UsePrivilegeSeparation line.", setting)
        setting = get("strictmodes")
        if setting and self.first(setting).lower() == "no":
            self.add("strict_modes_off", "medium", block, "strictmodes", "no",
                     "sshd does not check permissions of users' key files",
                     "Set 'StrictModes yes'.", setting)

    def server_defaults(self, block: Block) -> None:
        get = block.settings.get
        if "passwordauthentication" not in block.settings:
            self.add("password_authentication", "medium", block, "passwordauthentication",
                     "yes (default)", "PasswordAuthentication is not set; the OpenSSH "
                     "default allows password logins",
                     "Use keys and set 'PasswordAuthentication no'.", None)
        usepam = get("usepam")
        if ("kbdinteractiveauthentication" not in block.settings and usepam
                and self.first(usepam).lower() == "yes"):
            self.add("kbd_interactive_authentication", "medium", block,
                     "kbdinteractiveauthentication", "yes (default)",
                     "KbdInteractiveAuthentication is not set; with UsePAM yes the default "
                     "allows PAM password logins",
                     "Set 'KbdInteractiveAuthentication no'.", None)

    # -- client rules ------------------------------------------------------
    def client_block(self, block: Block) -> None:
        get = block.settings.get
        setting = get("stricthostkeychecking")
        if setting and self.first(setting).lower() in ("no", "off"):
            severity = "high" if block.all_hosts else "medium"
            self.add("strict_host_key_checking_off", severity, block,
                     "stricthostkeychecking", self.first(setting),
                     "host keys are accepted without verification (man-in-the-middle risk)",
                     "Use 'StrictHostKeyChecking ask' or 'accept-new'.", setting)
        setting = get("userknownhostsfile")
        if setting and any(token == "/dev/null" for token in setting.tokens):
            self.add("known_hosts_dev_null", "high", block, "userknownhostsfile",
                     "/dev/null", "known host keys are discarded, so every key is new",
                     "Remove 'UserKnownHostsFile /dev/null'.", setting)
        setting = get("forwardagent")
        if setting and self.first(setting).lower() not in ("no", "none"):
            severity = "medium" if block.all_hosts else "info"
            self.add("forward_agent", severity, block, "forwardagent", self.first(setting),
                     "the SSH agent is forwarded; a compromised server can use your keys",
                     "Forward the agent only to specific trusted hosts, or use ProxyJump.",
                     setting)
        self.algorithms(block)
        setting = get("passwordauthentication")
        if setting and self.first(setting).lower() == "yes":
            self.add("password_authentication", "info", block, "passwordauthentication",
                     "yes", "password authentication is offered",
                     "Prefer key-based logins where the server supports them.", setting)

    def run(self) -> list[dict[str, object]]:
        mode = self.parser.mode
        for block in self.parser.blocks:
            if mode == "server":
                self.server_block(block)
            else:
                self.client_block(block)
        if mode == "server":
            self.server_defaults(self.parser.blocks[0])
        self.findings.sort(key=lambda item: (-RANK[str(item["severity"])], str(item["file"]),
                                             item["line"] or 0, str(item["rule"]),
                                             str(item["block"])))
        return self.findings


def parse_time(value: str) -> int | None:
    """Parse an sshd time value (``90``, ``2m``, ``1h30m``) into seconds."""
    units = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
    total = 0
    number = ""
    text = value.lower()
    if not text:
        return None
    index = 0
    while index < len(text):
        char = text[index]
        if char.isdigit():
            number += char
        elif char in units and number:
            total += int(number) * units[char]
            number = ""
        else:
            return None
        index += 1
    if number:
        total += int(number)
    return total


def default_path(mode: str) -> Path:
    if mode == "client":
        candidate = Path.home() / ".ssh" / "config"
        if not os.path.lexists(candidate):
            raise ValueError(f"no SSH client configuration found at {candidate}; "
                             "pass a path")
        return candidate
    candidates = []
    prefix = os.environ.get("PREFIX")
    if prefix:
        candidates.append(Path(prefix) / "etc" / "ssh" / "sshd_config")
    candidates.append(Path("/etc/ssh/sshd_config"))
    for candidate in candidates:
        if os.path.lexists(candidate):
            return candidate
    raise ValueError("no sshd_config found (looked in "
                     + ", ".join(str(c) for c in candidates) + "); pass a path")


def audit(path: Path | None, mode: str) -> dict[str, object]:
    main = path if path is not None else default_path(mode)
    main = Path(os.path.abspath(main))
    parser = ConfigParser(mode, main.parent)
    parser.parse_main(main)
    findings = Auditor(parser, str(main)).run()
    defaults_table = SERVER_DEFAULTS if mode == "server" else CLIENT_DEFAULTS
    global_block = parser.blocks[0]
    defaults = [{"key": DISPLAY[key], "default": value}
                for key, value in sorted(defaults_table.items(), key=lambda kv: DISPLAY[kv[0]])
                if key not in global_block.settings]
    summary = {name: 0 for name in SEVERITIES}
    for item in findings:
        summary[str(item["severity"])] += 1
    summary["total"] = len(findings)
    blocks = [{"block": block.label, "kind": block.kind, "criteria": block.criteria,
               "file": block.file, "line": block.line, "settings": len(block.settings),
               "all_hosts": block.all_hosts if mode == "client" else None}
              for block in parser.blocks]
    return {
        "tool": "ssh_audit",
        "mode": mode,
        "config": str(main),
        "files": parser.files,
        "skipped": parser.skipped,
        "includes_without_match": parser.include_notes,
        "blocks": blocks,
        "findings": findings,
        "summary": summary,
        "defaults": defaults,
        "ignored_duplicates": {"count": parser.duplicate_count, "items": parser.duplicates},
        "unparsed_lines": {"count": parser.unparsed_count, "items": parser.unparsed},
        "limits": {"max_file_bytes": MAX_FILE_BYTES, "max_files": MAX_FILES,
                   "max_include_depth": MAX_INCLUDE_DEPTH, "max_listed": MAX_LISTED,
                   "reached": parser.limits_reached},
        "complete": not (parser.skipped or parser.limits_reached),
        "effective_config_note": EFFECTIVE_NOTE[mode],
    }


def short_path(path: object, base: str) -> str:
    """Show a path relative to the main file's directory when it lies below it."""
    text = str(path)
    return text.removeprefix(base.rstrip("/") + "/")


def render(report: dict) -> list[str]:
    mode = report["mode"]
    base = str(Path(report["config"]).parent)
    lines = [f"MFORCE / SSH CONFIG AUDIT ({mode}) - OFFLINE",
             f"Configuration: {report['config']} ({len(report['files'])} file(s) parsed)"]
    for item in report["files"][1:]:
        lines.append(f"  included: {short_path(item['path'], base)} "
                     f"(from {short_path(item['included_from'], base)})")
    extra = [b for b in report["blocks"] if b["kind"] != "global"]
    lines.append(f"Blocks: global + {len(extra)} {'Match/Host' if mode == 'client' else 'Match'}"
                 " block(s)")
    for block in extra:
        lines.append(f"  {block['block']}  ({short_path(block['file'], base)}:{block['line']}, "
                     f"{block['settings']} setting(s))")
    summary = report["summary"]
    lines.append(f"Findings: {summary['high']} high, {summary['medium']} medium, "
                 f"{summary['low']} low, {summary['info']} info")
    if report["findings"]:
        rows = []
        for item in report["findings"]:
            location = (f"{short_path(item['file'], base)}:{item['line']}"
                        if item["line"] is not None
                        else "(OpenSSH default)")
            rows.append([item["severity"].upper(), item["rule"], item["key"], item["value"],
                         item["block"], location])
        lines.append("")
        lines.extend(render_table(["SEVERITY", "RULE", "KEY", "VALUE", "BLOCK", "LOCATION"],
                                  rows, max_col_width=80))
        lines.append(f"Locations are relative to {base}.")
        lines.append("")
        lines.append("Recommendations:")
        seen = set()
        for item in report["findings"]:
            key = (item["rule"], item["recommendation"])
            if key not in seen:
                seen.add(key)
                lines.append(f"  {item['rule']}: {item['recommendation']}")
    if report["defaults"]:
        lines.append("")
        lines.append("Not set in the global section (OpenSSH default applies):")
        for item in report["defaults"]:
            lines.append(f"  {item['key']}: {item['default']}")
    duplicates = report["ignored_duplicates"]
    if duplicates["count"]:
        lines.append("")
        lines.append(f"Ignored repeated keywords (the first value wins): {duplicates['count']}")
        for item in duplicates["items"]:
            lines.append(f"  {item['key']} at {short_path(item['file'], base)}:{item['line']} "
                         f"({item['block']}); first set at "
                         f"{short_path(item['first_file'], base)}:{item['first_line']}")
    for item in report["includes_without_match"]:
        lines.append(f"NOTE: Include '{item['pattern']}' at {item['file']}:{item['line']} "
                     "matched no files.")
    unparsed = report["unparsed_lines"]
    if unparsed["count"]:
        lines.append(f"WARNING: {unparsed['count']} line(s) could not be parsed "
                     "(sshd would likely reject them):")
        for item in unparsed["items"]:
            lines.append(f"  {item['file']}:{item['line']}: {item['reason']}")
    for item in report["skipped"]:
        origin = f" (included from {item['included_from']})" if "included_from" in item else ""
        lines.append(f"WARNING: not parsed: {item['path']}: {item['reason']}{origin}")
    for message in report["limits"]["reached"]:
        lines.append(f"WARNING: {message}")
    if not report["complete"]:
        lines.append("Coverage is incomplete; settings in the files above were not audited.")
    lines.append(report["effective_config_note"])
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = build_parser(
        "Offline audit of OpenSSH configuration files (sshd_config or ~/.ssh/config).",
        epilog=("Server mode reads PATH or the first existing of $PREFIX/etc/ssh/sshd_config "
                "and /etc/ssh/sshd_config. --client reads PATH or ~/.ssh/config. Files up to "
                "1 MiB; Include up to depth 8 and 64 files. Nothing is executed; the "
                "effective configuration is shown by 'sshd -T' (server) or 'ssh -G' (client)."
                "\nExit code 1 means at least one medium or high finding."),
        prog="ssh_audit.py")
    parser.add_argument("path", nargs="?", help="configuration file to audit")
    parser.add_argument("--client", action="store_true",
                        help="audit an ssh client configuration instead of sshd_config")
    args = parser.parse_args(argv)
    mode = "client" if args.client else "server"
    try:
        report = audit(Path(args.path).expanduser() if args.path else None, mode)
    except (ValueError, OSError) as exc:
        return error(exc)
    emit(report, args.format, render)
    worst = max((RANK[str(item["severity"])] for item in report["findings"]), default=-1)
    return EXIT_ISSUES if worst >= RANK["medium"] else EXIT_OK


if __name__ == "__main__":
    run_main(main)
