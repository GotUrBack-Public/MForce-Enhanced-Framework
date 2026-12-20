# RDAP Registration (`rdp316`)

Review registration metadata from RDAP services.

## Compatibility

- Category: `osint`
- Legacy entrypoint: `src/functions/rdp316.sh`
- Legacy metadata: `src/lib/rdp316/rdp316.json` (present and verified by doctor)
- Registry state: **enabled**
- Permission classification: `passive-network`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The original Bash module remains the implementation and is unchanged by this phase.

## Scope and exit codes

- Passive module: there is **no** `--authorized` or `--allow-public` flag (passing one is an argument error).
- The lookup is sent to rdap.org (and the registry it redirects to), never to the target; non-public IP addresses are refused.
- Exit code 0 when completed; 2 for a refused or failed check (`[NOTICE]` on stderr); 130 when cancelled.

## Read-only inspection

```bash
python3 -m src.mforce describe rdp316 --json
```

For legacy help, use `bash src/functions/rdp316.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
