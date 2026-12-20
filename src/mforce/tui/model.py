"""A terminal-independent navigation model for the arrow-key menu.

All menu structure and cursor movement lives here, with no curses dependency,
so the whole navigation can be unit-tested. The curses front end in
:mod:`mforce.tui.app` only renders the current menu and feeds key presses to
this model.

A :class:`Row` is either a branch (opens a submenu, built lazily so module and
workspace lists stay live), a command (a console command string the front end
dispatches to :class:`mforce.console.MForceConsole`), a prompt (ask for a value
then dispatch a formatted command), or a control row (back/quit).

Standard library only.
"""
from __future__ import annotations

import dataclasses


BRANCH, COMMAND, PROMPT, BACK, QUIT = "branch", "command", "prompt", "back", "quit"


@dataclasses.dataclass
class Row:
    label: str
    kind: str
    builder: object = None      # BRANCH: callable() -> Menu
    command: str = ""           # COMMAND: the console command
    template: str = ""          # PROMPT: command template with one {} for the value
    prompt_label: str = ""      # PROMPT: what to ask the operator
    detail: str = ""            # a one-line explanation shown in the detail panel


@dataclasses.dataclass
class Menu:
    title: str
    rows: list

    def __post_init__(self):
        if not self.rows:
            raise ValueError("a menu needs at least one row")


class TuiModel:
    """A stack of menus with a cursor on the current one."""

    def __init__(self, root):
        self._stack = [[root, 0]]
        self.done = False
        self.last_output = ""

    # -- state ----------------------------------------------------------
    @property
    def depth(self):
        return len(self._stack)

    def current_menu(self):
        return self._stack[-1][0]

    def cursor(self):
        return self._stack[-1][1]

    def current_row(self):
        menu, index = self._stack[-1]
        return menu.rows[index]

    def breadcrumb(self):
        return " > ".join(frame[0].title for frame in self._stack)

    # -- movement -------------------------------------------------------
    def move(self, delta):
        frame = self._stack[-1]
        count = len(frame[0].rows)
        frame[1] = (frame[1] + delta) % count

    def move_to(self, index):
        frame = self._stack[-1]
        if 0 <= index < len(frame[0].rows):
            frame[1] = index

    # -- actions --------------------------------------------------------
    def select(self):
        """Act on the current row.

        Returns one of: ``("command", str)``, ``("prompt", Row)``,
        ``("navigate", Menu)``, ``("back", None)`` or ``("quit", None)``.
        """
        row = self.current_row()
        if row.kind == BRANCH:
            menu = row.builder()
            self._stack.append([menu, 0])
            return ("navigate", menu)
        if row.kind == COMMAND:
            return ("command", row.command)
        if row.kind == PROMPT:
            return ("prompt", row)
        if row.kind == BACK:
            self.back()
            return ("back", None)
        if row.kind == QUIT:
            self.done = True
            return ("quit", None)
        raise ValueError(f"unknown row kind: {row.kind}")

    def back(self):
        if len(self._stack) > 1:
            self._stack.pop()
            return True
        return False

    def fill_prompt(self, row, value):
        """Return the command string for a PROMPT row given the entered value."""
        return row.template.format(value)
