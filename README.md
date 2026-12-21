> **Looking for your first pull request?** Pick one of the [documentation and Markdown starter tasks](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/issues/383). No installation or security testing is needed.

<p align="center">
<a href="https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/actions/workflows/audit.yml"><img src="https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/actions/workflows/audit.yml/badge.svg" alt="Audit regression checks"></a>
<img src="https://img.shields.io/badge/Version-v0.14.3-blue" alt="Version">
<img src="https://img.shields.io/badge/Bug%20Bounties-1-purple" alt="Bug bounties">
</p>
<p align="center">
<img src="https://img.shields.io/github/contributors/GotUrBack-Public/MForce-Enhanced-Framework" alt="Contributors">
<img src="https://img.shields.io/github/stars/GotUrBack-Public/MForce-Enhanced-Framework" alt="Stars">
<img src="https://img.shields.io/github/forks/GotUrBack-Public/MForce-Enhanced-Framework" alt="Forks">
<img src="https://img.shields.io/github/issues-pr/GotUrBack-Public/MForce-Enhanced-Framework" alt="Pull requests">
<img src="https://img.shields.io/github/issues-pr-closed/GotUrBack-Public/MForce-Enhanced-Framework" alt="Closed PRs">
</p>
<p align="center">
<img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FGotUrBack-Public%2FMForce-Enhanced-Framework%2Frepo-stats%2Fcode-lines.json" alt="Code lines (automatically updated)">
<img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FGotUrBack-Public%2FMForce-Enhanced-Framework%2Frepo-stats%2Ffiles.json" alt="Files (automatically updated)">
<img src="https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FGotUrBack-Public%2FMForce-Enhanced-Framework%2Frepo-stats%2Fdirectories.json" alt="Directories (automatically updated)">
</p>
<!-- Automatically refreshed on pushes to main via .github/workflows/repository-stats.yml.
     Counts use Git-tracked files/directories and non-empty lines in source files
     (.sh, .bash, .lib, .py, .js, .jsx, .ts, .tsx, .html, .css, .sql), including tests/comments.
     Shields.io may cache values briefly. -->

<p align="center">
<img src="https://img.shields.io/badge/MariaDB-003545?logo=mariadb&logoColor=white" alt="MariaDB">
<img src="https://img.shields.io/badge/SQL-4479A1?logo=serverfault&logoColor=white" alt="SQL server">
<img src="https://img.shields.io/badge/Shell-4EAA25?logo=gnubash&logoColor=white" alt="Shell">
<img src="https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white" alt="Python">
<img src="https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black" alt="JavaScript">
<img src="https://img.shields.io/badge/HTML-E34F26?logo=html5&logoColor=white" alt="HTML">
<img src="https://img.shields.io/badge/CSS-663399?logo=css&logoColor=white" alt="CSS">
<img src="https://img.shields.io/badge/jq-JSON%20Processor-444444?logo=json&logoColor=white" alt="jq">
</p>
<p align="center">
<img src="https://img.shields.io/badge/Ubuntu-E95420?logo=ubuntu&logoColor=white" alt="Ubuntu">
<img src="https://img.shields.io/badge/Debian-A81D33?logo=debian&logoColor=white" alt="Debian">
<img src="https://img.shields.io/badge/Termux-000000?logo=termux&logoColor=white" alt="Termux">
<img src="https://img.shields.io/badge/Android-ARM-3DDC84?logo=android&logoColor=white" alt="Android ARM">
<img src="https://img.shields.io/badge/Desktop-x86__64-3B82F6?logo=linux&logoColor=white" alt="Desktop x86_64">
</p>
<p align="center"><a href="https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/pulls?q=is%3Apr+is%3Amerged">Merges</a> · <a href="https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/graphs/contributors">Contributors</a></p>




--------------




<p align="center"><img src="assets/banners/logo.png" alt="MForce Enhanced Framework" width="80%"></p>

---

# MForce Enhanced Framework – Comprehensive Modular Penetration Testing & Red Teaming Framework

[Deutsch – Einführung](docs/README.de.md)

**MForce Enhanced Framework** is an extensive open-source **penetration testing framework**, **automated reconnaissance toolkit** and **red teaming** companion for **authorized** security assessments. It bundles **vulnerability assessment**, **network reconnaissance**, **OSINT**, **security auditing** and **exploitation-adjacent** tooling into a single modular, menu-driven interface built for **Kali Linux**, **Termux**, **Ubuntu**, **Debian** and other Linux distributions. Whether you run **automated reconnaissance**, **security auditing**, or structured **red teaming** workflows, MForce keeps every check bounded, low-impact and audit-friendly.

