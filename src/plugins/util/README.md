# util plugin family

Offline general-purpose utilities. They read local files or standard input only and make no network requests.

| ID | Name | Purpose |
| --- | --- | --- |
| [`hsh701`](hsh701/README.md) | Hash Toolkit | Hash files and folders, write and verify checksum lists, compare with an expected digest. |
| [`enc702`](enc702/README.md) | Encoding Workbench | Encode, decode and identify common encodings; inspect JSON Web Tokens without verifying them. |
| [`rpt703`](rpt703/README.md) | Report Builder | Build Markdown, HTML, text or JSON-bundle reports from saved MForce JSON output. |

Each module is independently documented under its own directory. Discovery reads only `manifest.json`; it does not execute shell scripts or issue network requests. The legacy `src/data/funcs.json` registry remains the source of truth for the interactive interface during the compatibility phase.
