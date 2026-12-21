# XSS Payload Lab (`xss402`)

Generate and inspect local XSS test payloads without targeting live services.

## Compatibility

- Category: `offensive`
- Legacy entrypoint: `src/functions/xss402.sh`
- Library script: `src/lib/xss402/xss402.sh`
- Legacy metadata: `src/lib/xss402/xss402.json`, `xss402.conf` and `xss402.help` (present and [verified by doctor](../../../../docs/MODULE_AUTHORING.md#what-doctor-verifies))
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The Bash wrapper and library script remain the implementation.

The payload library is generated offline by `src/offensive/xss_lab.py`; no request is sent to any service.

## Limitations

The offline library never injects examples into pages or checks a live
application. See the [lab limitations](../../../../docs/OFFENSIVE_XSS.md#limitations)
before handling exported text.

## Read-only inspection

```bash
python3 -m src.mforce describe xss402 --json
```

For legacy help, use `bash src/functions/xss402.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
