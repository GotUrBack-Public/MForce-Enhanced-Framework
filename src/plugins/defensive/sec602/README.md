# SSH Config Auditor (`sec602`)

Audit local OpenSSH server or client configuration files offline for risky settings and weak algorithms.

## Compatibility

- Category: `defensive`
- Legacy entrypoint: `src/functions/sec602.sh`
- Legacy metadata: `src/lib/sec602/sec602.json` (present and verified by doctor)
- Implementation: `src/defensive/ssh_audit.py` (Python 3.10+, standard library only)
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module.

## What it checks

The tool reads configuration files only. It never runs `sshd`, `ssh` or any other program and never opens a network connection.

Parsing follows OpenSSH: keywords are case-insensitive, `Key value` and `Key=value` are accepted, double quotes group arguments, `#` starts a comment, and the first value of a keyword wins (later repeats are listed as ignored). `Include` accepts several paths and glob patterns; relative paths are resolved from the main file's directory (`/etc/ssh` for the system file, `~/.ssh` for the user file). After an included file ends, the block that contained the `Include` continues. Every `Match` (server) and `Host`/`Match` (client) block is audited separately and reported with its criteria.

Server mode (default):

| Rule | Severity | Condition |
| --- | --- | --- |
| `permit_root_login` | high | `PermitRootLogin yes` (`prohibit-password`, `forced-commands-only` and `no` are accepted) |
| `permit_empty_passwords` | high | `PermitEmptyPasswords yes` |
| `protocol_1` | high | `Protocol` lists `1` |
| `password_authentication` | medium | `PasswordAuthentication yes`, or not set (the OpenSSH default is `yes`) |
| `kbd_interactive_authentication` | medium | `KbdInteractiveAuthentication` or `ChallengeResponseAuthentication yes`; when not set only with `UsePAM yes` |
| `permit_user_environment` | medium / low | `PermitUserEnvironment yes` (medium) or a variable pattern list (low) |
| `weak_ciphers` | medium | `*-cbc`, `3des*`, `arcfour*`, `blowfish*` |
| `weak_macs` | medium / low | `hmac-md5*`, `hmac-sha1-96*` (medium); `hmac-sha1`, `umac-64@openssh.com` without ETM (low) |
| `weak_kex` | medium | `diffie-hellman-group1-sha1`, `diffie-hellman-group14-sha1`, `diffie-hellman-group-exchange-sha1` |
| `weak_key_algorithms` | medium | `ssh-dss` or `ssh-rsa` (SHA-1) in `HostKeyAlgorithms`, `PubkeyAcceptedAlgorithms`, `HostbasedAcceptedAlgorithms` or `CASignatureAlgorithms` |
| `privilege_separation_off` | medium | `UsePrivilegeSeparation no` |
| `strict_modes_off` | medium | `StrictModes no` |
| `x11_forwarding` | low | `X11Forwarding yes` |
| `max_auth_tries` | low | `MaxAuthTries` above 6 |
| `login_grace_time` | low | `LoginGraceTime` above 120 seconds or `0` (no limit); `2m`-style values are understood |
| `agent_forwarding`, `tcp_forwarding` | info | `AllowAgentForwarding yes`, `AllowTcpForwarding yes/all/local/remote` |
| `invalid_value` | info | non-numeric `MaxAuthTries` or an invalid `LoginGraceTime` |

Client mode (`--client`):

| Rule | Severity | Condition |
| --- | --- | --- |
| `strict_host_key_checking_off` | high / medium | `StrictHostKeyChecking no` or `off`; high in the global section, `Host *` or `Match all`, medium for specific hosts |
| `known_hosts_dev_null` | high | `UserKnownHostsFile /dev/null` |
| `forward_agent` | medium / info | `ForwardAgent` enabled; medium for all hosts, info for specific hosts |
| `weak_*` | as above | weak `Ciphers`, `MACs`, `KexAlgorithms`, `HostKeyAlgorithms`, `PubkeyAcceptedAlgorithms` |
| `password_authentication` | info | `PasswordAuthentication yes` |

Algorithm lists that start with `-` only remove algorithms and are never reported; `+` and `^` lists and wildcard patterns are checked against the known weak names. Each finding has a rule ID, severity, file, line, block, keyword, value, message, recommendation and source (`config`, or `default` for a finding caused by an absent keyword). Security-relevant keywords that the global section does not set are listed with their upstream OpenSSH default.

**Limits of a file audit.** Distribution patches, compiled-in options and `Match` evaluation at connection time are not visible in the files. The effective server configuration is shown by `sshd -T` run as root (add `-C user=...,host=...,addr=...` to evaluate `Match` blocks); for a client, `ssh -G HOST`. This tool never runs either command.

## Options

| Option | Meaning |
| --- | --- |
| `PATH` | File to audit. Server default: the first existing of `$PREFIX/etc/ssh/sshd_config` (Termux) and `/etc/ssh/sshd_config`. Client default: `~/.ssh/config`. |
| `--client` | Audit an ssh client configuration instead of `sshd_config`. |
| `--json` / `--format json` | Deterministic JSON report (sorted keys). `--format text` is the default. |

Without arguments the module asks for the mode and an optional path.

## Bounds and coverage

- Files larger than 1 MiB are not read.
- `Include` is followed up to 8 nested levels and 64 files in total. A file that is included again (including loops) is skipped and reported.
- Symlinks are never followed: a symlinked main file is refused (pass the target path), symlinked included files are skipped and listed.
- Every skipped file, include pattern without matches, unparsed line (at most 50 listed) and reached limit is shown as a `WARNING` or `NOTE`; the JSON report has `"complete": false` when coverage was incomplete.

## Exit codes

- `0`: no medium or high finding.
- `1`: at least one medium or high finding.
- `2`: usage error, or the main file is missing, a symlink, not a regular file, unreadable or larger than 1 MiB.

## Privacy and safety

Configuration files rarely contain secrets, but they can reveal user names, host names and internal addresses (`Match User`, `Host` blocks). Output is local only; text output is sanitized so that file content cannot drive the terminal. Values are shortened to 200 characters.

## Read-only inspection

```bash
python3 -m src.mforce describe sec602 --json
```

For legacy help, use `bash src/functions/sec602.sh --help`. Only audit systems you own or have explicit permission to assess.
