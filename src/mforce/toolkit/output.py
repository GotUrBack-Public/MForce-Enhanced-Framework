"""Deterministic JSON, sanitized text and table output for local MForce tools."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
import json
from pathlib import PurePath
import re
import sys
from typing import Any, TextIO

from .cli import EXIT_ERROR, FORMATS

TextRenderer = Callable[[Mapping[str, Any]], "str | Iterable[str]"]

_ESCAPE_SEQUENCE = re.compile(
    r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\|$)"        # OSC: title changes, hyperlinks
    r"|\x1b[P^_X].*?(?:\x1b\\|\x07|$)"             # DCS, PM, APC, SOS strings
    r"|(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]?"          # CSI: colours, cursor movement
    r"|\x1b[ -/]*[0-~]?",                          # other two-byte escapes, lone ESC
    re.DOTALL)
_BIDI_AND_SEPARATORS = frozenset("\u061c\u200e\u200f\u2028\u2029"
                                 "\u202a\u202b\u202c\u202d\u202e"
                                 "\u2066\u2067\u2068\u2069")


def _escape_char(char: str) -> str:
    code = ord(char)
    return f"\\x{code:02x}" if code <= 0xFF else f"\\u{code:04x}"


def sanitize(value: object, max_length: int | None = None,
             allow_newlines: bool = False) -> str:
    """Return ``value`` as printable text that cannot drive the terminal.

    Escape sequences (CSI, OSC, DCS and similar) are removed entirely. Any other
    C0/C1 control character, DEL, bidirectional override, line separator or
    lone UTF-16 surrogate (which strict UTF-8 output cannot encode) is replaced
    by a visible ``\\xNN``/``\\uNNNN`` escape. Tabs are kept; newlines are
    kept only with ``allow_newlines``. ``max_length`` truncates with ``...``.
    """
    text = _ESCAPE_SEQUENCE.sub("", str(value))
    out = []
    for char in text:
        code = ord(char)
        if char == "\t" or (char == "\n" and allow_newlines):
            out.append(char)
        elif (code < 0x20 or 0x7F <= code <= 0x9F or 0xD800 <= code <= 0xDFFF
              or char in _BIDI_AND_SEPARATORS):
            out.append(_escape_char(char))
        else:
            out.append(char)
    result = "".join(out)
    if max_length is not None and max_length >= 0 and len(result) > max_length:
        result = result[:max(max_length - 3, 0)] + "..."[:max_length]
    return result


def _json_default(value: object) -> object:
    if isinstance(value, PurePath):
        return value.as_posix()
    if isinstance(value, (set, frozenset)):
        return sorted(value, key=lambda item: json.dumps(item, sort_keys=True, default=str))
    if isinstance(value, bytes):
        raise TypeError("bytes are not JSON serializable; decode or hash them first")
    raise TypeError(f"{type(value).__name__} is not JSON serializable")


def to_json(report: object, indent: int | None = 2) -> str:
    """Serialize ``report`` deterministically: sorted keys, ASCII only, no NaN."""
    return json.dumps(report, indent=indent, sort_keys=True, ensure_ascii=True,
                      allow_nan=False, default=_json_default)


def emit(report: Mapping[str, Any], fmt: str, text_renderer: TextRenderer,
         stream: TextIO | None = None) -> None:
    """Write ``report`` as JSON or via ``text_renderer`` to ``stream`` (stdout).

    In text mode every rendered line passes through :func:`sanitize`, so values
    taken from files, logs or the network cannot inject terminal escapes even if
    a renderer forgets to sanitize them.
    """
    if fmt not in FORMATS:
        raise ValueError(f"unsupported output format: {fmt!r}")
    stream = sys.stdout if stream is None else stream
    if fmt == "json":
        stream.write(to_json(report) + "\n")
        return
    rendered = text_renderer(report)
    if isinstance(rendered, str):
        rendered = rendered.removesuffix("\n")
        lines: Iterable[object] = [rendered] if rendered else []
    else:
        lines = rendered
    for line in lines:
        for part in str(line).split("\n"):
            stream.write(sanitize(part) + "\n")


def render_table(headers: Sequence[str], rows: Iterable[Sequence[object]],
                 max_col_width: int = 60) -> list[str]:
    """Return aligned table lines: header, dash separator, one line per row.

    Cells are sanitized and truncated to ``max_col_width``; ``int``/``float``
    cells are right-aligned, everything else is left-aligned. ``None`` renders
    as ``-``. Rows shorter than the header are padded with empty cells.
    """
    if not headers:
        raise ValueError("a table needs at least one column")
    if max_col_width < 4:
        raise ValueError("max_col_width must be at least 4")
    width = len(headers)
    head = [sanitize(h, max_col_width) for h in headers]
    body: list[list[tuple[str, bool]]] = []
    for row in rows:
        if len(row) > width:
            raise ValueError(f"row has {len(row)} cells but the table has {width} columns")
        cells = []
        for cell in list(row) + [""] * (width - len(row)):
            numeric = isinstance(cell, (int, float)) and not isinstance(cell, bool)
            cells.append((sanitize("-" if cell is None else cell, max_col_width), numeric))
        body.append(cells)
    sizes = [max([len(head[i])] + [len(r[i][0]) for r in body]) for i in range(width)]
    lines = ["  ".join(h.ljust(sizes[i]) for i, h in enumerate(head)).rstrip(),
             "  ".join("-" * size for size in sizes)]
    for cells in body:
        lines.append("  ".join(text.rjust(sizes[i]) if numeric else text.ljust(sizes[i])
                               for i, (text, numeric) in enumerate(cells)).rstrip())
    return lines


def error(message: object, stream: TextIO | None = None) -> int:
    """Print ``Error: <message>`` (sanitized) to stderr and return exit code 2."""
    stream = sys.stderr if stream is None else stream
    stream.write(f"Error: {sanitize(message)}\n")
    return EXIT_ERROR
