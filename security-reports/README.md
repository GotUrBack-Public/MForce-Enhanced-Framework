# Security reports archive

This folder is a **historical archive**. It is not current CI output and it
does not describe the security state of the code you are looking at.

| Report | Generated | Source |
| --- | --- | --- |
| [2026-10-13_23-10-21_berlin_run-38468533575.md](2026-10-13_23-10-21_berlin_run-38468533575.md) | 2026-10-13 (GitHub Actions run 38468533575) | An earlier "AI Security Bot" workflow that has since been removed from `.github/workflows/` |

That workflow only checked workflow permissions and Python syntax across the 64
files the repository had at the time. Its "no findings" result says nothing
about later code and was never a vulnerability, dependency or secret scan.

## Where current results come from

No workflow writes to this folder any more. Current checks run in GitHub
Actions and are shown on each commit and pull request:

- `Audit regression checks` (`.github/workflows/audit.yml`): the full
  `tests/` suite and a Python 3.10 syntax check.
- `Security audit` (`.github/workflows/security-audit.yml`): ShellCheck,
  Bandit and Semgrep.
- `Local dashboard checks` (`.github/workflows/local-dashboard.yml`): the
  dashboard API and launcher tests on 127.0.0.1.
- `Markdown links` (`.github/workflows/markdown-links.yml`): relative
  references in Markdown and the website pages.

To report a vulnerability, follow [SECURITY.md](../SECURITY.md); do not open
a public issue with details. Release archives built by
`.github/workflows/cli-release.yml` leave this folder out.
