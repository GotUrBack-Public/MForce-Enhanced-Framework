# Running MForce tests locally

Run these commands from the root of your fork, as a regular user. The test
suites use local fixtures, mocked tools or loopback services; you do not need
a scan target, an account, API credentials or a running MForce session. Do
not substitute live targets for the test fixtures.

## 1. Install prerequisites

On Debian/Ubuntu Linux:

```bash
sudo apt update
sudo apt install git bash jq python3 python3-venv coreutils ncurses-bin iproute2 nodejs
```

On Termux, use a checkout under `$HOME` rather than Android shared storage:

```bash
pkg update
pkg install git bash jq python coreutils ncurses-utils iproute2 nodejs
```

Check that the commands are available:

```bash
python3 --version
jq --version
node --version
python3 -m src.mforce doctor --runtime
```

Node.js enables the website syntax and simulated-DOM interaction tests. No
npm installation, browser, database server or external security tool is
needed for the main suite. Use Python 3.11 or newer for the Local dashboard.

## 2. Run the main suite

```bash
python3 -m unittest discover -s tests -v
```

This is the primary regression command used by the [Audit regression
workflow](../.github/workflows/audit.yml). It discovers terminal behavior,
module, registry, documentation, privacy and website checks, including the
`tests/module_suite/` package. A successful run ends with `OK`; `FAILED`
means at least one test failed or errored. An `OK (skipped=...)` result means
some checks did not run. Report the actual test count, skips and exit status.

To rerun a failing area during development:

```bash
python3 -m unittest discover -s tests -p 'test_website.py' -v
python3 -m unittest discover -s tests -p 'test_modular_*.py' -v
```

A focused run does not replace the main suite. For website changes, see the
[website guide](WEBSITE.md#tests) for the module-index and interaction
checks. The interaction test can also be run directly:

```bash
node tests/site_interactions.js
python3 scripts/build_module_index.py --check
```

If Node.js is missing, the main suite skips the JavaScript syntax and
interaction tests. Install Node.js and rerun before claiming website test
coverage. The simulated DOM is not a real browser: use the [viewport
checklist](../social/website-viewport-checklist.md) for manual verification.

## 3. Run the separate Local dashboard suite

The [Local dashboard workflow](../.github/workflows/local-dashboard.yml)
uses Python 3.11 and 3.13 on Linux and installs the pinned requirements in
an isolated environment. To reproduce its checks locally, use a regular
(non-root) account and make a new temporary virtual environment:

```bash
python3 src/local_health/tools/update_manifest.py
venv_dir="$(mktemp -d)"
python3 -m venv "$venv_dir"
"$venv_dir/bin/python" -m pip install -r src/local_health/requirements.txt
PATH="$venv_dir/bin:$PATH" MFORCE_DASHBOARD_TESTS=required python3 -m unittest discover -s src/local_health/tests -v
```

Package installation requires access to the package index. The tests
exercise only `127.0.0.1` and use isolated test data. The `required` setting
makes missing server dependencies or running as root an error rather than
a skip. If a dashboard change intentionally modifies a hashed program file,
follow the [manifest instructions](../src/local_health/README.md#verifikation-und-grenzen)
before rerunning the check. Do not regenerate the manifest merely to hide a
failure. Linux is covered by CI; the dashboard's Termux compatibility has
not been automatically verified. Report any dependency or platform block
instead of treating a skipped check as a pass.

## 4. Before opening a pull request

```bash
git diff --check
```

If a test fails, read the first traceback, rerun the affected test file,
and compare against the same base revision before your edits. Avoid
changing unrelated tests just to make the run green. In your PR, record
Python and Node versions, OS, commands, pass/fail/skip counts, and any
untested platform or manual checks. See the [contributor
checklist](../social/how_to_contribute.md#pull-request-checklist).
