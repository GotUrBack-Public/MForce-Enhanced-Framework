# defensive plugin family

Local defensive checks and privacy-preserving security diagnostics. All modules in this family work offline on local files.

| ID | Name | Purpose |
| --- | --- | --- |
| [`sec601`](sec601/README.md) | Local Secret Scanner | Bounded scan of a local tree for credential patterns; values are always redacted. |
| [`sec602`](sec602/README.md) | SSH Config Auditor | Audit OpenSSH server or client configuration files for risky settings and weak algorithms. |
| [`sec603`](sec603/README.md) | Dependency Pin Auditor | Review dependency pinning in manifests, Dockerfiles and workflows without contacting a registry. |
| [`log604`](log604/README.md) | Auth Log Analyzer | Aggregated summary of SSH, sudo and su authentication logs. |

Each module is independently documented under its own directory. Discovery reads only `manifest.json`; it does not execute shell scripts or issue network requests. The legacy `src/data/funcs.json` registry remains the source of truth for the interactive interface during the compatibility phase.
