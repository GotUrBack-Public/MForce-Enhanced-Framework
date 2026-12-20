"""Arrow-key navigation model and the menu tree built from the console."""
import io
import tempfile
import unittest
from pathlib import Path

from src.mforce.console import MForceConsole
from src.mforce.tui import Menu, Row, TuiModel, build_root
from src.mforce.tui.model import BACK, COMMAND, PROMPT

ROOT = Path(__file__).resolve().parents[1]


class ModelTests(unittest.TestCase):
    def menu(self):
        return Menu("Root", [
            Row("Alpha", COMMAND, command="alpha"),
            Row("Ask", PROMPT, template="set X {}", prompt_label="X"),
            Row("Deeper", "branch", builder=lambda: Menu("Deep", [Row("Back", BACK)])),
            Row("Quit", "quit"),
        ])

    def test_move_wraps(self):
        m = TuiModel(self.menu())
        self.assertEqual(m.cursor(), 0)
        m.move(-1)
        self.assertEqual(m.cursor(), 3)
        m.move(1)
        self.assertEqual(m.cursor(), 0)

    def test_command_selection(self):
        m = TuiModel(self.menu())
        self.assertEqual(m.select(), ("command", "alpha"))

    def test_prompt_fill(self):
        m = TuiModel(self.menu())
        m.move_to(1)
        kind, row = m.select()
        self.assertEqual(kind, "prompt")
        self.assertEqual(m.fill_prompt(row, "42"), "set X 42")

    def test_branch_and_back(self):
        m = TuiModel(self.menu())
        m.move_to(2)
        kind, menu = m.select()
        self.assertEqual(kind, "navigate")
        self.assertEqual(m.current_menu().title, "Deep")
        self.assertEqual(m.depth, 2)
        m.back()
        self.assertEqual(m.depth, 1)

    def test_quit_sets_done(self):
        m = TuiModel(self.menu())
        m.move_to(3)
        m.select()
        self.assertTrue(m.done)

    def test_empty_menu_rejected(self):
        with self.assertRaises(ValueError):
            Menu("x", [])


class MenuTreeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.console = MForceConsole(ROOT, base=Path(self.tmp.name), stdout=io.StringIO())

    def tearDown(self):
        self.tmp.cleanup()

    def test_root_menu_sections(self):
        root = build_root(self.console)
        labels = [r.label for r in root.rows]
        self.assertIn("Modules", labels)
        self.assertIn("External tools", labels)
        self.assertIn("Workspaces", labels)

    def test_navigate_into_module_selects_it(self):
        m = TuiModel(build_root(self.console))
        m.move_to(0)  # Modules
        m.select()
        self.assertGreater(len(m.current_menu().rows), 1)
        m.move_to(0)  # first module
        kind, _ = m.select()
        self.assertEqual(kind, "navigate")
        self.assertIsNotNone(self.console.selected)
        labels = [r.label for r in m.current_menu().rows]
        self.assertIn("Run", labels)

    def test_tools_menu_lists_adapters(self):
        m = TuiModel(build_root(self.console))
        m.move_to(1)  # External tools
        m.select()
        labels = " ".join(r.label for r in m.current_menu().rows)
        self.assertIn("nmap", labels)


if __name__ == "__main__":
    unittest.main()
