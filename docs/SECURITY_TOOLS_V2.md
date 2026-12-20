# MForce Security Tools V2 — 1 defensive + 4 offensive

These five modules are implemented using Python 3's standard library and
integrated with the existing MForce registry, module preview and help system.
No third-party Python packages are required. They are not exploit frameworks.

## Defensive Security

**sec601 — Local Secret Scanner:** scans a local file or directory offline,
up to 250 regular files of at most 1 MiB each. Reports possible private-key
markers (RSA, EC, DSA, OpenSSH, encrypted PKCS#8, PGP and bare `PRIVATE KEY`
blocks), classic GitHub tokens (`ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`),
fine-grained GitHub tokens (`github_pat_`), AWS access-key identifiers and
generic credential assignments. Output contains only relative file paths, line
numbers and rule IDs, **never secret values**. Patterns can generate false
positives; manual validation is necessary. Symlinks and common
dependency/cache folders (`.git`, `.venv`, `node_modules`, `__pycache__`,
`.tox`) are skipped.

Coverage limits are never silent:

- A folder with **more than 250 files is refused as a whole** (exit code 2,
  `Too many files: N found, maximum 250`); nothing is scanned. Scan smaller
  sub-folders instead.
- Files **over 1 MiB are skipped**; text output prints a `WARNING` with the
  count and up to 20 skipped paths, JSON has `skipped_large` and
  `skipped_large_files`. Unreadable files are reported the same way.
- After **100 matches** the scan stops; text output prints a `WARNING`, JSON
  has `"truncated": true`.

| Exit code | Meaning |
| --- | --- |
| 0 | No matches and every file was scanned |
| 1 | Possible matches found (review them) |
| 2 | Scan refused or failed (missing path, symlink, more than 250 files) |
| 3 | No matches, but some files were skipped or unreadable — coverage incomplete |

```bash
bash src/functions/sec601.sh ./my-project --json
```

## Offensive Security (authorized targets only)

Every active module requires `--authorized`. Public destinations and the
shared address space `100.64.0.0/10` additionally require `--allow-public`.
Link-local addresses (including the `169.254.169.254` cloud metadata
endpoint), multicast, reserved and unspecified addresses are always refused,
as is a hostname that resolves to both private and public addresses. The same
rules apply to `tcp401`, `ref403` and `cor404`–`pth407`; they live in one
shared helper, `src/offensive/mfscope/addresses.py`. DNS addresses are
validated before connections and the chosen destination IP is pinned (the
hostname is still used for the Host header, SNI and certificate checks);
environment proxies (`HTTP_PROXY`, `HTTPS_PROXY`) are therefore not used. HTTP
redirects are not followed, HTTP 429 stops checks, and requests have a bounded
timeout (default 4 seconds, 0.5–8 seconds). No credentials or authentication
headers are sent.

Passive OSINT/Network modules (`dns211`–`rdp316`) have no scope flags; they
only ever contact public addresses (see [OSINT](OSINT.md)).

| ID | Module | Actual behavior | Limit |
| --- | --- | --- | --- |
| `cor404` | CORS Policy Auditor | Two GETs with harmless distinct Origin headers | 2 requests |
| `met405` | HTTP Method Auditor | Reads OPTIONS / Allow headers; no PUT/DELETE requests | 1 request |
| `coo406` | Cookie Flag Auditor | Reviews Secure, HttpOnly and SameSite without printing cookie names/values; flags missing or invalid SameSite and `SameSite=None` without Secure (`review_reasons`) | 1 GET, first 20 cookies |
| `pth407` | Exposure Path Auditor | HEAD-only checks for five fixed potentially sensitive paths | 5 HEADs |

```bash
bash src/functions/cor404.sh http://127.0.0.1:8000 --authorized --json
bash src/functions/met405.sh http://127.0.0.1:8000 --authorized --json
bash src/functions/coo406.sh http://127.0.0.1:8000 --authorized --json
bash src/functions/pth407.sh http://127.0.0.1:8000 --authorized --json
```

To try the auditors without any third-party system, start the loopback-only
practice target first (see [Offensive XSS](OFFENSIVE_XSS.md#local-practice-lab)):

```bash
python3 src/offensive/lab/lab_server.py --port 8000 &
bash src/functions/cor404.sh http://127.0.0.1:8000/cors --authorized --json
bash src/functions/coo406.sh http://127.0.0.1:8000/cookies --authorized --json
kill %1
```

`coo406` marks a cookie for review (`review_reasons`) when `Secure` is missing
on HTTPS, `HttpOnly` is missing, `SameSite` is missing or has an invalid value
(`samesite_invalid`), or `SameSite=None` is used without `Secure`.

A reflected CORS origin, a permissive method header, missing cookie flags or
an HTTP 200 response from a sensitive path is a **review signal**, not proof
of a vulnerability. The path auditor never downloads sensitive file contents.
Checks can still appear in target web server logs; ensure written authorization,
a defined scope, suitable privacy/legal basis and an approved test window.

## Limitations

- A single GET or HEAD cannot validate full application security.
- HTTP status 200 may be a generic fallback; false positives are possible.
- The CORS checker uses two synthetic, non-existent origin hostnames; it
  does not attempt browser exploitation.
- HTTP GET is assumed to be safe; poorly designed endpoints may have side
  effects even for GET/HEAD. Prefer a test environment.
- Local secret scanning does not replace dedicated secret-management tools.
- Results are printed locally and are not automatically uploaded.
- `--json` enables structured output; handle any exported results responsibly.
