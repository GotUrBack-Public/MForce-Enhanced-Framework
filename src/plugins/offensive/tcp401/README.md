# TCP Port Scanner (`tcp401`)

Perform bounded TCP reachability checks for explicitly authorized targets.

## Compatibility

- Category: `offensive`
- Legacy entrypoint: `src/functions/tcp401.sh`
- Legacy metadata: `src/lib/tcp401/tcp401.json` (present and verified by doctor)
- Registry state: **enabled**
- Permission classification: `authorized-network`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The original Bash module remains the implementation and is unchanged by this phase.

## Scope and exit codes

- `--authorized` is always required; public and shared-address (`100.64.0.0/10`) targets also need `--allow-public`.
- Link-local (including `169.254.169.254`), multicast, reserved and unspecified addresses are always refused, as are names resolving to both private and public addresses (shared policy: `src/offensive/mfscope/addresses.py`).
- Defaults: 19 common ports, 4 workers, 0.7 s per-port timeout. Limits: 128 ports, 8 workers, 3 s, 256 address/port combinations.
- Exit code 0 after a completed scan; 2 for argument, scope or DNS errors (nothing is probed).

## Limitations

An open port means a TCP connection succeeded from this location at that
moment. It does not identify the application or establish a vulnerability.
A timeout can reflect filtering, congestion or an unavailable host.
Only the selected addresses and ports are covered. Exit code 0 means the
check completed, without making a claim about the system's security.

## Practice locally

Start the loopback-only practice target and point the module at it:

```bash
python3 src/offensive/lab/lab_server.py --port 8000 &
bash src/functions/tcp401.sh 127.0.0.1 --authorized --ports 8000
```

## Read-only inspection

```bash
python3 -m src.mforce describe tcp401 --json
```

For legacy help, use `bash src/functions/tcp401.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
