#!/usr/bin/env python3
"""MForce Settings: local user preferences stored in one JSON file.

The settings file is ``$MFORCE_SETTINGS_FILE`` or, when that is unset,
``${XDG_CONFIG_HOME:-$HOME/.config}/mforce/settings.json``. Its keys, types,
allowed values and defaults come only from ``schema/settings.schema.json``.
The file is read only if it is a regular file (never through a symlink) of at
most 64 KiB that belongs to the current user and is not writable by group or
others. Writes are atomic (temporary file plus rename); a new directory gets
mode 0700 and the file mode 0600. No network access is used.

Exit codes: 0 = success; 1 = ``validate`` found an invalid settings file;
2 = usage error, invalid settings file for any other command, or I/O error.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import types
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.mforce.toolkit import (EXIT_ERROR, EXIT_ISSUES, EXIT_OK, build_parser,  # noqa: E402
                                emit, error, open_regular_file, render_table, sanitize, to_json)

SCHEMA_PATH = Path(__file__).resolve().parent / "schema" / "settings.schema.json"
MAX_SETTINGS_BYTES = 64 * 1024
MAX_SCHEMA_BYTES = 64 * 1024
MAX_STRING_LENGTH = 256
MAX_REPORTED_ISSUES = 50
KEY_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,63}")
ENV_PATTERN = re.compile(r"MF_[A-Z_]+")
ENUM_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,64}")
BOOLEAN_WORDS = {"true": True, "yes": True, "1": True, "on": True,
                 "false": False, "no": False, "0": False, "off": False}
SUPPORTED_TYPES = ("boolean", "string")
PROPERTY_KEYWORDS = frozenset({"type", "enum", "default", "description", "x-mforce-env"})
SCHEMA_KEYWORDS = frozenset({"$schema", "$id", "title", "description", "type",
                             "additionalProperties", "properties"})
PROG = "cfg901.sh"


class SettingsError(Exception):
    """A problem reported as ``Error: ...`` with exit code 2."""


class SettingsLocationError(SettingsError):
    """The settings file cannot be located (HOME unset or not absolute)."""


@dataclass(frozen=True)
class Setting:
    """One key of the settings schema."""

    key: str
    type: str
    default: Any
    description: str
    enum: tuple[str, ...] | None = None
    env: str | None = None

    def allowed(self) -> list[Any] | None:
        if self.type == "boolean":
            return [False, True]
        return list(self.enum) if self.enum is not None else None

    def check(self, value: object) -> str | None:
        """Return why ``value`` is not acceptable for this key, or ``None``."""
        if self.type == "boolean":
            return None if isinstance(value, bool) else f"expected boolean, got {_json_type(value)}"
        if not isinstance(value, str):
            return f"expected string, got {_json_type(value)}"
        if self.enum is not None and value not in self.enum:
            return f"expected one of {', '.join(self.enum)}, got {sanitize(value, 40)!r}"
        if len(value) > MAX_STRING_LENGTH:
            return f"string longer than {MAX_STRING_LENGTH} characters"
        if sanitize(value) != value:
            return "string contains control characters"
        return None

    def parse(self, text: str) -> Any:
        """Parse a command-line value strictly; raise ``SettingsError`` if invalid."""
        if self.type == "boolean":
            word = text.lower() if text.isascii() else text
            if word not in BOOLEAN_WORDS:
                raise SettingsError(f"invalid value for {self.key}: {text!r} "
                                    "(use true/false, yes/no, 1/0 or on/off)")
            return BOOLEAN_WORDS[word]
        problem = self.check(text)
        if problem:
            raise SettingsError(f"invalid value for {self.key}: {problem}")
        return text


@dataclass
class SettingsFile:
    """What was found at the settings path. ``values`` holds only valid entries."""

    path: Path
    exists: bool
    values: dict[str, Any] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)


def _json_type(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def format_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {sanitize(key, 64)!r}")
        result[key] = value
    return result


def _reject_constant(name: str) -> Any:
    raise ValueError(f"{name} is not allowed")


def parse_json_text(text: str) -> Any:
    """Strict JSON: duplicate keys, NaN and Infinity are rejected."""
    return json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)


def load_schema(path: Path = SCHEMA_PATH) -> dict[str, Setting]:
    """Load and check the schema subset; return settings in schema order."""
    def bad(reason: str) -> SettingsError:
        return SettingsError(f"settings schema {path} is invalid: {reason}")

    try:
        with open_regular_file(path) as handle:
            raw = handle.read(MAX_SCHEMA_BYTES + 1)
    except (OSError, ValueError) as exc:
        raise SettingsError(f"cannot read settings schema {path}: {exc}") from None
    if len(raw) > MAX_SCHEMA_BYTES:
        raise bad(f"larger than {MAX_SCHEMA_BYTES} bytes")
    try:
        document = parse_json_text(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise bad(f"not valid JSON: {exc}") from None
    if not isinstance(document, dict) or document.get("type") != "object":
        raise bad('top level must be an object schema with "type": "object"')
    unknown = sorted(set(document) - SCHEMA_KEYWORDS)
    if unknown:
        raise bad(f"unsupported keyword {unknown[0]!r}")
    if document.get("additionalProperties", False) is not False:
        raise bad("additionalProperties must be false")
    properties = document.get("properties")
    if not isinstance(properties, dict) or not properties:
        raise bad("properties must be a non-empty object")
    settings: dict[str, Setting] = {}
    env_names: set[str] = set()
    for key, spec in properties.items():
        if not KEY_PATTERN.fullmatch(key):
            raise bad(f"key {key!r} must match {KEY_PATTERN.pattern}")
        if not isinstance(spec, dict):
            raise bad(f"{key}: property must be an object")
        extra = sorted(set(spec) - PROPERTY_KEYWORDS)
        if extra:
            raise bad(f"{key}: unsupported keyword {extra[0]!r}")
        kind = spec.get("type")
        if kind not in SUPPORTED_TYPES:
            raise bad(f"{key}: type must be one of {', '.join(SUPPORTED_TYPES)}")
        description = spec.get("description")
        if not isinstance(description, str) or not description.strip():
            raise bad(f"{key}: description must be a non-empty string")
        enum = spec.get("enum")
        if enum is not None:
            if (kind != "string" or not isinstance(enum, list) or not enum
                    or not all(isinstance(item, str) and ENUM_PATTERN.fullmatch(item)
                               for item in enum)
                    or len(set(enum)) != len(enum)):
                raise bad(f"{key}: enum must be a non-empty list of unique strings "
                          f"matching {ENUM_PATTERN.pattern} on a string key")
            enum = tuple(enum)
        env = spec.get("x-mforce-env")
        if env is not None:
            if kind != "boolean" or not isinstance(env, str) or not ENV_PATTERN.fullmatch(env):
                raise bad(f"{key}: x-mforce-env must be a name matching "
                          f"{ENV_PATTERN.pattern} on a boolean key")
            if env in env_names:
                raise bad(f"{key}: x-mforce-env {env} is used twice")
            env_names.add(env)
        if "default" not in spec:
            raise bad(f"{key}: default is required")
        setting = Setting(key, kind, spec["default"], description.strip(), enum, env)
        problem = setting.check(setting.default)
        if problem:
            raise bad(f"{key}: default {problem}")
        settings[key] = setting
    return settings


def settings_path(environ: Mapping[str, str] | None = None) -> Path:
    """Return the settings file path from the environment (see module docstring)."""
    environ = os.environ if environ is None else environ
    explicit = environ.get("MFORCE_SETTINGS_FILE", "")
    if explicit:
        if explicit.endswith(("/", os.sep)):
            raise SettingsError("MFORCE_SETTINGS_FILE must name a file, not a directory")
        path = Path(explicit)
        return path if path.is_absolute() else Path.cwd() / path
    config = environ.get("XDG_CONFIG_HOME", "")
    if config and Path(config).is_absolute():
        base = Path(config)
    else:
        home = environ.get("HOME", "")
        if not home or not Path(home).is_absolute():
            raise SettingsLocationError("cannot locate the settings file: HOME is not an "
                                        "absolute path; set MFORCE_SETTINGS_FILE")
        base = Path(home) / ".config"
    return base / "mforce" / "settings.json"


def read_settings(path: Path, schema: Mapping[str, Setting]) -> SettingsFile:
    """Inspect the settings file. Content problems become ``issues``."""
    result = SettingsFile(path, exists=False)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return result
    except OSError as exc:
        raise SettingsError(f"cannot inspect {path}: {exc.strerror or exc}") from None
    result.exists = True
    if stat.S_ISLNK(info.st_mode):
        result.issues.append("the settings file is a symlink; MForce never follows it")
        return result
    if not stat.S_ISREG(info.st_mode):
        result.issues.append("the settings path is not a regular file")
        return result
    try:
        with open_regular_file(path) as handle:
            opened = os.fstat(handle.fileno())
            raw = handle.read(MAX_SETTINGS_BYTES + 1)
    except ValueError as exc:
        result.issues.append(str(exc))
        return result
    except OSError as exc:
        raise SettingsError(f"cannot read {path}: {exc.strerror or exc}") from None
    if hasattr(os, "geteuid") and opened.st_uid != os.geteuid():
        result.issues.append("the settings file belongs to another user")
    if opened.st_mode & 0o022:
        result.issues.append(f"the settings file is writable by group or others "
                             f"(mode {stat.S_IMODE(opened.st_mode):04o}); run: chmod 600 {path}")
    if len(raw) > MAX_SETTINGS_BYTES:
        result.issues.append(f"the settings file is larger than the limit of "
                             f"{MAX_SETTINGS_BYTES} bytes")
        return result
    try:
        document = parse_json_text(raw.decode("utf-8"))
    except UnicodeDecodeError:
        result.issues.append("the settings file is not valid UTF-8")
        return result
    except RecursionError:
        result.issues.append("not valid JSON: nested too deeply")
        return result
    except ValueError as exc:
        result.issues.append(f"not valid JSON: {exc}")
        return result
    if not isinstance(document, dict):
        result.issues.append(f"top level must be a JSON object, got {_json_type(document)}")
        return result
    for key in sorted(document):
        setting = schema.get(key)
        if setting is None:
            result.issues.append(f"unknown key {sanitize(key, 64)!r}")
            continue
        problem = setting.check(document[key])
        if problem:
            result.issues.append(f"{key}: {problem}")
        else:
            result.values[key] = document[key]
    return result


def require_valid(loaded: SettingsFile, force: bool = False,
                  forceable: bool = False) -> None:
    """Raise ``SettingsError`` for an invalid file unless ``force`` is set."""
    if loaded.issues and not force:
        hint = ", or add --force to replace it" if forceable else ""
        raise SettingsError(f"settings file {loaded.path} is invalid: {loaded.issues[0]} "
                            f"(run 'validate' to list every problem{hint})")


def _ensure_directory(directory: Path) -> None:
    missing: list[Path] = []
    current = directory
    while True:
        try:
            info = current.lstat()
        except FileNotFoundError:
            missing.append(current)
            if current.parent == current:
                raise SettingsError(f"cannot create {directory}") from None
            current = current.parent
            continue
        except OSError as exc:
            raise SettingsError(f"cannot inspect {current}: {exc.strerror or exc}") from None
        if current == directory and stat.S_ISLNK(info.st_mode):
            raise SettingsError(f"refusing to write into a symlinked directory: {directory}")
        if not stat.S_ISDIR(os.stat(current).st_mode):
            raise SettingsError(f"not a directory: {current}")
        break
    for path in reversed(missing):
        try:
            os.mkdir(path, 0o700)
            os.chmod(path, 0o700)
        except FileExistsError:
            pass
        except OSError as exc:
            raise SettingsError(f"cannot create {path}: {exc.strerror or exc}") from None


def write_settings(path: Path, values: Mapping[str, Any]) -> None:
    """Atomically replace ``path`` with ``values`` as sorted JSON, mode 0600."""
    _ensure_directory(path.parent)
    content = (to_json(dict(values)) + "\n").encode("utf-8")
    descriptor, temporary = tempfile.mkstemp(prefix=".settings.", suffix=".tmp",
                                             dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "wb") as handle:
            os.fchmod(handle.fileno(), 0o600)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    try:
        directory = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError:
        return
    try:
        os.fsync(directory)
    except OSError:
        pass
    finally:
        os.close(directory)


def lookup(schema: Mapping[str, Setting], key: str) -> Setting:
    setting = schema.get(key)
    if setting is None:
        raise SettingsError(f"unknown setting {key!r}; known settings: {', '.join(schema)}")
    return setting


def entry(setting: Setting, loaded: SettingsFile) -> dict[str, Any]:
    stored = setting.key in loaded.values
    return {"key": setting.key, "type": setting.type, "description": setting.description,
            "default": setting.default, "allowed": setting.allowed(), "env": setting.env,
            "value": loaded.values[setting.key] if stored else setting.default,
            "source": "file" if stored else "default"}


# Commands. Each returns (report, exit code); the caller emits the report.

def cmd_show(schema, path, args):
    loaded = read_settings(path, schema)
    require_valid(loaded)
    return {"command": "show", "path": path, "file_exists": loaded.exists,
            "settings": [entry(s, loaded) for s in schema.values()]}, EXIT_OK


def cmd_get(schema, path, args):
    setting = lookup(schema, args.key)
    loaded = read_settings(path, schema)
    require_valid(loaded)
    item = entry(setting, loaded)
    return {"command": "get", "path": path, "key": setting.key, "value": item["value"],
            "default": setting.default, "source": item["source"]}, EXIT_OK


def cmd_set(schema, path, args):
    setting = lookup(schema, args.key)
    value = setting.parse(args.value)
    loaded = read_settings(path, schema)
    require_valid(loaded, args.force, forceable=True)
    previous = loaded.values.get(setting.key, setting.default)
    stored_same = (setting.key in loaded.values and loaded.values[setting.key] == value
                   and not loaded.issues)
    if not stored_same:
        write_settings(path, {**loaded.values, setting.key: value})
    return {"command": "set", "path": path, "key": setting.key, "value": value,
            "previous": previous, "changed": not stored_same}, EXIT_OK


def cmd_reset(schema, path, args):
    if args.all == (args.key is not None):
        raise SettingsError("reset needs exactly one of KEY or --all")
    if args.key is not None:
        keys = [lookup(schema, args.key).key]
    else:
        keys = list(schema)
    loaded = read_settings(path, schema)
    require_valid(loaded, args.force, forceable=True)
    removed = False
    changed = False
    if args.all:
        if loaded.exists:
            try:
                os.unlink(path)
            except OSError as exc:
                raise SettingsError(f"cannot remove {path}: {exc.strerror or exc}") from None
            removed = changed = True
    elif loaded.exists and (keys[0] in loaded.values or loaded.issues):
        write_settings(path, {k: v for k, v in loaded.values.items() if k != keys[0]})
        changed = True
    return {"command": "reset", "path": path, "keys": keys, "changed": changed,
            "file_removed": removed,
            "defaults": {k: schema[k].default for k in keys}}, EXIT_OK


def cmd_path(schema, path, args):
    return {"command": "path", "path": path, "exists": os.path.lexists(path)}, EXIT_OK


def cmd_validate(schema, path, args):
    loaded = read_settings(path, schema)
    issues = loaded.issues
    return {"command": "validate", "path": path, "exists": loaded.exists,
            "valid": not issues, "issue_count": len(issues),
            "issues": issues[:MAX_REPORTED_ISSUES],
            "issues_truncated": len(issues) > MAX_REPORTED_ISSUES,
            "max_reported_issues": MAX_REPORTED_ISSUES,
            "max_file_bytes": MAX_SETTINGS_BYTES,
            "keys_set": sorted(loaded.values)}, EXIT_ISSUES if issues else EXIT_OK


def cmd_export_env(schema, path, args):
    loaded = read_settings(path, schema)
    require_valid(loaded)
    variables = {s.env: "1" if entry(s, loaded)["value"] else "0"
                 for s in schema.values() if s.env}
    return {"command": "export-env", "path": path, "variables": variables}, EXIT_OK


def export_env_defaults(schema) -> dict[str, Any]:
    """export-env report when no settings file can be located: there is no file
    to read, so the defaults apply (the launcher must not report a broken file)."""
    variables = {s.env: "1" if s.default else "0" for s in schema.values() if s.env}
    return {"command": "export-env", "path": None, "variables": variables}


# Text renderers.

def text_show(report) -> Iterable[str]:
    state = "present" if report["file_exists"] else "not created yet (all values are defaults)"
    yield f"MForce settings: {report['path']}"
    yield f"File: {state}"
    rows = [(number, item["key"], format_value(item["value"]), format_value(item["default"]),
             item["source"], item["description"])
            for number, item in enumerate(report["settings"], 1)]
    yield from render_table(["#", "KEY", "VALUE", "DEFAULT", "SOURCE", "DESCRIPTION"], rows,
                            max_col_width=80)


def text_get(report) -> str:
    return format_value(report["value"])


def text_set(report) -> str:
    value = format_value(report["value"])
    if not report["changed"]:
        return f"Unchanged: {report['key']} is already {value} in {report['path']}"
    return (f"Saved: {report['key']} = {value} (was {format_value(report['previous'])}) "
            f"in {report['path']}")


def text_reset(report) -> str:
    if len(report["keys"]) > 1:
        if report["file_removed"]:
            return f"Removed {report['path']}; every setting uses its default."
        return f"No settings file at {report['path']}; every setting already uses its default."
    key = report["keys"][0]
    default = format_value(report["defaults"][key])
    if report["changed"]:
        return f"Reset {key} to its default ({default}) in {report['path']}."
    return f"{key} already uses its default ({default}); nothing changed."


def text_path(report) -> str:
    return str(report["path"])


def text_validate(report) -> Iterable[str]:
    if report["valid"]:
        if not report["exists"]:
            yield f"Valid: no settings file at {report['path']}; defaults in use."
        else:
            count = len(report["keys_set"])
            yield f"Valid: {report['path']} ({count} {'key' if count == 1 else 'keys'} set)"
        return
    yield f"Invalid: {report['path']}"
    for issue in report["issues"]:
        yield f"  - {issue}"
    if report["issues_truncated"]:
        hidden = report["issue_count"] - len(report["issues"])
        yield (f"  ... {hidden} more problems not shown (limit "
               f"{report['max_reported_issues']})")


def text_export_env(report) -> Iterable[str]:
    for name, value in report["variables"].items():
        yield f"{name}={value}"


COMMANDS = {
    "show": (cmd_show, text_show),
    "get": (cmd_get, text_get),
    "set": (cmd_set, text_set),
    "reset": (cmd_reset, text_reset),
    "path": (cmd_path, text_path),
    "validate": (cmd_validate, text_validate),
    "export-env": (cmd_export_env, text_export_env),
}


def _parser_error(self: argparse.ArgumentParser, message: str) -> None:
    self.exit(EXIT_ERROR, f"Error: {sanitize(message)}\nRun '{PROG} --help' for usage.\n")


class _SubParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        _parser_error(self, message)


def make_parser() -> argparse.ArgumentParser:
    parser = build_parser(
        "View and change MForce user preferences stored in one local JSON file "
        "(no network access).",
        epilog=("Settings file: $MFORCE_SETTINGS_FILE, otherwise "
                "${XDG_CONFIG_HOME:-$HOME/.config}/mforce/settings.json.\n"
                "Booleans accept true/false, yes/no, 1/0 and on/off.\n"
                "validate exits with 1 when the file is invalid."),
        prog=PROG)
    parser.error = types.MethodType(_parser_error, parser)  # type: ignore[method-assign]
    common = argparse.ArgumentParser(add_help=False)
    group = common.add_mutually_exclusive_group()
    group.add_argument("--format", choices=("text", "json"), default=argparse.SUPPRESS,
                       dest="format", help="output format (default: text)")
    group.add_argument("--json", action="store_const", const="json", dest="format",
                       default=argparse.SUPPRESS, help="alias for --format json")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", parser_class=_SubParser)
    sub.required = True
    sub.add_parser("show", parents=[common], help="list every setting with value, default "
                   "and source")
    get = sub.add_parser("get", parents=[common], help="print the value of one setting")
    get.add_argument("key", metavar="KEY")
    put = sub.add_parser("set", parents=[common], help="store a value")
    put.add_argument("key", metavar="KEY")
    put.add_argument("value", metavar="VALUE")
    put.add_argument("--force", action="store_true",
                     help="replace an invalid settings file, keeping only its valid entries")
    reset = sub.add_parser("reset", parents=[common],
                           help="return one setting (KEY) or every setting (--all) to the default")
    reset.add_argument("key", metavar="KEY", nargs="?")
    reset.add_argument("--all", action="store_true", help="remove the settings file")
    reset.add_argument("--force", action="store_true",
                       help="also act when the settings file is invalid")
    sub.add_parser("path", parents=[common], help="print the settings file path")
    sub.add_parser("validate", parents=[common],
                   help="check the settings file; exit 1 if it is invalid")
    sub.add_parser("export-env", parents=[common],
                   help="print MF_*=0/1 lines for the MForce launcher")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    handler, renderer = COMMANDS[args.command]
    try:
        schema = load_schema()
        try:
            path = settings_path()
        except SettingsLocationError as exc:
            if args.command != "export-env":
                raise
            sys.stderr.write(f"Note: {sanitize(exc)}; using the defaults.\n")
            report, status = export_env_defaults(schema), EXIT_OK
        else:
            report, status = handler(schema, path, args)
    except SettingsError as exc:
        return error(exc)
    except (OSError, ValueError) as exc:
        return error(f"{args.command} failed: {exc}")
    emit(report, args.format, renderer)
    return status


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except BrokenPipeError:
        try:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        finally:
            sys.exit(EXIT_ERROR)
