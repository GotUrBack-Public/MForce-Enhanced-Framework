# TLS Certificate (`tls213`)

Inspect public TLS certificate information.

## Compatibility

- Category: `net`
- Legacy entrypoint: `src/functions/tls213.sh`
- Library script: `src/lib/tls213/tls213.sh`
- Legacy metadata: `src/lib/tls213/tls213.json`, `tls213.conf` and `tls213.help` (present and [verified by doctor](../../../../docs/MODULE_AUTHORING.md#what-doctor-verifies))
- Registry state: **enabled**
- Permission classification: `passive-network`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The Bash wrapper and library script remain the implementation.

## Read-only inspection

```bash
python3 -m src.mforce describe tls213 --json
```

For legacy help, use `bash src/functions/tls213.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
