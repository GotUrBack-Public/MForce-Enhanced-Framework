# Start here — MForce Enhanced Framework

MForce is an open-source, modular Termux/Linux toolkit for authorized security assessment, security education, and defensive research. Its Bash menu, Python helpers, and documented modules support reproducible checks and local learning environments.

> **Use MForce only on systems you own or have explicit permission to assess.** Read the [security policy](SECURITY.md) before reporting potential vulnerabilities.

## Choose a path

| I want to… | Start here |
| --- | --- |
| Understand what MForce does | [Features and module catalog](README.md#-key-features) |
| Install it on Termux or Linux | [Installation and requirements](README.md#-installation) |
| Check whether my environment is ready | Run `python3 -m src.mforce doctor --runtime` from a cloned checkout. It checks that every enabled module's files and settings are consistent and that `bash` 4+, `jq` and `python3` are installed (missing `stty`, `tput` or `ip` is only a warning). Without `--runtime` it checks the module files only. See [what doctor verifies](docs/MODULE_AUTHORING.md#what-doctor-verifies). |
| Explore the CLI safely | Run `python3 -m src.mforce catalog` or `python3 -m src.mforce describe dns211` |
| Find documentation for modules | [Architecture](docs/MODULAR_ARCHITECTURE.md) and [OSINT guide](docs/OSINT.md) |
| Change display or startup settings | Run `bash src/functions/cfg901.sh show`, or see [Settings and display options](README.md#settings-and-display-options) |
| Check the local installation in a browser | Tool Manager → **Local dashboard**; see [src/local_health/README.md](src/local_health/README.md) |
| Contribute a small change | [Beginner-friendly issues](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) |
| Submit a pull request | [Contribution guide](CONTRIBUTING.md) and [detailed setup](social/how_to_contribute.md) |
| Report a regular bug | [Bug report template](.github/ISSUE_TEMPLATE/bug_report.md) |
| Report a security vulnerability | [Private disclosure instructions](SECURITY.md) |
| Get help | [Support](SUPPORT.md) |

## A first contribution in six steps

1. Check [open issues](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/issues) and [existing PRs](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/pulls) to avoid duplicates.
2. Pick a documented, well-scoped issue, preferably tagged [`good first issue`](https://github.com/GotUrBack-Public/MForce-Enhanced-Framework/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).
3. Fork the repo, clone your fork, and make a focused branch.
4. Implement one improvement with tests or documentation as appropriate.
5. Run the relevant tests and include *actual* results in your PR. The full Python suite is `python3 -m unittest discover -s tests -v`.
6. Open a PR using the [project PR template](.github/PULL_REQUEST_TEMPLATE.md), and explain what changed and what was not tested.

Read [the detailed contributor instructions](social/how_to_contribute.md) for Termux/Linux dependencies and repository conventions.

## Project trust and expectations

- [License](LICENSE): MIT.
- [Security and responsible disclosure](SECURITY.md): never publish unpatched vulnerabilities or sensitive targets in public issues.
- [Code of Conduct](CODE_OF_CONDUCT.md): community expectations.
- [AI assistance disclosure](social/ai_usage.txt): review generated changes and disclose material use.
- [Test suite](tests/): execute relevant checks rather than assuming a badge proves runtime behavior.

**Stars** help others discover the project, **forks** support independent experiments, and **pull requests** are welcome when they provide a focused, reviewable improvement. No artificial engagement is requested.
