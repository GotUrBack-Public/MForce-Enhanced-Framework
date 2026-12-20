# Network Information (`frc386`)

Show local network interfaces and the host name without sending network requests.

## Compatibility

- Category: `net`
- Legacy entrypoint: `src/functions/lar386.sh`
- Library script: `src/lib/frc386/frc386.sh`
- Legacy metadata: `src/lib/frc386/frc386.json`, `frc386.conf` and `frc386.help` (present and [verified by doctor](../../../../docs/MODULE_AUTHORING.md#what-doctor-verifies))
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The Bash wrapper and library script remain the implementation.

The module only reads local interface addresses (`ip -brief address`) and the host name; it sends no network traffic.

## Read-only inspection

```bash
python3 -m src.mforce describe frc386 --json
```

For legacy help, use `bash src/functions/lar386.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
