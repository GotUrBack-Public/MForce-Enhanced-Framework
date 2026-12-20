#!/usr/bin/env python3
"""Offline review of dependency pinning in a local project directory.

Checks requirements*.txt / constraints*.txt (and *.txt inside a folder named
"requirements"), package.json, Dockerfile* / Containerfile*, GitHub Actions
workflows (.github/workflows/*.yml|yaml) and pyproject.toml. It never contacts
a package registry, container registry or any other host: every finding is
derived from the files alone.

The walk is bounded (default 2000 files, at most 1 MiB per file), never follows
symlinks and skips .git, .hg, .svn, node_modules, venv, .venv, .tox and
__pycache__. pyproject.toml is parsed with tomllib (Python 3.11+); on older
Python versions those files are listed as skipped.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
import heapq
import json
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.mforce.toolkit import (DEFAULT_SKIP_DIRS, EXIT_ISSUES,  # noqa: E402
                                EXIT_OK, WalkStats, bounded_int, build_parser, emit, error,
                                read_text_limited, render_table, sanitize, walk,
                                run_main)

try:  # Python 3.11+
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - exercised on Python 3.10 only
    tomllib = None  # type: ignore[assignment]

DEFAULT_MAX_FILES = 2000
MAX_FILES_LIMIT = 50_000
MAX_FILE_BYTES = 1024 * 1024
MAX_FINDINGS = 1000
MAX_SUBJECT_CHARS = 200
MAX_LISTED = 20
SKIP_DIRS = frozenset(DEFAULT_SKIP_DIRS | {".hg", ".svn", "venv", ".venv", ".tox", "__pycache__"})
SEVERITIES = ("high", "medium", "low", "info")
RANK = {"high": 3, "medium": 2, "low": 1, "info": 0}
LOCKFILES = ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml")
REPORT_SCHEMA = "mforce.dependency-audit/1"

# rule id: (severity, issue, fix hint)
RULES: dict[str, tuple[str, str, str]] = {
    "REQ001": ("medium", "requirement has no version pin",
               "Pin an exact version (name==1.2.3), ideally with --hash, or use a lock file."),
    "REQ002": ("low", "requirement has only a lower bound",
               "Pin an exact version with == so new releases are not installed unreviewed."),
    "REQ003": ("low", "requirement uses a wildcard pin (==x.*)",
               "Replace the wildcard with an exact version."),
    "REQ004": ("info", "requirement uses a compatible-release range (~=)",
               "Acceptable for libraries; pin with == for reproducible deployments."),
    "REQ005": ("info", "requirement uses a bounded version range",
               "Pin an exact version with == for reproducible deployments."),
    "REQ010": ("medium", "VCS requirement is not pinned to a full commit hash",
               "Reference a full 40-character commit SHA (git+https://...@<sha>)."),
    "REQ011": ("high", "requirement is downloaded over plain HTTP",
               "Use https:// and pin the artifact with a #sha256= hash."),
    "REQ012": ("low", "direct URL requirement has no hash",
               "Add #sha256=<hash> to the URL or use --hash."),
    "REQ020": ("high", "package index or find-links location uses plain HTTP",
               "Use an https:// index URL."),
    "REQ021": ("medium", "--trusted-host disables TLS verification for a host",
               "Remove --trusted-host and serve the index over valid HTTPS."),
    "REQ022": ("low", "--extra-index-url mixes package sources (dependency confusion risk)",
               "Prefer a single --index-url that proxies all sources, and pin with hashes."),
    "REQ030": ("medium", "editable VCS requirement (-e) tracks a checkout",
               "Install a released, pinned version instead of an editable VCS checkout."),
    "NPM001": ("medium", "dependency accepts any version (*, x, latest or empty)",
               "Specify an exact version (1.2.3) and commit a lock file."),
    "NPM002": ("low", "dependency uses a version range (^, ~, x-range, >=, ||)",
               "Commit a lock file, or pin exact versions (npm config save-exact=true)."),
    "NPM010": ("high", "dependency is downloaded over plain HTTP",
               "Use an https:// URL or a registry version."),
    "NPM011": ("medium", "git dependency is not pinned to a full commit hash",
               "Append #<40-character commit SHA> to the git URL."),
    "NPM012": ("medium", "dependency is a remote tarball URL",
               "Publish to or mirror via a registry and pin an exact version."),
    "NPM013": ("low", "dependency points to a local path (file: or link:)",
               "Make sure the local path is part of the repository or use a registry version."),
    "NPM020": ("medium", "package.json has dependencies but no lock file",
               "Commit package-lock.json, npm-shrinkwrap.json, yarn.lock or pnpm-lock.yaml."),
    "DKR001": ("medium", "base image has no tag or uses :latest",
               "Use an explicit version tag and pin it by digest (image:tag@sha256:...)."),
    "DKR002": ("info", "base image tag is not pinned by digest",
               "Append @sha256:<digest> so the tag cannot change underneath the build."),
    "DKR003": ("info", "base image is chosen through a build argument",
               "Make sure the argument default is a digest-pinned image."),
    "DKR010": ("medium", "ADD fetches a remote URL without --checksum",
               "Download with a verified checksum (ADD --checksum=sha256:...) or COPY local files."),
    "DKR011": ("high", "ADD fetches a URL over plain HTTP",
               "Use https:// together with ADD --checksum=sha256:..."),
    "DKR020": ("high", "remote script piped directly into a shell",
               "Download to a file, verify its checksum or signature, then run it."),
    "GHA001": ("low", "action is referenced by a branch name",
               "Pin the action to a full 40-character commit SHA (add the tag as a comment)."),
    "GHA002": ("info", "action is referenced by a tag",
               "Tags can be moved; pin to a full commit SHA for immutable builds."),
    "GHA003": ("low", "action is referenced by an abbreviated commit SHA",
               "Use the full 40-character commit SHA."),
    "GHA004": ("medium", "action reference has no @ref",
               "Add @<40-character commit SHA> to the uses: value."),
    "GHA010": ("medium", "docker:// action image has no tag or uses :latest",
               "Pin the image by digest: docker://image@sha256:..."),
    "GHA011": ("low", "docker:// action image is not pinned by digest",
               "Append @sha256:<digest> to the image reference."),
    "GHA020": ("high", "pull_request_target workflow checks out the pull request head",
               "Never run untrusted PR code with pull_request_target; use pull_request instead "
               "or keep the checkout away from secrets and write tokens."),
    "GHA021": ("info", "workflow uses the pull_request_target trigger",
               "It runs with repository secrets; never check out or execute PR code in it."),
    "PYP001": ("low", "pyproject dependency has no version constraint",
               "Add a lower bound for libraries; pin exact versions in a lock or requirements "
               "file for deployments."),
    "PYP002": ("info", "pyproject dependency uses a version range",
               "Normal for libraries; pin exact versions in a lock file for deployments."),
    "PYP010": ("medium", "pyproject VCS dependency is not pinned to a full commit hash",
               "Reference a full 40-character commit SHA (rev = \"<sha>\" or @<sha>)."),
    "PYP011": ("high", "pyproject dependency is downloaded over plain HTTP",
               "Use https:// and a hash-pinned artifact."),
    "PYP012": ("low", "pyproject direct URL dependency has no hash",
               "Add #sha256=<hash> to the URL."),
}

FULL_SHA = re.compile(r"[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?")
VERSION_TAG = re.compile(r"v?\d+(?:\.\d+)*(?:[-.+][0-9A-Za-z.-]+)?")
SHORT_SHA = re.compile(r"[0-9a-fA-F]{7,39}")
URL_USERINFO = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/@\s]+@")
REQ_NAME = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)$")
REQ_SPEC = re.compile(r"(===|~=|==|!=|<=|>=|<|>)\s*([^\s,;()]+)")
VCS_PREFIX = re.compile(r"(?i)^(?:git|hg|svn|bzr)\+|^git://")
PIPE_TO_SHELL = re.compile(
    r"\b(?:curl|wget)\b[^|;&\n]*\|\s*(?:sudo\s+(?:-\S+\s+)*)?(?:env\s+(?:\S+=\S*\s+)*)?"
    r"(?:/usr)?(?:/bin/)?(?:ba|da|z|k)?sh\b")
WORKFLOW_USES = re.compile(r"^\s*(?:-\s+)?uses\s*:\s*(.*)$")
PR_TARGET = re.compile(r"\bpull_request_target\b")
HEAD_EXPRESSION = re.compile(r"github\.event\.pull_request\.head\.(?:sha|ref)|github\.head_ref"
                             r"|refs/pull/")
HEAD_CHECKOUT = re.compile(
    r"^\s*(?:-\s+)?ref\s*:.*(?:" + HEAD_EXPRESSION.pattern + r")"
    r"|\b(?:git\s+(?:checkout|fetch|switch)|gh\s+pr\s+checkout)\b")


@dataclass
class Finding:
    rule: str
    file: str
    line: int
    subject: str

    def as_dict(self) -> dict[str, Any]:
        severity, issue, fix = RULES[self.rule]
        return {"rule": self.rule, "severity": severity, "file": self.file,
                "line": self.line, "subject": self.subject, "message": issue, "fix": fix}


@dataclass
class Audit:
    """Collects findings; all are counted, at most MAX_FINDINGS are stored.

    When there are more, the highest-severity findings are kept (earlier ones
    win ties), so a high finding late in the walk is never pushed out by
    earlier low findings. ``_stored`` is a min-heap keyed on that ranking.
    """

    _stored: list[tuple[int, int, Finding]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(SEVERITIES, 0))
    total: int = 0
    scanned: dict[str, int] = field(default_factory=lambda: dict.fromkeys(
        ("requirements", "package_json", "dockerfile", "workflow", "pyproject"), 0))
    pyproject_skipped: list[str] = field(default_factory=list)
    errors: list[dict[str, str]] = field(default_factory=list)
    unparsed_lines: int = 0

    def add(self, rule: str, file: str, line: int, subject: str) -> None:
        self.total += 1
        severity = RULES[rule][0]
        self.counts[severity] += 1
        key = (RANK[severity], -self.total)
        if len(self._stored) >= MAX_FINDINGS and (not self._stored or key <= self._stored[0][:2]):
            return
        entry = (*key, Finding(rule, file, max(int(line), 1), clean_subject(subject)))
        if len(self._stored) < MAX_FINDINGS:
            heapq.heappush(self._stored, entry)
        else:
            heapq.heapreplace(self._stored, entry)

    @property
    def findings(self) -> list[Finding]:
        return [entry[2] for entry in self._stored]

    def fail(self, file: str, message: str) -> None:
        self.errors.append({"file": file, "message": message})


def clean_subject(value: str) -> str:
    """Hide URL credentials and query strings; bound the length."""
    text = URL_USERINFO.sub(r"\1***@", str(value).strip())
    text = re.sub(r"\?[^#\s]*", "?***", text)
    return sanitize(text, MAX_SUBJECT_CHARS)


# ------------------------------------------------------------------ requirements

def logical_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yield (first line number, line) with continuations joined, comments removed."""
    buffer, start = "", 0
    for number, raw in enumerate(text.splitlines(), 1):
        if not buffer:
            start = number
        line = raw.rstrip()
        if line.endswith("\\"):
            buffer += line[:-1] + " "
            continue
        buffer += line
        cleaned = re.sub(r"(?:^|\s)#.*$", "", buffer).strip()
        buffer = ""
        if cleaned:
            yield start, cleaned
    if buffer.strip():
        cleaned = re.sub(r"(?:^|\s)#.*$", "", buffer).strip()
        if cleaned:
            yield start, cleaned


