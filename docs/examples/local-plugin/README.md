# Line Counter (`txt901`)

This disabled [manifest](manifest.json) illustrates an offline utility.
The proposed tool reads standard input and prints only a line count. It needs
no network access or credentials and saves no input. There is no executable
in this example. Keeping it under `docs/` leaves the live catalog unchanged.

## Adapt the template

1. Pick an unused ID and the matching category from `src/data/cats.json`.
   Copy both files into `src/plugins/<category>/<id>/`. Replace the sample
   ID, name, entry, description and data-handling notes with your own.
2. Follow the [module authoring guide](../../MODULE_AUTHORING.md) to add the
   matching registry record, wrapper, library files and tests. Even disabled
   manifests need a registry record for `doctor` to pass.
3. Keep the module disabled until the implementation is ready. When enabling
   it, update the registry, manifest, metadata and configuration together.
   Run the following checks from the repository root.

```bash
python3 -m src.mforce doctor --json
python3 -m unittest discover -s tests -p 'test_modular_*.py'
```
