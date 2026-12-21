# Adding a modular MForce tool

Each tool owns a stable identifier, an independent directory and a documented
compatibility contract. This guide applies while the interactive Bash registry
is still authoritative.

1. Choose a unique ID matching `[a-z]{3}[0-9]{3}` and an existing category.
2. Implement the shell wrapper under `src/functions/` and the library script,
   metadata, configuration and help under `src/lib/<id>/` (see
   [Module files](#module-files)).
3. Register the module in `src/data/funcs.json`. Disabled prototypes
   should remain disabled until implementation and tests are complete.
4. Add `src/plugins/<category>/<id>/manifest.json` conforming to
   `src/mforce/contracts/manifest.schema.json`. The catalog loader reads its
   required keys, permission labels and ID/entry patterns from that schema,
   so the schema is the single source of truth.
5. Add `src/plugins/<category>/<id>/README.md` explaining the purpose,
   safe invocation, authorization requirements and data handling.
6. Add unit tests for normal, invalid and boundary inputs. Avoid external
   network calls in tests; use local fixtures or a mock server.
   `tests/test_module_wrappers.py` runs `--help` through every enabled
   wrapper automatically, so a new module is covered as soon as it is
   registered.
7. Run `python3 -m src.mforce doctor --json` and
   `python3 -m unittest discover -s tests -v`.

## Manifest fields

Start with the [disabled local example](examples/local-plugin/README.md)
and its [copyable JSON](examples/local-plugin/manifest.json). The
[schema](../src/mforce/contracts/manifest.schema.json) defines the keys.
The loader rejects duplicate keys, unknown fields and blank required text.

| Required field | Type | Rule |
| --- | --- | --- |
| `id` | string | Three lowercase letters and three digits, unique across categories. Match the module directory. |
| `name` | string | Display name, including the capitalization used in the registry. |
| `category` | string | Existing category ID matching the parent directory. |
| `entry` | string | Wrapper filename ending in `.sh`. Use letters, digits, underscores or hyphens before the suffix. Omit the path. |
| `enabled` | boolean | Use JSON `false` for a prototype. Match the registry. |
| `version` | string | Use `MAJOR.MINOR.PATCH` to match the metadata and configuration. |
| `interface` | string | Exactly `legacy-shell-v1`. |
| `permission` | string | Choose a [label allowed for the category](#permission-labels). |
| `description` | string | Explain the purpose and any external effects. |

| Optional field | Type | Rule |
| --- | --- | --- |
| `author` | string | Nonblank attribution. |
| `references` | array | Nonblank strings pointing to supporting documentation. |
| `tags` | array | Lowercase letters, digits and hyphens. Start each tag with a letter or digit. |
| `risk` | string | One of `info`, `low`, `medium`, `high`. |
| `requires_authorization` | boolean | Declares a sign-off requirement. Never grants permission by itself. |
| `options` | array | Each object needs `name`, a nonblank `description` and a boolean `required`. Only `default` (string) is optional. |

Option names start with an uppercase letter and may contain uppercase letters,
digits and underscores. For example, `{"name":"FORMAT","description":"Output style","required":false,"default":"text"}`.

## Module files

| File | Purpose |
| --- | --- |
| `src/functions/<entry>` | Public wrapper; `exec`s the library script with all arguments |
| `src/lib/<id>/<id>.sh` | Library script; sources `src/core/runtime.sh` and calls `mf_module_resources "<id>" "${1:-}"` |
| `src/lib/<id>/<id>.json` | Metadata: `id`, `name`, `version`, `type`, `category`, `entry`, `enabled`, `library` |
| `src/lib/<id>/<id>.conf` | Runtime settings (format below) |
| `src/lib/<id>/<id>.help` | Non-empty text printed by `--help` / `-h` |

Use `#!/usr/bin/env bash` as the shebang. It works on desktop Linux and on
Termux, where `termux-exec` maps `/usr/bin/env` into `$PREFIX`.

### Configuration format

`<id>.conf` is parsed strictly by `mf_module_config` in `src/core/runtime.sh`
and, with identical rules, by `src/mforce/compat/config.py` for `doctor`:

```text
# <id>: MForce module settings
enabled=true
version=1.0.0
mode=terminal
```

- Blank lines and lines starting with `#` are ignored.
- Every other line must be `key=value` with no spaces around `=`.
- `enabled` (`true` or `false`), `version` (`MAJOR.MINOR.PATCH`) and `mode`
  (`terminal`) must each appear exactly once; any other key is rejected.
- Use Unix line endings; a carriage return is rejected.
- `version` must equal the metadata version, and the metadata `id` and
  `library` must equal the module ID.

Every rejected file produces one `ERROR: ...` line on stderr that names the
module, the file and the problem, and the module exits with status 1.

## What doctor verifies

`python3 -m src.mforce doctor` is read-only: it executes no module, writes
no file and sends no network request. It checks:

- `src/data/cats.json` and `src/data/funcs.json` are JSON objects with
  arrays, unique IDs and known categories;
- every registry entry has exactly one valid manifest and vice versa, and
  `id`, `name`, `category`, `entry` and `enabled` agree;
- the manifest permission label is known and allowed for its category
  (see [Permission labels](#permission-labels));
- for enabled modules: the wrapper, library script, metadata, configuration
  and help file exist as regular files and the help text is not empty;
- the metadata is a JSON object whose `id`, `name`, `category`, `entry`,
  `enabled`, `version` and `library` match the manifest;
- the configuration follows the format above, its `enabled` value matches
  the manifest, and its `version` matches the manifest and metadata.

With `--runtime` it also looks up host commands. Missing `bash`, `jq` or
`python3`, or a bash older than 4, is an error and makes the result fail.
Missing `stty`, `tput` or `ip` is a warning; `git` and `shellcheck` are
reported for information only.

## Compatibility guarantees

- IDs and entrypoints remain stable; renames require an explicit migration.
- No plugin is executed during discovery, validation or catalog display.
- All external active assessments require explicit authorization.
- Keep requests bounded and avoid collecting secrets or personal data.
- Do not add placeholder files that have no function.
- Keep README and existing bot runtime unchanged during Phase 1.

## Permission labels

`local`: no remote target. `passive-network`: metadata-oriented remote
requests. `authorized-network`: explicit permission required for target
assessment. `maintenance`: user-initiated update operations. These are
descriptive classifications; the implementation must enforce safety.

Each manifest declares its own label; `src/mforce/security/policy.py` only
limits which labels a category may use, so new modules need no code change:

| Category | Allowed labels |
| --- | --- |
| `offensive` | `local`, `authorized-network` |
| `upd` | `maintenance` |
| any other | `local`, `passive-network`, `authorized-network` |

Choose the label that matches what the code actually does. For example,
`frc386` only reads local interfaces and is therefore `local`.