def classify_url(url: str) -> str | None:
    """Return a kind for a direct reference: url_http, vcs_unpinned, url_no_hash or None."""
    lower = url.lower()
    scheme_less = VCS_PREFIX.sub("", lower)
    if scheme_less.startswith("http://") or lower.startswith("http://"):
        return "url_http"
    if VCS_PREFIX.match(url) or lower.endswith(".git"):
        location = url.split("#", 1)[0]
        path = location.split("://", 1)[-1]
        path = path.split("/", 1)[1] if "/" in path else ""
        ref = path.rsplit("@", 1)[1] if "@" in path else ""
        return None if FULL_SHA.fullmatch(ref) else "vcs_unpinned"
    if lower.startswith("file:"):
        return None
    if re.search(r"#(?:.*&)?(?:sha256|sha384|sha512)=", lower):
        return None
    return "url_no_hash"


def classify_specs(specs: list[tuple[str, str]]) -> str | None:
    ops = {op for op, _ in specs}
    if any(op == "===" or (op == "==" and not value.endswith(".*")) for op, value in specs):
        return None
    if any(op == "==" for op, _ in specs):
        return "wildcard"
    if "~=" in ops:
        return "compatible"
    if ops & {"<", "<="}:
        return "range"
    if ops & {">", ">="}:
        return "lower_bound"
    return "unpinned"


