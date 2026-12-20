# CORS Policy Auditor (`cor404`)

Audit CORS response behavior using two bounded synthetic-origin requests.

## Compatibility

- Category: `offensive`
- Legacy entrypoint: `src/functions/cor404.sh`
- Legacy metadata: `src/lib/cor404/cor404.json` (present and verified by doctor)
- Registry state: **enabled**
- Permission classification: `authorized-network`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The original Bash module remains the implementation and is unchanged by this phase.

## Scope and exit codes

- `--authorized` is always required; public and shared-address (`100.64.0.0/10`) targets also need `--allow-public`.
- Link-local (including `169.254.169.254`), multicast, reserved and unspecified addresses are always refused, as are names resolving to both private and public addresses (shared policy: `src/offensive/mfscope/addresses.py`).
- Two GETs with inert `.invalid` origins; the connection is pinned to the validated IP.
- Exit code 0 when the audit completed; 2 when it was refused or stopped (scope, DNS, HTTP 429, connection error).

## Practice locally

Start the loopback-only practice target and point the module at it:

```bash
python3 src/offensive/lab/lab_server.py --port 8000 &
bash src/functions/cor404.sh http://127.0.0.1:8000/cors --authorized --json
```

## Read-only inspection

```bash
python3 -m src.mforce describe cor404 --json
```

For legacy help, use `bash src/functions/cor404.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
