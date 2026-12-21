"""Regression checks for MForce governance, documentation and privacy links."""
import json
import os
import re
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DOCS = [
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "CHANGELOG.md",
    "SUPPORT.md",
    "SECURITY.md",
    "GUIDELINES&&TERMSOFUSE.md",
    "social/ai_usage.txt",
    "social/contributors.md",
    "social/how_to_contribute.md",
    "docs/MAINTAINERS.md",
    "DSGVO/README.md",
    "DSGVO/DATENFLUESSE.md",
    "DSGVO/CHECKLISTE.md",
    "DSGVO/LOESCHUNG_UND_AUFBEWAHRUNG.md",
    "DSGVO/DATENSCHUTZHINWEISE_VORLAGE.md",
    "DSGVO/VERZEICHNIS_VORLAGE.md",
    "DSGVO/INCIDENT_RESPONSE.md",
    ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/ISSUE_TEMPLATE/bug_report.md",
    ".github/ISSUE_TEMPLATE/feature_request.md",
    ".github/ISSUE_TEMPLATE/module_request.md",
    ".github/ISSUE_TEMPLATE/custom.md",
    "docs/WEBSITE.md",
    "security-reports/README.md",
    "src/local_health/README.md",
]
BOUNTY_SCOPE = "Bug_Bounty/2026-10-13_1000_CET/scope.txt"
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache", ".pytest_cache"}
SHELL_FENCES = {"bash", "sh", "shell", "console", "zsh"}
REPO_PATH = re.compile(r"^(?:\./)?([A-Za-z0-9_.!-]+)/(?:[A-Za-z0-9_.@-]+/)*[A-Za-z0-9_.@-]*$")
# Characters and names that Windows (NTFS) refuses in a checkout path.
WINDOWS_INVALID = re.compile(r'[<>:"|?*\\\x00-\x1f]')
WINDOWS_RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?$", re.I)


def repository_files(root=ROOT):
    for current, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            yield Path(current, name).relative_to(root)


