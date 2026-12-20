# cfg plugin family

Local MForce configuration. Settings stay on this device and make no network requests.

| ID | Name | Purpose |
| --- | --- | --- |
| [`cfg901`](cfg901/README.md) | MForce Settings | View and change user preferences in one private JSON file that the launcher applies at startup; explicit environment variables win. |

Each module is independently documented under its own directory. Discovery reads only `manifest.json`; it does not execute shell scripts or issue network requests. The legacy `src/data/funcs.json` registry remains the source of truth for the interactive interface during the compatibility phase.
