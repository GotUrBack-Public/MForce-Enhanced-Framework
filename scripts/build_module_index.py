#!/usr/bin/env python3
"""Build web/data/modules.json, the data file of the website's Module Explorer.

Sources (all read-only, all inside the repository):
- src/data/cats.json                      category ids, names and flags
- src/data/funcs.json                     legacy module registry
- src/plugins/<cat>/<id>/manifest.json    plugin manifests
- src/lib/<id>/<id>.help                  first line = help summary
- cfg/zrk391.json                         project version and repository

The output is deterministic: no timestamps, sorted keys, modules sorted by id
and categories in registry order. Run without arguments to (re)write the file,
or with --check to verify that the committed file is current (exit 1 if not).
Standard library only.
"""
import argparse
import difflib
import json
import os
import sys
import tempfile
from pathlib import Path

GENERATOR = "scripts/build_module_index.py"
GENERATOR_VERSION = 1
SCHEMA_VERSION = 1
OUTPUT = Path("web/data/modules.json")
MANIFEST_FIELDS = ("id", "name", "category", "entry", "enabled", "version",
                   "interface", "permission", "description")
# Optional v2 metadata a manifest may also carry; see the manifest schema.
MANIFEST_OPTIONAL_FIELDS = ("author", "risk", "requires_authorization",
                            "tags", "references", "options")
MANIFEST_ALLOWED_FIELDS = frozenset(MANIFEST_FIELDS) | frozenset(MANIFEST_OPTIONAL_FIELDS)
# Shown on the website next to each permission badge. The labels themselves
# come from the manifests; these texts only explain what each label means.
PERMISSIONS = {
    "local": {
        "label": "Local",
        "explanation": "Works on this device only and sends no network traffic.",
    },
    "passive-network": {
        "label": "Passive network",
        "explanation": ("Reads public information (for example DNS, TLS or HTTP metadata) "
                        "with a few ordinary requests; no intrusive probing."),
    },
    "authorized-network": {
        "label": "Authorized network",
        "explanation": ("Sends bounded test requests to a target and requires --authorized; "
                        "use only on systems you own or have written permission to test."),
    },
    "maintenance": {
        "label": "Maintenance",
        "explanation": "Updates or maintains the MForce installation itself.",
    },
}
EXIT_OK, EXIT_STALE, EXIT_ERROR = 0, 1, 2


class ModuleIndexError(ValueError):
    """Raised when the registry sources are missing or inconsistent."""


def read_json(path):
    def unique(pairs):
        data = {}
        for key, value in pairs:
            if key in data:
                raise ModuleIndexError(f"{path}: duplicate JSON key {key!r}")
            data[key] = value
        return data
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ModuleIndexError(f"{path}: {exc}") from exc


def help_summary(root, module_id):
    """Return the first non-empty line of the module's help file, or None."""
    path = root / "src/lib" / module_id / f"{module_id}.help"
    if not path.is_file() or path.is_symlink():
        return None
    try:
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                text = " ".join(line.split())
                if text:
                    return text
    except (OSError, UnicodeError) as exc:
        raise ModuleIndexError(f"{path}: {exc}") from exc
    return None