def analyze_requirement(text: str) -> tuple[str | None, str, bool]:
    """Classify a PEP 508 requirement string.

    Returns ``(kind, subject, parsed)``; ``kind`` is ``None`` for a pinned or
    local requirement and ``parsed`` is ``False`` for text that is not understood.
    """
    requirement = re.split(r"\s+--?[A-Za-z]", " " + text, maxsplit=1)[0].strip()
    requirement = re.split(r"\s*;\s*", requirement, maxsplit=1)[0].strip()
    if not requirement:
        return None, text, False
    if re.match(r"(?i)^[a-z][a-z0-9+.-]*://", requirement) or VCS_PREFIX.match(requirement):
        return classify_url(requirement), requirement, True
    if requirement.startswith((".", "/", "~")) or (
            "@" not in requirement and re.search(r"\.(?:whl|zip|tar\.gz|tgz)$", requirement)):
        return None, requirement, True
    match = REQ_NAME.match(requirement)
    if not match:
        return None, requirement, False
    name, rest = match.group(1), match.group(3).strip()
    if rest.startswith("@"):
        return classify_url(rest[1:].strip()), requirement, True
    rest = rest.strip("() ")
    specs = REQ_SPEC.findall(rest)
    if rest and not specs:
        return None, requirement, False
    return classify_specs(specs), name if not specs else requirement, True


