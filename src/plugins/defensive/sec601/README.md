# Local Secret Scanner (`sec601`)

Scan local files for possible credential patterns without revealing secret values.

## Compatibility

- Category: `defensive`
- Legacy entrypoint: `src/functions/sec601.sh`
- Legacy metadata: `src/lib/sec601/sec601.json` (present and verified by doctor)
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module. The original Bash module remains the implementation and is unchanged by this phase.

## Coverage and exit codes

- Offline only; at most 250 files of up to 1 MiB each. More than 250 files refuses the whole scan; larger files are skipped and listed in a `WARNING`.
- Rules: private-key blocks (RSA, EC, DSA, OpenSSH, ENCRYPTED, PGP, PKCS#8), classic and fine-grained (`github_pat_`) GitHub tokens, AWS key IDs, generic credential assignments.
- Exit codes: 0 clean and complete; 1 possible matches; 2 refused or failed; 3 no matches but coverage incomplete (skipped or unreadable files).

## Read-only inspection

```bash
python3 -m src.mforce describe sec601 --json
```

For legacy help, use `bash src/functions/sec601.sh --help`. Only run active checks on systems you own or have explicit permission to assess.
