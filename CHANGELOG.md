# Changelog

This project is in early development. The canonical application version is
defined in [cfg/zrk391.json](cfg/zrk391.json), currently **v0.14.3** (2026-12-20).
Git history and merged pull requests provide the authoritative sequence of
changes; this file is a high-level summary, not a claim that a new release
tag has been published.

## Unreleased

### Fixed

- Failed OSINT requests (refused connection, timeout, TLS error) now end with a
  `[NOTICE]` and exit code 2 instead of a Python traceback.
- The OSINT public-address check now refuses multicast addresses,
  site-local and unassigned IPv6 addresses, and private IPv4 addresses
  embedded using the well-known NAT64 prefix (`64:ff9b::/96`).
- Robots & Sitemap (`rob315`) stops after an error response carrying
  `Retry-After`, not only after HTTP 429.
- The Update Center prints the current step before Git starts. Redirected
  output, reduced-motion sessions and dumb terminals skip the activity bar.
- Tool catalogs reject malformed package mappings and keep the enabled flag
  in its own field when a description is empty.
- Invalid list or object values for plugin risk now produce a validation
  error without a Python traceback.

### Added

- Regression tests cover runtime warnings, private session modes with a
  permissive umask, catalog validation and update refusal on unofficial remotes.
- Offline tests cover `rob315` flag refusals, public-address checks and
  request back-off.
- The [terminal guide](docs/TOOL_MANAGER.md) and [quick start](docs/QUICKSTART.md)
  cover palette changes and missing dependencies. The [module guide](docs/MODULE_AUTHORING.md)
  includes a disabled sample manifest.
- English Markdown spelling checks run on documentation changes.

## v0.14.3 (2026-12-20) — Stable

### Fixed
- Arrow-key navigation now redraws the whole screen on every key, shows a detail panel that explains the highlighted row as you move, and opens multi-line command output (info, reports, the audit trail) in a scrollable pager instead of a single status line.
- Running a module or external tool from the navigation now suspends curses, runs the tool on a clean terminal and restores the menu afterwards, so a tool's own output no longer corrupts the display.
- Dependency install now refreshes the package index first (`apt-get update` and the equivalents), which fixes the common first-run failure where a missing `jq` was reported but could not be installed; the `./mforce` prompt now defaults to yes.

### Added
- `python3 -m src.mforce deps --install` installs the missing required dependencies with the detected package manager (index refresh first, `sudo` when needed); `./mforce` uses it.
- `dependencies.refresh_command()` and `dependencies.install_commands()` with tests.

## v0.14.2 (2026-12-20) — Major Update

