# MForce on GitHub Packages (GHCR)

The MForce Linux CLI is automatically built and published as a multi-platform
OCI container package to GitHub Container Registry (GHCR) after every push to
`main`. This is **separate** from the downloadable ZIP/tar.gz releases.

Package: `ghcr.io/goturback-public/mforce-enhanced-framework`

Package page (visible after first successful workflow):
https://github.com/orgs/GotUrBack-Public/packages/container/package/mforce-enhanced-framework

## Run the container

Run on Linux with Docker:

```bash
docker pull ghcr.io/goturback-public/mforce-enhanced-framework:latest
docker run --rm -it --network none ghcr.io/goturback-public/mforce-enhanced-framework:latest
```

## What the container can do

The image includes Nmap and the runtime dependencies of the bundled modules,
so the tool manager shows Nmap as `READY`. Automatic dependency installation
is off (`MF_AUTO_INSTALL_DEPENDENCIES=0`): the container never runs package
commands at startup and needs neither root nor `sudo`. The menu item
**Install or upgrade dependencies** reports that `sudo` is unavailable; extend
the image instead if you need more packages.

With `--network none` the container has only a loopback interface. Offline
modules (for example the Local Secret Scanner and the XSS Payload Lab)
work, and Nmap can scan only `127.0.0.1` or `::1` inside the container.

For authorized network checks, replace `--network none` with a network
configuration suitable for the permitted target; the container defaults to
Docker's network settings if no network option is specified. The Nmap
profiles are unprivileged connect scans and do not need extra capabilities.
Do not grant privileged mode or host network access unless explicitly
required and approved.

The container uses Debian Bookworm, supports amd64 and arm64, runs as an
unprivileged user and starts `xrm742.sh` directly (portable
`#!/usr/bin/env bash` shebang). A terminal is needed for the interactive UI
(`-it`). Local data does not persist unless you mount a volume.

Ctrl+C stops a running scan or module and returns to the menu; it ends the
session only from the tool manager menu itself.

The GitHub Actions workflow requires the repository's `GITHUB_TOKEN` to have
`packages: write` access. Repository/org package policies may prevent
publishing; inspect the workflow logs if publication fails. A package's
visibility (public/private) is governed by GHCR package settings, independently
of repository visibility.

For native Termux installations, use the release archives instead:
https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/releases/latest
