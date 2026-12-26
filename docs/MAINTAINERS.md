# Maintainer handbook

This guide describes a recommended review and release workflow for
MForce. It is not a claim that the project has a formal release
committee, SLA or compliance certification.

## Triage

- Bugs: request a minimal, redacted reproduction and platform details.
- Features: confirm scope, compatibility, dependencies and acceptance tests.
- Security: move to private disclosure as described in [SECURITY.md](../SECURITY.md).
- Privacy: review [DSGVO/DATENFLUESSE.md](../DSGVO/DATENFLUESSE.md)
  and the [checklist](../DSGVO/CHECKLISTE.md). MariaDB audit logging is
  disabled by default and, when enabled, stores only module ID, exit
  code and timestamp — never raw module output. Use `MF_DB_DISABLE=1`
  when persistence is not required.
  `MF_DB_RETENTION_DAYS` defaults to 7 days and accepts integers from
  1 to 365. Invalid values disable logging for that session. MForce
  automatically deletes older records only at startup with logging enabled.
  See the [retention policy](../DSGVO/LOESCHUNG_UND_AUFBEWAHRUNG.md)
  and the manual [retention tool](../scripts/mariadb-retention.sh).
- Conduct: avoid exposing personal information in public discussions.

## Review requirements

1. Review the actual diff and check that no secrets or personal data were
   introduced.
2. Verify executable shell entry points, unique JSON module IDs,
   configuration metadata and help text.
3. Run `python3 -m unittest discover -s tests -v` and review CI.
4. For web changes, verify keyboard navigation, reduced-motion behavior,
   mobile layout and third-party requests. Every external host and
   LocalStorage key must be listed in `web/html/datenschutz.html` and
   [DSGVO/DATENFLUESSE.md](../DSGVO/DATENFLUESSE.md); the website tests
   enforce this. Bump the shared `?v=` asset version on all pages together.
5. For security modules, check target authorization, request limits,
   redirects, DNS resolution, timeout handling and honest findings.
6. Confirm README/manual commands, docs and CHANGELOG are accurate.
7. Check license and attribution; verify any AI-generated content.
8. For Local dashboard changes (including Renovate updates of
   `src/local_health/requirements.txt`), regenerate the manifest with
   `python3 src/local_health/tools/update_manifest.py --write` and check the
   `Local dashboard checks` workflow.
9. Keep file and folder names portable (no `:`, `*`, `?`, `"`, `<`, `>`,
   `|` or reserved Windows names); `tests/test_documentation.py` checks this.

## Troubleshooting

**A check fails in CI. Did this change cause it?**

Find the first failing test and rerun its file from the repository root.
For example, use `python3 -m unittest discover -s tests -p 'test_website.py' -v`
for the website. Run the same command on the base commit in a separate
checkout with the same dependencies. Include both results in the review.

**Why did the test report skip the JavaScript checks?**

The [website tests](../tests/test_website.py) skip syntax and interaction
checks when Node.js is unavailable. Check `node --version` in the test
environment, install Node.js if needed and rerun the website tests.
If the suite fails before running any tests, check that the HTML pages
and `web/data/modules.json` contain data in the revision under review.

**Why does a statistics badge still show the previous count?**

Check the [statistics workflow](../.github/workflows/repository-stats.yml)
for the latest commit on `main`. Compare the relevant JSON file on
`repo-stats` with the displayed badge. If the JSON is current, allow
time for the image cache to refresh. If it is stale, inspect the workflow
log for a failed publish step or unchanged counts.

## Suggested release procedure

- Review and merge tested changes to `main`.
- Decide whether the changes warrant a new version.
- Update `cfg/zrk391.json`, README badge and `CHANGELOG.md`
  **together**; avoid version drift.
- Run CI on the final commit and, where possible, a physical Termux test.
- Verify the published GitHub Pages website after deployment.
- AdSense reads `ads.txt` only from the root of the domain. On the project
  site (`goturback-public.github.io/MForce-Enhanced-Framework/`) the file in
  this repository is not at that root; publish the same line from the
  `goturback-public.github.io` repository or a custom domain root.
- Publish a release tag only after intentionally choosing the version.
- Keep security disclosures private until coordinated publication.

## Operational limits

The Update Center performs Git fast-forward updates from official
`main`; it is not a signed release verification mechanism.
The static website previews are illustrative, not live security scans.
The project's MIT license includes warranty limitations.

## Support and communication

Use GitHub issues for non-sensitive reports. For vulnerabilities, use
private reporting if available. Do not invent a dedicated email,
financial reward, training certificate or maintainer identity.