def build(root):
    """Return the index as a Python object built from the repository at root."""
    root = Path(root).resolve()
    project = read_json(root / "cfg/zrk391.json")
    categories = read_json(root / "src/data/cats.json").get("categories")
    functions = read_json(root / "src/data/funcs.json").get("functions")
    if not isinstance(categories, list) or not isinstance(functions, list):
        raise ModuleIndexError("cats.json/funcs.json must contain 'categories'/'functions' lists")

    category_by_id = {}
    for item in categories:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ModuleIndexError(f"invalid category entry: {item!r}")
        if item["id"] in category_by_id:
            raise ModuleIndexError(f"duplicate category id: {item['id']}")
        category_by_id[item["id"]] = item

    registry = {}
    for item in functions:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            raise ModuleIndexError(f"invalid funcs.json entry: {item!r}")
        if item["id"] in registry:
            raise ModuleIndexError(f"duplicate module id in funcs.json: {item['id']}")
        registry[item["id"]] = item

    manifests = {}
    for path in sorted((root / "src/plugins").glob("*/*/manifest.json")):
        if path.is_symlink() or path.parent.is_symlink():
            raise ModuleIndexError(f"symlinked manifest: {path}")
        data = read_json(path)
        if not isinstance(data, dict):
            raise ModuleIndexError(f"{path}: manifest must be a JSON object")
        missing_fields = set(MANIFEST_FIELDS) - set(data)
        extra_fields = set(data) - MANIFEST_ALLOWED_FIELDS
        if missing_fields or extra_fields:
            raise ModuleIndexError(f"{path}: manifest fields differ: "
                                   f"missing={sorted(missing_fields)}; extra={sorted(extra_fields)}")
        if (path.parent.name, path.parent.parent.name) != (data["id"], data["category"]):
            raise ModuleIndexError(f"{path}: location does not match id/category")
        if data["id"] in manifests:
            raise ModuleIndexError(f"duplicate manifest id: {data['id']}")
        if data["permission"] not in PERMISSIONS:
            raise ModuleIndexError(f"{path}: unknown permission {data['permission']!r}")
        manifests[data["id"]] = (path, data)

    missing = sorted(set(registry) - set(manifests))
    orphans = sorted(set(manifests) - set(registry))
    if missing or orphans:
        raise ModuleIndexError(f"registry and manifests differ: no manifest for {missing}, "
                          f"not registered: {orphans}")

    modules = []
    for module_id in sorted(manifests):
        path, data = manifests[module_id]
        entry = registry[module_id]
        for key in ("name", "entry", "category", "enabled"):
            if entry.get(key) != data[key]:
                raise ModuleIndexError(f"{module_id}: {key} differs between funcs.json "
                                  f"({entry.get(key)!r}) and {path.relative_to(root).as_posix()} "
                                  f"({data[key]!r})")
        category = category_by_id.get(data["category"])
        if category is None:
            raise ModuleIndexError(f"{module_id}: unknown category {data['category']!r}")
        readme = path.parent / "README.md"
        modules.append({
            "id": module_id,
            "name": data["name"],
            "category": {"id": category["id"], "name": category["name"]},
            "enabled": data["enabled"],
            "permission": data["permission"],
            "entry": data["entry"],
            "version": data["version"],
            "description": data["description"],
            "author": data.get("author"),
            "risk": data.get("risk"),
            "tags": data.get("tags", []),
            "help_summary": help_summary(root, module_id),
            "docs": readme.relative_to(root).as_posix() if readme.is_file() else None,
            "manifest": path.relative_to(root).as_posix(),
        })

    counts = {}
    for module in modules:
        key = module["category"]["id"]
        counts.setdefault(key, {"modules": 0, "enabled": 0})
        counts[key]["modules"] += 1
        counts[key]["enabled"] += int(module["enabled"])
    category_list = [
        {
            "id": item["id"],
            "name": item["name"],
            "enabled": bool(item.get("enabled", True)),
            "modules": counts.get(item["id"], {}).get("modules", 0),
            "enabled_modules": counts.get(item["id"], {}).get("enabled", 0),
        }
        for item in categories
    ]
    return {
        "schema": SCHEMA_VERSION,
        "generator": {"name": GENERATOR, "version": GENERATOR_VERSION},
        "project": {
            "name": project.get("name"),
            "version": project.get("version"),
            "repository": project.get("repository"),
        },
        "permissions": PERMISSIONS,
        "categories": category_list,
        "modules": modules,
    }


def render(index):
    return json.dumps(index, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def summarize_difference(old_text, new_text, limit=40):
    """Return human-readable lines describing how the file is out of date."""
    lines = []
    try:
        old_ids = {m["id"]: m for m in json.loads(old_text).get("modules", [])}
    except (ValueError, AttributeError, TypeError, KeyError):
        old_ids = None
    new_ids = {m["id"]: m for m in json.loads(new_text)["modules"]}
    if old_ids is None:
        lines.append("existing file is not a valid module index")
    else:
        added = sorted(set(new_ids) - set(old_ids))
        removed = sorted(set(old_ids) - set(new_ids))
        changed = sorted(i for i in set(new_ids) & set(old_ids) if new_ids[i] != old_ids[i])
        if added:
            lines.append("modules added: " + ", ".join(added))
        if removed:
            lines.append("modules removed: " + ", ".join(removed))
        if changed:
            lines.append("modules changed: " + ", ".join(changed))
    diff = list(difflib.unified_diff(old_text.splitlines(), new_text.splitlines(),
                                     "committed", "generated", lineterm="", n=1))
    lines.extend(diff[:limit])
    if len(diff) > limit:
        lines.append(f"... diff shortened ({len(diff) - limit} more lines)")
    return lines


def write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(prefix=".modules-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.chmod(temp, 0o644)
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true",
                        help="do not write; exit 1 if the committed file is missing or stale")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1]),
                        help="repository root (default: the checkout containing this script)")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    target = root / OUTPUT
    try:
        text = render(build(root))
    except ModuleIndexError as exc:
        print(f"build_module_index: error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    current = target.read_text(encoding="utf-8") if target.is_file() else None
    if args.check:
        if current == text:
            print(f"{OUTPUT.as_posix()} is up to date")
            return EXIT_OK
        print(f"{OUTPUT.as_posix()} is out of date; run: python3 {GENERATOR}", file=sys.stderr)
        if current is None:
            print("file is missing", file=sys.stderr)
        else:
            for line in summarize_difference(current, text):
                print(line, file=sys.stderr)
        return EXIT_STALE
    if current == text:
        print(f"{OUTPUT.as_posix()} already up to date")
    else:
        write_atomic(target, text)
        print(f"wrote {OUTPUT.as_posix()}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
