"""Compare manifests with legacy registry, metadata and configuration.

Everything here is read-only: no module is executed, no file is written and
no network request is made. ``--runtime`` additionally looks up host commands.
"""
from pathlib import Path
from ..catalog.loader import CatalogError, load_modules, strict_json
from ..compat.config import ConfigError, parse_file
from ..compat.legacy import paths
from ..platform.dependencies import MIN_BASH_MAJOR, bash_major, inspect as dependencies
from ..security.policy import problem

METADATA_KEYS = ("id", "name", "category", "entry", "enabled", "version")
REGISTRY_KEYS = ("id", "name", "category", "entry", "enabled")


class Report:
    """Collect issues relative to the repository root."""

    def __init__(self, root):
        self.root = root
        self.issues = []

    def add(self, code, path, message, severity="error"):
        path = Path(path)
        if path.is_absolute():
            try:
                path = path.relative_to(self.root)
            except ValueError:
                pass
        self.issues.append({"severity": severity, "code": code,
                            "path": path.as_posix(), "message": str(message)})

    @property
    def ok(self):
        return not any(i["severity"] == "error" for i in self.issues)


def _registry(report, path, key):
    try:
        data = strict_json(report.root / path)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        items = data[key]
        if not isinstance(items, list):
            raise ValueError(f"{key!r} must be an array")
        return items
    except (CatalogError, KeyError, ValueError) as exc:
        report.add("invalid-registry", path, exc)
        return []


def _ids(items):
    return [i["id"] for i in items if isinstance(i, dict) and isinstance(i.get("id"), str)]


def check_registries(report):
    """Validate cats.json/funcs.json and return (category ids, registry map)."""
    categories = _registry(report, "src/data/cats.json", "categories")
    entries = _registry(report, "src/data/funcs.json", "functions")
    category_ids = _ids(categories)
    if len(category_ids) != len(set(category_ids)):
        report.add("duplicate-category", "src/data/cats.json", "duplicate category IDs")
    ids = _ids(entries)
    if len(ids) != len(set(ids)):
        report.add("duplicate-module", "src/data/funcs.json", "duplicate module IDs")
    registry = {m["id"]: m for m in entries
                if isinstance(m, dict) and isinstance(m.get("id"), str)}
    for mid, item in registry.items():
        if item.get("category") not in category_ids:
            report.add("unknown-category", "src/data/funcs.json", mid)
    return category_ids, registry


def check_metadata(report, module, path):
    """Compare src/lib/<id>/<id>.json with the manifest; return its version."""
    try:
        data = strict_json(path)
    except CatalogError as exc:
        report.add("invalid-metadata", path, exc)
        return None
    if not isinstance(data, dict):
        report.add("invalid-metadata", path,
                   f"metadata must be a JSON object, got {type(data).__name__}")
        return None
    for key in METADATA_KEYS:
        if data.get(key) != module[key]:
            report.add("metadata-mismatch", path, key)
    if data.get("library") != module["id"]:
        report.add("metadata-mismatch", path, "library")
    version = data.get("version")
    return version if isinstance(version, str) else None


def check_config(report, module, path, metadata_version):
    """Validate src/lib/<id>/<id>.conf exactly as the Bash runtime does."""
    try:
        config = parse_file(path, source=path.name)
    except ConfigError as exc:
        report.add("invalid-config", path, exc)
        return
    if config["enabled"] != module["enabled"]:
        report.add("config-mismatch", path,
                   f"enabled={str(config['enabled']).lower()} but manifest enabled="
                   f"{str(module['enabled']).lower()}")
    for source, version in (("manifest", module["version"]), ("metadata", metadata_version)):
        if version is not None and config["version"] != version:
            report.add("config-mismatch", path,
                       f"version {config['version']} differs from {source} version {version}")


def check_module(report, module, registry):
    mid = module["id"]
    if mid not in registry:
        return
    for key in REGISTRY_KEYS:
        if module[key] != registry[mid].get(key):
            report.add("registry-mismatch", module["manifest"], key)
    reason = problem(module)
    if reason:
        report.add("permission-mismatch", module["manifest"], reason)
    if not module["enabled"]:
        return
    locations = paths(report.root, module)
    for kind, path in locations.items():
        if path.is_symlink() or not path.is_file():
            report.add("missing-legacy-file", path, kind)
    if locations["help"].is_file():
        try:
            if not locations["help"].read_text(encoding="utf-8").strip():
                report.add("empty-help", locations["help"], "help text is empty")
        except (OSError, UnicodeError) as exc:
            report.add("empty-help", locations["help"], exc)
    version = None
    if locations["metadata"].is_file():
        version = check_metadata(report, module, locations["metadata"])
    if locations["config"].is_file():
        check_config(report, module, locations["config"], version)


def check_runtime(report, path=None):
    """Look up host commands; missing required commands are errors."""
    host = dependencies(path)
    for name, found in host["required"].items():
        if not found:
            report.add("missing-command", name, "required runtime command unavailable")
    for name, found in host["recommended"].items():
        if not found:
            report.add("missing-command", name,
                       "recommended command unavailable; some features will not work",
                       "warning")
    if host["required"].get("bash"):
        major = bash_major(path)
        if major is not None and major < MIN_BASH_MAJOR:
            report.add("unsupported-bash", "bash",
                       f"bash {major} found; bash {MIN_BASH_MAJOR} or newer is required")
    return host


def doctor(root, runtime=False, path=None):
    root = Path(root).resolve()
    report = Report(root)
    _, registry = check_registries(report)
    try:
        modules = load_modules(root)
    except CatalogError as exc:
        report.add("invalid-manifest", "src/plugins", exc)
        modules = []
    manifest_ids = {m["id"] for m in modules}
    for mid in sorted(set(registry) - manifest_ids):
        report.add("missing-manifest", "src/plugins", mid)
    for mid in sorted(manifest_ids - set(registry)):
        report.add("orphan-manifest", "src/plugins", mid)
    for module in modules:
        check_module(report, module, registry)
    host = check_runtime(report, path) if runtime else None
    return {"ok": report.ok, "checked_modules": len(modules),
            "issues": report.issues, "runtime": host}
