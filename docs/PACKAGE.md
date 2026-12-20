# MForce installable packages

MForce is automatically packaged from the current `main` branch on every
push. The workflow runs the full regression suite and ShellCheck (all `*.sh`
scripts and the Bash `*.lib` libraries), then
publishes both **ZIP** and **tar.gz** archives with `SHA256SUMS` to a public
GitHub Release. Packages include the application, all enabled tools, docs,
tests and an **offline installer**. No clone or GitHub account is required
to install a downloaded package.

Latest published release:
https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/releases/latest

## Linux / Termux

1. Download either archive from the latest release.
2. Extract the archive.
3. Run the installer from the extracted directory:

```bash
bash mforce-enhanced-framework/packaging/install-local.sh
~/.local/bin/mforce
```

The installer copies the complete package to
`~/.local/share/mforce-enhanced-framework` and creates
`~/.local/bin/mforce`. It **never overwrites an existing installation**.
Set `MFORCE_INSTALL_DIR` and `MFORCE_BIN_DIR` to choose alternate paths:

```bash
MFORCE_INSTALL_DIR="$HOME/apps/mforce" MFORCE_BIN_DIR="$HOME/bin" \
  bash mforce-enhanced-framework/packaging/install-local.sh
"$HOME/bin/mforce"
```

The installation path is resolved to an absolute path and written into the
`mforce` launcher at install time, shell-quoted. The launcher therefore keeps
working without these variables in later shells. An existing `mforce`
launcher is not replaced; set `MFORCE_FORCE=1` to replace only the launcher
(an existing installation directory is still refused).

The package includes the application but does not install OS dependencies.
Install `bash`, `jq`, `python3` and platform-specific utilities as
needed. Optional tools such as Nmap can be installed later from the tool
manager item **Install or upgrade dependencies**, which asks before running
any package command. Git is **not** required for this offline installation.

## Verify archive integrity

Download `SHA256SUMS` alongside the two archives, then run:

```bash
sha256sum -c SHA256SUMS
```

Checksums detect accidental corruption; for high-assurance supply-chain
verification also verify the GitHub workflow, source commit and publisher.
The release name includes the source commit prefix.

## Git installer (`install.sh`)

`install.sh` follows the same rules (`MFORCE_INSTALL_DIR`, `MFORCE_BIN_DIR`,
`MFORCE_FORCE`, no overwrite of an existing installation):

- Run from a checkout (`git clone ...`, `cd`, `./install.sh`), it copies that
  checkout, including local changes, and does not clone a second copy.
- Run as a stream (`curl -fsSL .../install.sh | bash`), it clones the
  official repository with `git clone --depth 1`.
