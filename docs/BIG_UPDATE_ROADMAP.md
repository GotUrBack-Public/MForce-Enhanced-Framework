# Big Update — modularity and capability roadmap

**Planning date:** 15 October 2026. **Status updated:** 20 December 2026
(release v0.14.2 Major Update).

Starting point on `main` in October 2026: 23 registered modules, 21 enabled.
Current state: **32 registered modules**, **30 enabled** (two reserved IDs,
`frc742` and `osn521`, are not implemented), each with a plugin manifest.

The phases describe deliverables. Work counts as delivered only when it is
merged and verified by the test suite and CI.

| Phase | Deliverable | Status |
| --- | --- | --- |
| Phase 1: modular foundation | Per-module manifests, catalog, `doctor`, metrics, CI (`modularity.yml`) | Delivered |
| Phase 2: shared services | Typed outputs and input validation | Delivered for offline tools: `src/mforce/toolkit` (sanitized text and sorted JSON output, bounded integer options, bounded symlink-safe walker) |
| | Shared scope policy for active network modules | Delivered: `src/offensive/mfscope` (target classification, pinned connections, URL checks) used by `tcp401`, `ref403` and `cor404`-`pth407` |
| | Platform adapters | Partly delivered: host prerequisite checks (`src/mforce/platform`, `doctor --runtime`); no per-platform module adapters yet |
| | Shared test fixtures | Planned: tests use temporary directories and a loopback lab (`src/offensive/lab/lab_server.py`), but there is no shared fixture library |
| Phase 3: extension ecosystem | Contract tests | Delivered: manifest schema (`src/mforce/contracts/manifest.schema.json`), registry integrity checks, `--help` of every enabled wrapper (`tests/test_module_wrappers.py`) |
| | Module templates | Partly delivered: conventions in `docs/MODULE_AUTHORING.md` and `docs/TOOL_MANAGER.md`; no generator or template directory |
| | Capability registry | Partly delivered: category-based permission policy (`src/mforce/security/policy.py`); no separate capability registry |
| | Test matrix | Delivered: Python 3.10 syntax compatibility and 3.13 in `audit.yml`; Local dashboard on 3.11 and 3.13 |
| | New module families | Delivered: Utilities (`hsh701`, `enc702`, `rpt703`), Files (`fil801`, `fil802`), Settings (`cfg901`) and Defensive (`sec602`, `sec603`, `log604`) |
| Phase 4: hardening and release | Packaging verification | Delivered: `package.yml`, `tests/test_package_install.py`, non-root container image with Nmap |
| | Accessibility | Delivered for the terminal: documented display settings (`ACCESSIBILITY.md`) and the `cfg901` settings module |
| | Documentation | Delivered for this release: README, module READMEs and help files, `docs/TOOL_MANAGER.md`, DSGVO documents |
| | Migration tests | Planned |

## Milestone targets

Starting point on `main` in October 2026: **226 tracked files**, **59 parent
directories**. Targets: **at least 500 useful tracked files** and **150
meaningful folders**. These are milestones, not a reason to generate filler or
compromise tests.

| Milestone | Target files | Target folders |
| --- | ---: | ---: |
| Phase 1: modular foundation | ~310 | ~100 |
| Phase 2: shared services | 380 | 120 |
| Phase 3: extension ecosystem | 450 | 140 |
| Phase 4: hardening and release | 500+ | 150+ |

Growth is measured from tracked files and their parent directories; empty
directories do not count. Run `python3 -m src.mforce stats --json` to see the
current count and remaining gap; the result uses `git ls-files` when a checkout
is available. Counts are published by the existing repository-statistics
workflow.

## Quality gates

- The interactive CLI and all enabled modules keep working.
- Registry, manifests and per-module metadata must agree (`python3 -m src.mforce doctor`).
- No breaking changes to user config, install paths or bot logic without a changelog entry.
- Every new module or adapter needs behavior-focused tests.
- Security assessments retain authorization, rate and privacy safeguards.
- GitHub Packages and release workflows remain operational.
