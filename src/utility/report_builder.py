#!/usr/bin/env python3
"""Build a readable report from saved JSON output of MForce modules.

Reads 1 to 50 JSON files (at most 5 MiB each) or "-" for standard input and
renders them as Markdown (default), self-contained HTML, plain text or a
normalized JSON bundle. Works offline only: nothing is fetched or sent.

Rendering is generic: the scalar values of an object become a key/value
table, lists become tables with a bounded number of rows, nested objects
become subsections. Every limit that shortens the output is stated in the
report itself. ``--redact`` masks e-mail addresses, IPv4/IPv6 addresses and
long hexadecimal or base64-like token strings (best effort, heuristic).
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import datetime as dt
import html
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import stat
import string
import sys
import tempfile
from typing import Any, BinaryIO

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.mforce.toolkit import (EXIT_ERROR, EXIT_OK, bounded_int, error,  # noqa: E402
                                open_regular_file, read_text_limited, render_table,
                                sanitize, to_json,
                                run_main)

MAX_INPUTS = 50
MAX_INPUT_BYTES = 5 * 1024 * 1024
MAX_NESTING = 200
DEFAULT_MAX_ROWS = 100
MAX_ROWS_LIMIT = 5000
MAX_CELL_CHARS = 500
TEXT_CELL_CHARS = 80
MAX_COLUMNS = 20
MAX_DEPTH = 6
MAX_TITLE_CHARS = 200
MAX_TEMPLATE_BYTES = 64 * 1024
DEFAULT_TITLE = "MForce Report"
FORMATS = ("markdown", "html", "text", "json")
BUNDLE_SCHEMA = "mforce.report-bundle/1"
TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "report.html"
EXIT_CODES = "Exit codes: 0 = report built; 2 = bad input, usage error or write refused."
STDIN_NAME = "<stdin>"


class InputError(Exception):
    """Bad input or a refused write; reported as ``Error: ...`` with exit code 2."""


# --------------------------------------------------------------------------- input

def _reject_constant(name: str) -> Any:
    raise ValueError(f"non-standard JSON constant {name} is not allowed")


def _check_nesting(value: Any, limit: int = MAX_NESTING) -> None:
    stack = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, (dict, list)):
            if depth > limit:
                raise InputError(f"JSON nesting is deeper than {limit} levels")
            children = item.values() if isinstance(item, dict) else item
            stack.extend((child, depth + 1) for child in children
                         if isinstance(child, (dict, list)))


def _read_limited(handle: BinaryIO, label: str, max_bytes: int) -> bytes:
    data = handle.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise InputError(f"{label} is larger than the input limit of {max_bytes} bytes")
    return data


def load_source(name: str, stdin: BinaryIO | None, max_bytes: int | None = None
                ) -> dict[str, Any]:
    """Read and parse one input; return ``{"name", "bytes", "data"}``."""
    max_bytes = MAX_INPUT_BYTES if max_bytes is None else max_bytes
    if name == "-":
        label = STDIN_NAME
        if stdin is None:
            raise InputError("standard input is not available")
        raw = _read_limited(stdin, label, max_bytes)
    else:
        label = Path(name).name or name
        try:
            with open_regular_file(name) as handle:
                raw = _read_limited(handle, label, max_bytes)
        except FileNotFoundError:
            raise InputError(f"input file does not exist: {name}") from None
        except ValueError as exc:
            raise InputError(str(exc)) from None
        except OSError as exc:
            raise InputError(f"cannot read {name}: {exc.strerror or exc}") from None
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InputError(f"{label} is not valid UTF-8") from None
    if not text.strip():
        raise InputError(f"{label} is empty")
    try:
        data = json.loads(text, parse_constant=_reject_constant)
    except json.JSONDecodeError as exc:
        raise InputError(f"{label} is not valid JSON (line {exc.lineno}, "
                         f"column {exc.colno}: {exc.msg})") from None
    except RecursionError:
        raise InputError(f"{label}: JSON nesting is too deep") from None
    except ValueError as exc:
        raise InputError(f"{label}: {exc}") from None
    try:
        _check_nesting(data)
    except InputError as exc:
        raise InputError(f"{label}: {exc}") from None
    return {"name": label, "bytes": len(raw), "data": data}


# ----------------------------------------------------------------------- redaction

_EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*"
                    r"[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*"
                    r"\.[A-Za-z]{2,}(?![A-Za-z0-9-])")
_IPV6_CANDIDATE = re.compile(r"(?<![0-9A-Za-z:.])(?:[0-9A-Fa-f]{0,4}:){2,7}"
                             r"(?:[0-9A-Fa-f]{0,4}|(?:\d{1,3}\.){3}\d{1,3})"
                             r"(?:%[0-9A-Za-z_-]+)?(?![0-9A-Za-z:.])")
_IPV4 = re.compile(r"(?<![0-9.])(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}"
                   r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![0-9]|\.\d)")
_HEX = re.compile(r"(?<![0-9A-Za-z])(?:0x)?[0-9A-Fa-f]{32,}(?![0-9A-Za-z])")
_TOKEN = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{32,}={0,2}(?![A-Za-z0-9+/_=-])")
REDACTION_KINDS = ("email", "hex", "ipv4", "ipv6", "token")


def _entropy(text: str) -> float:
    counts: dict[str, int] = {}
    for char in text:
        counts[char] = counts.get(char, 0) + 1
    total = len(text)
    return -sum(n / total * math.log2(n / total) for n in counts.values())


def looks_like_token(candidate: str) -> bool:
    """Heuristic for base64/URL-safe secrets: long, mixed, high-entropy strings."""
    body = candidate.rstrip("=")
    if len(body) < 32 or not re.search(r"\d", body) or not re.search(r"[A-Za-z]", body):
        return False
    mixed_case = bool(re.search(r"[a-z]", body) and re.search(r"[A-Z]", body))
    if "/" in body:
        # Paths contain "/" too: demand base64-like case mixing and entropy.
        return mixed_case and _entropy(body) >= 4.3
    return _entropy(body) >= (3.6 if mixed_case else 3.9)


@dataclass
class Redactor:
    """Masks personal data and token-like strings; keeps per-kind counts only."""

    enabled: bool = False
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(REDACTION_KINDS, 0))

    def _mask(self, kind: str) -> str:
        self.counts[kind] += 1
        return f"[redacted-{kind}]"

    def _ipv6(self, match: re.Match[str]) -> str:
        text = match.group(0)
        address = text.split("%", 1)[0]
        if not re.search(r"[0-9A-Fa-f]", address):
            return text
        try:
            ipaddress.IPv6Address(address)
        except ValueError:
            return text
        return self._mask("ipv6")

    def _token(self, match: re.Match[str]) -> str:
        text = match.group(0)
        return self._mask("token") if looks_like_token(text) else text

    def text(self, value: str) -> str:
        if not self.enabled:
            return value
        value = _EMAIL.sub(lambda m: self._mask("email"), value)
        value = _IPV6_CANDIDATE.sub(self._ipv6, value)
        value = _IPV4.sub(lambda m: self._mask("ipv4"), value)
        value = _HEX.sub(lambda m: self._mask("hex"), value)
        return _TOKEN.sub(self._token, value)

    def tree(self, value: Any) -> Any:
        """Return a copy of ``value`` with every string key and value redacted."""
        if not self.enabled:
            return value
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.tree(item) for item in value]
        if isinstance(value, dict):
            result: dict[str, Any] = {}
            for key, item in value.items():
                new_key = self.text(key)
                while new_key in result:      # two keys masked to the same text
                    new_key += "'"
                result[new_key] = self.tree(item)
            return result
        return value


# ------------------------------------------------------------------ document model

def is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def scalar_text(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(", ", ": "))


@dataclass
class Block:
    kind: str                              # "heading" | "table" | "note"
    text: str = ""
    level: int = 2
    columns: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)


@dataclass
class Builder:
    """Turns parsed JSON into a bounded, format-neutral list of blocks."""

    max_rows: int = DEFAULT_MAX_ROWS
    blocks: list[Block] = field(default_factory=list)
    truncated_cells: int = 0
    omitted_rows: int = 0
    omitted_columns: int = 0
    depth_limited: int = 0

    def cell(self, value: Any) -> str:
        text = scalar_text(value)
        if len(text) > MAX_CELL_CHARS:
            self.truncated_cells += 1
            text = text[:MAX_CELL_CHARS - 3] + "..."
        return text

    def note(self, text: str) -> None:
        self.blocks.append(Block("note", text=text))

    def heading(self, text: str, level: int) -> None:
        self.blocks.append(Block("heading", text=text, level=min(level, 6)))

    def table(self, columns: list[str], rows: list[list[str]]) -> None:
        self.blocks.append(Block("table", columns=columns, rows=rows))

    def _limit(self, total: int, what: str) -> int:
        if total <= self.max_rows:
            return total
        omitted = total - self.max_rows
        self.omitted_rows += omitted
        self.note(f"Showing the first {self.max_rows} of {total} {what}; {omitted} omitted "
                  "(raise --max-rows or use --format json for everything).")
        return self.max_rows

    def source(self, index: int, name: str, data: Any) -> None:
        self.heading(f"{index}. {name}", 2)
        self.value(data, [], 2)

    def value(self, data: Any, path: list[str], level: int) -> None:
        if isinstance(data, dict):
            self.mapping(data, path, level)
        elif isinstance(data, list):
            self.sequence(data, path, level)
        else:
            self.table(["Key", "Value"], [["value", self.cell(data)]])

    def mapping(self, data: dict[str, Any], path: list[str], level: int) -> None:
        if not data:
            self.note("(empty object)")
            return
        flat = [(k, v) for k, v in data.items() if is_scalar(v) or v == [] or v == {}]
        nested = [(k, v) for k, v in data.items() if not (is_scalar(v) or v == [] or v == {})]
        if level - 2 >= MAX_DEPTH and nested:
            self.depth_limited += len(nested)
            self.note(f"Nesting deeper than {MAX_DEPTH} levels is shown as compact JSON.")
            flat, nested = flat + nested, []
        if flat:
            shown = self._limit(len(flat), "keys")
            self.table(["Key", "Value"],
                       [[self.cell(k), self.cell(v)] for k, v in flat[:shown]])
        shown = self._limit(len(nested), "nested sections") if nested else 0
        for key, item in nested[:shown]:
            child = path + [key]
            self.heading(".".join(child), level + 1)
            self.value(item, child, level + 1)

    def sequence(self, data: list[Any], path: list[str], level: int) -> None:
        if not data:
            self.note("(empty list)")
            return
        shown = self._limit(len(data), "rows")
        items = data[:shown]
        if all(isinstance(item, dict) for item in items):
            columns: list[str] = []
            seen: set[str] = set()
            for item in items:
                for key in item:
                    if key not in seen:
                        seen.add(key)
                        columns.append(key)
            if len(columns) > MAX_COLUMNS:
                extra = len(columns) - MAX_COLUMNS
                self.omitted_columns += extra
                self.note(f"Showing {MAX_COLUMNS} of {len(columns)} columns; {extra} omitted "
                          "(use --format json for everything).")
                columns = columns[:MAX_COLUMNS]
            rows = [[self.cell(item[c]) if c in item else "" for c in columns] for item in items]
            self.table([self.cell(c) for c in columns], rows)
        else:
            self.table(["#", "Value"],
                       [[str(number), self.cell(item)] for number, item in enumerate(items, 1)])


# ----------------------------------------------------------------------- rendering

_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|~&#])")
_MD_ORDERED = re.compile(r"^(\d+)([.)])")


def md_escape(text: str, cell: bool = False) -> str:
    """Escape text for Markdown.

    Backslash-escapes the characters that start emphasis, code, links, raw HTML,
    entities, headings and table cells. Outside tables a leading ``-``, ``+``,
    ``=`` or ``1.`` is escaped so it cannot start a list or heading underline.
    In table cells newlines become ``<br>``; elsewhere they are shown as ``\\x0a``.
    """
    value = _MD_SPECIAL.sub(r"\\\1", sanitize(text, allow_newlines=cell))
    if cell:
        return value.replace("\n", "<br>")
    if value[:1] in ("-", "+", "="):
        return "\\" + value
    return _MD_ORDERED.sub(r"\1\\\2", value)


def html_escape(text: str, multiline: bool = False) -> str:
    value = html.escape(sanitize(text, allow_newlines=multiline), quote=True)
    return value.replace("\n", "<br>") if multiline else value


def _limits_line(max_rows: int) -> str:
    return (f"Limits: up to {max_rows} rows per table, {MAX_COLUMNS} columns, cells up to "
            f"{MAX_CELL_CHARS} characters, nesting shown to depth {MAX_DEPTH}.")


def summary_notes(builder: Builder, redactor: Redactor, max_rows: int) -> list[str]:
    notes = [_limits_line(max_rows)]
    shortened = []
    if builder.omitted_rows:
        shortened.append(f"{builder.omitted_rows} rows/keys omitted")
    if builder.omitted_columns:
        shortened.append(f"{builder.omitted_columns} columns omitted")
    if builder.truncated_cells:
        shortened.append(f"{builder.truncated_cells} long values shortened")
    if builder.depth_limited:
        shortened.append(f"{builder.depth_limited} deep values shown as compact JSON")
    notes.append("Output shortened: " + ", ".join(shortened) + "." if shortened
                 else "Output complete: nothing was omitted or shortened.")
    if redactor.enabled:
        parts = [f"{kind} {redactor.counts[kind]}" for kind in REDACTION_KINDS]
        notes.append("Redaction on (best effort, review before sharing): " + ", ".join(parts)
                     + ".")
    else:
        notes.append("Redaction off: values are shown as found in the inputs.")
    return notes


def render_markdown(title: str, generated: str, sources: list[dict[str, Any]],
                    builder: Builder, notes: list[str]) -> str:
    out = [f"# {md_escape(title)}", "", f"Generated: {generated} (UTC)", "", "Sources:", ""]
    out += [f"- {md_escape(f'{i}. ' + s['name'])} ({s['bytes']} bytes)"
            for i, s in enumerate(sources, 1)]
    out.append("")
    out += [f"> {md_escape(n)}" for n in notes]
    for block in builder.blocks:
        out.append("")
        if block.kind == "heading":
            out.append("#" * block.level + " " + md_escape(block.text))
        elif block.kind == "note":
            out.append(f"*{md_escape(block.text)}*")
        else:
            out.append("| " + " | ".join(md_escape(c, True) for c in block.columns) + " |")
            out.append("|" + "|".join(" --- " for _ in block.columns) + "|")
            for row in block.rows:
                out.append("| " + " | ".join(md_escape(c, True) for c in row) + " |")
    return "\n".join(out) + "\n"


def render_html(template: str, title: str, generated: str, sources: list[dict[str, Any]],
                builder: Builder, notes: list[str]) -> str:
    source_items = "\n".join(
        f"<li>{html_escape(s['name'])} <span class=\"bytes\">({s['bytes']} bytes)</span></li>"
        for s in sources)
    note_items = "\n".join(f"<p class=\"note\">{html_escape(n)}</p>" for n in notes)
    body: list[str] = []
    for block in builder.blocks:
        if block.kind == "heading":
            body.append(f"<h{block.level}>{html_escape(block.text)}</h{block.level}>")
        elif block.kind == "note":
            body.append(f"<p class=\"note\">{html_escape(block.text)}</p>")
        else:
            head = "".join(f"<th>{html_escape(c, True)}</th>" for c in block.columns)
            rows = "\n".join("<tr>" + "".join(f"<td>{html_escape(c, True)}</td>" for c in row)
                             + "</tr>" for row in block.rows)
            body.append(f"<table>\n<thead><tr>{head}</tr></thead>\n<tbody>\n{rows}\n"
                        "</tbody>\n</table>")
    return string.Template(template).substitute(
        title=html_escape(title), generated_at=html_escape(generated),
        sources=f"<ol class=\"sources\">\n{source_items}\n</ol>", notes=note_items,
        body="\n".join(body))


def render_text(title: str, generated: str, sources: list[dict[str, Any]],
                builder: Builder, notes: list[str]) -> str:
    safe_title = sanitize(title)
    out = [safe_title, "=" * len(safe_title), f"Generated: {generated} (UTC)", "Sources:"]
    out += [f"  {i}. {sanitize(s['name'])} ({s['bytes']} bytes)" for i, s in enumerate(sources, 1)]
    out += notes
    long_cells = any(len(c) > TEXT_CELL_CHARS for b in builder.blocks if b.kind == "table"
                     for row in b.rows for c in row)
    if long_cells:
        out.append(f"Text tables shorten cells to {TEXT_CELL_CHARS} characters; "
                   "use --format markdown, html or json for full values.")
    for block in builder.blocks:
        if block.kind == "heading":
            text = sanitize(block.text)
            out += ["", text, ("=" if block.level == 2 else "-") * len(text)]
        elif block.kind == "note":
            out.append(f"Note: {sanitize(block.text)}")
        else:
            out += render_table(block.columns, block.rows, max_col_width=TEXT_CELL_CHARS)
    return "\n".join(sanitize(line) for line in out) + "\n"


def build_bundle(title: str, generated: str, sources: list[dict[str, Any]],
                 redactor: Redactor) -> dict[str, Any]:
    return {
        "schema": BUNDLE_SCHEMA,
        "title": title,
        "generated_at": generated,
        "offline": True,
        "redacted": redactor.enabled,
        "redactions": dict(redactor.counts),
        "limits": {"max_inputs": MAX_INPUTS, "max_input_bytes": MAX_INPUT_BYTES},
        "sources": [{"index": i, "name": s["name"], "bytes": s["bytes"], "data": s["data"]}
                    for i, s in enumerate(sources, 1)],
    }


# -------------------------------------------------------------------- output & CLI

def generation_time(environ: dict[str, str] | os._Environ[str]) -> str:
    """UTC timestamp; ``SOURCE_DATE_EPOCH`` makes it reproducible."""
    epoch = environ.get("SOURCE_DATE_EPOCH")
    if epoch is not None and epoch != "":
        if not re.fullmatch(r"[0-9]{1,12}", epoch):
            raise InputError("SOURCE_DATE_EPOCH must be a whole number of seconds")
        moment = dt.datetime.fromtimestamp(int(epoch), tz=dt.timezone.utc)
    else:
        moment = dt.datetime.now(dt.timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_all(descriptor: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(descriptor, view)
        view = view[written:]


def write_output(target: str, content: str, force: bool) -> int:
    """Write ``content`` to ``target`` with mode 0600; refuse to overwrite without force.

    Lone UTF-16 surrogates (for example from a ``\\ud800`` JSON escape in an
    input file) cannot be encoded as UTF-8; they are written as visible
    ``\\udXXX`` escapes, the same way standard output shows them.
    """
    path = Path(target)
    data = content.encode("utf-8", errors="backslashreplace")
    parent = path.parent if str(path.parent) else Path(".")
    if not path.name or not parent.is_dir():
        raise InputError(f"output directory does not exist: {parent}")
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        info = None
    except OSError as exc:
        raise InputError(f"cannot inspect output path {target}: {exc.strerror}") from None
    if info is not None:
        if not force:
            raise InputError(f"output file already exists: {target} (use --force to overwrite)")
        if stat.S_ISLNK(info.st_mode):
            raise InputError(f"refusing to overwrite a symlink: {target}")
        if not stat.S_ISREG(info.st_mode):
            raise InputError(f"output path is not a regular file: {target}")
        try:
            descriptor, temp_name = tempfile.mkstemp(dir=parent, prefix=f".{path.name}.",
                                                     suffix=".tmp")
        except OSError as exc:
            raise InputError(f"cannot write to {parent}: {exc.strerror}") from None
        try:
            try:
                _write_all(descriptor, data)
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            os.replace(temp_name, path)
        except OSError as exc:
            Path(temp_name).unlink(missing_ok=True)
            raise InputError(f"cannot write {target}: {exc.strerror}") from None
        return len(data)
    flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
             | getattr(os, "O_CLOEXEC", 0))
    try:
        descriptor = os.open(path, flags, 0o600)
    except FileExistsError:
        raise InputError(f"output file already exists: {target} (use --force to overwrite)"
                         ) from None
    except OSError as exc:
        raise InputError(f"cannot create {target}: {exc.strerror}") from None
    try:
        try:
            _write_all(descriptor, data)
        finally:
            os.close(descriptor)
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise InputError(f"cannot write {target}: {exc.strerror}") from None
    return len(data)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # type: ignore[override]
        self.print_usage(sys.stderr)
        raise SystemExit(error(message))


def build_arg_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="report_builder.py", description=__doc__,
                     epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", nargs="+", metavar="INPUT",
                        help=f"JSON file saved from an MForce module's --json output, or - "
                             f"for standard input (1..{MAX_INPUTS} inputs, "
                             f"{MAX_INPUT_BYTES // (1024 * 1024)} MiB each)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--format", choices=FORMATS, default=None,
                       help="output format (default: markdown)")
    group.add_argument("--json", action="store_const", const="json", dest="format",
                       help="alias for --format json")
    parser.add_argument("--title", default=DEFAULT_TITLE,
                        help=f"report title (default: {DEFAULT_TITLE!r}, "
                             f"at most {MAX_TITLE_CHARS} characters)")
    parser.add_argument("--output", metavar="FILE",
                        help="write the report to FILE (mode 0600) instead of standard output")
    parser.add_argument("--force", action="store_true",
                        help="allow --output to replace an existing regular file")
    parser.add_argument("--redact", action="store_true",
                        help="mask e-mail addresses, IPv4/IPv6 addresses and long hex/base64 "
                             "token-like strings")
    parser.add_argument("--max-rows", type=bounded_int(1, MAX_ROWS_LIMIT),
                        default=DEFAULT_MAX_ROWS,
                        help=f"rows per table (1..{MAX_ROWS_LIMIT}, default {DEFAULT_MAX_ROWS})")
    return parser


def run(args: argparse.Namespace, stdin: BinaryIO | None,
        environ: dict[str, str] | os._Environ[str]) -> tuple[str, str]:
    fmt = args.format or "markdown"
    if len(args.inputs) > MAX_INPUTS:
        raise InputError(f"too many inputs: {len(args.inputs)} given, maximum {MAX_INPUTS}")
    if args.inputs.count("-") > 1:
        raise InputError("'-' (standard input) may be given only once")
    title = args.title.strip()
    if not title:
        raise InputError("--title must not be empty")
    if len(title) > MAX_TITLE_CHARS:
        raise InputError(f"--title is longer than {MAX_TITLE_CHARS} characters")
    if args.force and not args.output:
        raise InputError("--force only applies together with --output")
    generated = generation_time(environ)
    template = None
    if fmt == "html":
        try:
            template = read_text_limited(TEMPLATE_PATH, MAX_TEMPLATE_BYTES)
        except (OSError, ValueError) as exc:
            raise InputError(f"HTML template is not readable: {exc}") from None
    redactor = Redactor(enabled=args.redact)
    sources = []
    for name in args.inputs:
        source = load_source(name, stdin)
        source["name"] = redactor.text(source["name"])
        source["data"] = redactor.tree(source["data"])
        sources.append(source)
    if fmt == "json":
        return fmt, to_json(build_bundle(title, generated, sources, redactor)) + "\n"
    builder = Builder(max_rows=args.max_rows)
    for index, source in enumerate(sources, 1):
        builder.source(index, source["name"], source["data"])
    notes = summary_notes(builder, redactor, args.max_rows)
    if fmt == "markdown":
        return fmt, render_markdown(title, generated, sources, builder, notes)
    if fmt == "html":
        assert template is not None
        try:
            return fmt, render_html(template, title, generated, sources, builder, notes)
        except (KeyError, ValueError) as exc:
            raise InputError(f"HTML template is invalid: {exc}") from None
    return fmt, render_text(title, generated, sources, builder, notes)


def main(argv: list[str] | None = None, stdin: BinaryIO | None = None,
         environ: dict[str, str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    if stdin is None and sys.stdin is not None:
        stdin = getattr(sys.stdin, "buffer", None)
    try:
        fmt, content = run(args, stdin, os.environ if environ is None else environ)
        if args.output:
            size = write_output(args.output, content, args.force)
            print(sanitize(f"Wrote {fmt} report to {args.output} ({size} bytes, mode 0600)."))
        else:
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(errors="backslashreplace")
            sys.stdout.write(content)
    except InputError as exc:
        return error(exc)
    except MemoryError:
        return error("not enough memory to build the report")
    return EXIT_OK


if __name__ == "__main__":
    run_main(main)
