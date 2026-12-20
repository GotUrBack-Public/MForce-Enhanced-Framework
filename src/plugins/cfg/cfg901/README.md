# MForce Settings (`cfg901`)

View and change local MForce user preferences stored in one private JSON file.

## Compatibility

- Category: `cfg`
- Legacy entrypoint: `src/functions/cfg901.sh`
- Legacy metadata: `src/lib/cfg901/cfg901.json` (present and verified by doctor)
- Implementation: `src/settings/preferences.py` (Python 3.10+, standard library only)
- Schema: `src/settings/schema/settings.schema.json`
- Launcher integration: `src/core/settings.lib`, sourced by `xrm742.sh`
- Permission classification: `local`

The manifest is **declarative** and does not grant authorization or bypass existing runtime checks. Discovery never executes the module.

## What it does

- Stores preferences in `$MFORCE_SETTINGS_FILE`, otherwise in `${XDG_CONFIG_HOME:-$HOME/.config}/mforce/settings.json`. A relative `XDG_CONFIG_HOME` is ignored, as the XDG specification requires.
- The keys, their types, allowed values, defaults and descriptions come only from the schema. `preferences.py` checks the schema itself (keywords `type`, `enum`, `default`, `description`, plus `x-mforce-env` for the variable name) and rejects anything else in it.

| Key | Type | Default | Exported as |
| --- | --- | --- | --- |
| `reduced_motion` | boolean | `false` | `MF_UI_REDUCED_MOTION` |
| `no_color` | boolean | `false` | `MF_UI_NO_COLOR` |
| `ascii_ui` | boolean | `false` | `MF_UI_ASCII` |
| `auto_install_dependencies` | boolean | `false` | `MF_AUTO_INSTALL_DEPENDENCIES` |
| `database_logging` | boolean | `false` | `MF_DB_ENABLE` |
| `default_output` | `text` or `json` | `text` | not exported |

- When `xrm742.sh` starts, `mf_settings_apply` runs `preferences.py export-env` and exports the five variables above **only if they are not already set** in the environment, so an explicit `MF_DB_ENABLE=0 bash xrm742.sh` always wins. It accepts only lines that match `^MF_[A-Z_]+=[01]$` and name one of those five variables, reads at most 16 lines and 4096 bytes, and never uses `eval`. If `python3` is missing, nothing changes. If the file is invalid, the launcher prints one warning and starts with the defaults. If no settings file can be located (`HOME` unset or not absolute and `MFORCE_SETTINGS_FILE` unset), `export-env` prints the defaults with a note on stderr and exits 0, so the launcher starts with the defaults without a warning.
- `database_logging` only sets `MF_DB_ENABLE=1`; MariaDB must still be installed, and `MF_DB_DISABLE=1` still turns logging off (see `src/core/mariadb.sh`). `auto_install_dependencies` restores the startup package sync described in `docs/TOOL_MANAGER.md`.
- `default_output` is stored for scripts that read it with `get default_output`. It does not change the output of other modules by itself.

## Commands and options

| Command | Effect |
| --- | --- |
| `show` | Every key with value, default, source (`file` or `default`) and description, numbered |
| `get KEY` | The value of one key (text: just the value) |
| `set KEY VALUE` | Store a value. Booleans accept `true/false`, `yes/no`, `1/0`, `on/off` (any letter case); enum values must match exactly |
| `reset KEY` / `reset --all` | Remove one key from the file / remove the file, so the defaults apply |
| `path` | Print the settings file path |
| `validate` | Check the file; exit 1 if it is invalid. A missing file is valid |
| `export-env` | Print `MF_*=0/1` lines for the launcher |

- `--json` or `--format text|json` works with every command; JSON output has sorted keys.
- `--force` (`set`, `reset`): act even when the file is invalid. `set --force` keeps the valid entries and drops the rest; `reset --all --force` removes the file (or a symlink at that path, never its target).
- Without arguments the module shows the settings and asks for a number. A boolean is flipped and `default_output` switches to the next allowed value, each only after a `[y/N]` confirmation. An invalid file can be removed from there, again after confirmation.

## Limits and file handling

- The file is used only if it is a regular file (a symlink at the path is never followed), at most 64 KiB, valid UTF-8 JSON with an object at the top level, owned by the current user and not writable by group or others. Duplicate keys, `NaN`/`Infinity`, unknown keys and values of the wrong type make it invalid. `validate` lists up to 50 problems and reports how many there were in total.
- Writes go to a temporary file in the same directory (mode 0600) and are renamed over the old file. A missing directory is created with mode 0700; the command refuses to write into a symlinked directory.
- An invalid file is never overwritten or removed without `--force`.

## Exit codes

- 0: success.
- 1: `validate` found an invalid settings file.
- 2: usage error, unknown key or value, invalid settings file for any other command, or a file system error. Errors are printed as one `Error: ...` line; `export-env` prints nothing to stdout in that case.

## Privacy

The module works offline and never opens a network connection. The settings file holds only the preferences listed above; nothing about modules, targets or results is stored. Text output is sanitized, so a crafted file cannot inject terminal escape sequences.

## Read-only inspection

```bash
python3 -m src.mforce describe cfg901 --json
```

For legacy help, use `bash src/functions/cfg901.sh --help`.