REQ_RULES = {"unpinned": "REQ001", "lower_bound": "REQ002", "wildcard": "REQ003",
             "compatible": "REQ004", "range": "REQ005", "vcs_unpinned": "REQ010",
             "url_http": "REQ011", "url_no_hash": "REQ012"}
PYP_RULES = {"unpinned": "PYP001", "lower_bound": "PYP002", "wildcard": "PYP002",
             "vcs_unpinned": "PYP010", "url_http": "PYP011", "url_no_hash": "PYP012"}


def scan_requirements(audit: Audit, rel: str, text: str) -> None:
    for number, line in logical_lines(text):
        if line.startswith("-"):
            match = re.match(r"^(--?[A-Za-z][A-Za-z-]*)(?:\s*=\s*|\s+)?(.*)$", line)
            option, value = (match.group(1), match.group(2).strip()) if match else (line, "")
            lowered = value.lower()
            if option in ("-i", "--index-url", "--extra-index-url", "-f", "--find-links"):
                if lowered.startswith("http://"):
                    audit.add("REQ020", rel, number, f"{option} {value}")
                elif option == "--extra-index-url":
                    audit.add("REQ022", rel, number, f"{option} {value}")
            elif option == "--trusted-host":
                audit.add("REQ021", rel, number, f"{option} {value}")
            elif option in ("-e", "--editable"):
                if VCS_PREFIX.match(value):
                    kind = classify_url(value)
                    audit.add("REQ011" if kind == "url_http" else "REQ030", rel, number, value)
                elif lowered.startswith("http://"):
                    audit.add("REQ011", rel, number, value)
            continue
        kind, subject, parsed = analyze_requirement(line)
        if not parsed:
            audit.unparsed_lines += 1
        elif kind:
            audit.add(REQ_RULES[kind], rel, number, subject)


# ------------------------------------------------------------------ package.json

def find_line(lines: list[str], needle: str, start: int = 0) -> int:
    for index in range(start, len(lines)):
        if needle in lines[index]:
            return index + 1
    return start + 1 if start < len(lines) else 1


def classify_npm(spec: str) -> str | None:
    value = spec.strip()
    if value.startswith("npm:"):
        alias = value[4:]
        value = alias.rsplit("@", 1)[1] if alias.rfind("@") > 0 else ""
    lower = value.lower()
    if lower.startswith(("workspace:", "catalog:", "portal:", "patch:")):
        return None
    if lower in ("", "*", "x", "x.x", "x.x.x", "latest", "next"):
        return "NPM001"
    if lower.startswith("http://") or lower.startswith("git+http://"):
        return "NPM010"
    if (lower.startswith(("git+", "git://", "github:", "gitlab:", "bitbucket:", "gist:"))
            or lower.endswith(".git") or ".git#" in lower
            or re.fullmatch(r"[a-z0-9][a-z0-9._-]*/[a-z0-9._-]+(?:#.*)?", lower)):
        ref = value.split("#", 1)[1] if "#" in value else ""
        ref = ref.split("semver:", 1)[0]
        return None if FULL_SHA.fullmatch(ref) else "NPM011"
    if lower.startswith("https://"):
        return "NPM012"
    if lower.startswith(("file:", "link:")) or value.startswith(("./", "../", "/", "~/")):
        return "NPM013"
    if re.fullmatch(r"=?v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?", value):
        return None
    return "NPM002"


