# When a statistics badge looks stale

A push to `main` or a manual run starts the
[statistics workflow](../.github/workflows/repository-stats.yml).
It publishes JSON on the `repo-stats` branch. A successful run can leave the
branch unchanged when all three counts are unchanged.

| README badge | Published source |
| --- | --- |
| Code lines | [code-lines.json](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/blob/repo-stats/code-lines.json) |
| Files | [files.json](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/blob/repo-stats/files.json) |
| Directories | [directories.json](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/blob/repo-stats/directories.json) |

1. Check the workflow for the relevant commit on `main`. A fork or an open
   pull request has its own counts.
2. Compare the JSON `message` above with the expected count. If the JSON
   is stale, check the workflow log and branch first.
3. If the JSON is current, open the corresponding Shields image URL from
   the README source. [Shields](https://shields.io/badges/endpoint-badge)
   caches responses and can ignore a requested `cacheSeconds` below its
   default. The README requests no custom lifetime.
4. If Shields is current but the README lags, a browser or
   [GitHub image proxy](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/about-anonymized-urls)
   may still serve an earlier image. Allow time for refresh before
   investigating again. Repeated commits will not clear those caches.

For a persistent mismatch, report the badge name, commit, workflow URL,
JSON message and displayed value. Keep private browser headers out of reports.
