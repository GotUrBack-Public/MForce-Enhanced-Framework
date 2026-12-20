# HTTP Headers (`hdr214`)

Review HTTP response headers and their security-relevant properties.

## Compatibility

- Category: `net`
- Legacy entrypoint: `src/functions/hdr214.sh`
- Library script: `src/lib/hdr214/hdr214.sh`
- Legacy metadata: `src/lib/hdr214/hdr214.json`, `hdr214.conf` and `hdr214.help` (present and [verified by doctor](../../../../docs/MODULE_AUTHORING.md#what-doctor-verifies))
- Registry state: **enabled**
- Permission classification: `passive-network`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The Bash wrapper and library script remain the implementation.

## Read-only inspection

```bash
python3 -m src.mforce describe hdr214 --json
```

For legacy help, use `bash src/functions/hdr214.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
