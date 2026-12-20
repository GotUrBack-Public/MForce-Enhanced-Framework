# Connection Test (`frc742`)

Reserved module ID for a connection test; not implemented yet.

## Compatibility

- Category: `net`
- Planned entrypoint: `src/functions/qtx742.sh` (not present)
- Legacy metadata: `src/lib/frc742/` (not required while disabled; no files exist yet)
- Registry state: **disabled** (reserved ID, not implemented)
- Planned permission classification: `passive-network`

The manifest only reserves the module ID and entrypoint name so they are not reused. There is no Bash or Python implementation. Enabling the registry entry alone would not make the module work: `python3 -m src.mforce doctor` would report every missing file as `missing-legacy-file`.

## Read-only inspection

```bash
python3 -m src.mforce describe frc742 --json
```

This entry is intentionally disabled; do not enable it without an implementation, legacy metadata and tests.