### Added
- Operator console (`python3 -m src.mforce console`, scriptable with `-x "cmd; cmd"`): a front end over the catalog with `search`, `use`, `info`, `show options`, `set`/`unset`, `run`, `workspace`, `findings`, `report` and `audit`.
- Arrow-key navigation (`python3 -m src.mforce tui`): a curses menu over the same engine, with module and tool browsing, option entry and engagement management; it falls back to the console when no terminal is attached.
- Engagement workspaces (`src/mforce/workspace`): each engagement records its authorized scope (addresses, CIDRs, hostnames and `*.wildcard` entries), a signed authorization (approver, reference, timestamp), a host inventory, findings and an append-only run log, stored as JSON under the per-operator state directory (`MFORCE_HOME`/XDG).
- Authorization gate (`src/mforce/authorization`): modules that reach a target run only when an active engagement has that target in scope; actively probing modules additionally require a signed authorization; local actions that still need sign-off and operator handoffs are gated accordingly. The gate never relaxes a module's own safety checks.
- Append-only audit trail (`src/mforce/audit`): workspace changes and every decision to run or refuse a module are appended as JSON lines with a UTC timestamp.
- Structured findings and engagement reports (`src/mforce/findings`, `src/mforce/reports/engagement.py`): severity-ranked findings rendered as Markdown, self-contained HTML (escaped) or JSON.
- External-tool adapters (`src/mforce/tools`): gated wrappers that drive an installed Nmap (bounded TCP connect/service scan, no stealth, decoy, timing or fragmentation options), tcpdump (bounded, non-promiscuous local capture), John the Ripper (offline hash audit) and an operator-driven Metasploit console; each adapter is offered only when its binary is present and runs through the same authorization gate and audit trail.
- Uniform module metadata: manifests may carry `author`, `risk`, `tags`, `references`, `options` and `requires_authorization`, validated by the loader and surfaced by `describe`, the console and the website Module Explorer.
- One-command bootstrap `./mforce`: fast-forward update on a clean checkout, dependency check with an opt-in install via the system package manager, safe self-repair, then the navigation. New developer commands `version`, `deps`, `repair`, `console` and `tui`.
- Hash Toolkit (`hsh701`): offline file and folder hashing (sha256, sha512, sha3_256, blake2b; sha1/md5 labelled legacy; at most 500 files of up to 256 MiB each by default, no symlinks), GNU/BSD checksum lists (`--checksums`, `--tag`), verification with OK/MISMATCH/MISSING/UNREADABLE (`--verify`; entries outside the list's folder are checked only with `--allow-outside`, symlinked folders in entries are never followed) and constant-time `--expect`.
- Encoding Workbench (`enc702`): offline encode/decode for base64, base64url, base32, hex, URL and HTML (strict decoding, non-UTF-8 results as hex, `--output` with mode 0600; `--force` replaces an existing file with a new 0600 file), `identify` with reasons and confidence, and an unverified `jwt` inspector that never prints the signature and flags alg none, missing or expired exp, future nbf/iat, lifetimes over 30 days, duplicate claims or header keys and a missing kid.
- Report Builder (`rpt703`): renders saved `--json` output of MForce modules as Markdown, self-contained HTML (strict CSP, no scripts), text or a normalized JSON bundle; `--redact` masks e-mail, IPv4/IPv6 and token-like values; `--output` writes mode 0600 and refuses to overwrite without `--force`.
- File Permission Auditor (`fil801`): offline, bounded permission audit (world/group-writable files and directories, setuid/setgid, readable keys and `.env` files, outward symlinks, unmapped owners) with `--min-severity`, `--max-files` 1..50000 (default 5000), JSON output and an Android shared-storage (FUSE) warning.
- Integrity Baseline (`fil802`): `create`, `compare` and `show` for offline SHA-256 baselines with optional mtime, strict format validation, atomic 0600 output and reporting of every file skipped because of limits; `compare` exits 1 whenever it cannot confirm the tree (new unreadable files, unreadable folders or a truncated walk).
- MForce Settings (`cfg901`): user preferences in `${XDG_CONFIG_HOME:-$HOME/.config}/mforce/settings.json` (or `$MFORCE_SETTINGS_FILE`), defined by `src/settings/schema/settings.schema.json`, with show/get/set/reset/path/validate/export-env and an interactive toggle menu. `xrm742.sh` applies the boolean settings at startup through `src/core/settings.lib` (`MF_UI_REDUCED_MOTION`, `MF_UI_NO_COLOR`, `MF_UI_ASCII`, `MF_AUTO_INSTALL_DEPENDENCIES`, `MF_DB_ENABLE`); variables already set in the environment always win. Without a locatable settings file (`HOME` unset or relative) the defaults apply without a warning.
- SSH Config Auditor (`sec602`): offline sshd_config / ssh_config audit with OpenSSH-style parsing (Include with globs, depth 8, 64 files, loop-safe), separate Match/Host block reporting, weak cipher/MAC/KEX/key algorithm checks and reported defaults for keywords that are not set.
- Dependency Pin Auditor (`sec603`): bounded offline walk (default 2000 files) that flags unpinned or mutable dependencies, plain-HTTP indexes, unpinned images and actions, curl-pipe-to-shell and `pull_request_target` head checkouts; when more than 1000 findings exist, the highest-severity ones are listed; never contacts a registry.
- Auth Log Analyzer (`log604`): offline analysis of auth.log/secure, journalctl JSON/export and `.gz` logs with aggregated counts only (sudo commands and unparsed lines are never printed); brute-force candidates (`--threshold`), successful logins after failures, `--top`, `--since`/`--until`, `--redact`, and every limit it reaches is reported.
- Shared stdlib toolkit for offline tools (`src/mforce/toolkit`): common `--format text|json`/`--json` parser, sanitized text (control characters, bidi overrides and lone surrogates escaped) and sorted JSON output, bounded symlink-safe directory walker, and `run_main` (quiet exit when the output pipe is closed).
- Shared target-scope policy for `tcp401`, `ref403` and `cor404`-`pth407` (`src/offensive/mfscope`) and a loopback-only practice lab (`python3 src/offensive/lab/lab_server.py`).
- **Module workspaces** item in the Tool Manager: all enabled modules are reachable from the TUI again.
- Tool Manager item **Install or upgrade dependencies** that shows the exact package commands and asks before running them.
- Local dashboard test suite, `src/local_health/tools/update_manifest.py` and the **Local dashboard checks** workflow.
- `tests/test_module_wrappers.py` runs `--help` for every enabled module wrapper.
- Website privacy overview page `web/html/datenschutz.html`.
- Website Module Explorer (`web/html/modules.html`, linked from every page) built from the registry by `scripts/build_module_index.py` into `web/data/modules.json`; `modularity.yml` checks it with `--check`.

### Changed
- Dependency installation is explicit: startup only detects tools. `MF_AUTO_INSTALL_DEPENDENCIES=1` (or the `cfg901` setting) restores the earlier automatic sync at startup. This replaces the automatic installation and upgrade at every start added in v0.01.2.
- The shared dependency catalog and the Nmap integration under unified dependency management (previously listed as Unreleased) ship with this release.
- Ctrl+C stops only the running tool, module or prompt and returns to the menu; it ends the session only from the Tool Manager menu itself.
- Portable `#!/usr/bin/env bash` shebangs for `xrm742.sh`, `runtime.sh`, `classes*.lib` and all module scripts; `./xrm742.sh` runs on desktop Linux.
- `install.sh` run from a checkout copies that checkout (including local changes) instead of cloning again; launcher paths are fixed at install time, and an existing launcher is replaced only with `MFORCE_FORCE=1`.
- The Docker/GHCR image includes Nmap, runs as a non-root user and needs no `sudo`.
- The permission policy is category-based; `frc386` is classified `local`. The manifest loader derives its rules from `manifest.schema.json`.
- `doctor` checks library scripts and `.conf` contents, handles non-object JSON, and fails under `--runtime` when `bash` 4+, `jq` or `python3` is missing.
- MariaDB timestamps and retention use UTC.
- CI: Python 3.10 syntax-compatibility job; ShellCheck covers `.lib` files; the link check covers HTML pages and paths in shell code blocks; Bandit passes.
- Lucide is pinned to 0.460.0 and shared website assets use `?v=5`.
- The "Code lines" badge also counts the Bash libraries (`.lib`).
- `upd501` accepts the official repository URL case-insensitively, with an optional trailing slash and in the `ssh://` form.
- `Bug_Bounty` folder renamed for Windows compatibility and `Ads.txt` renamed to `ads.txt`; `security-reports/` is marked as a historical archive.

### Fixed
- OSINT modules work on Python 3.14: the shared inspector `src/osint/inspect.py` shadowed the standard library module `inspect` and is now `src/osint/osint_inspect.py`; a test keeps tool files from using standard library module names.
- The `xss402` and `ref403` `.conf` files: both wrappers exited 1 without a message before.
- `mf_module_resources` reports every configuration or metadata failure as `ERROR: Module <id>: ...`.
- `ref403`: correct script/style context classification, charset fallback, pinned requests, partial reports (exit 3) and an enforced limit of 8 requests.
- OSINT modules: IDNA errors give a clean `[NOTICE]`, connections are pinned to the validated IP, and script redirects are followed only within the same origin.
- `coo406` flags invalid SameSite values and SameSite=None without Secure, and adds `review_reasons` and `samesite_invalid` to JSON output.
- Spurious `jq: parse error` at every Tool Manager start.
- The startup confirmation code is echoed while typing.
- Account page (`web/js/konto.js`): per-account storage, escaping, import validation, real sign-out, Firebase creation date, no 10-second blank page.
- `auth.js`: no crash at load, working password reset (`sendPasswordResetEmail`), real error codes, `window.auth` API and `mforce:auth` event.
- `src/local_health/open.sh` is executable; the Local dashboard settings text matches its behaviour.

### Security
- Active modules share one scope policy: public and shared-address (100.64.0.0/10) targets need `--allow-public`; link-local, multicast and reserved targets are always refused; `tcp401` rejects mixed public/private DNS answers.
- The Nmap adapter adds `-6` for IPv6 literals and rejects numeric shorthand names (`127.1`, `2130706433`, `10`, `192.168.1`, `0x7f.1`, `010.0.0.1`) that Nmap would resolve to a different address.
- `sec601` reports skipped, unreadable and truncated output, exits 3 for incomplete coverage, refuses folders with more than 250 files, and detects ENCRYPTED/DSA/PGP private keys and `github_pat_` tokens.
- No package command, `sudo` or full system upgrade runs without confirmation or the explicit opt-in.
- The settings file is ignored unless it is a regular file owned by the current user and not writable by group or others; settings are applied without `eval` and only for five known variables.

### Documentation
- README updated for this release: module tables for Utilities, Files, Settings and the extended Defensive family, scope-flag wording, `tcp401` defaults and limits, `sec601` limits and exit codes, installation and dependency behaviour, Docker image, Tool Manager and Module workspaces, display settings, architecture tree, usage examples, both test commands and the website privacy note.
- `ACCESSIBILITY.md` documents the terminal display settings (`MF_UI_REDUCED_MOTION`, `NO_COLOR`/`MF_UI_NO_COLOR`, `MF_UI_ASCII`, `MF_UI_FORCE_COMPACT`, `MF_UI_COLUMNS`).
- `docs/TOOL_MANAGER.md` describes the menu, explicit dependency installation, the settings module, Ctrl+C handling and the module convention.
- DSGVO documents name Google AdSense, Firebase Authentication, CDNs, LocalStorage, the dashboard store and the new local modules, with deletion guidance.
- Reserved IDs `frc742` and `osn521` are documented as not implemented.
- `docs/BIG_UPDATE_ROADMAP.md` marks delivered and planned items.
- `docs/OSINT.md`, `docs/OFFENSIVE_XSS.md` and `docs/SECURITY_TOOLS_V2.md` state that environment proxies are not used, because connections are pinned to the validated IP.
- Website CDN scripts and stylesheets (AOS, Lucide, highlight.js) carry verified Subresource Integrity hashes; `docs/WEBSITE.md` records AdSense and the dynamically imported Firebase modules as the remaining residual risk; `.github/SECURITY_TOOLS.md` lists the scope gate of every local and maintenance module.
- `web/html/wiki.html` and `main.html` describe the current source tree, the Defensive modules and the confirmed dependency installation.

## v0.01.2 (2026-11-23)

### Added
- Guided Nmap integration into the MForce Tool Manager (#75)
  - Arrow-driven scan profiles with fixed authorized-use scope
  - Single-target prompt with arrow-key confirmation
  - Bounded Nmap adapter with fixed scan profiles
  - Readiness check before showing scan profiles
- External Tool Manager overlay replacing legacy module menu (#74)
  - Arrow-key navigation for tool selection
  - External tool catalog with schema validation
  - Sourceable shell library components (`.lib` extension)
  - PTY-based terminal regression tests
- Automatic Nmap package installation and updates
- Repository statistic badges (auto-refreshed)

### Fixed
- Shell variable expansion in Nmap adapter and UI
- Control-character validation for tool descriptions
- Hostname validation regex interpolation
- Terminal escape sequences in PTY tests
- Startup keyboard regression for registered Nmap tool

## v0.01.2-3 (2026-10-28)

### Fixed
- Post-contribution validation gaps (#69)
- Dependency updates: docker/setup-buildx-action 3→4, actions/github-script 7→9 (#71, #72)

### Added
- Contributor recognition directory (`!CONTRIBUTORS/`) (#67)
- Community governance documents (DSGVO, AI usage policy, Code of Conduct)

## v0.01.2-2 (2026-10-18)

### Added
- Rahul-pamula recognized as first external contributor with 5 accepted PRs (#64–#68)
  - Category registry schema checks and invalid-input fixtures (#64)
  - Category-reference checks and orphaned-module fixtures (#65)
  - Shell syntax checks for public module entry points (#66)
  - Filesystem and Git-index executable-permission checks (#67)
  - Tests for protective attributes on links opening new tabs (#68)
- Offline schema validation for Shields statistics JSON (#55)
- External link safety verification (rel attributes for `target="_blank"`) (#53)
- Executable file permission and git mode verification on shell entry points (#37)
- Shell syntax checks for public module entry points (#34)
- Registry category reference verification with orphaned module fixtures (#48)
- Offline schema checks for category registry (#47)

### Fixed
- Validation gaps after contributor merges

## v0.01.2-1 (2026-10-16)

### Added
- Contributor credits and recognition principles documentation
- MIT License copyright attribution update

## 2026-10-15 — Big Update Phase 1 (#62)

### Added
- Modular plugin architecture (net, osint, offensive, defensive, file, cfg, util, sys, upd)
- Doctor CLI for system diagnostics
- 500/150 roadmap documentation
- Website refresh with enterprise design
- Independent Academy course overview

## 2026-10-14

### Added
- Publish Linux CLI as GitHub Packages OCI image on main pushes (#28)
- Build and publish ready-to-install MForce ZIP/tar.gz packages automatically (#27)
- Automatic repository statistic badges (code lines, files, directories) (#25)
- jq and platform architecture badges in README (#22)

## 2026-10-13

### Fixed
- Website paths and design improvements (#6)
- CI privacy and release hardening (#23, #24)

## 2026-10-12

### Added
- MariaDB logging documentation (#21)

## 2026-10-11

### Added
- CLI installable package feature (#20)

## 2026-10-10

### Added
- MForce AI Security Bot framework scan report (#19)

## 2026-10-09

### Added
- Security scanner canary tests (#17, #18)
- Defense in depth bots (#17)

## 2026-10-08

### Added
- Dependabot GitHub Actions updates (#16)

## 2026-10-07

### Added
- Community governance DSGVO documentation (#15)

## 2026-10-06

### Added
- XSS Payload Lab and HTTP Reflection Inspector (#14)
- Glass-motion website v7 with Academy tutorials (#13)
- Terminal updater with interactive progress (#11)
- Authorized TCP Port Scanner (#10)
- OSINT suite with web audit and responsible use (#9)
- Enterprise terminal workspace (#8)
- Interactive site with motion design for Linux (#7)

## Existing framework capabilities (current `main`)

- Bash terminal interface for Termux and Linux, startup confirmation and modular registry
- Local system/network information and ten OSINT inspection modes
- Authorized TCP Connect Port Scanner
- Offline XSS Payload Lab and bounded HTTP Reflection Inspector
- Git fast-forward Update Center with interactive progress
- Static glass-style website with interactive tutorials and an Academy roadmap (courses and certificates not yet offered)
- Python regression suite and GitHub Actions workflow

---

Do not infer a release date or production-readiness guarantee from the
presence of these features. Refer to GitHub commits and PRs for details.