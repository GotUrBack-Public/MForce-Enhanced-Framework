# Offensive Security: XSS Payload Lab and HTTP Reflection Inspector

**Educational Purpose · Professional Usage · Authorized Targets Only.**

Both modules are functional Python 3 tools that run on Termux and Linux without root access. Neither generates simulated scan results. The payload library is fully offline; the reflection inspector makes actual, bounded HTTP GET requests using harmless alphanumeric markers.

## XSS Payload Lab — `xss402`

100 local example payloads across HTML, attribute, JavaScript string, DOM sink, URL and encoding contexts. The payloads use visible `alert(...)` proof-of-concept markers rather than data exfiltration, stealth or bypass chains. Examples may execute JavaScript **when you deliberately insert them into a vulnerable local lab page**. The tool itself never injects or transmits them.

```bash
bash src/functions/xss402.sh --list-categories
bash src/functions/xss402.sh --category html
bash src/functions/xss402.sh --search innerHTML --format json
bash src/functions/xss402.sh --format lines --output xss-lab.txt
```

The payload list is a reference library, **not** a vulnerability scanner or guarantee of exploitation. A payload working in one context does not imply it will work elsewhere. Contextual encoding and a strict Content Security Policy can prevent execution.

## HTTP Reflection Inspector — `ref403`

Tests at most eight named query parameters in a single run. For each parameter it sends a **unique, harmless alphanumeric marker** and inspects the actual response to identify reflected input in HTML text, HTML attributes, script blocks, style blocks, comments, or plain text/JSON. It does not send XSS payloads or execute scripts.

Reported contexts:

| Context | Meaning |
| --- | --- |
| `html_text` | Marker in normal HTML text content |
| `attribute:<name>` | Marker in the value of attribute `<name>` |
| `script_block` | Marker inside a `<script>…</script>` element (only there — text after `</script>` is `html_text`) |
| `style_block` | Marker inside a `<style>…</style>` element |
| `html_comment` | Marker inside an HTML comment |
| `html_other` | Marker present in an HTML response but in no context above (for example inside a tag name) |
| `text_or_json` | Marker in a non-HTML response |

Responses that declare an unknown or non-text charset are decoded as UTF-8 with replacement characters; the finding then carries `"charset_fallback": true`.

```bash
# Run a local test server or your own authorized application first:
bash src/functions/ref403.sh 'http://127.0.0.1:8000/?q=hello' --authorized
bash src/functions/ref403.sh 'http://127.0.0.1:8000/' --authorized --param q --json

# Explicitly authorized public site only:
bash src/functions/ref403.sh 'https://your-authorized-site.example/?q=test' --authorized --allow-public --json
```

Limits: maximum 8 requests per invocation (one GET per parameter, enforced by `MAX_REQUESTS`), 256 KiB response body, 0.5–10 second timeout, GET only, no redirect following, no brute force, no form submissions, no stealth, no authentication. URL parameters can contain sensitive data; the report omits existing query values. A reflected marker **does not establish XSS**.

Stop conditions and exit codes:

- **HTTP 4xx/5xx** (other than 429): the response body is still classified, because error pages often reflect input, and then the run stops. Remaining parameters are not tested.
- **HTTP 429**, a **redirect** (301/302/303/307/308, never followed), a response over 256 KiB or a connection/TLS error: the run stops immediately without classifying that response.
- If at least one parameter was tested before the stop, the partial report is printed with `"complete": false` and a `stop_reason` (text mode: `Stopped early: …`) and the exit code is **3**.
- If the stop happens before any result, or validation fails, the reason is printed to stderr and the exit code is **2**. A complete run exits **0**.

The `--authorized` flag is a declaration of permission, not a substitute for obtaining it. Loopback and private targets need `--authorized`; public hosts and the shared address space `100.64.0.0/10` additionally require `--allow-public`. Link-local (including `169.254.169.254` cloud metadata), multicast, reserved and unspecified addresses are always refused, and a name resolving to both private and public addresses is refused. These rules are shared with `tcp401` and `cor404`–`pth407` (`src/offensive/mfscope/addresses.py`). The connection is made to the address that passed validation, with the original hostname used for the Host header, SNI and certificate verification, so DNS changes after validation cannot redirect the request. Environment proxies (`HTTP_PROXY`, `HTTPS_PROXY`) are deliberately not used, because a proxy would resolve the name itself; on a proxy-only network the request fails. Respect written scope, service terms, data minimization and applicable GDPR/DSGVO obligations.

## Local practice lab

`src/offensive/lab/lab_server.py` is a standard-library practice target for `ref403`, `cor404`, `met405`, `coo406`, `pth407` and `tcp401`. It binds to `127.0.0.1` (or `::1`) only — other bind addresses are refused — stores nothing, and HTML-escapes or JSON-encodes every reflected value, so its pages demonstrate *reflection* without being exploitable.

```bash
python3 src/offensive/lab/lab_server.py --port 8000 &
bash src/functions/ref403.sh 'http://127.0.0.1:8000/reflect/script?q=x' --authorized --json
bash src/functions/ref403.sh 'http://127.0.0.1:8000/error?q=x&r=y' --authorized --json
kill %1
```

| Endpoint | Expected `ref403` result |
| --- | --- |
| `/reflect?q=` | `html_text` |
| `/reflect/attribute?q=` | `attribute:value` |
| `/reflect/script?q=` | `script_block` |
| `/reflect/comment?q=` | `html_comment` |
| `/reflect/json?q=` | `text_or_json` |
| `/reflect/none?q=` | not reflected |
| `/error?q=` | `html_text` with HTTP 404, then stop (exit 3) |
| `/redirect`, `/limited` | stop before any result (exit 2) |

The index page (`/`) lists all endpoints, including `/cors`, `/cors/strict`, `/cookies`, `/cookies/good` and `/.env` for the HTTP auditors.

## Test

```bash
python3 -m unittest discover -s tests -v
# only the reflection inspector (loopback server on 127.0.0.1):
python3 -m unittest discover -s tests -p 'test_reflection_loopback.py' -v
```
