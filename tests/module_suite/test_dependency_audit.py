"""Offline tests for the Dependency Pin Auditor (sec603, src/defensive/dependency_audit.py)."""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.defensive import dependency_audit as da  # noqa: E402

TOOL = ROOT / "src/defensive/dependency_audit.py"
WRAPPER = ROOT / "src/functions/sec603.sh"
HAVE_SHELL = bool(shutil.which("bash") and shutil.which("jq"))
SHA = "0123456789abcdef0123456789abcdef01234567"
OFFLINE_ENV = {**os.environ, "TERM": "dumb",
               "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
               "HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9"}
REPORT_KEYS = {"schema", "target", "offline", "complete", "files_scanned", "walk", "limits",
               "summary", "findings", "findings_truncated", "pyproject_skipped",
               "pyproject_skipped_count", "errors", "error_count", "unparsed_lines", "notes"}
FINDING_KEYS = {"rule", "severity", "file", "line", "subject", "message", "fix"}


def run_main(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = da.main(list(argv))
        except SystemExit as exc:
            code = exc.code if isinstance(exc.code, int) else 2
    return code, out.getvalue(), err.getvalue()


class AuditCase(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory()
        self.dir = Path(self._temp.name)

    def tearDown(self):
        self._temp.cleanup()

    def write(self, relative: str, text: str) -> Path:
        path = self.dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def report(self, *extra: str, target: Path | None = None) -> tuple[int, dict]:
        code, out, err = run_main(str(target or self.dir), "--json", *extra)
        self.assertIn(code, (0, 1), err)
        return code, json.loads(out)

    def rules(self, report: dict) -> list[tuple[str, str, int]]:
        return sorted((f["rule"], f["file"], f["line"]) for f in report["findings"])

    def rule_ids(self, report: dict) -> list[str]:
        return sorted(f["rule"] for f in report["findings"])


class RequirementsTests(AuditCase):
    def test_each_requirement_rule(self):
        self.write("requirements.txt", "\n".join([
            "# comment line",
            "requests",                                   # 2 REQ001
            "flask>=2.0",                                 # 3 REQ002
            "django==4.2.*",                              # 4 REQ003
            "attrs~=23.1",                                # 5 REQ004
            "numpy>=1.20,<2",                             # 6 REQ005
            "six==1.16.0  # pinned",                      # 7 ok
            "idna===3.4",                                 # 8 ok
            "lib @ git+https://github.com/o/lib.git@main",  # 9 REQ010
            f"ok @ git+https://github.com/o/ok.git@{SHA}",   # 10 ok
            "old @ http://example.invalid/old-1.0.tar.gz",  # 11 REQ011
            "arc @ https://example.invalid/arc-1.0.tar.gz",  # 12 REQ012
            "hashed @ https://example.invalid/h-1.0.tar.gz#sha256=" + "a" * 64,  # 13 ok
            "--index-url http://pypi.internal.invalid/simple",  # 14 REQ020
            "--trusted-host pypi.internal.invalid",       # 15 REQ021
            "--extra-index-url https://extra.invalid/simple",  # 16 REQ022
            "-e git+https://github.com/o/edit.git#egg=edit",  # 17 REQ030
            "-e .",                                       # 18 ok
            "-r other.txt",                               # 19 ok
            "pywin32==306; sys_platform == 'win32'",      # 20 ok
            "colorama; sys_platform == 'win32'",          # 21 REQ001
            "pinned==1.0 --hash=sha256:" + "b" * 64,      # 22 ok
            "this is not a requirement",                  # 23 unparsed
        ]) + "\n")
        code, report = self.report()
        self.assertEqual(code, 1)
        self.assertEqual(self.rules(report), sorted([
            ("REQ001", "requirements.txt", 2), ("REQ002", "requirements.txt", 3),
            ("REQ003", "requirements.txt", 4), ("REQ004", "requirements.txt", 5),
            ("REQ005", "requirements.txt", 6), ("REQ010", "requirements.txt", 9),
            ("REQ011", "requirements.txt", 11), ("REQ012", "requirements.txt", 12),
            ("REQ020", "requirements.txt", 14), ("REQ021", "requirements.txt", 15),
            ("REQ022", "requirements.txt", 16), ("REQ030", "requirements.txt", 17),
            ("REQ001", "requirements.txt", 21)]))
        self.assertEqual(report["unparsed_lines"], 1)
        self.assertEqual(report["files_scanned"]["requirements"], 1)
        by_rule = {f["rule"]: f for f in report["findings"]}
        self.assertEqual(by_rule["REQ011"]["severity"], "high")
        self.assertEqual(by_rule["REQ001"]["severity"], "medium")
        self.assertEqual(by_rule["REQ004"]["severity"], "info")
        self.assertTrue(all(f["fix"] for f in report["findings"]))

    def test_continuations_and_file_name_variants(self):
        self.write("requirements-dev.txt", "pytest \\\n  >=7\n")
        self.write("constraints.txt", "urllib3\n")
        self.write("requirements/base.txt", "click==8.1.7\nrich\n")
        self.write("notes.txt", "requests\n")
        _, report = self.report()
        self.assertEqual(self.rules(report), sorted([
            ("REQ001", "constraints.txt", 1), ("REQ002", "requirements-dev.txt", 1),
            ("REQ001", "requirements/base.txt", 2)]))
        self.assertEqual(report["files_scanned"]["requirements"], 3)

    def test_url_credentials_are_never_printed(self):
        secret = "ghp_" + "S3cr3tT0kenValue1234567890abcd"
        self.write("requirements.txt",
                   f"private @ git+https://user:{secret}@github.com/o/p.git@main\n"
                   f"--index-url http://bot:{secret}@pypi.invalid/simple?token={secret}\n")
        code, out, _ = run_main(str(self.dir))
        self.assertEqual(code, 1)
        self.assertNotIn(secret, out)
        self.assertIn("https://***@github.com/o/p.git@main", out)
        code, out, _ = run_main(str(self.dir), "--json")
        self.assertNotIn(secret, out)
        self.assertIn("?***", out)

    def test_pinned_only_file_exits_zero(self):
        self.write("requirements.txt", "a==1.0\nb===2\n")
        code, report = self.report()
        self.assertEqual(code, 0)
        self.assertEqual(report["findings"], [])
        self.assertTrue(report["complete"])


class PackageJsonTests(AuditCase):
    def test_each_npm_rule_and_line_numbers(self):
        package = {
            "name": "demo",
            "dependencies": {"a": "^1.2.3", "b": "~1.2.3", "c": "*", "d": "latest", "e": "",
                             "f": "1.2.3", "g": "git+https://github.com/o/g.git",
                             "h": f"github:o/h#{SHA}", "i": "http://example.invalid/i.tgz",
                             "j": "https://example.invalid/j.tgz", "k": "file:../k",
                             "l": "1.x", "m": "o/m", "n": "npm:real@^2.0.0",
                             "o": "workspace:*", "p": ">=1 <3"},
            "devDependencies": {"q": "x", "r": "=1.0.0"},
        }
        self.write("app/package.json", json.dumps(package, indent=2))
        code, report = self.report()
        self.assertEqual(code, 1)
        lines = {f["subject"].split("@")[0].split(" ")[0]: (f["rule"], f["line"])
                 for f in report["findings"] if f["rule"] != "NPM020"}
        self.assertEqual(lines, {
            "a": ("NPM002", 4), "b": ("NPM002", 5), "c": ("NPM001", 6), "d": ("NPM001", 7),
            "e": ("NPM001", 8), "g": ("NPM011", 10), "i": ("NPM010", 12), "j": ("NPM012", 13),
            "k": ("NPM013", 14), "l": ("NPM002", 15), "m": ("NPM011", 16), "n": ("NPM002", 17),
            "p": ("NPM002", 19), "q": ("NPM001", 22)})
        self.assertIn(("NPM020", "app/package.json", 1), self.rules(report))

    def test_lockfile_next_to_or_above_package_json(self):
        self.write("package.json", json.dumps({"dependencies": {"a": "1.0.0"}}))
        self.write("packages/sub/package.json", json.dumps({"dependencies": {"b": "1.0.0"}}))
        _, report = self.report()
        self.assertEqual(self.rule_ids(report), ["NPM020", "NPM020"])
        for lockfile in da.LOCKFILES:
            with self.subTest(lockfile=lockfile):
                lock = self.write(lockfile, "{}")
                code, report = self.report()
                self.assertEqual(code, 0)
                self.assertEqual(report["findings"], [])
                lock.unlink()

    def test_no_dependencies_needs_no_lockfile(self):
        self.write("package.json", json.dumps({"name": "x", "scripts": {"t": "echo"}}))
        code, report = self.report()
        self.assertEqual((code, report["findings"]), (0, []))

    def test_invalid_package_json_is_reported(self):
        self.write("package.json", "{not json")
        self.write("web/package.json", "[1, 2]")
        code, report = self.report()
        self.assertEqual(code, 0)
        self.assertEqual(report["error_count"], 2)
        self.assertFalse(report["complete"])
        self.assertEqual(sorted(e["file"] for e in report["errors"]),
                         ["package.json", "web/package.json"])


class DockerfileTests(AuditCase):
    def test_each_docker_rule(self):
        self.write("Dockerfile", "\n".join([
            "# syntax=docker/dockerfile:1",
            "ARG BASE=python:3.12",
            "FROM ubuntu",                                     # 3 DKR001
            "FROM node:latest AS build",                       # 4 DKR001
            "FROM python:3.12-slim",                           # 5 DKR002
            f"FROM alpine:3.19@sha256:{'c' * 64}",             # 6 ok
            "FROM build",                                      # 7 stage
            "FROM scratch",                                    # 8 ok
            "FROM ${BASE}",                                    # 9 DKR003
            "FROM --platform=$BUILDPLATFORM registry.invalid:5000/team/app",  # 10 DKR001
            "ADD https://example.invalid/tool.tar.gz /opt/",   # 11 DKR010
            "ADD http://example.invalid/tool.tar.gz /opt/",    # 12 DKR011
            "ADD --checksum=sha256:" + "d" * 64 + " https://example.invalid/t.tgz /opt/",  # ok
            "ADD local.tar.gz /opt/",                          # 14 ok
            "RUN apt-get update && \\",                        # 15 DKR020
            "    curl -fsSL https://example.invalid/install.sh | sudo bash -s --",
            'RUN ["sh", "-c", "wget -qO- https://example.invalid/x | sh"]',  # 17 DKR020
            "RUN curl -o x.sh https://example.invalid/x.sh && sha256sum -c x.sha",  # ok
        ]) + "\n")
        self.write("docker/Containerfile.dev", "FROM fedora:latest\n")
        self.write("build.Dockerfile", "FROM debian:12\n")
        code, report = self.report()
        self.assertEqual(code, 1)
        self.assertEqual(self.rules(report), sorted([
            ("DKR001", "Dockerfile", 3), ("DKR001", "Dockerfile", 4), ("DKR002", "Dockerfile", 5),
            ("DKR003", "Dockerfile", 9), ("DKR001", "Dockerfile", 10),
            ("DKR010", "Dockerfile", 11), ("DKR011", "Dockerfile", 12),
            ("DKR020", "Dockerfile", 15), ("DKR020", "Dockerfile", 17),
            ("DKR001", "docker/Containerfile.dev", 1), ("DKR002", "build.Dockerfile", 1)]))
        self.assertEqual(report["files_scanned"]["dockerfile"], 3)

    def test_digest_pinned_dockerfile_is_clean(self):
        self.write("Dockerfile", f"FROM debian:12@sha256:{'e' * 64}\nRUN echo ok\n")
        code, report = self.report()
        self.assertEqual((code, report["findings"]), (0, []))


class WorkflowTests(AuditCase):
    def test_uses_references(self):
        self.write(".github/workflows/ci.yml", "\n".join([
            "on: [push]",
            "jobs:",
            "  build:",
            "    runs-on: ubuntu-latest",
            "    steps:",
            "      - uses: actions/checkout@main",             # 6 GHA001
            "      - uses: actions/setup-python@v5",           # 7 GHA002
            "      - uses: 'actions/cache@v4.0.2'  # cache",   # 8 GHA002
            f"      - uses: actions/upload-artifact@{SHA} # v4",  # 9 ok
            "      - uses: owner/action@1a2b3c4",              # 10 GHA003
            "      - uses: owner/noref",                       # 11 GHA004
            "      - uses: docker://alpine",                   # 12 GHA010
            "      - uses: docker://alpine:3.19",              # 13 GHA011
            f"      - uses: docker://alpine@sha256:{'f' * 64}",  # 14 ok
            "      - uses: ./.github/actions/local",           # 15 ok
            "      # - uses: commented/out@main",              # 16 ok
            "  reuse:",
            "    uses: org/repo/.github/workflows/build.yml@develop",  # 18 GHA001
        ]) + "\n")
        self.write(".github/workflows/other.yaml", "jobs:\n  a:\n    steps:\n"
                                                   "      - uses: a/b@release-candidate\n")
        self.write("docs/workflows/ignored.yml", "steps:\n  - uses: a/b@main\n")
        code, report = self.report()
        self.assertEqual(code, 1)
        path = ".github/workflows/ci.yml"
        self.assertEqual(self.rules(report), sorted([
            ("GHA001", path, 6), ("GHA002", path, 7), ("GHA002", path, 8), ("GHA003", path, 10),
            ("GHA004", path, 11), ("GHA010", path, 12), ("GHA011", path, 13),
            ("GHA001", path, 18), ("GHA001", ".github/workflows/other.yaml", 4)]))
        self.assertEqual(report["files_scanned"]["workflow"], 2)

    def test_pull_request_target_with_head_checkout_is_high(self):
        self.write(".github/workflows/pr.yml", "\n".join([
            "on:",
            "  pull_request_target:",
            "    types: [opened]",
            "jobs:",
            "  test:",
            "    steps:",
            f"      - uses: actions/checkout@{SHA}",
            "        with:",
            "          ref: ${{ github.event.pull_request.head.sha }}",   # 9 GHA020
            "      - run: git fetch origin ${{ github.head_ref }}",    # 10 GHA020
            "      - run: gh pr checkout ${{ github.event.number }}",     # 11 GHA020
        ]) + "\n")
        code, report = self.report()
        self.assertEqual(code, 1)
        self.assertEqual(self.rules(report), [("GHA020", ".github/workflows/pr.yml", 9),
                                              ("GHA020", ".github/workflows/pr.yml", 10),
                                              ("GHA020", ".github/workflows/pr.yml", 11)])
        self.assertTrue(all(f["severity"] == "high" for f in report["findings"]))

    def test_pull_request_target_without_head_checkout_is_info(self):
        self.write(".github/workflows/label.yml",
                   "on: pull_request_target\njobs:\n  l:\n    steps:\n"
                   f"      - uses: actions/labeler@{SHA}\n")
        self.write(".github/workflows/plain.yml",
                   "on: pull_request\njobs:\n  t:\n    steps:\n"
                   "      - run: git checkout ${{ github.event.pull_request.head.sha }}\n")
        code, report = self.report()
        self.assertEqual(code, 0)
        self.assertEqual(self.rules(report), [("GHA021", ".github/workflows/label.yml", 1)])


class PyprojectTests(AuditCase):
    PYPROJECT = "\n".join([
        "[project]",
        'name = "demo"',
        "dependencies = [",
        '  "requests",',                                      # 4 PYP001
        '  "rich>=13",',                                      # 5 PYP002
        '  "click==8.1.7",',                                  # 6 ok
        '  "lib @ git+https://github.com/o/lib.git@main",',   # 7 PYP010
        "]",
        "[project.optional-dependencies]",
        'dev = ["pytest~=8.0", "old @ http://example.invalid/old.tgz"]',  # 10 PYP011
        "[tool.poetry.dependencies]",
        'python = "^3.10"',
        'httpx = "*"',                                         # 13 PYP001
        'pydantic = "^2.0"',                                   # 14 PYP002
        'attrs = "23.1.0"',                                    # 15 ok
        'mylib = { git = "https://github.com/o/mylib.git", branch = "main" }',  # 16 PYP010
        f'other = {{ git = "https://github.com/o/other.git", rev = "{SHA}" }}',  # 17 ok
    ]) + "\n"

    @unittest.skipIf(da.tomllib is None, "tomllib needs Python 3.11+")
    def test_pyproject_rules(self):
        self.write("pyproject.toml", self.PYPROJECT)
        code, report = self.report()
        self.assertEqual(code, 1)
        self.assertEqual(self.rules(report), sorted([
            ("PYP001", "pyproject.toml", 4), ("PYP002", "pyproject.toml", 5),
            ("PYP010", "pyproject.toml", 7), ("PYP011", "pyproject.toml", 10),
            ("PYP001", "pyproject.toml", 13), ("PYP002", "pyproject.toml", 14),
            ("PYP010", "pyproject.toml", 16)]))
        self.assertEqual(report["files_scanned"]["pyproject"], 1)
        self.assertTrue(report["complete"])

    @unittest.skipIf(da.tomllib is None, "tomllib needs Python 3.11+")
    def test_invalid_toml_is_reported(self):
        self.write("pyproject.toml", "[project\n")
        code, report = self.report()
        self.assertEqual(code, 0)
        self.assertEqual(report["error_count"], 1)
        self.assertIn("not valid TOML", report["errors"][0]["message"])

    def test_without_tomllib_pyproject_is_reported_as_skipped(self):
        self.write("pyproject.toml", self.PYPROJECT)
        with mock.patch.object(da, "tomllib", None):
            code, report = self.report()
            text_code, text, _ = run_main(str(self.dir))
        self.assertEqual(code, 0)
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["pyproject_skipped"], ["pyproject.toml"])
        self.assertEqual(report["pyproject_skipped_count"], 1)
        self.assertEqual(report["files_scanned"]["pyproject"], 0)
        self.assertFalse(report["complete"])
        self.assertIn("tomllib requires Python 3.11", report["notes"][0])
        self.assertEqual(text_code, 0)
        self.assertIn("pyproject.toml parsing skipped", text)
        self.assertIn("skipped: pyproject.toml", text)


class WalkAndLimitTests(AuditCase):
    def test_skipped_directories_are_not_scanned(self):
        for folder in ("node_modules/x", "venv", ".venv", ".git", ".tox", "__pycache__"):
            self.write(f"{folder}/requirements.txt", "requests\n")
        code, report = self.report()
        self.assertEqual((code, report["findings"]), (0, []))
        self.assertEqual(report["files_scanned"]["requirements"], 0)
        self.assertGreaterEqual(report["walk"]["skipped_dirs"], 6)

    def test_symlinks_are_never_followed(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        Path(outside.name, "requirements.txt").write_text("requests\n", encoding="utf-8")
        (self.dir / "linked").symlink_to(outside.name)
        (self.dir / "requirements.txt").symlink_to(Path(outside.name, "requirements.txt"))
        code, report = self.report()
        self.assertEqual((code, report["findings"]), (0, []))
        self.assertEqual(report["walk"]["skipped_symlinks"], 2)
        code, _, err = run_main(str(self.dir / "linked"))
        self.assertEqual(code, 2)
        self.assertIn("must not be a symlink", err)

    def test_max_files_limit_is_reported(self):
        for index in range(5):
            self.write(f"d{index}/requirements.txt", "requests\n")
        code, report = self.report("--max-files", "2")
        self.assertEqual(code, 1)
        self.assertTrue(report["walk"]["truncated"])
        self.assertFalse(report["complete"])
        self.assertEqual(report["limits"]["max_files"], 2)
        self.assertEqual(report["files_scanned"]["requirements"], 2)
        _, text, _ = run_main(str(self.dir), "--max-files", "2")
        self.assertIn("the walk stopped at the file limit (2)", text)
        self.assertIn("NOT checked", text)

    def test_large_files_are_skipped_and_reported(self):
        self.write("requirements.txt", "requests\n" + "#" * (1024 * 1024))
        code, report = self.report()
        self.assertEqual((code, report["findings"]), (0, []))
        self.assertEqual(report["walk"]["skipped_large"], 1)
        self.assertFalse(report["complete"])

    def test_findings_cap_keeps_counting(self):
        self.write("requirements.txt", "".join(f"pkg{i}\n" for i in range(8)))
        with mock.patch.object(da, "MAX_FINDINGS", 3):
            code, report = self.report()
            _, text, _ = run_main(str(self.dir))
        self.assertEqual(code, 1)
        self.assertEqual(len(report["findings"]), 3)
        self.assertTrue(report["findings_truncated"])
        self.assertEqual(report["summary"]["findings"], 8)
        self.assertEqual(report["summary"]["by_severity"]["medium"], 8)
        self.assertIn("only the 3 highest-severity findings are listed", text)

    def test_findings_cap_keeps_highest_severity(self):
        # Low findings walked first must not push a later high finding out of the list.
        self.write("a/requirements.txt", "".join(f"pkg{i}>=1\n" for i in range(12)))
        self.write("b/requirements.txt", "evil @ http://example.com/e.tar.gz\n")
        with mock.patch.object(da, "MAX_FINDINGS", 5):
            code, report = self.report()
        self.assertEqual(code, 1)
        self.assertTrue(report["findings_truncated"])
        self.assertEqual(len(report["findings"]), 5)
        self.assertEqual(report["summary"]["by_severity"]["high"], 1)
        self.assertEqual(report["findings"][0]["severity"], "high")
        self.assertEqual(report["findings"][0]["file"], "b/requirements.txt")
        # Ties keep the earliest findings in walk order.
        self.assertEqual([f["subject"] for f in report["findings"][1:]],
                         [f"pkg{i}>=1" for i in range(4)])

    def test_max_files_option_bounds(self):
        for value in ("0", "50001", "-5", "ten"):
            with self.subTest(value=value):
                code, out, err = run_main(str(self.dir), "--max-files", value)
                self.assertEqual(code, 2)
                self.assertEqual(out, "")
                self.assertIn("Error:", err)

    def test_single_file_target(self):
        path = self.write("sub/requirements.txt", "requests\n")
        code, report = self.report(target=path)
        self.assertEqual(code, 1)
        self.assertEqual(self.rules(report), [("REQ001", "requirements.txt", 1)])


class OutputAndErrorTests(AuditCase):
    def test_json_schema_is_stable_and_deterministic(self):
        self.write("requirements.txt", "requests\nflask>=2\n")
        self.write("Dockerfile", "FROM python:3.12\n")
        code, out, _ = run_main(str(self.dir), "--json")
        self.assertEqual(code, 1)
        report = json.loads(out)
        self.assertEqual(set(report), REPORT_KEYS)
        self.assertEqual(report["schema"], "mforce.dependency-audit/1")
        self.assertTrue(report["offline"])
        self.assertEqual(set(report["files_scanned"]),
                         {"requirements", "package_json", "dockerfile", "workflow", "pyproject"})
        self.assertEqual(set(report["summary"]), {"findings", "by_severity", "fails_threshold"})
        self.assertEqual(set(report["summary"]["by_severity"]), {"high", "medium", "low", "info"})
        self.assertEqual(set(report["limits"]), {"max_files", "max_bytes_per_file",
                                                 "max_findings"})
        for finding in report["findings"]:
            self.assertEqual(set(finding), FINDING_KEYS)
            self.assertIn(finding["severity"], da.SEVERITIES)
            self.assertIsInstance(finding["line"], int)
        self.assertEqual([f["severity"] for f in report["findings"]], ["medium", "low", "info"])
        self.assertEqual(out, json.dumps(report, indent=2, sort_keys=True) + "\n")
        self.assertEqual(run_main(str(self.dir), "--format", "json")[1], out)

    def test_low_and_info_only_exit_zero(self):
        self.write("requirements.txt", "flask>=2\nattrs~=23.1\n")
        code, out, _ = run_main(str(self.dir))
        self.assertEqual(code, 0)
        self.assertIn("Findings: 2 (high 0, medium 0, low 1, info 1)", out)
        self.assertIn("Fix hints:", out)
        self.assertIn("REQ002", out)

    def test_text_output_is_sanitized(self):
        self.write("requirements-\x1b[31mred.txt", "evil\x1b]0;title\x07pkg\n")
        code, out, _ = run_main(str(self.dir))
        self.assertIn(code, (0, 1))
        self.assertNotIn("\x1b", out)
        self.assertNotIn("\x07", out)

    def test_errors(self):
        code, out, err = run_main(str(self.dir / "missing"))
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("Error: "), err)
        self.assertIn("does not exist", err)
        code, _, err = run_main(str(self.dir), "--json", "--format", "text")
        self.assertEqual(code, 2)
        self.assertIn("Error:", err)
        result = subprocess.run([sys.executable, str(TOOL), str(self.dir / "missing")],
                                capture_output=True, text=True, timeout=30,
                                stdin=subprocess.DEVNULL, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("Traceback", result.stderr)

    def test_every_rule_is_documented(self):
        help_text = (ROOT / "src/lib/sec603/sec603.help").read_text(encoding="utf-8")
        readme = (ROOT / "src/plugins/defensive/sec603/README.md").read_text(encoding="utf-8")
        for rule, (severity, issue, fix) in da.RULES.items():
            with self.subTest(rule=rule):
                self.assertIn(severity, da.SEVERITIES)
                self.assertTrue(issue and fix)
                self.assertIn(rule, readme)
        for option in ("--format", "--json", "--max-files"):
            self.assertIn(option, help_text)
            self.assertIn(option, readme)


class RepositorySmokeTest(unittest.TestCase):
    def test_audit_of_this_repository_completes(self):
        result = subprocess.run([sys.executable, str(TOOL), str(ROOT), "--json",
                                 "--max-files", "50000"],
                                capture_output=True, text=True, timeout=120,
                                stdin=subprocess.DEVNULL, env=OFFLINE_ENV, check=False)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(set(report), REPORT_KEYS)
        self.assertEqual(report["schema"], "mforce.dependency-audit/1")
        self.assertGreater(report["walk"]["files"], 0)
        self.assertGreaterEqual(sum(report["files_scanned"].values()), 1)
        self.assertEqual(result.returncode == 1, report["summary"]["fails_threshold"])


@unittest.skipUnless(HAVE_SHELL, "bash and jq are required for wrapper tests")
class WrapperTests(AuditCase):
    def run_wrapper(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(WRAPPER), *args], cwd=self.dir, env=OFFLINE_ENV,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=60, check=False)

    def test_help(self):
        result = self.run_wrapper("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        help_text = (ROOT / "src/lib/sec603/sec603.help").read_text(encoding="utf-8")
        self.assertIn(help_text.strip(), result.stdout)

    def test_non_interactive_run(self):
        self.write("requirements.txt", "requests\n")
        result = self.run_wrapper(str(self.dir), "--json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["summary"]["findings"], 1)

    def test_interactive_flow_defaults_to_current_folder(self):
        self.write("requirements.txt", "a==1\n")
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Dependency Pin Auditor", result.stdout)
        self.assertIn("Findings: 0", result.stdout)
        self.assertNotIn("Press Enter", result.stdout)


if __name__ == "__main__":
    unittest.main()
