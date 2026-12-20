# Dependency Pin Auditor (`sec603`)

Review dependency pinning in a local project folder offline, without contacting any package or container registry.

## Compatibility

- Category: `defensive`
- Legacy entrypoint: `src/functions/sec603.sh`
- Legacy metadata: `src/lib/sec603/sec603.json` (present and verified by doctor)
- Implementation: `src/defensive/dependency_audit.py` (Python 3.10+, standard library only)
- Registry state: **enabled**
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module.

## What it checks

Every finding has a rule ID, a severity (`high`, `medium`, `low`, `info`), the file, the line and a fix hint.

| File | Rules |
| --- | --- |
| `requirements*.txt`, `constraints*.txt`, `requirements/*.txt` | `REQ001` no version (medium), `REQ002` lower bound only (low), `REQ003` `==x.*` (low), `REQ004` `~=` (info), `REQ005` bounded range (info), `REQ010` git/VCS URL without full commit SHA (medium), `REQ011` download over plain HTTP (high), `REQ012` direct URL without `#sha256=` (low), `REQ020` `--index-url` / `--extra-index-url` / `--find-links` over plain HTTP (high), `REQ021` `--trusted-host` (medium), `REQ022` `--extra-index-url` (low), `REQ030` `-e` editable VCS checkout (medium) |
| `package.json` (`dependencies`, `devDependencies`, `optionalDependencies`) | `NPM001` `*`, `x`, `latest` or empty (medium), `NPM002` `^`, `~`, x-ranges, `>=`, `\|\|` (low), `NPM010` plain HTTP (high), `NPM011` git/GitHub reference without full commit SHA (medium), `NPM012` remote tarball (medium), `NPM013` `file:` / `link:` path (low), `NPM020` no `package-lock.json`, `npm-shrinkwrap.json`, `yarn.lock` or `pnpm-lock.yaml` next to it or in a parent folder inside the scanned folder (medium) |
| `Dockerfile*`, `Containerfile*`, `*.Dockerfile` | `DKR001` `FROM` without tag or with `:latest` (medium), `DKR002` tag without `@sha256` digest (info), `DKR003` image from a build argument (info), `DKR010` `ADD` of a remote URL without `--checksum` (medium), `DKR011` `ADD` over plain HTTP (high), `DKR020` `curl`/`wget` piped into `sh`/`bash` (high) |
| `.github/workflows/*.yml`, `*.yaml` | `GHA001` `uses:` with a branch such as `main` (low), `GHA002` with a tag such as `v4` (info), `GHA003` abbreviated SHA (low), `GHA004` no `@ref` (medium), `GHA010` `docker://` without tag or `:latest` (medium), `GHA011` `docker://` tag without digest (low), `GHA020` `pull_request_target` together with a checkout of the PR head (`github.event.pull_request.head.*`, `github.head_ref`, `refs/pull/`, `gh pr checkout`) (high), `GHA021` `pull_request_target` without such a checkout (info) |
| `pyproject.toml` (`[project]`, optional dependencies, `[dependency-groups]`, Poetry tables) | `PYP001` no constraint (low), `PYP002` range (info), `PYP010` VCS without full commit SHA (medium), `PYP011` plain HTTP (high), `PYP012` direct URL without hash (low) |

A full 40-character commit SHA (or a `@sha256:` digest for images) counts as pinned. Library manifests (`pyproject.toml`) use lower severities because ranges are normal there; pin exact versions in a lock or requirements file for deployments.

## Usage and options

```bash
bash src/functions/sec603.sh ./project
bash src/functions/sec603.sh ./project --json
bash src/functions/sec603.sh ./project --max-files 10000 --format text
```

- `--format text|json` (default `text`); `--json` is an alias for `--format json`. JSON keys are sorted and the schema is `mforce.dependency-audit/1`.
- `--max-files N` (1..50000, default 2000): the walk stops after N files and the report says so (`walk.truncated`, `WARNING` line).
- Without arguments the module asks for a folder (default: the current folder).

## Limits and coverage

- Files over 1 MiB are skipped and counted (`walk.skipped_large`); symlinks are never followed; `.git`, `.hg`, `.svn`, `node_modules`, `venv`, `.venv`, `.tox` and `__pycache__` are skipped.
- At most 1000 findings are listed, highest severity first (when there are more, the
  highest-severity ones are kept); all of them are counted in `summary`.
- `pyproject.toml` needs `tomllib` (Python 3.11+). On Python 3.10 these files are listed in `pyproject_skipped` and the report is marked incomplete.
- Files that cannot be parsed (invalid JSON or TOML) are listed in `errors`. `complete` is `false` whenever anything was skipped, truncated or unparsed.
- YAML and Dockerfiles are read line by line, not with a full parser; unusual layouts (for example heredocs) may be missed.

## Exit codes

- `0` no finding of severity medium or high (low and info findings may exist)
- `1` at least one medium or high finding
- `2` usage error, or the path is missing, a symlink or not readable

## Privacy and network

The module reads local files only and never opens a network connection; it does not check whether versions exist or are vulnerable. URL credentials (`user:token@`) and query strings are masked as `***` in every output. No file is written.

## Read-only inspection

```bash
python3 -m src.mforce describe sec603 --json
```

For legacy help, use `bash src/functions/sec603.sh --help`. Only run checks on projects you own or have explicit permission to assess.