def has_lockfile(directory: Path, root: Path) -> bool:
    current = directory
    while True:
        for name in LOCKFILES:
            try:
                if stat.S_ISREG(os.lstat(current / name).st_mode):
                    return True
            except OSError:
                pass
        if current == root or current.parent == current:
            return False
        current = current.parent


def scan_package_json(audit: Audit, rel: str, text: str, path: Path, root: Path) -> None:
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        audit.fail(rel, f"package.json is not valid JSON: {getattr(exc, 'msg', exc)}")
        return
    if not isinstance(data, dict):
        audit.fail(rel, "package.json is not a JSON object")
        return
    lines = text.splitlines()
    any_dependency = False
    for section in ("dependencies", "devDependencies", "optionalDependencies"):
        deps = data.get(section)
        if not isinstance(deps, dict):
            continue
        section_line = find_line(lines, f'"{section}"') - 1
        for name, spec in deps.items():
            any_dependency = True
            if not isinstance(spec, str):
                continue
            rule = classify_npm(spec)
            if rule:
                line = find_line(lines, json.dumps(name), section_line)
                audit.add(rule, rel, line, f"{name}@{spec}" if spec else f"{name} (empty)")
    if any_dependency and not has_lockfile(path.parent, root):
        audit.add("NPM020", rel, 1, path.name)


# -------------------------------------------------------------------- Dockerfile

def docker_instructions(text: str) -> Iterator[tuple[int, str, str]]:
    buffer, start = "", 0
    for number, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not buffer:
            if not stripped or stripped.startswith("#"):
                continue
            start = number
        elif stripped.startswith("#"):
            continue
        if stripped.endswith("\\"):
            buffer += stripped[:-1] + " "
            continue
        buffer += stripped
        parts = buffer.split(None, 1)
        buffer = ""
        if parts:
            yield start, parts[0].upper(), parts[1] if len(parts) > 1 else ""
    if buffer.strip():
        parts = buffer.split(None, 1)
        yield start, parts[0].upper(), parts[1] if len(parts) > 1 else ""


def image_kind(image: str) -> str:
    """Return 'digest', 'latest' (no tag or :latest) or 'tag'."""
    if "@" in image:
        return "digest"
    last = image.rsplit("/", 1)[-1]
    tag = last.split(":", 1)[1] if ":" in last else ""
    return "latest" if tag in ("", "latest") else "tag"


def scan_dockerfile(audit: Audit, rel: str, text: str) -> None:
    stages: set[str] = set()
    for number, instruction, args in docker_instructions(text):
        if instruction == "FROM":
            tokens = [t for t in args.split() if not t.startswith("--")]
            if not tokens:
                continue
            image = tokens[0]
            if len(tokens) >= 3 and tokens[1].lower() == "as":
                stages.add(tokens[2].lower())
            if image.lower() in stages or image.lower() == "scratch":
                continue
            if "$" in image:
                audit.add("DKR003", rel, number, image)
                continue
            kind = image_kind(image)
            if kind == "latest":
                audit.add("DKR001", rel, number, image)
            elif kind == "tag":
                audit.add("DKR002", rel, number, image)
        elif instruction == "ADD":
            checksum = re.search(r"(?:^|\s)--checksum=", args) is not None
            body = " ".join(t for t in args.split() if not t.startswith("--"))
            try:
                tokens = json.loads(body) if body.startswith("[") else body.split()
            except (ValueError, RecursionError):  # 3.11 raises RecursionError on deep nesting
                tokens = body.split()
            for source in [str(t) for t in tokens][:-1]:
                lower = source.lower()
                if lower.startswith("http://"):
                    audit.add("DKR011", rel, number, source)
                elif lower.startswith(("https://", "git@", "git://", "ssh://")) and not checksum:
                    audit.add("DKR010", rel, number, source)
        elif instruction == "RUN" and PIPE_TO_SHELL.search(args):
            audit.add("DKR020", rel, number, PIPE_TO_SHELL.search(args).group(0))


