# HTTP Reflection Inspector (`ref403`)

Inspect HTTP reflection behavior on explicitly authorized targets.

## Compatibility

- Category: `offensive`
- Legacy entrypoint: `src/functions/ref403.sh`
- Library script: `src/lib/ref403/ref403.sh`
- Legacy metadata: `src/lib/ref403/ref403.json`, `ref403.conf` and `ref403.help` (present and [verified by doctor](../../../../docs/MODULE_AUTHORING.md#what-doctor-verifies))
- Registry state: **enabled**
- Permission classification: `authorized-network`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The Bash wrapper and library script remain the implementation.

Requests are bounded and require explicit authorization at runtime; only test targets you own or are permitted to assess.

## Exit codes and partial reports

- `0`: the check completed.
- `2`: usage error, refused target, or the run stopped before any result.
- `3`: the run stopped early (for example on a redirect, HTTP 429, an error status, an oversized body or a connection error) and a **partial report** was printed. JSON output then has `"complete": false` and a `stop_reason`.

At most 8 parameters, and therefore at most 8 requests, are sent per run.

## Practice lab

The loopback-only lab server provides endpoints with known reflection contexts (`/reflect`, `/reflect/attribute`, `/reflect/script`, `/reflect/comment`, `/reflect/json`, `/reflect/none`); see [docs/OFFENSIVE_XSS.md](../../../../docs/OFFENSIVE_XSS.md#local-practice-lab).

```bash
python3 src/offensive/lab/lab_server.py --port 8000
```

## Read-only inspection

```bash
python3 -m src.mforce describe ref403 --json
```

For legacy help, use `bash src/functions/ref403.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
