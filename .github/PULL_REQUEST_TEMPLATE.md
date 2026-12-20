## Summary

Describe the problem, the implemented change and why it belongs in MForce.

## Related issue

Closes # (if applicable)

## Testing and evidence

- [ ] `python3 -m unittest discover -s tests -v`
- [ ] `python3 -m unittest discover -s src/local_health/tests -v` (dashboard changes)
- [ ] `git diff --check`
- [ ] Termux tested (device/version): __________
- [ ] Linux tested (distribution/version): __________
- [ ] Website checked for keyboard, mobile and reduced motion (if applicable)
- [ ] Not applicable / not tested (explain below)

**Actual test results and limitations:**

## Security, privacy and compatibility

- [ ] I used only owned/authorized targets.
- [ ] No credentials, personal data or private scan logs are committed.
- [ ] New network calls have bounded timeouts, scope and output.
- [ ] New data flows or external services are documented in `DSGVO/`.
- [ ] Website: new external hosts or LocalStorage keys are listed in
      `web/html/datenschutz.html` and `DSGVO/DATENFLUESSE.md`.
- [ ] Local dashboard: after changing a hashed file, I ran
      `python3 src/local_health/tools/update_manifest.py --write`.
- [ ] I reviewed relevant licensing and attribution.
- [ ] Module registration, permissions and README commands are updated.

## AI assistance

Describe material AI assistance, which files were affected and which parts
you reviewed manually. If none, write "None". See `social/ai_usage.txt`.

## Reviewer notes

Breaking changes, known limitations, screenshots (redacted), and follow-up
work. Do not include private vulnerability details here.