# --------------------------------------------------------------------- workflows

def strip_yaml_comment(line: str) -> str:
    quote = ""
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = ""
        elif char in ("'", '"'):
            quote = char
        elif char == "#" and (index == 0 or line[index - 1] in " \t"):
            return line[:index]
    return line


def scan_workflow(audit: Audit, rel: str, text: str) -> None:
    lines = [strip_yaml_comment(line) for line in text.splitlines()]
    trigger_line = 0
    head_lines = []
    for number, line in enumerate(lines, 1):
        if not trigger_line and PR_TARGET.search(line):
            trigger_line = number
        if HEAD_CHECKOUT.search(line) and (HEAD_EXPRESSION.search(line)
                                           or "gh pr checkout" in " ".join(line.split())):
            head_lines.append(number)
        match = WORKFLOW_USES.match(line)
        if not match:
            continue
        value = match.group(1).strip().strip("'\"").strip()
        if not value or value.startswith("./") or "${{" in value:
            continue
        if value.lower().startswith("docker://"):
            kind = image_kind(value[9:])
            if kind == "latest":
                audit.add("GHA010", rel, number, value)
            elif kind == "tag":
                audit.add("GHA011", rel, number, value)
            continue
        if "@" not in value:
            audit.add("GHA004", rel, number, value)
            continue
        ref = value.rsplit("@", 1)[1]
        if FULL_SHA.fullmatch(ref):
            continue
        if VERSION_TAG.fullmatch(ref):
            audit.add("GHA002", rel, number, value)
        elif SHORT_SHA.fullmatch(ref):
            audit.add("GHA003", rel, number, value)
        else:
            audit.add("GHA001", rel, number, value)
    if trigger_line:
        if head_lines:
            for number in head_lines:
                audit.add("GHA020", rel, number, lines[number - 1].strip())
        else:
            audit.add("GHA021", rel, trigger_line, "pull_request_target")


# --------------------------------------------------------------------- pyproject

def _pyproject_line(lines: list[str], needle: str) -> int:
    for quote in ('"', "'"):
        quoted = f"{quote}{needle}{quote}"
        for index, line in enumerate(lines):
            if quoted in line:
                return index + 1
    return 1


def scan_pyproject(audit: Audit, rel: str, text: str) -> None:
    if tomllib is None:
        audit.pyproject_skipped.append(rel)
        return
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as exc:
        audit.fail(rel, f"pyproject.toml is not valid TOML: {exc}")
        return
    audit.scanned["pyproject"] += 1
    lines = text.splitlines()
    requirements: list[str] = []
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    if isinstance(project.get("dependencies"), list):
        requirements += project["dependencies"]
    optional = project.get("optional-dependencies")
    if isinstance(optional, dict):
        for group in optional.values():
            if isinstance(group, list):
                requirements += group
    groups = data.get("dependency-groups")
    if isinstance(groups, dict):
        for group in groups.values():
            if isinstance(group, list):
                requirements += [item for item in group if isinstance(item, str)]
    for requirement in requirements:
        if not isinstance(requirement, str):
            continue
        kind, subject, parsed = analyze_requirement(requirement)
        if not parsed:
            audit.unparsed_lines += 1
        elif kind in PYP_RULES:
            audit.add(PYP_RULES[kind], rel, _pyproject_line(lines, requirement), subject)
    scan_poetry(audit, rel, data, lines)


