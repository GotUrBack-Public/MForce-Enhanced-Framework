# DNS Records (`dns211`)

Inspect DNS records for a specified domain.

## Compatibility

- Category: `net`
- Legacy entrypoint: `src/functions/dns211.sh`
- Library script: `src/lib/dns211/dns211.sh`
- Legacy metadata: `src/lib/dns211/dns211.json`, `dns211.conf` and `dns211.help` (present and [verified by doctor](../../../../docs/MODULE_AUTHORING.md#what-doctor-verifies))
- Registry state: **enabled**
- Permission classification: `passive-network`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The Bash wrapper and library script remain the implementation.

## Read-only inspection

```bash
python3 -m src.mforce describe dns211 --json
```

For legacy help, use `bash src/functions/dns211.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
