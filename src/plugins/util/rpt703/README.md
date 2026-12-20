# Report Builder (`rpt703`)

Build a Markdown, HTML, text or JSON report from saved JSON output of MForce modules, offline, with optional redaction.

## Compatibility

- Category: `util`
- Legacy entrypoint: `src/functions/rpt703.sh`
- Legacy metadata: `src/lib/rpt703/rpt703.json` (present and verified by doctor)
- Implementation: `src/utility/report_builder.py` with the HTML template `src/utility/templates/report.html` (Python 3.10+, standard library only)
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module.

## What it does

Save the `--json` output of any MForce module to a file, then combine up to 50 such files (or `-` for standard input) into one report:

- the scalar values of an object become a key/value table;
- lists become tables (lists of objects get one column per key, at most 20 columns);
- nested objects become subsections named by their key path (for example `summary.by_severity`), down to depth 6; deeper values are shown as compact JSON;
- the report header lists the title, the generation time in UTC and the source file names (names only, never folders) with their sizes, followed by the limits in effect and whether anything was shortened.

Every value is escaped for its format: HTML escaping (also inside attributes) for `html`, backslash escaping of Markdown syntax plus `|` and newline handling (`<br>`) for Markdown table cells, and terminal-safe sanitizing for `text`. The HTML page is self-contained: inline CSS, no scripts, no external resources and `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'`.

## Usage and options

```bash
bash src/functions/sec601.sh ./project --json > secrets.json
bash src/functions/rpt703.sh secrets.json
bash src/functions/rpt703.sh secrets.json deps.json --format html --output report.html
bash src/functions/sec603.sh ./project --json | bash src/functions/rpt703.sh - --title "Weekly review"
```

- `--format markdown|html|text|json` (default `markdown`); `--json` is an alias for `--format json`. The JSON format is a normalized bundle (`mforce.report-bundle/1`) with sorted keys: title, timestamp, redaction counts, limits and each source's name, size and data.
- `--title TEXT`: report title (default `MForce Report`, at most 200 characters).
- `--output FILE`: write to FILE instead of standard output. The file is created with mode `0600`. An existing file is never replaced unless `--force` is given; symlinks and non-regular files are always refused.
- `--force`: allow `--output` to replace an existing regular file (atomic replacement, mode `0600`).
- `--redact`: mask e-mail addresses, IPv4 and IPv6 addresses, hexadecimal strings of 32 or more characters and long, mixed base64/URL-safe token-like strings in keys and values (`[redacted-email]`, `[redacted-ipv4]`, ...). Only the number of masked values per kind is reported.
- `--max-rows N` (1..5000, default 100): rows per table, keys per object and nested sections per object. Every omission is stated next to the table and summarized in the header.
- `SOURCE_DATE_EPOCH` (environment): fixed generation time for reproducible reports.
- Without arguments the module asks for the input files, the format, an optional output file and whether to redact.

## Limits

- 1 to 50 inputs, at most 5 MiB each; JSON nesting deeper than 200 levels is refused.
- `NaN`, `Infinity`, invalid UTF-8 and empty inputs are refused; a UTF-8 byte order mark is accepted.
- Table cells are shortened to 500 characters (80 in `text` tables); the report says how many values were shortened.

## Exit codes

- `0` report built (printed or written)
- `2` bad input (missing, unreadable, oversized, symlinked or invalid JSON file), bad option, or `--output` refused

## Privacy and network

Works fully offline and never opens a network connection. The inputs may contain personal data or findings that are sensitive; reports are therefore written with mode `0600`. Redaction is a heuristic: it can miss values and may also mask harmless strings such as version numbers that look like IPv4 addresses, so review a report before sharing it.

## Read-only inspection

```bash
python3 -m src.mforce describe rpt703 --json
```

For legacy help, use `bash src/functions/rpt703.sh --help`.
