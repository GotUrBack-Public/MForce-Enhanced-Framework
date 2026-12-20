# Arrow-key navigation

```bash
python3 -m src.mforce tui     # or just ./mforce
```

The navigation is a curses menu over the same engine as the
[console](CONSOLE.md), so the [authorization gate](AUTHORIZATION.md) and the
audit trail apply identically. Without a terminal (for example in a pipe or
CI), or with `--console`, the console opens instead.

## Keys

| Key | Action |
| --- | --- |
| Up / Down, or `k` / `j` | move the cursor |
| Enter | select |
| Left / Backspace, or `h` | go back one menu |
| `q` | quit |

## Layout

- A header banner and a breadcrumb showing the current path and the active
  workspace.
- The menu rows, with the selected row highlighted.
- A footer with the key hints and a one-line status showing the result of the
  last action.

## Menu tree

```
MForce
├─ Modules            → each module → Info / Show options / Set <OPT> / Run
├─ External tools     → nmap, tcpdump, john, msfconsole (marked installed or not)
├─ Workspaces         → list, info, new, select, scope add/remove, authorize
├─ Findings (active engagement)
├─ Report (Markdown)
├─ Audit trail
└─ Quit
```

Branch menus are built from live state each time they open, so the module list,
the installed-tool markers and the engagement list are always current. Setting
an option prompts for the value on the bottom line; selecting **Run** dispatches
the run through the gate and shows the outcome in the status line.

## Design note

All navigation logic lives in `src/mforce/tui/model.py` and the menu builders in
`src/mforce/tui/menus.py`, both terminal-independent and unit-tested
(`tests/test_tui.py`). The curses front end `src/mforce/tui/app.py` only renders
and reads keys, so behaviour can be verified without a real terminal.