def scan_poetry(audit: Audit, rel: str, data: dict[str, Any], lines: list[str]) -> None:
    tool = data.get("tool")
    poetry = tool.get("poetry") if isinstance(tool, dict) else None
    if not isinstance(poetry, dict):
        return
    tables = [poetry.get("dependencies"), poetry.get("dev-dependencies")]
    group = poetry.get("group")
    if isinstance(group, dict):
        tables += [g.get("dependencies") for g in group.values() if isinstance(g, dict)]
    for table in tables:
        if not isinstance(table, dict):
            continue
        for name, spec in table.items():
            if name.lower() == "python":
                continue
            line = next((i + 1 for i, text in enumerate(lines)
                         if re.match(rf"\s*[\"']?{re.escape(name)}[\"']?\s*=", text)), 1)
            if isinstance(spec, dict):
                if "git" in spec:
                    url = str(spec["git"])
                    if url.lower().startswith("http://"):
                        audit.add("PYP011", rel, line, f"{name} (git {url})")
                    elif not FULL_SHA.fullmatch(str(spec.get("rev", ""))):
                        audit.add("PYP010", rel, line, f"{name} (git {url})")
                    continue
                if "url" in spec:
                    url = str(spec["url"])
                    rule = "PYP011" if url.lower().startswith("http://") else None
                    if rule:
                        audit.add(rule, rel, line, f"{name} ({url})")
                    continue
                if "path" in spec:
                    continue
                spec = spec.get("version", "")
            if not isinstance(spec, str):
                continue
            value = spec.strip()
            if value in ("", "*"):
                audit.add("PYP001", rel, line, name)
            elif not re.fullmatch(r"(?:==)?\s*\d+(?:\.\d+)*(?:[a-zA-Z0-9.+-]*)", value):
                audit.add("PYP002", rel, line, f"{name} {value}")


# ------------------------------------------------------------------------- driver

def file_kind(path: Path) -> str | None:
    name = path.name
    lower = name.lower()
    if lower.endswith(".txt") and (lower.startswith(("requirements", "constraints"))
                                   or path.parent.name.lower() == "requirements"):
        return "requirements"
    if name == "package.json":
        return "package_json"
    if lower.startswith(("dockerfile", "containerfile")) or lower.endswith(".dockerfile"):
        return "dockerfile"
    if (lower.endswith((".yml", ".yaml")) and path.parent.name == "workflows"
            and path.parent.parent.name == ".github"):
        return "workflow"
    if name == "pyproject.toml":
        return "pyproject"
    return None


def audit_path(target: str, max_files: int = DEFAULT_MAX_FILES) -> dict[str, Any]:
    base = Path(target).expanduser()
    stats = WalkStats()
    audit = Audit()
    root = Path(os.path.abspath(base))
    if not base.is_symlink() and base.is_file():
        root = root.parent
    for entry in walk(base, max_files=max_files, max_bytes_per_file=MAX_FILE_BYTES,
                      skip_dirs=SKIP_DIRS, stats=stats):
        absolute = Path(os.path.abspath(entry.path))
        kind = file_kind(absolute)
        if kind is None:
            continue
        try:
            text = read_text_limited(entry.path, MAX_FILE_BYTES)
        except (OSError, ValueError) as exc:
            audit.fail(entry.relative, f"cannot read file: {getattr(exc, 'strerror', None) or exc}")
            continue
        if kind == "pyproject":
            scan_pyproject(audit, entry.relative, text)
            continue
        audit.scanned[kind] += 1
        if kind == "requirements":
            scan_requirements(audit, entry.relative, text)
        elif kind == "package_json":
            scan_package_json(audit, entry.relative, text, absolute, root)
        elif kind == "dockerfile":
            scan_dockerfile(audit, entry.relative, text)
        else:
            scan_workflow(audit, entry.relative, text)
    return build_report(target, max_files, stats, audit)


def build_report(target: str, max_files: int, stats: WalkStats, audit: Audit) -> dict[str, Any]:
    findings = sorted((f.as_dict() for f in audit.findings),
                      key=lambda f: (-RANK[f["severity"]], f["file"], f["line"], f["rule"],
                                     f["subject"]))
    complete = not (stats.truncated or stats.skipped_large or stats.unreadable
                    or audit.errors or audit.pyproject_skipped)
    notes = []
    if audit.pyproject_skipped:
        notes.append("pyproject.toml parsing skipped: tomllib requires Python 3.11 or newer.")
    return {
        "schema": REPORT_SCHEMA,
        "target": sanitize(target),
        "offline": True,
        "complete": complete,
        "files_scanned": dict(audit.scanned),
        "walk": stats.as_dict(),
        "limits": {"max_files": max_files, "max_bytes_per_file": MAX_FILE_BYTES,
                   "max_findings": MAX_FINDINGS},
        "summary": {"findings": audit.total, "by_severity": dict(audit.counts),
                    "fails_threshold": audit.counts["high"] + audit.counts["medium"] > 0},
        "findings": findings,
        "findings_truncated": audit.total > len(audit.findings),
        "pyproject_skipped": audit.pyproject_skipped[:MAX_LISTED],
        "pyproject_skipped_count": len(audit.pyproject_skipped),
        "errors": audit.errors[:MAX_LISTED],
        "error_count": len(audit.errors),
        "unparsed_lines": audit.unparsed_lines,
        "notes": notes,
    }


