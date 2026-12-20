# Encoding Workbench (`enc702`)

Encode, decode and identify base64, base64url, base32, hex, URL and HTML encodings and inspect JSON Web Tokens without verifying them, offline.

## Compatibility

- Category: `util`
- Legacy entrypoint: `src/functions/enc702.sh`
- Legacy metadata: `src/lib/enc702/enc702.json` (present and verified by doctor)
- Implementation: `src/utility/encoding_tool.py` (Python 3.10+, standard library only)
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module.

## What it does

- **`encode` / `decode --codec CODEC`**: `base64`, `base64url`, `base32`, `hex`, `url` (percent-encoding of every byte except unreserved characters) and `html` (entities). Decoding is strict: wrong characters, wrong padding, odd hex length or a `%` not followed by two hex digits give a clean `Error: ...`. Whitespace is ignored for base64, base64url, base32 and hex; missing `=` padding is accepted. A decoded result that is not valid UTF-8 is printed as hex with a note; control characters and terminal escape sequences are escaped or removed in text output (JSON and `--output` keep the exact result).
- **`identify`**: lists plausible encodings (hex, base64, base64url, base32, url, html, JWT) with a confidence level and the reasons, for example "length matches a SHA-256 digest" or "decodes to printable UTF-8 text", plus a short sanitized preview. These are guesses and are labelled as such.
- **`jwt`**: decodes the header and claims of a signed JWT (three segments; a leading `Bearer ` is accepted) and prints them as JSON. The signature is **never verified and never printed**; only whether it is present. Encrypted JWE tokens (five segments) are rejected. Flags:

| Flag | Severity |
| --- | --- |
| `alg_none` (`alg` is `none`) | high |
| `missing_alg`, `empty_signature`, `missing_exp`, `invalid_exp`, `expired`, `iat_in_future`, `long_lifetime` (over 30 days: `exp - iat`, or remaining validity without `iat`), `duplicate_claim` / `duplicate_header_key` (a key appears more than once; every value is listed in the flag and in `duplicate_keys`, the decoded JSON shows the last one) | medium |
| `nbf_in_future`, `invalid_iat`, `invalid_nbf` | low |
| `missing_kid` with an RS/PS/ES or EdDSA algorithm | info |

"In the future" allows 60 seconds of clock skew. `--now EPOCH` evaluates the time claims at a fixed Unix time.

## Options

| Option | Meaning |
| --- | --- |
| `TEXT` | Input text; `-` reads stdin |
| `--file PATH` | Read input from a regular file (symlinks refused) |
| `--codec`, `-c` | Codec for `encode` / `decode` |
| `--no-padding` | `encode` only: drop trailing `=` |
| `--output PATH` | `encode` / `decode`: write the raw result to a new file created with mode 0600 |
| `--force` | With `--output`: replace an existing regular file (never a symlink) with a new mode-0600 file |
| `--now EPOCH` | `jwt` only: reference time for `exp`, `nbf` and `iat` |
| `--json`, `--format text\|json` | Deterministic JSON (sorted keys); accepted before or after the command |

Without arguments the module shows a menu (encode, decode, identify, inspect a JWT). Text is passed to the tool on stdin, and the token prompt hides the input.

## Limits and exit codes

- Input is limited to 1 MiB from any source; larger input is refused with an error, never truncated. The limit is part of every JSON report.
- JWT header and claims nested deeper than 64 levels are refused as invalid.
- Exit codes: 0 success (`jwt`: no high or medium flag; `identify` always 0 for valid input); 1 `jwt` raised at least one high or medium flag; 2 invalid input or usage error.

## Privacy and safety

- Offline only: no network request is made.
- A JWT is a credential. Prefer `--file` or stdin to a command-line argument, which other local users may see in the process list. The output contains the decoded claims, so treat it as sensitive too.
- Decoded output passes through the toolkit sanitizer, so decoded data cannot drive the terminal.
- Files are written only with `--output`, never over an existing file without `--force`, and never through a symlink.

## Read-only inspection

```bash
python3 -m src.mforce describe enc702 --json
```

For legacy help, use `bash src/functions/enc702.sh --help`. Only inspect tokens and data you own or are allowed to handle.
