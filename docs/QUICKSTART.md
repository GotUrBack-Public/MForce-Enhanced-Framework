# Quick start: one command

```bash
git clone https://github.com/GotUrBack-Public/MForce-Enhanced-Framework.git
cd MForce-Enhanced-Framework
./mforce
```

`./mforce` is a bootstrap that gets the framework ready and then opens the
navigation. Every step is safe and optional.

## What the bootstrap does

1. **Update.** On a clean git checkout with an upstream branch, it fetches and
   fast-forwards to the latest version (`git pull --ff-only`). It never
   force-updates: a checkout with local changes, a diverged branch or no
   network is left as-is with a note.
2. **Dependencies.** It runs `python3 -m src.mforce deps`. If a required command
   (`bash`, `jq`, `python3`) is missing it shows what is missing and offers to
   install it (the prompt defaults to yes; `--yes` skips the prompt). The install
   refreshes the package index first (`apt-get update` and the equivalents) and
   uses `sudo` when you are not root, which is what makes a fresh clone's `jq`
   install succeed. External security tools (nmap, …) are reported but never
   installed automatically. You can also run `python3 -m src.mforce deps --install`
   directly.
3. **Repair.** It applies safe, idempotent fixes (`repair`): it gives shell
   entry scripts their execute bit and creates the per-operator state
   directory. Then it runs the read-only `doctor` self-check and prints any
   remaining issues.
4. **Navigate.** It opens the arrow-key navigation (`tui`). Without a terminal,
   or with `--console`, it opens the scriptable console instead; without
   Python it falls back to the classic Bash menu.

## Flags and environment

| Flag | Environment | Effect |
| --- | --- | --- |
| `--no-update` | `MFORCE_NO_UPDATE=1` | skip the update step |
| `--no-deps` | `MFORCE_NO_DEPS=1` | skip the dependency check |
| `--no-repair` | `MFORCE_NO_REPAIR=1` | skip the self-repair |
| `--console` | | open the typed console instead of the menu |
| `--yes`, `-y` | `MFORCE_ASSUME_YES=1` | install missing dependencies without asking |

## Putting `mforce` on your PATH

Run it in place with `./mforce`, or install a launcher on your PATH:

```bash
./install.sh            # copies the checkout and adds ~/.local/bin/mforce
```

Then run `mforce` from anywhere. State (engagement workspaces and the audit
trail) lives under `$MFORCE_HOME` or `$XDG_STATE_HOME/mforce`
(default `~/.local/state/mforce`), never inside the checkout.
