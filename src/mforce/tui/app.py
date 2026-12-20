"""The curses front end for the arrow-key console.

This module only renders the current menu and translates key presses into
calls on :class:`mforce.tui.model.TuiModel`; all behaviour lives in the model,
the menu builders and the console engine. It is intentionally small because it
cannot be exercised without a real terminal. Use the arrow keys (or j/k) to
move, Enter to select, Left/Backspace to go back and q to quit.

Standard library only.
"""
from __future__ import annotations

import io

from ..console import MForceConsole
from .menus import build_root
from .model import TuiModel

BANNER = "M F O R C E   \u2014   authorized security operations console"


class _Session:
    """Holds the console engine and captures its text output for display."""

    def __init__(self, root, base, operator):
        self._buffer = io.StringIO()
        self.console = MForceConsole(root, base=base, operator=operator, stdout=self._buffer)

    def dispatch(self, command):
        before = self._buffer.tell()
        self.console.onecmd(command)
        self._buffer.seek(before)
        return self._buffer.read().strip()

    def active_workspace(self):
        from ..workspace import store
        return store.get_active(self.console.base) or "(none)"


def run(root, base=None, operator=""):
    """Start the curses application. Requires a real terminal."""
    import curses

    session = _Session(root, base, operator)
    model = TuiModel(build_root(session.console))
    curses.wrapper(_loop, model, session)


def _loop(stdscr, model, session):
    import curses

    curses.curs_set(0)
    stdscr.keypad(True)
    _init_colors()
    status = "Ready. Active modules run only inside an authorized, in-scope engagement."
    while not model.done:
        _render(stdscr, model, session, status)
        key = stdscr.getch()
        if key in (curses.KEY_UP, ord("k")):
            model.move(-1)
        elif key in (curses.KEY_DOWN, ord("j")):
            model.move(1)
        elif key in (curses.KEY_LEFT, curses.KEY_BACKSPACE, 127, 8, ord("h")):
            model.back()
        elif key in (ord("q"), ord("Q")):
            break
        elif key in (curses.KEY_ENTER, 10, 13):
            status = _activate(stdscr, model, session)


def _activate(stdscr, model, session):
    kind, payload = model.select()
    if kind == "command":
        session.last = session.dispatch(payload)
        return session.last.splitlines()[-1] if session.last else "done"
    if kind == "prompt":
        value = _read_line(stdscr, payload.prompt_label)
        if value is None:
            return "cancelled"
        session.last = session.dispatch(model.fill_prompt(payload, value))
        return session.last.splitlines()[-1] if session.last else "done"
    if kind == "quit":
        return "bye"
    return ""


def _read_line(stdscr, label):
    import curses

    height, width = stdscr.getmaxyx()
    curses.echo()
    curses.curs_set(1)
    stdscr.move(height - 1, 0)
    stdscr.clrtoeol()
    stdscr.addstr(height - 1, 0, (label + ": ")[: width - 1])
    try:
        raw = stdscr.getstr(height - 1, min(len(label) + 2, width - 1), 256)
    finally:
        curses.noecho()
        curses.curs_set(0)
    text = raw.decode("utf-8", "replace").strip() if raw else ""
    return text or None


def _init_colors():
    import curses

    if not curses.has_colors():
        return
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)     # header
    curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_CYAN)  # selection
    curses.init_pair(3, curses.COLOR_YELLOW, -1)   # status


def _render(stdscr, model, session, status):
    import curses

    stdscr.erase()
    height, width = stdscr.getmaxyx()
    header = BANNER[: width - 1]
    attr = curses.color_pair(1) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD
    stdscr.addstr(0, 0, header, attr)
    crumb = (model.breadcrumb() + "    [workspace: " + session.active_workspace() + "]")[: width - 1]
    stdscr.addstr(1, 0, crumb)
    stdscr.hline(2, 0, curses.ACS_HLINE, width)

    menu = model.current_menu()
    top = 3
    for index, row in enumerate(menu.rows):
        line = (" > " if index == model.cursor() else "   ") + row.label
        line = line[: width - 1]
        y = top + index
        if y >= height - 2:
            break
        if index == model.cursor():
            sel = curses.color_pair(2) if curses.has_colors() else curses.A_REVERSE
            stdscr.addstr(y, 0, line.ljust(width - 1), sel)
        else:
            stdscr.addstr(y, 0, line)

    footer = ("  arrows/j-k move  .  Enter select  .  Left/Backspace back  .  q quit")[: width - 1]
    stdscr.addstr(height - 2, 0, footer[: width - 1],
                  curses.color_pair(3) if curses.has_colors() else curses.A_DIM)
    stdscr.addstr(height - 1, 0, status[: width - 1])
    stdscr.refresh()
