"""Plugin discovery and CLI smoke tests, with no module execution."""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

from src.mforce.catalog import loader
from src.mforce.catalog.loader import CatalogError, load_modules, validate
from src.mforce.catalog.query import select

ROOT = Path(__file__).resolve().parents[1]


class ModularCatalogTests(unittest.TestCase):
    def test_all_registered_modules_discoverable(self):
        modules = load_modules(ROOT)
        legacy = json.loads((ROOT / "src/data/funcs.json").read_text())["functions"]
        self.assertEqual({m["id"] for m in modules}, {m["id"] for m in legacy})
        self.assertEqual(len(modules), len(legacy))
        self.assertEqual(len(select(modules, enabled_only=True)), sum(bool(m["enabled"]) for m in legacy))
        self.assertEqual(len(select(modules, category="defensive")), 4)

    def test_manifest_validation_rejects_unsafe_paths_and_wrong_types(self):
        valid = load_modules(ROOT)[0].copy()
        valid.pop("manifest")
        self.assertEqual(validate(valid), [])
        for bad in ({"entry": "../escape.sh"}, {"enabled": "true"},
                    {"permission": ["invalid"]}, {"id": "../../x"},
                    {"risk": ["low"]}, {"risk": {"level": "low"}}):
            data = {**valid, **bad}
            with self.subTest(bad=bad):
                self.assertTrue(validate(data))

    def test_documented_manifest_is_valid_and_disabled(self):
        example = loader.strict_json(ROOT / "docs/examples/local-plugin/manifest.json")
        self.assertEqual(validate(example), [])
        self.assertIs(example["enabled"], False)
        self.assertNotIn(example["id"], {m["id"] for m in load_modules(ROOT)})

    def test_catalog_json_and_describe_cli(self):
        result = subprocess.run([sys.executable, "-m", "src.mforce", "catalog",
                                 "--enabled-only", "--json"],
                                cwd=ROOT, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(json.loads(result.stdout)), sum(bool(m["enabled"]) for m in load_modules(ROOT)))
        result = subprocess.run([sys.executable, "-m", "src.mforce", "describe",
                                 "sec601", "--json"],
                                cwd=ROOT, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["permission"], "local")

    def test_missing_manifest_directory_is_error(self):
        with self.assertRaises(CatalogError):
            load_modules(ROOT / "nonexistent")


class ManifestSchemaSyncTests(unittest.TestCase):
    """The documented schema and the loader must enforce the same contract."""

    @classmethod
    def setUpClass(cls):
        path = ROOT / "src/mforce/contracts/manifest.schema.json"
        cls.schema = json.loads(path.read_text(encoding="utf-8"))
        cls.valid = {k: v for k, v in load_modules(ROOT)[0].items() if k != "manifest"}

    def test_loader_constants_match_schema(self):
        props = self.schema["properties"]
        self.assertEqual(set(loader.REQUIRED), set(self.schema["required"]))
        self.assertTrue(set(loader.REQUIRED).issubset(props))
        self.assertEqual(set(loader.ALLOWED), set(props))
        self.assertIs(self.schema["additionalProperties"], False)
        self.assertEqual(set(loader.PERMISSIONS), set(props["permission"]["enum"]))
        self.assertEqual(loader.INTERFACE, props["interface"]["const"])
        self.assertEqual(loader.ID_PATTERN.pattern, props["id"]["pattern"])
        self.assertEqual(loader.ENTRY_PATTERN.pattern, props["entry"]["pattern"])

    def test_every_manifest_satisfies_schema_rules(self):
        for path in sorted((ROOT / "src/plugins").glob("*/*/manifest.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            with self.subTest(manifest=path.parent.name):
                self.assertTrue(set(self.schema["required"]).issubset(data))
                self.assertTrue(set(data).issubset(self.schema["properties"]))
                for key, rule in self.schema["properties"].items():
                    if key not in data:
                        continue
                    value = data[key]
                    if "pattern" in rule:
                        self.assertRegex(value, rule["pattern"])
                    if "enum" in rule:
                        self.assertIn(value, rule["enum"])
                    if "const" in rule:
                        self.assertEqual(value, rule["const"])
                    if rule.get("type") == "boolean":
                        self.assertIsInstance(value, bool)
                    if "minLength" in rule:
                        self.assertGreaterEqual(len(value), rule["minLength"])

    def test_loader_rejects_each_schema_violation(self):
        """Derive invalid manifests from the schema itself."""
        self.assertEqual(validate(self.valid), [])
        for key in self.schema["required"]:
            with self.subTest(missing=key):
                broken = dict(self.valid)
                broken.pop(key)
                self.assertTrue(validate(broken))
        with self.subTest(extra="unexpected"):
            self.assertTrue(validate({**self.valid, "unexpected": "x"}))
        for key, rule in self.schema["properties"].items():
            bad_values = [None, 7]
            if rule.get("type") == "string":
                bad_values.append("")
            if "pattern" in rule:
                bad_values += ["../x.sh", self.valid[key] + "\n", self.valid[key].upper() + "!"]
            if "enum" in rule:
                bad_values.append("not-" + rule["enum"][0])
            if "const" in rule:
                bad_values.append(rule["const"] + "-v2")
            if rule.get("type") == "boolean":
                bad_values += ["true", 1]
            for value in bad_values:
                if "pattern" in rule and isinstance(value, str) and re.fullmatch(rule["pattern"], value):
                    continue
                with self.subTest(key=key, value=value):
                    self.assertTrue(validate({**self.valid, key: value}),
                                    f"{key}={value!r} accepted by loader")


if __name__ == "__main__":
    unittest.main()
