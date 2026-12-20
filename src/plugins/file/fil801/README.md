# File Permission Auditor (`fil801`)

Audit a local directory tree for risky permission bits, exposed sensitive-looking files and outward symlinks without following links or reading contents.

## Compatibility

- Category: `file`
- Legacy entrypoint: `src/functions/fil801.sh`
- Legacy metadata: `src/lib/fil801/fil801.json` (present and verified by doctor)
- Implementation: `src/files/permission_audit.py` (Python 3.10+, standard library only)
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module.

## What it checks

| Rule | Severity | Condition |
| --- | --- | --- |
| `world_writable_file` | high | regular file writable by everyone |
| `world_writable_executable` | high | world-writable file with an execute bit, a script extension or a `#!` line |
| `world_writable_dir` | high | directory writable by everyone without the sticky bit |
| `world_writable_dir_sticky` | info | directory writable by everyone with the sticky bit (like `/tmp`) |
| `group_writable_file` | low | regular file writable by its group (not by everyone) |
| `setid_file` | medium, high if world-writable | regular file with setuid and/or setgid |
| `sensitive_readable` | high | sensitive-looking name readable by group or others: `id_rsa`, `id_ed25519`, `id_ecdsa`, `id_dsa`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.kdbx`, `*.ovpn`, `.env*`, `.netrc`, `.pgpass`, `credentials.json` |
| `symlink_outside_root` | info | symlink whose target text points outside the audited root; never followed |
| `unmapped_owner` | low | file or directory whose uid or gid has no account entry (only when `pwd`/`grp` exist) |

Each finding shows the mode in octal (`0644`) and symbolic form (`-rw-r--r--`), the owner and group names when they can be resolved (otherwise the numeric IDs) and the path relative to the root. The root directory itself is checked as `.`.

Sensitive files are recognised by **name only**; a `.pem` file may hold a public certificate, so review each match. The walk examines file names and metadata; only world-writable files are opened, for their first two bytes, to recognise a `#!` script.

## Options

- `ROOT`: local directory (or a single regular file) to audit. A symlinked root is refused.
- `--max-files N`: directory entries examined, `1..50000`, default `5000`. When the limit is reached the audit stops, prints a `WARNING` and sets `"truncated": true` and `"complete": false` in JSON.
- `--min-severity info|low|medium|high`: default `low`. Lower findings are still counted (`counts`) and the number hidden is printed.
- `--json` or `--format text|json`: JSON output has sorted keys and a `schema_version`.

```bash
bash src/functions/fil801.sh ~/project
bash src/functions/fil801.sh ~/project --min-severity info --max-files 20000 --json
```

## Exit codes

- `0`: no findings at or above `--min-severity`.
- `1`: at least one finding at or above `--min-severity`.
- `2`: usage error or failure (missing path, symlinked root, invalid option); the message starts with `Error:`.

Unreadable directories are counted and reported in a `WARNING`; they do not change the exit code, so check `complete` in JSON.

## Limits and platform notes

- Symlinks are never followed; whether a target lies outside the root is judged from the link text only.
- **Android shared storage** (`/sdcard`, `/storage/emulated`) is served through a FUSE layer whose permission bits are synthetic and not meaningful. The tool adds a warning when the root lies there; audit Termux's private home or other native filesystems instead.
- On Android, app accounts may have no `pwd` entry visible to Termux, so `unmapped_owner` can be noisy there.

## Privacy

The tool works offline and sends nothing over the network. File contents are never printed or stored; the output contains paths, modes, owner names and, for outward symlinks, the link text. Do not share reports of systems you are not allowed to describe.

## Read-only inspection

```bash
python3 -m src.mforce describe fil801 --json
```

For legacy help, use `bash src/functions/fil801.sh --help`. Only audit systems you own or have explicit permission to assess.
