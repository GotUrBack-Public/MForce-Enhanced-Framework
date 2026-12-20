# file plugin family

Offline checks of local directory trees. They never follow symlinks and make no network requests.

| ID | Name | Purpose |
| --- | --- | --- |
| [`fil801`](fil801/README.md) | File Permission Auditor | Report risky permission bits, exposed sensitive-looking files and outward symlinks. |
| [`fil802`](fil802/README.md) | Integrity Baseline | Record a SHA-256 baseline of a tree and later report added, removed, modified and mode-changed files. |

Each module is independently documented under its own directory. Discovery reads only `manifest.json`; it does not execute shell scripts or issue network requests. The legacy `src/data/funcs.json` registry remains the source of truth for the interactive interface during the compatibility phase.
