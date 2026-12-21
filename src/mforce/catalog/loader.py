"""Strict, safe, side-effect-free manifest discovery."""
import json
import re
from pathlib import Path
from ..contracts import load_schema

# The manifest contract lives in contracts/manifest.schema.json; the loader
# derives its rules from that file so documentation and enforcement agree.
SCHEMA = load_schema("manifest")
_PROPERTIES = SCHEMA["properties"]
REQUIRED = frozenset(SCHEMA["required"])
ALLOWED = frozenset(_PROPERTIES)
OPTIONAL = ALLOWED - REQUIRED
PERMISSIONS = frozenset(_PROPERTIES["permission"]["enum"])
RISKS = frozenset(_PROPERTIES["risk"]["enum"])
INTERFACE = _PROPERTIES["interface"]["const"]
ID_PATTERN = re.compile(_PROPERTIES["id"]["pattern"])
ENTRY_PATTERN = re.compile(_PROPERTIES["entry"]["pattern"])
TAG_PATTERN = re.compile(_PROPERTIES["tags"]["items"]["pattern"])
OPTION_NAME_PATTERN = re.compile(
    _PROPERTIES["options"]["items"]["properties"]["name"]["pattern"])


class CatalogError(ValueError):
    pass


def strict_json(path):
    def pairs_unique(pairs):
        data = {}
        for key, value in pairs:
            if key in data:
                raise CatalogError(f"duplicate JSON key: {key}")
            data[key] = value
        return data
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"),
                          object_pairs_hook=pairs_unique)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise CatalogError(f"{path}: {exc}") from exc


def validate(data):
    if not isinstance(data, dict):
        return ["manifest must be a JSON object"]
    errors = []
    missing = REQUIRED - set(data)
    extra = set(data) - ALLOWED
    if missing or extra:
        errors.append(f"manifest fields differ: missing={sorted(missing)}; extra={sorted(extra)}")
    if not isinstance(data.get("id"), str) or not ID_PATTERN.fullmatch(data["id"]):
        errors.append("invalid module id")
    if not isinstance(data.get("entry"), str) or not ENTRY_PATTERN.fullmatch(data["entry"]):
        errors.append("entry must be a simple shell filename")
    if type(data.get("enabled")) is not bool:
        errors.append("enabled must be boolean")
    for key in ("name", "category", "version", "description"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            errors.append(f"{key} must be nonempty text")
    if data.get("interface") != INTERFACE:
        errors.append("unsupported module interface")
    if not isinstance(data.get("permission"), str) or data["permission"] not in PERMISSIONS:
        errors.append("invalid permission label")
    errors.extend(_optional_errors(data))
    return errors


def _optional_errors(data):
    """Validate the optional v2 metadata fields when present."""
    errors = []
    if "author" in data and (not isinstance(data["author"], str) or not data["author"].strip()):
        errors.append("author must be nonempty text")
    if "risk" in data and (not isinstance(data["risk"], str) or data["risk"] not in RISKS):
        errors.append(f"risk must be one of {sorted(RISKS)}")
    if "requires_authorization" in data and type(data["requires_authorization"]) is not bool:
        errors.append("requires_authorization must be boolean")
    if "references" in data:
        refs = data["references"]
        if not isinstance(refs, list) or any(not isinstance(r, str) or not r.strip() for r in refs):
            errors.append("references must be a list of nonempty strings")
    if "tags" in data:
        tags = data["tags"]
        if not isinstance(tags, list) or any(not isinstance(t, str) or not TAG_PATTERN.fullmatch(t) for t in tags):
            errors.append("tags must be a list of lowercase slug strings")
    if "options" in data:
        errors.extend(_option_errors(data["options"]))
    return errors


def _option_errors(options):
    if not isinstance(options, list):
        return ["options must be a list"]
    errors = []
    for opt in options:
        if not isinstance(opt, dict):
            errors.append("each option must be an object")
            continue
        name = opt.get("name")
        if not isinstance(name, str) or not OPTION_NAME_PATTERN.fullmatch(name):
            errors.append("option name must be an UPPER_SNAKE identifier")
        if not isinstance(opt.get("description"), str) or not opt.get("description", "").strip():
            errors.append("option description must be nonempty text")
        if type(opt.get("required")) is not bool:
            errors.append("option required must be boolean")
        if "default" in opt and not isinstance(opt["default"], str):
            errors.append("option default must be a string")
        extra = set(opt) - {"name", "description", "required", "default"}
        if extra:
            errors.append(f"unknown option keys: {sorted(extra)}")
    return errors


def load_modules(root):
    root = Path(root).resolve()
    base = root / "src/plugins"
    if not base.is_dir():
        raise CatalogError(f"missing directory: {base}")
    modules = []
    seen = set()
    for path in sorted(base.glob("*/*/manifest.json")):
        if path.is_symlink() or path.parent.is_symlink():
            raise CatalogError(f"symlink manifest: {path}")
        data = strict_json(path)
        errors = validate(data)
        if errors:
            raise CatalogError(f"{path}: {'; '.join(errors)}")
        if (path.parent.name, path.parent.parent.name) != (data["id"], data["category"]):
            raise CatalogError(f"manifest location mismatch: {path}")
        if data["id"] in seen:
            raise CatalogError(f"duplicate module id: {data['id']}")
        seen.add(data["id"])
        modules.append({**data, "manifest": path.relative_to(root).as_posix()})
    return modules
