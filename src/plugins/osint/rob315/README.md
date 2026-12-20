# Robots & Sitemap (`rob315`)

Inspect robots.txt and sitemap discovery metadata.

## Compatibility

- Category: `osint`
- Legacy entrypoint: `src/functions/rob315.sh`
- Legacy metadata: `src/lib/rob315/rob315.json` (present and verified by doctor)
- Registry state: **enabled**
- Permission classification: `passive-network`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The original Bash module remains the implementation and is unchanged by this phase.

## Scope and exit codes

- Passive module: there is **no** `--authorized` or `--allow-public` flag (passing one is an argument error).
- Only globally routable addresses are contacted, and each request (and redirect hop) connects to the validated IP; private, loopback, link-local, shared and reserved targets are always blocked.
- Exit code 0 when completed; 2 for a refused or failed check (`[NOTICE]` on stderr); 130 when cancelled.

## Read-only inspection

```bash
python3 -m src.mforce describe rob315 --json
```

For legacy help, use `bash src/functions/rob315.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
