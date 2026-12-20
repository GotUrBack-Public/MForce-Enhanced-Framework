# MForce security integrations

The repository includes a Renovate configuration (`renovate.json`) and CI checks for ShellCheck, Bandit and Semgrep (`.github/workflows/security-audit.yml`).

## Enable separately in GitHub settings
- Enable **CodeQL default setup** under Settings > Advanced Security.
- Enable **Dependabot alerts**, **Dependabot security updates**, **secret scanning**, and **push protection** where available.
- Configure a ruleset for main: require pull requests, reviews, passing checks, block force pushes and deletions.
- Configure private vulnerability reporting.

## External apps (manual authorization required)
- Renovate GitHub App: https://github.com/apps/renovate
- Snyk: https://snyk.io/
- Socket: https://socket.dev/
- SonarQube Cloud: https://sonarcloud.io/
- Semgrep AppSec Platform (optional; CLI is included): https://semgrep.dev/
- Gitleaks: https://github.com/gitleaks/gitleaks
- OSV-Scanner: https://github.com/google/osv-scanner

Do not install multiple overlapping dependency update bots without deciding ownership of ecosystems. Dependabot already manages GitHub Actions here; Renovate can be configured to exclude that manager.

## Security review
Review and pin third-party GitHub Actions to full commit SHAs before treating this as production-hardened. Test workflows on this PR, triage findings, and never auto-merge security fixes without tests and review. Avoid giving untrusted pull-request code write tokens or repository secrets.

## Runtime scope gates of the MForce modules
These are enforced by the modules themselves, independent of the CI integrations above:

| Modules | Gate |
| --- | --- |
| `tcp401`, `ref403`, `cor404`, `met405`, `coo406`, `pth407` (active) | `--authorized` always; `--allow-public` for public and shared (100.64.0.0/10) targets; link-local, multicast and reserved addresses always refused |
| `dns211`, `ipa212`, `tls213`, `hdr214`, `web311`, `api312`, `rat313`, `jsn314`, `rob315`, `rdp316` (passive OSINT) | No flag; public addresses only, non-public targets always blocked |
| `frc386`, `sys193`, `xss402`, Defensive (`sec601`, `sec602`, `sec603`, `log604`), Utilities (`hsh701`, `enc702`, `rpt703`), Files (`fil801`, `fil802`), Settings (`cfg901`) (local) | No flag; no network requests |
| `upd501` (maintenance) | No flag; contacts only the official GitHub repository (fast-forward of `main`) |

Details: [docs/SECURITY_TOOLS_V2.md](../docs/SECURITY_TOOLS_V2.md), [docs/OSINT.md](../docs/OSINT.md), [docs/OFFENSIVE_XSS.md](../docs/OFFENSIVE_XSS.md).