def shell_block_paths(text):
    """Yield (line, word) for repository paths used in shell code blocks."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        marker = stripped[:3]
        if marker in ("```", "~~~"):
            if fence is None:
                info = stripped[3:].strip().split()
                fence = (marker, info[0].lower() if info else "")
            elif marker == fence[0]:
                fence = None
            continue
        if fence and fence[1] in SHELL_FENCES:
            for word in line.split():
                word = word.strip("'\"").rstrip(",;")
                if REPO_PATH.match(word):
                    yield number, word


class DocumentationTests(unittest.TestCase):
    def test_required_docs_are_substantial(self):
        for path in DOCS:
            with self.subTest(path=path):
                file = ROOT / path
                self.assertTrue(file.is_file(), f"Missing documentation: {path}")
                self.assertGreater(len(file.read_text(encoding="utf-8").strip()), 280, path)

    def test_internal_markdown_links_resolve(self):
        # Check only relative links, not remote destinations or generated anchors.
        for name in ["README.md", *[p for p in DOCS if p.endswith(".md")]]:
            file = ROOT / name
            content = file.read_text(encoding="utf-8")
            for href in re.findall(r"(?<!!)\[[^\]]+\]\(([^)]+)\)", content):
                href = href.strip().split("#", 1)[0]
                if not href or href.startswith(("http://", "https://", "mailto:", "/")):
                    continue
                target = (file.parent / unquote(href)).resolve()
                with self.subTest(file=name, href=href):
                    self.assertTrue(target.is_relative_to(ROOT.resolve()))
                    self.assertTrue(target.exists(), f"{name}: broken link {href}")

    def test_module_count_and_offensive_registry(self):
        # The README is maintained independently; never assert on its wording.
        registry = json.loads((ROOT / "src/data/funcs.json").read_text(encoding="utf-8"))
        enabled = [x for x in registry["functions"] if x["enabled"]]
        self.assertEqual(len(enabled), 30)
        self.assertEqual(len({item["id"] for item in enabled}), len(enabled))
        names = {item["name"] for item in enabled}
        for module in ("TCP Port Scanner", "XSS Payload Lab", "HTTP Reflection Inspector"):
            self.assertIn(module, names)
        self.assertTrue((ROOT / "README.md").is_file())

    def test_dsgvo_templates_do_not_claim_certification(self):
        hub = (ROOT / "DSGVO/README.md").read_text(encoding="utf-8")
        template = (ROOT / "DSGVO/DATENSCHUTZHINWEISE_VORLAGE.md").read_text(encoding="utf-8")
        self.assertIn("Keine", hub)
        self.assertIn("NICHT UNVERÄNDERT VERÖFFENTLICHEN", template)
        self.assertIn("[eintragen]", template)
        flows = (ROOT / "DSGVO/DATENFLUESSE.md").read_text(encoding="utf-8")
        for term in ("rdap.org", "GitHub Pages", "Shell-History", "HTTP Reflection Inspector"):
            self.assertIn(term, flows)

    def test_github_templates_and_dependabot_config(self):
        dependabot = (ROOT / ".github/dependabot.yml").read_text(encoding="utf-8")
        self.assertIn("version: 2", dependabot)
        self.assertIn('package-ecosystem: "github-actions"', dependabot)
        for name in ("bug_report.md", "feature_request.md", "module_request.md", "custom.md"):
            content = (ROOT / ".github/ISSUE_TEMPLATE" / name).read_text(encoding="utf-8")
            self.assertTrue(content.startswith("---\n"))
            self.assertIn("about:", content)
        self.assertTrue((ROOT / ".github/ISSUE_TEMPLATE/config.yml").exists())

    def test_bounty_reward_limit_is_consistent(self):
        scope = (ROOT / BOUNTY_SCOPE).read_text(encoding="utf-8")
        self.assertIn("€70", scope)
        self.assertNotIn("€100", scope)
        self.assertIn("No automatic payout", scope)
        program = (ROOT / "Bug_Bounty/Our_Programm").read_text(encoding="utf-8")
        for href in re.findall(r"\]\(([^)]+)\)", program):
            if not href.startswith(("http://", "https://")):
                with self.subTest(href=href):
                    self.assertTrue((ROOT / "Bug_Bounty" / href).resolve().exists())
        self.assertIn(BOUNTY_SCOPE.split("/", 1)[1], program)

    def test_repository_paths_are_portable(self):
        for path in repository_files():
            for part in path.parts:
                with self.subTest(path=str(path)):
                    self.assertIsNone(WINDOWS_INVALID.search(part), "character not allowed on Windows")
                    self.assertIsNone(WINDOWS_RESERVED.match(part), "reserved name on Windows")
                    self.assertFalse(part.endswith((" ", ".")), "trailing dot or space")

    def test_portability_rules_detect_bad_names(self):
        self.assertIsNotNone(WINDOWS_INVALID.search("13.10.2026-10:00C"))
        self.assertIsNotNone(WINDOWS_RESERVED.match("aux.txt"))
        self.assertIsNone(WINDOWS_INVALID.search("2026-10-13_1000_CET"))
        self.assertIsNone(WINDOWS_INVALID.search("GUIDELINES&&TERMSOFUSE.md"))

    def test_shell_code_blocks_reference_existing_paths(self):
        top_dirs = {p.parts[0] for p in repository_files() if len(p.parts) > 1}
        for path in repository_files():
            if path.suffix.lower() != ".md":
                continue
            file = ROOT / path
            for line, word in shell_block_paths(file.read_text(encoding="utf-8")):
                if REPO_PATH.match(word).group(1) not in top_dirs:
                    continue
                with self.subTest(file=str(path), line=line, path=word):
                    self.assertTrue((ROOT / word).exists() or (file.parent / word).exists(),
                                    f"{path}:{line} uses missing path {word}")

    def test_shell_block_parser_fixture(self):
        sample = "text web/js/x.js\n```bash\nnode --check web/js/main.js\n```\n```python\nopen('web/a.py')\n```\n"
        self.assertEqual(list(shell_block_paths(sample)), [(3, "web/js/main.js")])

    def test_privacy_docs_describe_website_services(self):
        hub = (ROOT / "DSGVO/README.md").read_text(encoding="utf-8")
        flows = (ROOT / "DSGVO/DATENFLUESSE.md").read_text(encoding="utf-8")
        template = (ROOT / "DSGVO/DATENSCHUTZHINWEISE_VORLAGE.md").read_text(encoding="utf-8")
        for doc in (hub, flows, template):
            self.assertIn("Google AdSense", doc)
            self.assertIn("Firebase Authentication", doc)
        self.assertNotIn("ohne im Projekt eingebautes\n  Analytics-Skript", hub)
        self.assertNotIn("Keine eigene Analytics-Integration im Projektcode", flows)
        self.assertNotIn("enthält kein eigenes Analytics-Skript", template)
        for term in ("reports.sqlite3", "LocalStorage", "fonts.googleapis.com", "measurementId"):
            self.assertIn(term, flows)

    def test_data_flow_table_rows_are_well_formed(self):
        flows = (ROOT / "DSGVO/DATENFLUESSE.md").read_text(encoding="utf-8")
        self.assertNotIn("|\\n|", flows)
        rows = [line for line in flows.splitlines() if line.startswith("|")]
        self.assertGreater(len(rows), 15)
        for row in rows:
            with self.subTest(row=row[:60]):
                self.assertEqual(row.count("|") - row.count("\\|"), 5)

    def test_security_reports_are_marked_historical(self):
        folder = ROOT / "security-reports"
        readme = (folder / "README.md").read_text(encoding="utf-8")
        self.assertIn("historical", readme.lower())
        for report in folder.glob("*.md"):
            if report.name != "README.md":
                with self.subTest(report=report.name):
                    self.assertIn(report.name, readme)


if __name__ == "__main__":
    unittest.main()
