# Auth Log Analyzer (`log604`)

Summarize local SSH, sudo and su authentication logs offline as aggregated counts and flag brute-force sources.

## Compatibility

- Category: `defensive`
- Legacy entrypoint: `src/functions/log604.sh`
- Legacy metadata: `src/lib/log604/log604.json` (present and verified by doctor)
- Implementation: `src/defensive/authlog_audit.py` (Python 3.10+, standard library only)
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module.

## What it does

The tool reads log files and prints aggregated counts. It never resolves IP addresses or host names and never opens a network connection.

Accepted input formats (plain or gzip-compressed, detected by content):

- classic syslog: `Mar  3 10:00:01 host sshd[123]: ...`
- syslog with ISO timestamps: `2026-03-03T10:00:01.123456+01:00 host sshd[123]: ...`
- `journalctl -o json` (one object per line) and `journalctl -o export`

Recognized events (`sshd`, including `sshd-session`, `sudo`, `su`):

| Event type | Source line |
| --- | --- |
| `failed_password`, `failed_publickey`, `failed_keyboard_interactive`, `failed_other` | `Failed <method> for [invalid user] USER from IP port N` |
| `accepted_password`, `accepted_publickey`, `accepted_keyboard_interactive`, `accepted_other` | `Accepted <method> for USER from IP port N` |
| `invalid_user` | `Invalid user USER from IP` |
| `closed_during_authentication` | `Connection closed by` / `Disconnected from` `authenticating user` or `invalid user` + `USER IP port N` |
| `max_auth_attempts_exceeded` | `maximum authentication attempts exceeded for ...` |
| `pam_auth_failure` | `pam_unix(<service>:auth): authentication failure` |
| `sudo_command` | `USER : ... COMMAND=...` (counted per user; the command is never stored or printed) |
| `sudo_auth_failure` | `USER : N incorrect password attempts` (counts N) |
| `sudo_denied` | `USER : command not allowed`, `user NOT in sudoers` |
| `su_session`, `su_failure` | `pam_unix(su:session): session opened ... by USER`, `Successful su`, `FAILED SU` |

`message repeated N times: [ ... ]` lines are counted N times. Lines from other programs are counted as `other`; lines without a recognizable log structure are counted as `unparsed`. Neither is printed.

The report contains totals by event type, the top source IPs by failures, the top targeted user names and sudo/su counts per user. Failures of a source are its `Failed ...` lines plus `Invalid user` lines that have no matching `Failed ... for invalid user` line (key-only probes).

Findings:

- `brute_force_candidate` (medium): a source IP with at least `--threshold` failures.
- `login_after_failures` (high): a successful login from a source IP that failed before, within the analysed data. Timestamps decide the order when both events have one; otherwise the reading order is used. Verify these logins.

**Timestamps.** Classic syslog lines carry no year. The year of the log file's modification time is assumed; a date that would be more than one day after that time is moved to the previous year, so logs that span New Year stay in order. ISO timestamps with an offset are converted to local time. `--since`/`--until` compare in local time; when a filter is active, events without a usable timestamp are excluded and counted.

## Options

| Option | Meaning |
| --- | --- |
| `FILE ...` | Log files. Default: the first readable of `/var/log/auth.log` and `/var/log/secure`. Termux has neither; export a log from another system. |
| `--top N` | Rows in the source, user and sudo/su tables (1-1000, default 10). |
| `--threshold N` | Failures per source IP for a brute-force candidate (1-1000000, default 10). |
| `--since DATE` | Only events at or after `YYYY-MM-DD[THH:MM[:SS]]`. |
| `--until DATE` | Only events at or before the date; a date alone includes the whole day. |
| `--redact` | Replace IP addresses and user names with `ip-N` / `user-N` labels (numbered by rank) before sharing a report. |
| `--json` / `--format json` | Deterministic JSON report (sorted keys). `--format text` is the default. |

Without arguments the module asks for a log file and a threshold.

## Bounds and coverage

- At most 20 files (more are ignored and reported), 64 MiB of decompressed data and 2,000,000 lines in total; lines longer than 16 KiB are skipped and counted as `overlong`.
- At most 100,000 distinct source IPs and user names are tracked each; the rest are counted as `(other)`.
- Symlinks are refused; damaged gzip data stops that file and is reported in its status.
- Every reached limit is printed as a `WARNING`; the JSON report has `"complete": false`.

## Exit codes

- `0`: no brute-force candidate and no successful login after failures.
- `1`: at least one medium (brute-force candidate) or high (login after failures) finding.
- `2`: usage error (invalid option or date), no default log found, or a file is missing, a symlink or not a regular file.

## Privacy notes

Authentication logs contain personal data: IP addresses and user names. The report shows aggregated counts only, but the top tables and findings still name IP addresses and user names; use `--redact` before sharing it, and keep reports under the same access controls as the logs. Unparsed lines are never printed, and sudo command lines are never stored or printed because they may contain passwords or tokens. Reading `/var/log/auth.log` usually requires membership of the `adm` group or root; only analyse logs you are authorized to read.

## Read-only inspection

```bash
python3 -m src.mforce describe log604 --json
```

For legacy help, use `bash src/functions/log604.sh --help`.
