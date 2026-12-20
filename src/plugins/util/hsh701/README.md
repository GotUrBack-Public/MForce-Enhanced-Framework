# Hash Toolkit (`hsh701`)

Hash local files and folders, write and verify GNU or BSD checksum lists and compare a file with an expected digest, offline and without following symlinks.

## Compatibility

- Category: `util`
- Legacy entrypoint: `src/functions/hsh701.sh`
- Legacy metadata: `src/lib/hsh701/hsh701.json` (present and verified by doctor)
- Implementation: `src/utility/hash_tool.py` (Python 3.10+, standard library only)
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module.

## What it does

- **Hash** (default): prints the digest, size and path of every regular file below the given files or folders, in sorted order. Files are read in 1 MiB chunks.
- **`--checksums`**: prints only GNU-format lines (`<hex>  <path>`) to stdout, or BSD lines (`SHA256 (path) = <hex>`) with `--tag`. Names containing `\`, newline or carriage return use the GNU backslash escaping. Names with other control characters or undecodable bytes are not listed and are named in a warning on stderr. Write the list outside the folder you hash, otherwise the list file itself is hashed while it is still being written.
- **`--verify FILE`**: reads GNU (`<hex>  <path>`, `<hex> *<path>`) and BSD (`TAG (path) = <hex>`) lines, resolves relative paths against the folder of the checksum file and reports every entry as `OK`, `MISMATCH`, `MISSING` or `UNREADABLE` (symlink, symlinked folder in the entry's path, special file, permission error or over the size limit). Entries that point outside the list's folder (an absolute path elsewhere, or `..` leading out of it) are not inspected at all and are reported as `UNREADABLE` unless you pass `--allow-outside`, so a downloaded list cannot test files elsewhere on the device; absolute entries below the list's folder are checked normally. Blank lines and `#` comments are ignored; other unparsable lines are reported as improperly formatted. Without `--algorithm` the algorithm comes from the BSD tag or the digest length (32 = md5, 40 = sha1, 64 = sha256, 128 = sha512); `sha3_256` and `blake2b` lists need `--algorithm`, and the report says so.
- **`--expect HEX`**: hashes one file and compares the result with the given digest using a constant-time comparison.
- Algorithms: `sha256` (default), `sha512`, `sha3_256`, `blake2b`, `sha1`, `md5`. `sha1` and `md5` are labelled `legacy: not collision resistant` in every output; use them only to match existing published checksums.

## Options

| Option | Meaning |
| --- | --- |
| `PATH ...` | Files or folders to hash; each must exist and must not be a symlink |
| `--algorithm`, `-a` | Hash algorithm (see above) |
| `--checksums` | Print a checksum list that `--verify` reads back |
| `--tag` | With `--checksums`: BSD-style lines |
| `--verify FILE` | Verify a checksum list (no `PATH` arguments) |
| `--allow-outside` | With `--verify`: also check entries outside the list's folder (only for lists you trust) |
| `--expect HEX` | Compare exactly one file with a digest |
| `--max-files N` | Files to hash or entries to verify; default 500, at most 100000 |
| `--max-file-mib N` | Per-file size limit in MiB; default 256, at most 4096 |
| `--json`, `--format text\|json` | Deterministic JSON (sorted keys); not combinable with `--checksums` |

Without arguments the module asks for one path and prints its SHA-256.

## Limits and exit codes

- Symlinks: a `PATH` that is itself a symlink is refused, and symlinks inside folders and in the folders of a `--verify` entry are never followed. The folders of a `PATH` you type yourself are resolved by the system as usual (for example `~/storage/shared/...` on Termux).
- Every report states the active limits. When the file limit stops a walk, files are skipped as too large, or a file cannot be read, the output says so in a `WARNING` and the run counts as incomplete; nothing is dropped silently. Symlinks, FIFOs, sockets and devices inside folders are skipped and counted.
- Checksum lists larger than 16 MiB are refused; entries beyond `--max-files` are not checked and are reported.
- Exit codes: 0 all files hashed, all entries `OK` or `--expect` matched; 1 any mismatch, missing or unreadable entry, malformed checksum line, or incomplete run; 2 usage error (missing or symlinked path, invalid option, invalid digest).

## Privacy and safety

- Offline only: no network request is made.
- Only digests, sizes and paths are printed; file contents are never shown. Paths and names are sanitized so that file names cannot inject terminal escape sequences.
- The tool writes no files; redirect `--checksums` output yourself.

## Read-only inspection

```bash
python3 -m src.mforce describe hsh701 --json
```

For legacy help, use `bash src/functions/hsh701.sh --help`. Only hash data you own or are allowed to inspect.