def render_text(report: dict[str, Any]) -> list[str]:
    scanned = report["files_scanned"]
    counts = report["summary"]["by_severity"]
    walk_info = report["walk"]
    out = ["MFORCE / DEPENDENCY PIN AUDIT - OFFLINE (no registry lookups)",
           f"Target: {report['target']}",
           "Scanned: " + ", ".join(f"{scanned[k]} {k}" for k in sorted(scanned))
           + f" ({walk_info['files']} files walked, limit {report['limits']['max_files']})",
           f"Findings: {report['summary']['findings']} ("
           + ", ".join(f"{s} {counts[s]}" for s in SEVERITIES) + ")"]
    if report["findings"]:
        out.append("")
        out += render_table(["SEVERITY", "RULE", "LOCATION", "SUBJECT", "ISSUE"],
                            [[f["severity"], f["rule"], f"{f['file']}:{f['line']}",
                              f["subject"], f["message"]] for f in report["findings"]],
                            max_col_width=70)
        out += ["", "Fix hints:"]
        for rule in sorted({f["rule"] for f in report["findings"]}):
            out.append(f"  {rule}  {RULES[rule][2]}")
    if report["findings_truncated"]:
        out.append(f"WARNING: only the {report['limits']['max_findings']} highest-severity "
                   "findings are listed; the counts above include all of them.")
    if walk_info["truncated"]:
        out.append(f"WARNING: the walk stopped at the file limit "
                   f"({report['limits']['max_files']}); raise --max-files or scan a smaller "
                   "folder. Files after the limit were NOT checked.")
    if walk_info["skipped_large"]:
        out.append(f"WARNING: {walk_info['skipped_large']} file(s) over 1 MiB were skipped.")
    if walk_info["unreadable"]:
        out.append(f"WARNING: {walk_info['unreadable']} entries could not be read.")
    if walk_info["skipped_symlinks"]:
        out.append(f"Note: {walk_info['skipped_symlinks']} symlink(s) were not followed.")
    for note in report["notes"]:
        out.append(f"WARNING: {note}")
    for name in report["pyproject_skipped"]:
        out.append(f"  skipped: {name}")
    if report["error_count"]:
        out.append(f"WARNING: {report['error_count']} file(s) could not be parsed:")
        out += [f"  {e['file']}: {e['message']}" for e in report["errors"]]
    if report["unparsed_lines"]:
        out.append(f"Note: {report['unparsed_lines']} requirement line(s) were not understood "
                   "and were not checked.")
    if not report["complete"]:
        out.append("Coverage is incomplete; see the warnings above.")
    out.append("Exit status 1 means at least one high or medium finding.")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = build_parser(
        "Offline review of dependency pinning (requirements, package.json, Dockerfile, "
        "GitHub workflows, pyproject.toml). Never contacts a registry.",
        epilog="Exit code 1 means at least one finding of severity medium or high.",
        prog="dependency_audit.py")

    def usage_error(message: str):
        parser.print_usage(sys.stderr)
        raise SystemExit(error(message))

    parser.error = usage_error  # type: ignore[method-assign]
    parser.add_argument("path", help="local project directory or single file")
    parser.add_argument("--max-files", type=bounded_int(1, MAX_FILES_LIMIT),
                        default=DEFAULT_MAX_FILES,
                        help=f"stop walking after this many files (1..{MAX_FILES_LIMIT}, "
                             f"default {DEFAULT_MAX_FILES})")
    args = parser.parse_args(argv)
    try:
        report = audit_path(args.path, args.max_files)
    except ValueError as exc:
        return error(exc)
    except OSError as exc:
        return error(f"cannot scan {args.path}: {exc.strerror or exc}")
    emit(report, args.format, render_text)
    return EXIT_ISSUES if report["summary"]["fails_threshold"] else EXIT_OK


if __name__ == "__main__":
    run_main(main)
