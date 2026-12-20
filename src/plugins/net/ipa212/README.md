# IP Intelligence (`ipa212`)

Review IP address metadata and network ownership context.

## Compatibility

- Category: `net`
- Legacy entrypoint: `src/functions/ipa212.sh`
- Library script: `src/lib/ipa212/ipa212.sh`
- Legacy metadata: `src/lib/ipa212/ipa212.json`, `ipa212.conf` and `ipa212.help` (present and [verified by doctor](../../../../docs/MODULE_AUTHORING.md#what-doctor-verifies))
- Registry state: **enabled**
- Permission classification: `passive-network`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The Bash wrapper and library script remain the implementation.

## Read-only inspection

```bash
python3 -m src.mforce describe ipa212 --json
```

For legacy help, use `bash src/functions/ipa212.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
