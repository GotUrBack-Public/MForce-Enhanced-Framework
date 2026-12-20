# OSINT Search (`osn521`)

Reserved module ID for an OSINT search; not implemented yet.

## Compatibility

- Category: `osint`
- Planned entrypoint: `src/functions/rpx521.sh` (not present)
- Legacy metadata: `src/lib/osn521/` (not required while disabled; no files exist yet)
- Registry state: **disabled** (reserved ID, not implemented)
- Planned permission classification: `passive-network`

The manifest only reserves the module ID and entrypoint name so they are not reused. There is no Bash or Python implementation. Enabling the registry entry alone would not make the module work: `python3 -m src.mforce doctor` would report every missing file as `missing-legacy-file`.

## Read-only inspection

```bash
python3 -m src.mforce describe osn521 --json
```

This entry is intentionally disabled; do not enable it without an implementation, legacy metadata and tests.
