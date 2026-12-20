"""Parse src/lib/<id>/<id>.conf with the same rules as src/core/runtime.sh.

The Bash function ``mf_module_config`` is the runtime authority; this parser
mirrors it so ``doctor`` reports exactly the files the runtime would reject.
"""
import re
from pathlib import Path

KEYS = ("enabled", "version", "mode")
RULES = {
    "enabled": (re.compile(r"(true|false)"), "expected true or false"),
    "version": (re.compile(r"[0-9]+\.[0-9]+\.[0-9]+"), "expected MAJOR.MINOR.PATCH"),
    "mode": (re.compile(r"terminal"), "expected terminal"),
}


class ConfigError(ValueError):
    """Raised for a configuration file the Bash runtime would refuse."""


def parse_text(text, source="<config>"):
    """Return ``{"enabled": bool, "version": str, "mode": str}`` or raise."""
    if not isinstance(text, str):
        raise ConfigError(f"{source}: configuration must be text")
    values = {}
    for number, line in enumerate(text.split("\n"), start=1):
        if "\r" in line:
            raise ConfigError(f"{source}: line {number} contains a carriage return "
                              "(use Unix line endings)")
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ConfigError(f"{source}: line {number} is not key=value")
        key, value = line.split("=", 1)
        if key not in RULES:
            raise ConfigError(f"{source}: invalid module setting {key!r} on line {number}")
        if key in values:
            raise ConfigError(f"{source}: duplicate setting {key!r} on line {number}")
        pattern, hint = RULES[key]
        if not pattern.fullmatch(value):
            raise ConfigError(f"{source}: invalid value for {key!r} ({hint}) on line {number}")
        values[key] = value
    for key in KEYS:
        if key not in values:
            raise ConfigError(f"{source}: missing required setting {key!r}")
    return {"enabled": values["enabled"] == "true", "version": values["version"],
            "mode": values["mode"]}


def parse_file(path, source=None):
    """Read and parse one module configuration file.

    ``source`` is the name used in error messages (default: the path).
    """
    path = Path(path)
    source = str(path) if source is None else source
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"{source}: {exc}") from exc
    return parse_text(text, source)
