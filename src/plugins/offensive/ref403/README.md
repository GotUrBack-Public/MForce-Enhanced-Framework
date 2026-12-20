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

## Read-only inspection

```bash
python3 -m src.mforce describe ref403 --json
```

For legacy help, use `bash src/functions/ref403.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
