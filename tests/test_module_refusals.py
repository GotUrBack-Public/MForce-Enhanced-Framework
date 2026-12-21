"""Exercise the public Bash entry points with rejected inputs, offline."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HTTP_MODULES = ("ref403", "cor404", "met405", "coo406", "pth407")
ACTIVE_MODULES = ("tcp401", *HTTP_MODULES)

# Loaded only in the wrapper's Python child. Permit numeric resolution for
# scope checks but fail the test before any DNS lookup or socket creation.
OFFLINE_GUARD = """
import sys

def offline(event, args):
    if event == "socket.getaddrinfo" and args[0] in ("127.0.0.1", "100.64.0.1"):
        return
    if event in ("socket.getaddrinfo", "socket.__new__"):
        raise SystemExit("unexpected network activity in refusal test")

sys.addaudithook(offline)
"""

# The updater invokes git -C ROOT ... . No real repository is ever updated.
FAKE_GIT = """#!/usr/bin/env bash
root=$2
shift 2
printf '%s\\n' "$*" >> "$GIT_LOG"
case "$*" in
    --version) echo 'git version 2.40.0' ;;
    'rev-parse --is-inside-work-tree') echo true ;;
    'rev-parse --show-toplevel') echo "$root" ;;
    'remote get-url origin') echo 'https://example.invalid/fork.git' ;;
    *) exit 99 ;;
esac
"""


@unittest.skipUnless(shutil.which("bash") and shutil.which("jq"), "requires bash and jq")
class ModuleRefusalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "work"
        self.root.mkdir()
        tools = Path(temp.name) / "tools"
        tools.mkdir()
        (tools / "sitecustomize.py").write_text(OFFLINE_GUARD, encoding="utf-8")
        git = tools / "git"
        git.write_text(FAKE_GIT, encoding="utf-8")
        git.chmod(0o755)
        self.git_log = Path(temp.name) / "git.log"
        self.env = {**os.environ, "TERM": "dumb", "PYTHONPATH": str(tools),
                    "PATH": str(tools) + os.pathsep + os.environ["PATH"],
                    "GIT_LOG": str(self.git_log)}

    def invoke(self, module, *args, stdin=""):
        script = ROOT / "src/functions" / f"{module}.sh"
        return subprocess.run(["bash", str(script), *args], cwd=self.root, env=self.env,
                              input=stdin, text=True, capture_output=True, timeout=10)

    def refused(self, module, args, reason, code=2):
        with self.subTest(module=module, args=str(args)[:80]):
            result = self.invoke(module, *args)
            self.assertEqual(result.returncode, code, result.stderr[:300])
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn(reason, result.stderr)

    def test_http_wrappers_reject_invalid_urls(self):
        for module in HTTP_MODULES:
            for url, reason in (("", "absolute http"), ("invalid", "absolute http"),
                                ("http://127.0.0.1/" + "a" * 2048, "excessively long"),
                                ("http://127.0.0.1:bad", "Invalid port")):
                self.refused(module, (url, "--authorized"), reason)
            self.refused(module, ("--unknown", "http://127.0.0.1"), "unrecognized arguments")

    def test_tcp_wrapper_rejects_invalid_input(self):
        self.refused("tcp401", ("", "--authorized"), "target required")
        self.refused("tcp401", ("bad host", "--authorized"), "Provide a hostname")
        self.refused("tcp401", ("127.0.0.1", "--authorized", "--ports", "1-129"), "limited")
        self.refused("tcp401", ("--unknown",), "unrecognized arguments")

    def test_missing_permission_and_unconfirmed_shared_scope(self):
        for module in ACTIVE_MODULES:
            prefix = "" if module == "tcp401" else "http://"
            local = prefix + "127.0.0.1"
            self.refused(module, (local,), "--authorized")
            self.refused(module, (local, "--allow-public"), "--authorized")
            self.refused(module, (local, "--authorized=no"), "error:")
            self.refused(module, (prefix + "100.64.0.1", "--authorized"), "--allow-public")

    def test_interactive_confirmation_defaults_to_cancel(self):
        for module in ACTIVE_MODULES:
            with self.subTest(module=module):
                result = self.invoke(module, stdin="127.0.0.1\n\n")
                self.assertEqual(result.returncode, 1)
                self.assertIn("Cancelled.", result.stdout)

    def test_rdap_rejects_nonpublic_and_invalid_identifiers(self):
        for value in ("", "a" * 254, "bad name"):
            self.refused("rdp316", (value,), "Invalid public hostname")
        self.refused("rdp316", ("--unknown",), "unrecognized arguments")
        self.refused("rdp316", ("127.0.0.1",), "Only public IPs")

    def test_offline_lab_rejects_invalid_format_and_unknown_options(self):
        for value in ("", "x" * 2049, "invalid"):
            self.refused("xss402", ("--format", value), "invalid choice")
        self.refused("xss402", ("--unknown",), "unrecognized arguments")

    def test_wrappers_without_scope_flags_reject_them(self):
        for module, args in (("rdp316", ("127.0.0.1",)), ("sec601", (".",)),
                             ("xss402", ()), ("upd501", ())):
            for flag in ("--authorized", "--allow-public"):
                self.refused(module, (*args, flag), "unrecognized arguments")
        self.assertFalse(self.git_log.exists())

    def test_secret_scanner_refuses_empty_path_but_accepts_explicit_directory(self):
        self.refused("sec601", ("",), "path must not be empty")
        blank = self.invoke("sec601", stdin="\n")
        self.assertEqual(blank.returncode, 2)
        self.assertIn("path must not be empty", blank.stderr)
        (self.root / "note.txt").write_text("example", encoding="utf-8")
        result = self.invoke("sec601", ".", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["checked_files"], 1)

    def test_secret_scanner_rejects_invalid_paths(self):
        self.refused("sec601", ("missing",), "must exist")
        self.refused("sec601", ("x" * 4096,), "Local audit stopped")
        self.refused("sec601", ("--unknown", "missing"), "unrecognized arguments")
        (self.root / "note.txt").touch()
        (self.root / "alias").symlink_to(self.root / "note.txt")
        self.refused("sec601", ("alias",), "symlink")

    def test_updater_rejects_invalid_args_before_git(self):
        for value in ("", "x" * 2049, "--unknown"):
            self.refused("upd501", (value,), "unrecognized arguments")
        self.refused("upd501", ("--check=bad",), "error:")
        self.assertFalse(self.git_log.exists())

    def test_updater_never_fetches_from_unofficial_origin(self):
        for flag in ("--check", "--yes"):
            self.refused("upd501", (flag,), "Origin does not match", code=1)
        calls = self.git_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(calls.count("remote get-url origin"), 2)
        self.assertFalse(any("fetch" in call or "merge" in call for call in calls))


if __name__ == "__main__":
    unittest.main()
