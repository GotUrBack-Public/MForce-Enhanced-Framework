"""Shared stdlib-only helpers for local MForce tools.

Tools under ``src/utility/``, ``src/files/``, ``src/settings/`` and
``src/defensive/`` are started as scripts (``python3 src/utility/hash_tool.py``),
so ``sys.path[0]`` is the tool's own directory. Each tool makes the repository
root importable first; ``src`` is a namespace package (it has no
``__init__.py``), which works from any working directory::

    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

    from src.mforce.toolkit import build_parser, emit, error, walk

Modules:

* :mod:`.cli` -- ``build_parser`` with ``--format text|json`` / ``--json``,
  ``parse_positive_int`` and ``bounded_int`` for limits, and the exit codes
  ``EXIT_OK`` (0, no issues), ``EXIT_ISSUES`` (1, issues found) and
  ``EXIT_ERROR`` (2, usage or runtime error), and ``run_main`` for the
  ``__main__`` block (exit 130 on Ctrl+C, quiet exit 2 on a closed pipe).
* :mod:`.output` -- ``emit`` (JSON or sanitized text), ``to_json``,
  ``sanitize`` for untrusted strings, ``render_table`` and ``error``.
* :mod:`.walker` -- ``walk``/``collect`` (bounded, never follows symlinks),
  ``open_regular_file``, ``read_bytes_limited`` and ``read_text_limited``.
"""
from .cli import (EXIT_CODES_HELP, EXIT_ERROR, EXIT_ISSUES, EXIT_OK, FORMATS,
                  bounded_int, build_parser, parse_positive_int, run_main)
from .output import emit, error, render_table, sanitize, to_json
from .walker import (DEFAULT_MAX_BYTES, DEFAULT_MAX_ENTRIES, DEFAULT_MAX_FILES,
                     DEFAULT_SKIP_DIRS, WalkEntry, WalkStats, collect,
                     open_regular_file, read_bytes_limited, read_text_limited, walk)

__all__ = [
    "DEFAULT_MAX_BYTES", "DEFAULT_MAX_ENTRIES", "DEFAULT_MAX_FILES", "DEFAULT_SKIP_DIRS",
    "EXIT_CODES_HELP", "EXIT_ERROR", "EXIT_ISSUES", "EXIT_OK", "FORMATS",
    "WalkEntry", "WalkStats", "bounded_int", "build_parser", "collect", "emit", "error",
    "open_regular_file", "parse_positive_int", "read_bytes_limited", "read_text_limited",
    "render_table", "run_main", "sanitize", "to_json", "walk",
]
