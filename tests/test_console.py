"""Operator console: the gate, audit and run flow driven non-interactively."""
import io
import tempfile
import unittest
from pathlib import Path

from src.mforce import audit
from src.mforce.console import run_commands
from src.mforce.workspace import store

ROOT = Path(__file__).resolve().parents[1]


class Spawn:
    """Records invocations instead of launching a process."""

    def __init__(self, status=0):
        self.calls = []
        self.status = status

    def __call__(self, argv, cwd):
        self.calls.append((argv, cwd))
        return self.status


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.out = io.StringIO()
        self.spawn = Spawn()

    def tearDown(self):
        self.tmp.cleanup()

    def drive(self, commands):
        run_commands(ROOT, commands, base=self.base, operator="tester",
                     spawn=self.spawn, stdout=self.out)
        return self.out.getvalue()

    def test_run_refused_without_authorization(self):
        text = self.drive([
            'workspace new "Lab"',
            "workspace scope add 203.0.113.0/24",
            "use tcp401",
            "set TARGET 203.0.113.10",
            "run",
        ])
        self.assertIn("refused", text)
        self.assertIn("no signed authorization", text)
        self.assertEqual(self.spawn.calls, [])

    def test_run_allowed_after_authorization(self):
        self.drive([
            'workspace new "Lab"',
            "workspace scope add 203.0.113.0/24",
            "workspace authorize CISO ROE-1 note",
            "use tcp401",
            "set TARGET 203.0.113.10",
            "run",
        ])
        self.assertEqual(len(self.spawn.calls), 1)
        argv, cwd = self.spawn.calls[0]
        self.assertEqual(argv[0], "bash")
        self.assertIn("src/functions/tcp401.sh", argv[1])
        self.assertIn("203.0.113.10", argv)
        self.assertIn("--authorized", argv)

    def test_run_refused_out_of_scope(self):
        self.drive([
            'workspace new "Lab"',
            "workspace scope add 203.0.113.0/24",
            "workspace authorize CISO ROE-1",
            "use tcp401",
            "set TARGET 8.8.8.8",
            "run",
        ])
        self.assertEqual(self.spawn.calls, [])

    def test_missing_required_option_blocks_run(self):
        text = self.drive([
            'workspace new "Lab"',
            "workspace scope add 203.0.113.0/24",
            "workspace authorize CISO ROE-1",
            "use tcp401",
            "run",
        ])
        self.assertIn("missing required option", text)
        self.assertEqual(self.spawn.calls, [])

    def test_local_module_runs_without_engagement(self):
        text = self.drive(["use hsh701", "run"])
        self.assertIn("authorized", text)
        self.assertEqual(len(self.spawn.calls), 1)

    def test_search_and_unknown_module(self):
        text = self.drive(["search auditor", "use zzz999"])
        self.assertIn("item(s).", text)
        self.assertIn("no such module or tool", text)

    def test_audit_trail_records_decisions(self):
        self.drive([
            'workspace new "Lab"',
            "workspace scope add 203.0.113.0/24",
            "use tcp401",
            "set TARGET 203.0.113.10",
            "run",  # refused
        ])
        entries = audit.read(self.base)
        actions = [e["action"] for e in entries]
        self.assertIn("workspace-new", actions)
        self.assertIn("module-run", actions)
        run_entry = [e for e in entries if e["action"] == "module-run"][0]
        self.assertEqual(run_entry["decision"], "refused")

    def test_report_written_to_file(self):
        path = self.base / "report.md"
        self.drive([
            'workspace new "Lab"',
            "workspace scope add 203.0.113.0/24",
            f"report markdown {path}",
        ])
        self.assertTrue(path.is_file())
        self.assertIn("Engagement report", path.read_text(encoding="utf-8"))

    def test_run_is_logged_in_engagement(self):
        self.drive([
            'workspace new "Lab"',
            "workspace scope add 203.0.113.0/24",
            "workspace authorize CISO ROE-1",
            "use tcp401",
            "set TARGET 203.0.113.10",
            "run",
        ])
        eng = store.load("lab", self.base)
        self.assertEqual(len(eng.run_log), 1)
        self.assertEqual(eng.run_log[0]["module"], "tcp401")


if __name__ == "__main__":
    unittest.main()
