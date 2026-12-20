"""Tests for scripts/build_module_index.py and web/data/modules.json."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/build_module_index.py"
INDEX = ROOT / "web/data/modules.json"
SPEC = spec_from_file_location("build_module_index", SCRIPT)
builder = module_from_spec(SPEC)
SPEC.loader.exec_module(builder)

ENTRY_KEYS = {"id", "name", "category", "enabled", "permission", "entry", "version",
              "description", "author", "risk", "tags", "help_summary", "docs", "manifest"}
TOP_KEYS = {"schema", "generator", "project", "permissions", "categories", "modules"}


def run(*args, root=None):
    command = [sys.executable, str(SCRIPT), *args]
    if root is not None:
        command += ["--root", str(root)]
    return subprocess.run(command, capture_output=True, text=True, timeout=60)


def copy_sources(target):
    """Copy only the files the generator reads (plus the committed index)."""
    for relative in ("cfg/zrk391.json", "src/data/cats.json", "src/data/funcs.json",
                     "web/data/modules.json"):
        (target / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target / relative)
    shutil.copytree(ROOT / "src/plugins", target / "src/plugins")
    for help_file in (ROOT / "src/lib").glob("*/*.help"):
        destination = target / help_file.relative_to(ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(help_file, destination)


class ModuleIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = INDEX.read_text(encoding="utf-8")
        cls.index = json.loads(cls.text)
        cls.funcs = json.loads((ROOT / "src/data/funcs.json").read_text(encoding="utf-8"))["functions"]
        cls.cats = json.loads((ROOT / "src/data/cats.json").read_text(encoding="utf-8"))["categories"]

    def test_generator_is_deterministic_and_committed_file_is_current(self):
        first = builder.render(builder.build(ROOT))
        second = builder.render(builder.build(ROOT))
        self.assertEqual(first, second)
        self.assertEqual(first, self.text, "run: python3 scripts/build_module_index.py")
        self.assertTrue(self.text.endswith("\n"))
        self.assertNotRegex(self.text, r"\d{4}-\d{2}-\d{2}T\d{2}:", "no timestamps in the index")

    def test_check_mode_passes_for_the_repository(self):
        result = run("--check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("up to date", result.stdout)

    def test_check_mode_detects_stale_file_in_a_temp_copy(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_sources(root)
            self.assertEqual(run("--check", root=root).returncode, 0)

            manifest = root / "src/plugins/net/dns211/manifest.json"
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data["description"] = "Changed description for the staleness test."
            manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            before = (root / "web/data/modules.json").read_text(encoding="utf-8")
            stale = run("--check", root=root)
            self.assertEqual(stale.returncode, 1)
            self.assertIn("out of date", stale.stderr)
            self.assertIn("modules changed: dns211", stale.stderr)
            self.assertIn("Changed description", stale.stderr)
            self.assertEqual((root / "web/data/modules.json").read_text(encoding="utf-8"), before,
                             "--check must not write")

            written = run(root=root)
            self.assertEqual(written.returncode, 0, written.stderr)
            self.assertIn("wrote web/data/modules.json", written.stdout)
            self.assertEqual(run("--check", root=root).returncode, 0)
            self.assertIn("already up to date", run(root=root).stdout)

            (root / "web/data/modules.json").unlink()
            missing = run("--check", root=root)
            self.assertEqual(missing.returncode, 1)
            self.assertIn("file is missing", missing.stderr)

    def test_inconsistent_registry_is_an_error(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            copy_sources(root)
            funcs_path = root / "src/data/funcs.json"
            funcs = json.loads(funcs_path.read_text(encoding="utf-8"))
            funcs["functions"].append({"id": "zzz999", "entry": "zzz999.sh", "name": "Ghost",
                                       "category": "util", "enabled": True})
            funcs_path.write_text(json.dumps(funcs), encoding="utf-8")
            result = run("--check", root=root)
            self.assertEqual(result.returncode, 2)
            self.assertIn("zzz999", result.stderr)

            funcs["functions"].pop()
            funcs["functions"][0]["name"] = "Renamed only in funcs.json"
            funcs_path.write_text(json.dumps(funcs), encoding="utf-8")
            result = run(root=root)
            self.assertEqual(result.returncode, 2)
            self.assertIn("name differs", result.stderr)

    def test_every_registered_module_is_present(self):
        ids = [module["id"] for module in self.index["modules"]]
        self.assertEqual(ids, sorted(ids), "modules are sorted by id")
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), {item["id"] for item in self.funcs})
        manifests = {path.parent.name for path in (ROOT / "src/plugins").glob("*/*/manifest.json")}
        self.assertEqual(set(ids), manifests)

    def test_data_matches_registry_and_manifests(self):
        sys.path.insert(0, str(ROOT))
        try:
            from src.mforce.catalog.loader import load_modules
        finally:
            sys.path.remove(str(ROOT))
        catalog = {module["id"]: module for module in load_modules(ROOT)}
        funcs = {item["id"]: item for item in self.funcs}
        cats = {item["id"]: item for item in self.cats}
        for module in self.index["modules"]:
            with self.subTest(module=module["id"]):
                manifest = catalog[module["id"]]
                for key in ("name", "entry", "enabled", "permission", "version", "description"):
                    self.assertEqual(module[key], manifest[key], key)
                for key in ("name", "entry", "enabled"):
                    self.assertEqual(module[key], funcs[module["id"]][key], key)
                self.assertEqual(module["category"]["id"], funcs[module["id"]]["category"])
                self.assertEqual(module["category"]["name"], cats[module["category"]["id"]]["name"])
                self.assertEqual(module["manifest"], manifest["manifest"])
        self.assertEqual([c["id"] for c in self.index["categories"]], [c["id"] for c in self.cats])
        for category in self.index["categories"]:
            members = [m for m in self.index["modules"] if m["category"]["id"] == category["id"]]
            self.assertEqual(category["modules"], len(members))
            self.assertEqual(category["enabled_modules"], sum(m["enabled"] for m in members))

    def test_schema_of_index_and_entries(self):
        self.assertEqual(set(self.index), TOP_KEYS)
        self.assertEqual(self.index["schema"], builder.SCHEMA_VERSION)
        self.assertEqual(self.index["generator"],
                         {"name": "scripts/build_module_index.py", "version": builder.GENERATOR_VERSION})
        project = json.loads((ROOT / "cfg/zrk391.json").read_text(encoding="utf-8"))
        self.assertEqual(self.index["project"]["version"], project["version"])
        self.assertEqual(self.index["project"]["repository"], project["repository"])
        self.assertEqual(set(self.index["permissions"]),
                         {"local", "passive-network", "authorized-network", "maintenance"})
        for key, info in self.index["permissions"].items():
            self.assertEqual(set(info), {"label", "explanation"}, key)
            self.assertTrue(info["label"].strip() and info["explanation"].strip())
        for module in self.index["modules"]:
            with self.subTest(module=module["id"]):
                self.assertEqual(set(module), ENTRY_KEYS)
                self.assertRegex(module["id"], r"^[a-z]{3}[0-9]{3}$")
                self.assertRegex(module["entry"], r"^[A-Za-z0-9_-]+\.sh$")
                self.assertIsInstance(module["enabled"], bool)
                self.assertIn(module["permission"], self.index["permissions"])
                self.assertEqual(set(module["category"]), {"id", "name"})
                for key in ("name", "description", "version"):
                    self.assertTrue(isinstance(module[key], str) and module[key].strip(), key)
                self.assertEqual(module["docs"],
                                 f"src/plugins/{module['category']['id']}/{module['id']}/README.md")
                self.assertTrue((ROOT / module["docs"]).is_file())
                help_file = ROOT / "src/lib" / module["id"] / f"{module['id']}.help"
                if help_file.is_file():
                    first = next(line for line in help_file.read_text(encoding="utf-8").splitlines()
                                 if line.strip())
                    self.assertEqual(module["help_summary"], " ".join(first.split()))
                else:
                    self.assertIsNone(module["help_summary"])
                if module["enabled"]:
                    self.assertTrue((ROOT / "src/functions" / module["entry"]).is_file())
                    self.assertIsNotNone(module["help_summary"])

    def test_generator_is_stdlib_only(self):
        source = SCRIPT.read_text(encoding="utf-8")
        imports = {line.split()[1].split(".")[0] for line in source.splitlines()
                   if line.startswith(("import ", "from "))}
        self.assertLessEqual(imports, set(sys.stdlib_module_names))
        self.assertTrue(source.startswith("#!/usr/bin/env python3\n"))

    def test_ci_workflow_checks_the_index(self):
        workflow = (ROOT / ".github/workflows/modularity.yml").read_text(encoding="utf-8")
        self.assertIn("run: python3 scripts/build_module_index.py --check", workflow)


if __name__ == "__main__":
    unittest.main()
