# Integrity Baseline (`fil802`)

Record SHA-256 hashes, sizes and modes of a local directory tree in a baseline file and report added, removed, modified and mode-changed files later.

## Compatibility

- Category: `file`
- Legacy entrypoint: `src/functions/fil802.sh`
- Legacy metadata: `src/lib/fil802/fil802.json` (present and verified by doctor)
- Implementation: `src/files/integrity_baseline.py` (Python 3.10+, standard library only)
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module.

## What it does

- `create ROOT --output FILE` walks `ROOT` without following symlinks and records, for each regular file, the relative path, size, SHA-256 (read in 1 MiB chunks) and permission mode; with `--include-mtime` also the modification time in nanoseconds. The baseline also stores a format name and `format_version` (1), the tool name, a UTC creation timestamp, the root exactly as given, the limits used, counts and the names of files skipped because of limits.
- `compare ROOT --baseline FILE` walks `ROOT` again with the limits stored in the baseline and reports:
  - `added`: regular files not in the baseline;
  - `removed`: recorded files that are no longer present as regular files (deleted, or replaced by a symlink, directory or special file);
  - `modified`: size or SHA-256 differs (also when a file has grown beyond the per-file limit);
  - `mode_changed`: permission bits differ;
  - `mtime_changed`: only when the baseline recorded modification times;
  - `unverified`: recorded files that could not be checked (the file or a folder above it is unreadable, or the walk limit was reached), and new files that cannot be read (reason `new, unreadable`);
  - `skipped`: files over the per-file limit or unreadable, now and in the baseline;
  - `matches_baseline`: `true` only when there are no differences and nothing was unreadable or cut off by the walk limit. Files inside an unreadable folder cannot be seen at all, so such a comparison is never reported as clean.
- `show FILE` summarizes a baseline; `--list` prints every recorded path with mode, size and SHA-256.

The baseline file is excluded from the walk when it lies inside `ROOT`. Baselines are validated strictly: unknown or missing keys, wrong types, bad hashes, inconsistent counts, duplicate JSON keys and other format versions are rejected with a clean `Error:` message.

## Options

- `create`: `--output/-o FILE` (required), `--force` to replace an existing file, `--include-mtime`, `--max-files N` (`1..100000`, default `10000`), `--max-file-mib MIB` (`1..4096`, default `512`).
- `compare`: `--baseline/-b FILE` (required).
- `show`: `--list`.
- Every command accepts `--json` or `--format text|json`; JSON output has sorted keys.

```bash
bash src/functions/fil802.sh create ./site --output ~/site-baseline.json --include-mtime
bash src/functions/fil802.sh compare ./site --baseline ~/site-baseline.json
bash src/functions/fil802.sh show ~/site-baseline.json --list --json
```

## Exit codes

- `0`: `create` or `show` succeeded; `compare` found no differences.
- `1`: `compare` found differences, or could not confirm the tree (unverified files, unreadable files or folders, or a truncated walk).
- `2`: usage error, refused overwrite, missing or malformed baseline, invalid root or other failure.

## Limits and file handling

- Limits are always reported: files over the per-file limit and unreadable files are listed by name (`WARNING` in text with the first 20 names, full lists in `skipped` in JSON; unreadable folders are counted), and a walk that reaches `--max-files` or the fixed limit of 200000 directory entries is marked `truncated`.
- The baseline is written to a temporary file with mode `0600` in the target directory, flushed and moved into place with `os.replace`. An existing file is never replaced without `--force`.
- A baseline only proves that the tree matches the moment it was recorded. Keep it outside the monitored tree, or on read-only media, so that an attacker who changes the files cannot also change the baseline.

## Privacy

The tool works offline and sends nothing over the network. File contents are hashed, never printed or stored. The baseline contains relative paths, sizes, modes, hashes and optionally modification times, which can reveal what a folder holds; it is therefore created with mode `0600`.

## Read-only inspection

```bash
python3 -m src.mforce describe fil802 --json
```

For legacy help, use `bash src/functions/fil802.sh --help`. Only record and compare systems you own or have explicit permission to assess.
