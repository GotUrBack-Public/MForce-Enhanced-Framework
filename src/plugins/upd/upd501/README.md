# Update MForce (`upd501`)

Run the existing MForce update workflow.

## Compatibility

- Category: `upd`
- Legacy entrypoint: `src/functions/upd501.sh`
- Legacy metadata: `src/lib/upd501/upd501.json` (present and verified by doctor)
- Registry state: **enabled**
- Permission classification: `maintenance`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The original Bash module remains the implementation and is unchanged by this phase.

## Origin check

- Accepts only the official repository `GotUrBack-Public/MForce-Enhanced-Framework` on `github.com` over HTTPS or SSH; owner and repository are compared case-insensitively and an optional `.git` suffix and one trailing `/` are allowed.
- Forks, mirrors, other hosts and plain `http://` origins are refused before any fetch.
- Exit code 0 on success, check-only or cancel; 1 on any refusal or Git error.

## Read-only inspection

```bash
python3 -m src.mforce describe upd501 --json
```

For legacy help, use `bash src/functions/upd501.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