> ⚠️ **Authorized use only.** MForce is an educational and professional security toolkit. Use it exclusively against systems you own or are explicitly authorized to test. The active modules (`tcp401`, `ref403`, `cor404`, `met405`, `coo406`, `pth407`) require `--authorized`; public and shared-address (100.64.0.0/10) targets also need `--allow-public`, and link-local, multicast and reserved targets are always refused. The ten passive Network/OSINT modules (`dns211` to `rdp316`) take no scope flag and only contact public addresses. `frc386`, `sys193`, `xss402` and all Defensive, Utilities, Files and Settings modules are local and make no network requests; `upd501` only contacts the official GitHub repository. No module bypasses rate limits, and all are designed for GDPR-conscious, data-minimizing workflows.

## 📑 Table of Contents

- [Key Features](#-key-features)
- [Badges & Project Status](#-badges--project-status)
- [Modules & Integrated Tools](#-modules--integrated-tools)
  - [Network Reconnaissance](#network-reconnaissance)
  - [OSINT & Web Intelligence](#osint--web-intelligence)
  - [Offensive Security & Exploitation Labs](#offensive-security--exploitation-labs)
  - [Defensive Security](#defensive-security)
  - [Utilities](#utilities)
  - [Files](#files)
  - [Settings](#settings)
  - [System & Updates](#system--updates)
  - [Integrated External Tools](#integrated-external-tools)
  - [Plugin Catalog](#plugin-catalog)
- [Architecture / Directory Structure](#-architecture--directory-structure)
- [Installation](#-installation)
- [Usage Examples](#-usage-examples)
- [Supported Platforms](#-supported-platforms)
- [Testing](#-testing)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Roadmap](#-roadmap)
- [Contributing](#-contributing)
- [Security & Responsible Disclosure](#-security--responsible-disclosure)
- [Website & Privacy](#-website--privacy)
- [License](#-license)

## 🚦 New here? Start in one minute

**MForce Enhanced Framework** is a modular Termux/Linux toolkit for authorized security assessment and defensive research. New to MForce? The [quick-start and contributor guide](START_HERE.md) gives you a short route to installation, documentation, support, and your first pull request.

- **Try it:** [Installation](#-installation) · [Read-only developer commands](#-usage-examples)
- **Help improve it:** [Good first issues](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) · [Contributor guide](CONTRIBUTING.md) · [Open PRs](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/pulls)
- **Stay safe:** [Scope and vulnerability reporting](SECURITY.md) · [Support](SUPPORT.md)

## ✨ Key Features

- **Modular architecture** – 32 registered modules (30 enabled) across 9 categories, plus a 32-entry plugin manifest catalog with a JSON-driven registry.
- **Automated reconnaissance** – DNS records, IP intelligence, TLS certificates, HTTP headers, RDAP/registration data and network information in one pass.
- **Vulnerability assessment & auditing** – CORS policy auditing, HTTP method auditing, cookie flag auditing, exposure-path review and HTTP reflection inspection.
- **Offensive security labs** – TCP port scanner and a 100-example XSS payload lab (local only, no automatic injection).
- **OSINT & web intelligence** – website inspector, API metadata, JavaScript DOM review, robots/sitemap parsing and rate-limit signal detection.
- **Defensive security** – offline secret scanner, SSH configuration auditor, dependency pin auditor and authentication log analyzer; matched secret values are never printed.
- **Offline utilities & file checks** – hash toolkit, encoding workbench (with unverified JWT inspection), report builder for saved JSON output, file permission auditor and SHA-256 integrity baselines.
- **Local settings** – one private settings file for motion, color, ASCII menus, dependency install and database logging; explicit environment variables always win.
- **Tool Manager TUI** – keyboard-friendly terminal UI: the Tool Manager opens external tools (Nmap) and the **Module workspaces**, with reduced-motion, no-color and ASCII display settings.
- **Safety-first design** – bounded request counts, no rate-limit bypass, no stealth or firewall evasion, `--authorized`/`--allow-public` scope flags for active modules, and privacy/GDPR guidance in every module.
- **Cross-platform** – runs on Termux (Android/ARM) and desktop Linux (x86_64).
- **Developer tooling** – read-only Python CLI (`doctor`, `catalog`, `describe`, `stats`) and a full automated test suite.

## 🏷️ Badges & Project Status

<p align="center">
<img src="https://img.shields.io/github/stars/GotUrBack-Public/MForce-Enhanced-Framework?style=for-the-badge" alt="Stars">
<img src="https://img.shields.io/github/forks/GotUrBack-Public/MForce-Enhanced-Framework?style=for-the-badge" alt="Forks">
<img src="https://img.shields.io/github/issues/GotUrBack-Public/MForce-Enhanced-Framework?style=for-the-badge" alt="Issues">
<img src="https://img.shields.io/github/last-commit/GotUrBack-Public/MForce-Enhanced-Framework?style=for-the-badge" alt="Last commit">
<img src="https://img.shields.io/github/license/GotUrBack-Public/MForce-Enhanced-Framework?style=for-the-badge" alt="License">
<img src="https://img.shields.io/badge/Shell_Script-4EAA25?style=for-the-badge&logo=gnubash&logoColor=white" alt="Shell">
<img src="https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
</p>

## 🧩 Modules & Integrated Tools

MForce organizes capabilities into **9 categories** (see `src/data/cats.json`) and **32 registered modules** (30 enabled, 2 reserved IDs that are not implemented) in `src/data/funcs.json`. Each enabled module ships with a thin wrapper in `src/functions/` and its own `.conf`, `.help`, `.json` metadata and `.sh` script under `src/lib/<id>/`. `python3 -m src.mforce catalog --json` lists all registered modules; add `--enabled-only` for the 30 enabled ones.

### Network Reconnaissance

| ID | Module | Entry Script | Category | Description |
|----|--------|--------------|----------|-------------|
| `frc386` | Network Information | `lar386.sh` | Network | Displays network interfaces and current hostname. |
| `dns211` | DNS Records | `dns211.sh` | Network | A/AAAA, MX, NS, TXT, CAA, CNAME and SOA lookups (optional `dig`). |
| `ipa212` | IP Intelligence | `ipa212.sh` | Network | IP family, public/non-public classification and reverse DNS. |
| `tls213` | TLS Certificate | `tls213.sh` | Network | Verified TLS connection, certificate expiry, cipher and SAN names. |
| `hdr214` | HTTP Headers | `hdr214.sh` | Network | Security response headers, HTTP metadata, cookies and rate-limit hints. |
| `frc742` | Connection Test | `qtx742.sh` | Network | Reserved ID, not implemented (entry script `qtx742.sh` planned). |

### OSINT & Web Intelligence

| ID | Module | Entry Script | Category | Description |
|----|--------|--------------|----------|-------------|
| `web311` | Website Inspector | `web311.sh` | OSINT | Passive HTML/HTTP audit, forms, metadata, rate signals and DOM sink detection. |
| `api312` | API Metadata | `api312.sh` | OSINT | Read-only public JSON key types, CORS indicators and security headers. |
| `rat313` | Rate Limit Signals | `rat313.sh` | OSINT | Detects 429 and RateLimit/Retry-After headers (no stress testing). |
| `jsn314` | JavaScript DOM Review | `jsn314.sh` | OSINT | Static `innerHTML`/`eval` sink pattern review (not XSS proof). |
| `rob315` | Robots & Sitemap | `rob315.sh` | OSINT | Reads `robots.txt` and `sitemap.xml` summaries without crawling. |
| `rdp316` | RDAP Registration | `rdp316.sh` | OSINT | Registration data via `rdap.org` (target disclosed to external provider). |
| `osn521` | OSINT Search | `rpx521.sh` | OSINT | Reserved ID, not implemented (entry script `rpx521.sh` planned). |

### Offensive Security & Exploitation Labs

| ID | Module | Entry Script | Category | Description |
|----|--------|--------------|----------|-------------|
| `tcp401` | TCP Port Scanner | `tcp401.sh` | Offensive | Bounded TCP connect scan (default 19 ports, 4 workers, 0.7 s timeout; max 128 ports, 8 workers, 3 s, 256 address/port combinations). |
| `xss402` | XSS Payload Lab | `xss402.sh` | Offensive | Local library of 100 contextual XSS examples; no network, no auto-injection. |
| `ref403` | HTTP Reflection Inspector | `ref403.sh` | Offensive | Bounded GET reflection check with a harmless unique marker (max 8 requests); exit 3 marks a partial report. |
| `cor404` | CORS Policy Auditor | `cor404.sh` | Offensive | Authorized CORS header audit with inert test origins (2 bounded GETs). |
| `met405` | HTTP Method Auditor | `met405.sh` | Offensive | Authorized `OPTIONS` inspector reporting `Allow`/CORS method headers. |
| `coo406` | Cookie Flag Auditor | `coo406.sh` | Offensive | Authorized cookie attribute review (Secure, HttpOnly, missing or invalid SameSite, SameSite=None without Secure); never prints values. |
| `pth407` | Exposure Path Auditor | `pth407.sh` | Offensive | Bounded HEAD-only review of five fixed exposure paths; never downloads content. |

### Defensive Security

| ID | Module | Entry Script | Category | Description |
|----|--------|--------------|----------|-------------|
| `sec601` | Local Secret Scanner | `sec601.sh` | Defensive | Offline secret-pattern scanner (private keys incl. ENCRYPTED/DSA/PGP blocks, GitHub tokens incl. `github_pat_`, AWS key IDs, credential assignments); up to 250 files (more refuses the scan), 1 MiB each (larger files are skipped and reported); reports path/line/rule only. Exit 0 clean, 1 matches, 2 refused or failed, 3 incomplete coverage. |
| `sec602` | SSH Config Auditor | `sec602.sh` | Defensive | Offline audit of OpenSSH server or client configuration files (Include, Match/Host blocks, weak algorithms, OpenSSH defaults); never runs sshd. |
| `sec603` | Dependency Pin Auditor | `sec603.sh` | Defensive | Offline review of dependency pinning in requirements/constraints files, package.json, Dockerfiles, GitHub workflows and pyproject.toml, with rule IDs, severities, line numbers and fix hints; never contacts a registry. |
| `log604` | Auth Log Analyzer | `log604.sh` | Defensive | Offline aggregated summary of SSH, sudo and su authentication logs (plain or gzip): event totals, top sources and users, brute-force candidates and logins after failures; `--redact` for shareable reports. |

### Utilities

| ID | Module | Entry Script | Category | Description |
|----|--------|--------------|----------|-------------|
| `hsh701` | Hash Toolkit | `hsh701.sh` | Utilities | Hash local files and folders (sha256, sha512, sha3_256, blake2b; legacy sha1/md5), write and verify GNU or BSD checksum lists and compare a file with an expected digest in constant time; offline, bounded, never follows symlinks. |
| `enc702` | Encoding Workbench | `enc702.sh` | Utilities | Encode and decode base64, base64url, base32, hex, URL and HTML; guess encodings with reasons; inspect JWT header and claims without verifying them (signature never printed) and flag alg none, expiry and lifetime issues; offline, input at most 1 MiB. |
| `rpt703` | Report Builder | `rpt703.sh` | Utilities | Builds a Markdown, HTML, text or JSON-bundle report from 1 to 50 saved MForce JSON outputs (max 5 MiB each, or stdin), offline, with bounded tables and optional redaction. |

### Files

| ID | Module | Entry Script | Category | Description |
|----|--------|--------------|----------|-------------|
| `fil801` | File Permission Auditor | `fil801.sh` | Files | Offline permission audit (world/group-writable files and dirs, setuid/setgid, readable keys and .env files, outward symlinks, unmapped owners); at most 5000 entries by default, symlinks never followed, contents never read. |
| `fil802` | Integrity Baseline | `fil802.sh` | Files | Offline SHA-256 baseline (`create`/`compare`/`show`) of a directory tree; atomic 0600 writes, no overwrite without `--force`, strict baseline validation, bounded to 10000 files of 512 MiB by default. |

### Settings

| ID | Module | Entry Script | Category | Description |
|----|--------|--------------|----------|-------------|
| `cfg901` | MForce Settings | `cfg901.sh` | Settings | View and change local user preferences (motion, color, ASCII menus, auto-install, database logging, output format) in one private JSON file (`~/.config/mforce/settings.json`) that the launcher applies at startup; explicit environment variables win. |

### System & Updates

| ID | Module | Entry Script | Category | Description |
|----|--------|--------------|----------|-------------|
| `sys193` | System Information | `vkn193.sh` | System | Android, Termux, kernel, architecture and runtime information. |
| `upd501` | Update MForce | `upd501.sh` | Updates | Git fast-forward updater to the latest official `main` commit (never force-resets). |

### Integrated External Tools

| Tool | ID | Category | Description |
|------|----|----------|-------------|
| **Nmap** | `nmap` | Network | Guided host discovery and bounded TCP port/service checks for one validated, authorized target; IPv6 literals get `-6`, numeric shorthand names such as `127.1` are rejected (see `src/tools/catalog.json`, `src/tools/nmap.lib`, `docs/NMAP.md`). Optional; never installed without confirmation. |

### Plugin Catalog

The `src/plugins/` tree contains **32 plugin manifests** (`manifest.json`) grouped by category, each with a dedicated `README.md`:

| Category | Plugins |
|----------|---------|
| `net` | `dns211`, `frc386`, `frc742`, `hdr214`, `ipa212`, `tls213` |
| `osint` | `api312`, `jsn314`, `osn521`, `rat313`, `rdp316`, `rob315`, `web311` |
| `offensive` | `coo406`, `cor404`, `met405`, `pth407`, `ref403`, `tcp401`, `xss402` |
| `defensive` | `log604`, `sec601`, `sec602`, `sec603` |
| `util` | `enc702`, `hsh701`, `rpt703` |
| `file` | `fil801`, `fil802` |
| `cfg` | `cfg901` |
| `sys` | `sys193` |
| `upd` | `upd501` |

Each manifest's permission label must be allowed for its category (`src/mforce/security/policy.py`); `frc386` is classified `local`.

## 🏗️ Architecture / Directory Structure

```text
MForce-Enhanced-Framework/
├── xrm742.sh                 # Main entrypoint (applies settings, optional MariaDB, launches TUI)
├── install.sh                # Installer (copies the local checkout, or clones when piped)
├── classes1.lib … classes5.lib  # Shared Bash helpers sourced by src/core/runtime.sh (required)
├── src/
│   ├── auth/                 # Startup verification and session handling
│   ├── colors/               # Theme, colors and status UI helpers
│   ├── core/                 # runtime.sh, settings.lib, MariaDB lifecycle, schema, tool manager
│   ├── data/                 # cats.json and funcs.json registries (cfg.json is an unused placeholder)
│   ├── defensive/            # secrets_audit, ssh_audit, dependency_audit, authlog_audit
│   ├── files/                # permission_audit, integrity_baseline
│   ├── functions/            # Thin module entry scripts (e.g. dns211.sh)
│   ├── lib/                  # Per-module .conf/.help/.json/.sh implementations
│   ├── local_health/         # Local self-check dashboard (Tool Manager → Local dashboard) + tests
│   ├── mforce/               # Python package: CLI, catalog, diagnostics, metrics
│   │   └── toolkit/          # Shared stdlib helpers for offline tools (parser, output, walker)
│   ├── offensive/            # http_audit, reflection, tcp_scan, xss_lab (Python)
│   │   ├── mfscope/          # Shared target-scope policy and pinned connections
│   │   └── lab/              # Loopback-only practice target (lab_server.py)
│   ├── osint/                # osint_inspect.py
│   ├── plugins/              # 32 plugin manifests grouped by category
│   ├── settings/             # preferences.py + schema/settings.schema.json (cfg901)
│   ├── tools/                # catalog.json + nmap.lib adapter
│   ├── ui/                   # TUI (epos.sh, theme.lib, tool_manager.lib, process.lib, workspace menus)
│   ├── update/               # updater.py
│   └── utility/              # hash_tool, encoding_tool, report_builder (+ templates/)
├── tests/                    # Full unittest + JS interaction test suite
│   └── module_suite/         # Tests for the toolkit and the offline utility/file/settings/defensive tools
├── docs/                     # Architecture, module authoring, tool manager, NMAP, OSINT, etc.
├── .github/                  # CI workflows, issue & PR templates, Dependabot
├── cfg/                      # zrk391.json (name/version/license/platform)
├── DSGVO/                    # Data-protection documentation (German)
└── web/, social/             # Multi-page website, community docs
```

## 🚀 Installation

### One command

```bash
git clone https://github.com/GotUrBack-Public/MForce-Enhanced-Framework.git
cd MForce-Enhanced-Framework
./mforce
```

`./mforce` is a bootstrap: it fast-forwards to the latest version on a clean checkout, checks dependencies (and offers to install the missing required ones), applies safe repairs, then opens the [arrow-key navigation](docs/NAVIGATION.md). See [docs/QUICKSTART.md](docs/QUICKSTART.md).

To run plain `mforce` from anywhere afterwards (no `cd`, no `./`), put a launcher on your PATH once — either:

```bash
./mforce --install     # links ~/.local/bin/mforce and offers to add it to PATH
```

or the network one-liner, which needs no `cd` or `./` at all:

```bash
curl -fsSL https://raw.githubusercontent.com/GotUrBack-Public/MForce-Enhanced-Framework/main/install.sh | bash
```

`git clone` by itself cannot make `mforce` a bare command — a command must be on your shell's PATH — so exactly one of the steps above is needed once; after it, `mforce` works from any directory.

### Classic installer

```bash
./install.sh
```

Run from a checkout, `./install.sh` copies that checkout (including local changes) into `~/.local/share/mforce-enhanced-framework` and creates a `mforce` launcher in `~/.local/bin`; it does not clone again. Piped from the network (`curl -fsSL https://raw.githubusercontent.com/GotUrBack-Public/MForce-Enhanced-Framework/main/install.sh | bash`), it clones the official repository instead. `MFORCE_INSTALL_DIR` and `MFORCE_BIN_DIR` change both locations; they are fixed in the launcher at install time. An existing installation directory is never overwritten, and an existing launcher is only replaced with `MFORCE_FORCE=1`.

### Run directly

```bash
./xrm742.sh
```

`xrm742.sh` uses a portable `#!/usr/bin/env bash` shebang and runs on Termux and desktop Linux. It starts the optional local MariaDB audit log only with `MF_DB_ENABLE=1` (or `database_logging` in the settings module).

### Docker / GHCR image

The image `ghcr.io/goturback-public/mforce-enhanced-framework:latest` (built from the `Dockerfile` by `.github/workflows/ghcr-package.yml`) includes Nmap, runs as the non-root user `mforce` and needs no `sudo`; automatic dependency installation is off (`MF_AUTO_INSTALL_DEPENDENCIES=0`).

### Runtime dependencies

[Missing jq or Python? Check the installation steps for your platform.](docs/QUICKSTART.md#troubleshooting-missing-jq-or-python)

Required: `bash` 4 or newer, `jq` and `python3`. Recommended: `coreutils`/`stty`, `ncurses`/`tput` and `iproute2`/`ip`. Optional: `git` (for updates) and `shellcheck`. `python3 -m src.mforce doctor --runtime` checks these and fails if a required command is missing.

Nmap is optional and only required for the Nmap adapter. MForce never installs it automatically: startup only detects it, and the Tool Manager item **Install or upgrade dependencies** shows the exact package commands and asks `[y/N]` (default No) before running them. On Linux these commands need root or `sudo`; Termux runs `pkg update`/`pkg upgrade` before installing, and Arch uses `pacman -Syu`. Export `MF_AUTO_INSTALL_DEPENDENCIES=1` (or enable `auto_install_dependencies` with `cfg901`) to run the same commands at startup without asking. See [docs/TOOL_MANAGER.md](docs/TOOL_MANAGER.md).

### Settings and display options

[Customize the classic terminal theme](docs/TOOL_MANAGER.md#customizing-the-classic-terminal-theme) or use the built-in switches below.

`cfg901` (MForce Settings) stores preferences in `${XDG_CONFIG_HOME:-$HOME/.config}/mforce/settings.json` (or `$MFORCE_SETTINGS_FILE`), private to your user. At startup `xrm742.sh` exports the boolean settings as `MF_UI_REDUCED_MOTION`, `MF_UI_NO_COLOR`, `MF_UI_ASCII`, `MF_AUTO_INSTALL_DEPENDENCIES` and `MF_DB_ENABLE`; a variable that is already set in the environment always wins.

The terminal UI also reads these environment variables directly: `MF_UI_REDUCED_MOTION=1` skips startup and session pauses, the wrong-code delay and the Update Center animation; `NO_COLOR` or `MF_UI_NO_COLOR=1` disables colors; `MF_UI_ASCII=1` uses ASCII borders and markers; `MF_UI_FORCE_COMPACT=1` forces the compact layout; `MF_UI_COLUMNS=N` fixes the layout width. Details: [ACCESSIBILITY.md](ACCESSIBILITY.md#terminal-display-settings).

## 💻 Usage Examples

Launch the interactive session:

```bash
./xrm742.sh
```

The session opens the **Tool Manager** with three sections: **AVAILABLE TOOLS** (Nmap), **MODULES** (**Module workspaces** opens the category and module menus for all enabled modules) and **MANAGER** (Refresh tool detection, Install or upgrade dependencies, Keyboard help, Local dashboard, Exit MForce). Ctrl+C stops a running tool or module and returns to the menu; it ends the session only from the Tool Manager menu itself. See [docs/TOOL_MANAGER.md](docs/TOOL_MANAGER.md).

Run individual modules directly (examples taken from each module's `--help`):

```bash
# DNS records for an authorized target
bash src/functions/dns211.sh example.org

# TLS certificate inspection
bash src/functions/tls213.sh example.org

# Website inspector (passive HTML/HTTP audit)
bash src/functions/web311.sh https://example.org

# TCP port scanner (authorized, bounded)
bash src/functions/tcp401.sh 192.168.1.10 --authorized --ports 22,80,443

# Loopback-only practice lab (keeps running; use a second terminal for the audit)
python3 src/offensive/lab/lab_server.py --port 8000

# CORS policy audit against the lab (authorized, JSON output)
bash src/functions/cor404.sh http://127.0.0.1:8000 --authorized --json

# Local offline secret scan
bash src/functions/sec601.sh ./project --json

# XSS payload lab (local only)
bash src/functions/xss402.sh --list-categories
bash src/functions/xss402.sh --category html
```

Offline utility, file, settings and defensive modules (no network requests):

```bash
# Hash a file; write a checksum list and verify it later
bash src/functions/hsh701.sh README.md
bash src/functions/hsh701.sh --checksums ~/project > ~/project.sha256
bash src/functions/hsh701.sh --verify ~/project.sha256

# Encode, identify an encoding, inspect a JWT without verifying it
bash src/functions/enc702.sh encode --codec base64 'hello world'
bash src/functions/enc702.sh identify 'aGVsbG8gd29ybGQ='
bash src/functions/enc702.sh jwt --file ~/token.txt

# Turn saved JSON output into a self-contained HTML report (mode 0600)
bash src/functions/sec601.sh ~/project --json > ~/secrets.json
bash src/functions/rpt703.sh ~/secrets.json --format html --output ~/report.html

# Permission audit and integrity baseline of a local folder
bash src/functions/fil801.sh ~/project
bash src/functions/fil802.sh create ~/project --output ~/project-baseline.json
bash src/functions/fil802.sh compare ~/project --baseline ~/project-baseline.json

# Settings applied by xrm742.sh at startup
bash src/functions/cfg901.sh set reduced_motion on
bash src/functions/cfg901.sh show
bash src/functions/cfg901.sh validate

# SSH configuration, dependency pinning and authentication log reviews
bash src/functions/sec602.sh ~/sshd_config
bash src/functions/sec603.sh . --max-files 5000
bash src/functions/log604.sh ~/auth.log --threshold 5 --redact
```

These modules exit with 1 when they report findings or differences (for example a checksum mismatch, a changed file in `fil802 compare`, a high or medium `enc702 jwt` flag or an invalid file in `cfg901 validate`) and with 2 for usage or input errors; each `--help` lists the exact codes.

Read-only developer CLI (Python package):

```bash
python3 -m src.mforce doctor --runtime
python3 -m src.mforce catalog --category offensive
python3 -m src.mforce describe tcp401
python3 -m src.mforce stats
```

`doctor` verifies each enabled module's wrapper, library script, metadata, `.conf` and help file; with `--runtime` it also fails when `bash` 4+, `jq` or `python3` is missing. Details: [docs/MODULE_AUTHORING.md](docs/MODULE_AUTHORING.md#what-doctor-verifies).

## 📱 Supported Platforms

| Platform | Architecture | Status |
|----------|--------------|--------|
| Termux (Android) | ARM | ✅ Primary target |
| Ubuntu | x86_64 | ✅ Supported |
| Debian | x86_64 | ✅ Supported |
| Kali Linux | x86_64 | ✅ Supported |
| Other Linux | x86_64 | ⚠️ Best effort |

## 🧪 Testing

```bash
python3 -m unittest discover -s tests -v
python3 -m unittest discover -s src/local_health/tests -v
```

The main suite covers the modular catalog, doctor/metrics, registry integrity, the `--help` of every enabled module wrapper (`tests/test_module_wrappers.py`), TCP scanning, the shared scope policy, XSS/reflection, the updater, MariaDB privacy, the Nmap adapter, the Tool Manager, the website and, in `tests/module_suite/`, the shared toolkit and the offline utility, file, settings and defensive tools. It also covers the framework layer: engagement workspaces, the authorization gate, the audit trail, findings and reports, the external-tool adapters, the operator console and the arrow-key navigation model. The second command runs the Local dashboard tests (some are skipped when run as root). `python3 src/local_health/tools/update_manifest.py` checks the dashboard manifest; `--write` regenerates it after a change to the dashboard files.

## 🧭 Framework, console & navigation

On top of the modules sits a framework layer for running MForce under a rules-of-engagement contract: an operator console and an arrow-key navigation, engagement workspaces with an explicit authorized scope, a mandatory authorization gate, an append-only audit trail, severity-ranked findings and reports, and gated adapters for established external tools (Nmap, tcpdump, John the Ripper, an operator-driven Metasploit console). The gate only adds requirements; it never relaxes a module's own safety checks, and tooling for deceiving users or harvesting credentials is intentionally excluded.

```bash
python3 -m src.mforce tui         # arrow-key navigation
python3 -m src.mforce console     # typed console (scriptable with -x)
```

See [docs/FRAMEWORK.md](docs/FRAMEWORK.md) for the map and [docs/CONSOLE.md](docs/CONSOLE.md), [docs/NAVIGATION.md](docs/NAVIGATION.md), [docs/WORKSPACES.md](docs/WORKSPACES.md), [docs/AUTHORIZATION.md](docs/AUTHORIZATION.md) and [docs/EXTERNAL_TOOLS.md](docs/EXTERNAL_TOOLS.md) for each area.

### Keyboard shortcuts

The [arrow-key menu](docs/NAVIGATION.md) and the classic
[Tool Manager](docs/TOOL_MANAGER.md) use different keys. These shortcuts
apply while a menu has focus.

| Action | `./mforce` (interactive TUI) | `bash xrm742.sh` (Tool Manager) |
| --- | --- | --- |
| Move up / down | ↑ / ↓ or `k` / `j` | ↑ / ↓ or `k` / `j` |
| Jump to first / last | Home / End | Home / End |
| Open the selected row | Enter, → or `l` | Enter |
| Go back one level | ←, Backspace or `h` | `q` in a submenu |
| Select a numbered row | Use the movement keys | `1`–`9`, then Enter to open |
| Quit | `q` in a menu | `q` at the top level |

In the TUI output viewer, PgUp and PgDn scroll a page. Enter or `q` closes
the viewer. In the classic Tool Manager, `?` opens keyboard help.

## 🗺️ Roadmap

See [docs/BIG_UPDATE_ROADMAP.md](docs/BIG_UPDATE_ROADMAP.md) for the plan and what the Major Update delivered; v0.14.3 follows up with navigation and first-run dependency fixes. Next steps:

- Implement the reserved `frc742` and `osn521` modules and add further third-party tool adapters.
- Add shared test fixtures, module templates and migration tests.
- Keep improving terminal accessibility and display settings.
- Broaden automated test coverage and CI hardening.
- Publish additional documentation and tutorial material.

## 🤝 Contributing

Contributions of reproducible bug fixes, Termux/Linux compatibility work, well-scoped modules, accessibility and documentation improvements are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md), the [full contribution guide](social/how_to_contribute.md) and [docs/MODULE_AUTHORING.md](docs/MODULE_AUTHORING.md).

```bash
# Before opening a PR
python3 -m unittest discover -s tests -v
```

## 🔐 Security & Responsible Disclosure

Do **not** open public issues for security vulnerabilities. Follow [SECURITY.md](SECURITY.md). Project data handling is documented in [DSGVO/](DSGVO/README.md). All modules are intended for **authorized, educational and professional** use only.

## 🌐 Website & Privacy

The project website (`web/`) loads Google AdSense on all pages and uses Firebase Authentication (Google) for optional accounts; account preferences are kept in the browser's LocalStorage. The [Module Explorer](web/html/modules.html) lists every registered module from `web/data/modules.json`, which `scripts/build_module_index.py` generates from the registry (see [docs/WEBSITE.md](docs/WEBSITE.md#module-explorer)). The privacy overview is [web/html/datenschutz.html](web/html/datenschutz.html), and all data flows are listed in [DSGVO/DATENFLUESSE.md](DSGVO/DATENFLUESSE.md). The terminal toolkit itself sends no telemetry; its local data (settings file, optional MariaDB log, Local dashboard reports) stays on your device.

## 📄 License

Released under the [MIT License](LICENSE) © 2026 Damian Proksch.
