"""Shared argparse conventions for local MForce tools.

Exit codes used by every tool built on this toolkit:

* ``0`` (``EXIT_OK``): the run finished and found no issues.
* ``1`` (``EXIT_ISSUES``): the run finished and reported at least one issue.
* ``2`` (``EXIT_ERROR``): usage error or runtime error; argparse itself also
  exits with ``2`` on invalid arguments.
"""
from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
import os
import re
import sys

EXIT_OK = 0
EXIT_ISSUES = 1
EXIT_ERROR = 2
FORMATS = ("text", "json")
EXIT_CODES_HELP = ("Exit codes: 0 = finished, no issues; 1 = finished, issues found; "
                   "2 = usage or runtime error.")
_DIGITS = re.compile(r"[0-9]{1,18}")


class ToolArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that fills in ``format="text"`` after parsing.

    The format options default to ``None`` so that argparse reliably detects
    ``--json`` combined with ``--format text`` on every supported Python version.
    """

    def parse_known_args(self, args: Sequence[str] | None = None,  # type: ignore[override]
                         namespace: argparse.Namespace | None = None,
                         ) -> tuple[argparse.Namespace, list[str]]:
        parsed, extras = super().parse_known_args(args, namespace)
        if getattr(parsed, "format", None) is None:
            parsed.format = "text"
        return parsed, extras


def build_parser(description: str, epilog: str | None = None,
                 prog: str | None = None) -> ToolArgumentParser:
    """Return a parser with the shared ``--format text|json`` and ``--json`` options.

    ``args.format`` is always ``"text"`` or ``"json"``. ``--json`` is an alias for
    ``--format json``; combining both options is rejected as a usage error.
    """
    text = EXIT_CODES_HELP if not epilog else f"{epilog.rstrip()}\n\n{EXIT_CODES_HELP}"
    parser = ToolArgumentParser(prog=prog, description=description, epilog=text,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--format", choices=FORMATS, default=None, dest="format",
                       help="output format (default: text)")
    group.add_argument("--json", action="store_const", const="json", dest="format",
                       help="alias for --format json")
    return parser


def parse_positive_int(value: str, minimum: int = 1, maximum: int | None = None) -> int:
    """Parse a plain ASCII decimal integer within ``minimum..maximum``.

    Signs, whitespace, underscores and non-ASCII digits are rejected so that
    limits passed on the command line mean exactly what they look like.
    """
    if minimum < 0 or (maximum is not None and maximum < minimum):
        raise ValueError("invalid range for parse_positive_int")
    if not isinstance(value, str) or not _DIGITS.fullmatch(value):
        raise argparse.ArgumentTypeError(f"expected a whole number, got {value!r}")
    number = int(value)
    if number < minimum or (maximum is not None and number > maximum):
        bound = f">= {minimum}" if maximum is None else f"in {minimum}..{maximum}"
        raise argparse.ArgumentTypeError(f"value must be {bound}, got {number}")
    return number


def bounded_int(minimum: int = 1, maximum: int | None = None) -> Callable[[str], int]:
    """Return an argparse ``type=`` callable that applies :func:`parse_positive_int`."""
    if minimum < 0 or (maximum is not None and maximum < minimum):
        raise ValueError("invalid range for bounded_int")

    def parse(value: str) -> int:
        return parse_positive_int(value, minimum, maximum)

    parse.__name__ = "integer"
    return parse


def run_main(main: Callable[[], int]) -> None:
    """Run a tool's ``main()`` as a script and exit with its status.

    Ctrl+C exits with 130. When the reader of standard output goes away early
    (``tool | head -1``), the remaining output is discarded and the tool exits
    with ``EXIT_ERROR`` instead of printing a ``BrokenPipeError`` traceback.
    """
    try:
        status = main()
        sys.stdout.flush()
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except BrokenPipeError:
        # Point stdout at /dev/null so the interpreter's final flush stays quiet.
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
            os.close(devnull)
        except (OSError, ValueError):
            pass
        raise SystemExit(EXIT_ERROR) from None
    raise SystemExit(status)
