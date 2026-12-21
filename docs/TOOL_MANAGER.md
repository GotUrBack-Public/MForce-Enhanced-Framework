# External Tool Manager

MForce's terminal interface is a control layer for separately installed command-line programs and for the bundled modules. Tool implementations do not belong in the menu code.

## Menu

The tool manager (`src/ui/tool_manager.lib`) is the main menu of an MForce session:

| Item | What it does |
|---|---|
| Registered tools (for example **Nmap**) | Opens the guided adapter for that tool. The row shows `READY`, `NOT INSTALLED` or `DISABLED`. |
| **Module workspaces** | Opens the module catalog (`src/ui/cs.sh`) as a child process. Leaving it with Q returns to the tool manager. |
| **Refresh tool detection** | Checks again which registered programs are on `PATH`. |
| **Install or upgrade dependencies** | Shows the package commands for all registered tools and runs them only after confirmation. |
| **Keyboard help** | Lists the navigation shortcuts. |
| **Local dashboard** | Starts the local self-check dashboard; see [src/local_health/README.md](../src/local_health/README.md). |
| **Exit MForce** | Ends the session. |

Navigation supports Up/Down, J/K, Home/End, the number keys 1-9, Enter, Q and `?` for keyboard help.

## Customizing the classic terminal theme

Start with the [display settings](../ACCESSIBILITY.md#terminal-display-settings).
Try `MF_UI_NO_COLOR=1 MF_UI_REDUCED_MOTION=1 bash xrm742.sh` for one
session. The settings module can save these preferences. The separate
[Python navigation](NAVIGATION.md) uses curses and has its own colors.

For a custom palette, work on a branch and change only the color you need.

- [clrs.json](../src/colors/clrs.json) maps names to ANSI styles for the
  [legacy color variables](../src/colors/bse.sh). For example, changing
  `"cyan": "\u001b[36m"` to `"cyan": "\u001b[96m"` makes `CLR_CYAN`
  bright cyan. Keep the JSON escape, the reset style and every key.
- The [classic menu](../src/ui/theme.lib) validates this file but assigns
  its own colors in `mf_ui_init`. To change the menu accent, edit
  `MF_UI_ACCENT` inside the color-enabled branch. For example, try
  `$'\e[38;5;75m'` on 256-color terminals and `$'\e[94m'` in the
  fallback for fewer colors. Leave the no-color initialization empty.

Validate the palette from the project root before restarting the menu.

```bash
( source src/core/runtime.sh && mf_require_json src/colors/clrs.json colors )
python3 -m unittest discover -s tests -p 'test_ui_theme.py'
```

Check the selected row and warning text on light and dark backgrounds,
then repeat with `NO_COLOR=1`. Keep status labels readable in all three cases.

## Local dashboard

**Local dashboard** starts the self-check dashboard in `src/local_health/` as a child process. It binds to a free loopback port, opens a private link in the browser when possible, and stops when you press Enter in the terminal. On first use it may create a virtual environment in `~/.mforce-local/venv`; reports are kept in `~/.mforce-local/reports.sqlite3`. It needs Python 3.11+ and refuses to run as root. Details and tests: [src/local_health/README.md](../src/local_health/README.md).

## Dependencies

### Startup: detection only

When the tool manager starts, it only detects whether the executables of the enabled tools in `src/tools/catalog.json` are on `PATH`. It does not refresh package lists, install or upgrade anything, and it never calls `sudo`. Missing tools are shown as `NOT INSTALLED`, with a hint to the dependency item.

### Install or upgrade dependencies

This menu item collects the packages that every enabled tool declares for the detected package manager and shows:

- the package manager and the packages;
- which packages are missing;
- the exact commands that will run, for example `sudo apt-get update` and `sudo apt-get install -y nmap`.

It then asks `Run these commands now? [y/N]`. The default is **No**: anything other than `y` or `yes` cancels without running a package command. Ctrl+C stops a running package command and returns to the menu.

Supported managers: Termux `pkg`, Debian-family `apt`, Fedora-family `dnf`, openSUSE `zypper`, Arch-family `pacman`, and Alpine `apk`. Linux package operations require root or `sudo`. Arch uses `pacman -Syu` because partial upgrades are unsupported. Termux runs `pkg update` and `pkg upgrade` before installing. These commands are listed on the confirmation screen.

### Automatic sync (opt-in)

Export `MF_AUTO_INSTALL_DEPENDENCIES=1` to restore the earlier behaviour: the tool manager then runs the same commands at startup, without the confirmation screen. Any other value, or no value, keeps startup detection-only. If an automatic sync fails, MForce reports the error and still opens the manager.

```bash
MF_AUTO_INSTALL_DEPENDENCIES=1 bash xrm742.sh
```

Tests and containers must leave this variable unset or `0`.

### Settings module

The settings module `cfg901` (MForce Settings, in the **Settings** workspace or `bash src/functions/cfg901.sh`) can set the same switch persistently: `auto_install_dependencies` becomes `MF_AUTO_INSTALL_DEPENDENCIES` and `database_logging` becomes `MF_DB_ENABLE`. `xrm742.sh` applies the settings file through `src/core/settings.lib` before the optional database and the tool manager start.

An explicit environment variable always wins: a variable that is already set (even to an empty value) is never changed by the settings file, so `MF_AUTO_INSTALL_DEPENDENCIES=0 bash xrm742.sh` keeps startup detection-only even when the setting is on. `MF_DB_DISABLE=1` still overrides `MF_DB_ENABLE`. An invalid settings file is ignored with one warning on stderr.

```bash
bash src/functions/cfg901.sh set auto_install_dependencies on
bash src/functions/cfg901.sh show
```

### Package mappings

Package mappings are arrays so a tool can declare multiple dependencies:

```json
"packages": {
  "termux": ["nmap", "python"],
  "apt": ["nmap", "python3"],
  "dnf": ["nmap", "python3"],
  "zypper": ["nmap", "python3"],
  "pacman": ["nmap", "python"],
  "apk": ["nmap", "python3"]
}
```

Package names are restricted by catalog validation and are never accepted from user input. The commands are built as argument arrays (`mf_tools_dependency_plan`) and run without `eval` (`mf_tools_run_plan`). Every new tool must include package mappings for the systems it supports.

## Troubleshooting

**Why does an installed program still show `NOT INSTALLED`?**

The manager checks for the executable on its own `PATH`. Select
**Refresh tool detection** after installing a program. If you changed
`PATH` in another shell, check the executable with `command -v` there
and restart the manager from that shell. A running menu keeps the
environment it inherited at startup.

**Why does refreshing leave a row marked `DISABLED`?**

The [menu](../src/ui/tool_manager.lib) checks the enabled flag before
checking for an executable. Look up the entry in the
[tool catalog](../src/tools/catalog.json). Reinstalling the program
cannot change its catalog status.

**Why does the manager try to update packages as soon as it opens?**

Check `MF_AUTO_INSTALL_DEPENDENCIES` in the launching shell and
`auto_install_dependencies` in [Settings](#settings-module). An explicit
environment value takes precedence. Start one detection-only session
with `MF_AUTO_INSTALL_DEPENDENCIES=0 bash xrm742.sh` from the repository
root. If that stops the updates, check your shell startup files and
saved setting before the next launch.

## Ctrl+C and child processes

Every tool, module, nested menu and package command runs as a child process of the menu that started it (`mf_ui_run_child` in `src/ui/process.lib`). Ctrl+C stops only that child:

- During a scan, Ctrl+C stops Nmap. The screen reports `Nmap scan was interrupted (Ctrl+C).` and returns to the tool manager after Enter.
- At a prompt inside a tool flow (for example the Nmap target input), Ctrl+C returns to the tool manager.
- In the module workspaces, Ctrl+C during a module returns to the module list.
- In the tool manager menu itself, Ctrl+C ends the session, like Q.

An exit status of 130 is reported as "interrupted", 0 as "finished" and anything else as "exited with status N".

## Module workspaces and the module convention

The workspace flow is `cs.sh` (workspaces) -> `cp.sh` (workspace info) -> `fs.sh` (module list) -> `fp.sh` (module preview). These screens replace each other with `exec`; the whole flow is one child process of the tool manager, so quitting `cs.sh` returns to the tool manager.

`fp.sh` runs the module entry point (`src/functions/<entry>.sh`) as a child process and:

1. captures its exit status;
2. records the module ID and exit status with `mf_db_record` when the optional database is active (`MF_DB_READY=1`); output is never stored;
3. shows `exited with status N` or `was interrupted`, and waits for Enter, when the status is not 0;
4. returns to the module list (`fs.sh`), which selects the module again and shows the result of the last run.

Module scripts (`src/lib/<id>/<id>.sh`) therefore follow this convention:

- Start with `#!/usr/bin/env bash` and be executable.
- With arguments, run the non-interactive command (usually with `exec`) and return its status.
- In interactive mode, after the work is done, show `Press Enter to return...` **only** when stdin and stdout are terminals, then `exit` with the module's status:

  ```bash
  python3 "$ROOT_DIR/src/osint/osint_inspect.py" web
  status=$?
  if [[ -t 0 && -t 1 ]]; then read -r -p 'Press Enter to return...' _ || :; fi
  exit "$status"
  ```

- Never `exec` a menu script (`src/ui/*.sh`). The menu that started the module is still running and takes over again when the module exits.

## Process boundary

The shared adapter `mf_tool_run ID ARG...` accepts only a registered, enabled tool. It checks the executable and invokes it as an argument array. It does not use `eval` or interpret a command string.

When the optional database is active, the tool manager records the tool ID (for example `nmap`) and the exit status of each run. Targets and output are not stored.

## Add a tool

1. Add a validated entry to `src/tools/catalog.json`, including package arrays for supported systems.
2. Implement a dedicated adapter that validates user input and constructs a safe argument array.
3. Run the tool through `mf_ui_run_child` so Ctrl+C returns to the menu.
4. Add tests for missing executables, malformed catalog entries, dependency metadata, argument handling and cancellation. Use fake executables on `PATH`; tests must never start a real package manager.
5. Only then expose the launch action in the UI.

### Worked example with a local clock

Suppose a proposed tool displays the local time. Start with a disabled entry
so it cannot run or add packages to a dependency plan. Save this standalone
fixture as `clock.json` outside the live catalog.

```json
{
  "schema_version": 1,
  "tools": [
    {
      "id": "local_clock",
      "name": "Local Clock",
      "command": "date",
      "category": "utility",
      "description": "Display the local time without saving it.",
      "enabled": false,
      "packages": {"apt": ["coreutils"], "termux": ["coreutils"]}
    }
  ]
}
```

From the repository root, validate the fixture in a subshell. This checks
the JSON without starting the clock or installing anything.

```bash
(
  source src/core/runtime.sh &&
  source src/core/tool_manager.lib &&
  mf_tools_validate clock.json
)
```

For integration, append just the object inside `tools` to the existing array.
Keep the ID unique and the command a bare program name. A catalog entry
alone displays a details screen. For a working menu item, handle `local_clock`
in `show_tool_details` in `src/ui/tool_manager.lib`, using a fixed date format
and no user-supplied arguments. Test with a fake `date` on `PATH` and check
the disabled and missing cases before enabling it. The Python
[console adapters](EXTERNAL_TOOLS.md) have a separate registry.
