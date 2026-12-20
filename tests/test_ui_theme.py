"""Terminal rendering and keyboard shortcuts; no external Python dependencies."""
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


def bash(code, data='', **environment):
    return subprocess.run(
        ['bash', '-c', code], input=data, capture_output=True, text=True,
        cwd=ROOT, timeout=12,
        env={**os.environ, 'TERM': 'dumb', 'NO_COLOR': '', **environment},
    )


class TerminalUiRegression(unittest.TestCase):
    def test_narrow_renderer_and_colorless_output(self):
        result = bash('source src/core/runtime.sh; source src/ui/theme.lib; '
                      'MF_UI_COLUMNS=36 MF_UI_FORCE_COMPACT=1 mf_ui_header "MAIN MENU" "LINUX"; '
                      'mf_ui_section "WORKSPACES"; '
                      'mf_ui_row 1 "Network Information" "READY" 1; '
                      'mf_ui_footer "FULL HELP" "Q  Exit"')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('MAIN MENU', result.stdout)
        self.assertIn('Network Information', result.stdout)
        self.assertIn('Q  Exit', result.stdout)
        self.assertNotIn('\x1b', result.stdout)
        self.assertTrue(all(len(line) <= 36 for line in result.stdout.splitlines()), result.stdout)

    def test_long_content_is_clipped(self):
        result = bash('source src/core/runtime.sh; source src/ui/theme.lib; '
                      'MF_UI_COLUMNS=32 MF_UI_FORCE_COMPACT=1 mf_ui_header "FUNCTION PREVIEW" "VERY LONG TITLE"; '
                      'mf_ui_row 9 "This is an intentionally excessive module title" "some metadata" 1')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(all(len(line) <= 32 for line in result.stdout.splitlines()), result.stdout)

    def test_vi_navigation_numbers_and_help(self):
        for data, expected in [('j', 'DOWN'), ('k', 'UP'), ('?', 'HELP'), ('2', 'DIGIT_2'),
                               ('\x1b[H', 'HOME'), ('\x1b[F', 'END')]:
            with self.subTest(data=data):
                result = bash('source src/core/runtime.sh; mf_read_key; printf "%s" "$MF_KEY"', data)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, expected)

    def test_linux_platform_label(self):
        result = bash('source src/core/runtime.sh; source src/ui/theme.lib; mf_ui_platform', PREFIX='')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(result.stdout, ('LINUX', 'UNIX'))


    def test_child_runner_restores_interrupt_trap_and_reports_status(self):
        result = bash('source src/core/runtime.sh; source src/ui/theme.lib; source src/ui/process.lib; '
                      'trap "exit 130" INT; mf_ui_run_child bash -c "exit 7"; '
                      'printf "status=%s child=%s\\n" "$?" "$MF_CHILD_STATUS"; trap -p INT')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('status=7 child=7', result.stdout)
        self.assertIn("trap -- 'exit 130' SIGINT", result.stdout)

    def test_child_runner_survives_interrupted_child(self):
        # The child is killed by SIGINT; the caller continues and sees status 130.
        result = bash('source src/core/runtime.sh; source src/ui/theme.lib; source src/ui/process.lib; '
                      'mf_ui_run_child bash -c "kill -INT \\$\\$"; s=$?; '
                      'printf "%s %s\\n" "$s" "$(mf_ui_child_outcome "$s")"; '
                      'mf_ui_child_report Scan "$s"')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('130 interrupted', result.stdout)
        self.assertIn('Scan was interrupted (Ctrl+C).', result.stdout)

    def test_child_outcomes(self):
        result = bash('source src/core/runtime.sh; source src/ui/theme.lib; source src/ui/process.lib; '
                      'for s in 0 1 130 255; do mf_ui_child_outcome "$s"; echo; done')
        self.assertEqual(result.stdout.split(), ['completed', 'failed', 'interrupted', 'failed'])

    def test_wait_enter_never_blocks_without_terminal(self):
        result = bash('source src/core/runtime.sh; source src/ui/theme.lib; source src/ui/process.lib; '
                      'mf_ui_wait_enter "Press Enter"; echo done', data='')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'done')

    def test_keyboard_guide_mentions_ctrl_c(self):
        result = bash('source src/core/runtime.sh; source src/ui/theme.lib; mf_ui_help', data='q')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('CTRL+C', result.stdout)

if __name__ == '__main__':
    unittest.main()
