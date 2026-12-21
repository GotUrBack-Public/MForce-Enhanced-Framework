#!/usr/bin/env python3
"""Offline, bounded local secret-pattern review. Never prints secret values.

Exit codes: 0 no matches and complete coverage; 1 possible matches found;
2 scan refused or failed (missing path, symlink, more than 250 files);
3 no matches, but coverage was incomplete (files over 1 MiB were skipped or
unreadable) — a clean result must not be assumed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

RULES = {
    # RSA, EC, DSA, OPENSSH, ENCRYPTED, PGP and bare PKCS#8 private-key blocks.
    "private_key_marker": re.compile(
        rb"-----BEGIN (?:[A-Z0-9]+ ){0,3}PRIVATE KEY(?: BLOCK)?-----"),
    "github_token": re.compile(rb"\b(?:ghp_|gho_|ghu_|ghs_|ghr_)[A-Za-z0-9]{20,}\b"),
    "github_fine_grained_token": re.compile(rb"\bgithub_pat_[A-Za-z0-9_]{22,}\b"),
    "aws_access_key_id": re.compile(rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "generic_credential_assignment": re.compile(
        rb"(?i)\b(?:password|passwd|api[_-]?key|secret[_-]?key)\s*[:=]\s*['\"]?[^\s'\"]{8,}"),
}
SKIP = frozenset({".git", ".venv", "node_modules", "__pycache__", ".tox"})
MAX_FILES = 250
MAX_FILE_SIZE = 1024 * 1024
MAX_FINDINGS = 100
EXIT_CLEAN = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2
EXIT_INCOMPLETE = 3


def collect(root: Path):
    if root.is_symlink() or not root.exists():
        raise ValueError("Target must exist and must not be a symlink")
    if root.is_file():
        return [root], root.parent
    if root.is_dir():
        paths = sorted((p for p in root.rglob("*")
                        if p.is_file() and not p.is_symlink()
                        and not any(part in SKIP for part in p.relative_to(root).parts)),
                       key=lambda p: str(p))
        return paths, root
    raise ValueError("Target must be a regular file or directory")


def scan(root: Path):
    paths, base = collect(root)
    if len(paths) > MAX_FILES:
        # Refuse rather than silently reviewing only part of the tree.
        raise ValueError(f"Too many files: {len(paths)} found, maximum {MAX_FILES}; "
                         "scan a smaller folder")
    findings = []
    checked = 0
    skipped_large = []
    unreadable = []
    for path in paths:
        relative = str(path.relative_to(base))
        try:
            if path.stat().st_size > MAX_FILE_SIZE:
                skipped_large.append(relative)
                continue
            with path.open("rb") as handle:
                checked += 1
                for number, line in enumerate(handle, 1):
                    for rule, pattern in RULES.items():
                        if pattern.search(line):
                            findings.append({"file": relative, "line": number, "rule": rule})
                            if len(findings) >= MAX_FINDINGS:
                                return report(checked, skipped_large, unreadable, findings, True)
        except OSError:
            unreadable.append(relative)
    return report(checked, skipped_large, unreadable, findings, False)


def report(checked, skipped_large, unreadable, findings, truncated):
    return {"checked_files": checked, "skipped_large": len(skipped_large),
            "skipped_large_files": skipped_large[:20], "unreadable": len(unreadable),
            "unreadable_files": unreadable[:20], "findings": findings,
            "truncated": truncated, "max_findings": MAX_FINDINGS,
            "complete": not (skipped_large or unreadable or truncated)}


def exit_code(result):
    if result["findings"]:
        return EXIT_FINDINGS
    if result["skipped_large"] or result["unreadable"]:
        return EXIT_INCOMPLETE
    return EXIT_CLEAN


def print_text(result):
    print("MFORCE / LOCAL SECRET PATTERN AUDIT — OFFLINE")
    print(f"Checked {result['checked_files']} files; {len(result['findings'])} pattern matches")
    for item in result["findings"]:
        print(f"{item['file']}:{item['line']}: {item['rule']}")
    if result["truncated"]:
        print(f"WARNING: stopped after {result['max_findings']} matches; "
              "further matches were not reported.")
    if result["skipped_large"]:
        print(f"WARNING: {result['skipped_large']} file(s) over 1 MiB were skipped and NOT scanned:")
        for name in result["skipped_large_files"]:
            print(f"  skipped: {name}")
    if result["unreadable"]:
        print(f"WARNING: {result['unreadable']} file(s) could not be read and were NOT scanned:")
        for name in result["unreadable_files"]:
            print(f"  unreadable: {name}")
    if result["skipped_large"] or result["unreadable"]:
        print("Coverage is incomplete; a clean result for the skipped files cannot be assumed.")
    elif result["truncated"]:
        print("Coverage is incomplete; further unreported matches may exist.")
    print("Potential matches need manual review. Secret values are never printed.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="Local file or folder; no network access")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    # Path("") would silently select the working directory.
    if not args.path:
        parser.error("path must not be empty")
    try:
        result = scan(Path(args.path).expanduser())
    except (ValueError, OSError) as exc:
        print(f"Local audit stopped: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print_text(result)
    return exit_code(result)


if __name__ == "__main__":
    raise SystemExit(main())
