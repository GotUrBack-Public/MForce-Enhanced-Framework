"""The curses front end for the arrow-key console.

This module renders the current menu and translates key presses into calls on
:class:`mforce.tui.model.TuiModel`; all behaviour lives in the model, the menu
builders and the console engine. It is deliberately isolated from that logic
because it cannot be exercised without a real terminal.

Design notes that matter for how it looks and behaves:

* the whole screen is erased and redrawn on every key, so moving never leaves
  stale rows behind;
* a detail panel explains the highlighted row as you move;
* multi-line command output (info, reports, the audit trail, ...) opens in a
  scrollable pager instead of being crushed into the status line;
* running a module or external tool spawns a real process, so curses is
  suspended first and restored afterwards -- the tool draws on a clean terminal
  and never corrupts the menu.

Keys: arrows or j/k move, Enter selects, Left/Backspace/h go back, PgUp/PgDn
scroll a pager, q quits. Standard library only.
"""
from __future__ import annotations

import io

from .. import __version__
from ..console import MForceConsole
from .menus import build_root
from .model import TuiModel

TITLE = f"MForce {__version__}  \u2014  authorized security operations console"
FOOTER = "\u2191\u2193/j k move   \u21b5 select   \u2190/Backspace back   q quit"
READY = "Ready. Active modules run only inside an authorized, in-scope engagement."


class _Session:
    """Owns the console engine and runs commands with output captured or live."""

    def __init__(self, root, base, operator):
        self.console = MForceConsole(root, base=base, operator=operator,
                                     stdout=io.StringIO())

    def dispatch(self, command):
        """Run *command* with output captured; return it as text."""
        buffer = io.StringIO()
        saved = self.console.stdout
        self.console.stdout = buffer
        try:
            self.console.onecmd(command)
        finally:
            self.console.stdout = saved
        return buffer.getvalue().rstrip("\n")

    def run_live(self, command):
        """Run *command* with output going straight to the real terminal."""
        import sys
        saved = self.console.stdout
        self.console.stdout = sys.stdout
        try:
            self.console.onecmd(command)
        finally:
            self.console.stdout = saved

    def selected_label(self):
        selected = self.console.selected
        return selected.get("id", "?") if selected else "?"

    def active_workspace(self):
        from ..workspace import store
        return store.get_active(self.console.base) or "(none)"


def run(root, base=None, operator=""):
    """Start the curses application. Requires a real terminal."""
    import curses

    session = _Session(root, base, operator)
    model = TuiModel(build_root(session.console))
    curses.wrapper(_loop, model, session)


# -- rendering helpers ------------------------------------------------------
def _put(stdscr, y, x, text, attr=0):
    """addstr that silently clips to the window instead of raising."""
    import curses

    height, width = stdscr.getmaxyx()
    if y < 0 or y >= height or x < 0 or x >= width:
        return
    text = text[: width - 1 - x]
    try:
        stdscr.addstr(y, x, text, attr)
    except curses.error:
        pass


def _init_colors():
    import curses

    if not curses.has_colors():
        return
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)                  # headings / rules
    curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_CYAN)  # selected row / title bar
    curses.init_pair(3, curses.COLOR_YELLOW, -1)                # status / hints


def _pair(n, fallback):
    import curses

    return curses.color_pair(n) if curses.has_colors() else fallback


def _loop(stdscr, model, session):
    import curses

    curses.curs_set(0)
    stdscr.keypad(True)
    _init_colors()
    status = READY
    while not model.done:
        _render(stdscr, model, session, status)
        try:
            key = stdscr.getch()
        except KeyboardInterrupt:
            break
        if key in (curses.KEY_UP, ord("k")):
            model.move(-1)
        elif key in (curses.KEY_DOWN, ord("j")):
            model.move(1)
        elif key in (curses.KEY_HOME,):
            model.move_to(0)
        elif key in (curses.KEY_END,):
            model.move_to(len(model.current_menu().rows) - 1)
        elif key in (curses.KEY_LEFT, curses.KEY_BACKSPACE, 127, 8, ord("h")):
            model.back()
        elif key in (ord("q"), ord("Q")):
            break
        elif key in (curses.KEY_ENTER, 10, 13, curses.KEY_RIGHT, ord("l")):
            status = _activate(stdscr, model, session) or status


def _render(stdscr, model, session, status):
    import curses

    stdscr.erase()
    height, width = stdscr.getmaxyx()

    # Title bar.
    _put(stdscr, 0, 0, (" " + TITLE).ljust(width - 1),
         _pair(2, curses.A_REVERSE) | curses.A_BOLD)

    # Breadcrumb (left) and active workspace (right).
    crumb = model.breadcrumb()
    workspace = "workspace: " + session.active_workspace()
    _put(stdscr, 1, 1, crumb, curses.A_BOLD)
    _put(stdscr, 1, max(1, width - 1 - len(workspace)), workspace,
         _pair(3, curses.A_DIM))
    try:
        stdscr.hline(2, 0, curses.ACS_HLINE, width)
    except curses.error:
        pass

    # Menu list, scrolled so the cursor is always visible.
    menu = model.current_menu()
    cursor = model.cursor()
    top = 3
    detail_lines = 2
    list_bottom = height - (detail_lines + 3)      # leave room for detail, rule, footer, status
    visible = max(1, list_bottom - top + 1)
    first = max(0, min(cursor - visible + 1, len(menu.rows) - visible))
    first = max(0, first)
    for offset in range(visible):
        index = first + offset
        if index >= len(menu.rows):
            break
        row = menu.rows[index]
        selected = index == cursor
        marker = " \u25b8 " if selected else "   "
        line = (marker + row.label)[: width - 1]
        y = top + offset
        if selected:
            _put(stdscr, y, 0, line.ljust(width - 1), _pair(2, curses.A_REVERSE))
        else:
            _put(stdscr, y, 0, line)
    if len(menu.rows) > visible:
        _put(stdscr, top, width - 4, f"{cursor + 1}/{len(menu.rows)}",
             _pair(3, curses.A_DIM))

    # Detail panel for the highlighted row.
    rule_y = height - (detail_lines + 2)
    try:
        stdscr.hline(rule_y, 0, curses.ACS_HLINE, width)
    except curses.error:
        pass
    detail = model.current_row().detail or ""
    for i, chunk in enumerate(_wrap(detail, width - 2)[:detail_lines]):
        _put(stdscr, rule_y + 1 + i, 1, chunk, _pair(1, 0))

    # Footer and status.
    _put(stdscr, height - 2, 1, FOOTER, _pair(3, curses.A_DIM))
    _put(stdscr, height - 1, 1, status[: width - 2], curses.A_BOLD)
    stdscr.refresh()


def _wrap(text, width):
    """Wrap *text* to *width* without importing textwrap for one call."""
    if width <= 0:
        return [""]
    words = text.split()
    if not words:
        return [""]
    lines, current = [], ""
    for word in words:
        candidate = (current + " " + word).strip()
        if len(candidate) <= width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word[:width]
    if current:
        lines.append(current)
    return lines


# -- actions ----------------------------------------------------------------
def _activate(stdscr, model, session):
    kind, payload = model.select()
    if kind == "navigate":
        return f"opened {payload.title}"
    if kind == "back":
        return ""
    if kind == "quit":
        return "bye"
    if kind == "command":
        return _run_command(stdscr, model, session, payload)
    if kind == "prompt":
        value = _read_line(stdscr, payload.prompt_label)
        if value is None:
            return "cancelled"
        return _run_command(stdscr, model, session, model.fill_prompt(payload, value))
    return ""


def _run_command(stdscr, model, session, command):
    """Dispatch *command*: spawn live for 'run', else capture and show it."""
    if command == "run":
        return _run_live(stdscr, session)
    output = session.dispatch(command)
    if not output:
        return "done"
    lines = output.splitlines()
    if len(lines) > 1:
        _pager(stdscr, command, lines)
        return f"{command}: {len(lines)} line(s)"
    return lines[0]


def _run_live(stdscr, session):
    """Suspend curses, run the module/tool on the real terminal, then restore."""
    import curses

    label = session.selected_label()
    curses.def_prog_mode()
    curses.endwin()
    try:
        print("\n" + "=" * 70)
        print(f"  MForce :: running {label}")
        print("=" * 70)
        session.run_live("run")
        print("-" * 70)
        try:
            input("  press Enter to return to the menu ")
        except (EOFError, KeyboardInterrupt):
            pass
    finally:
        curses.reset_prog_mode()
        try:
            curses.flushinp()
        except curses.error:
            pass
        stdscr.clear()
        stdscr.refresh()
    return f"ran {label}"


def _pager(stdscr, title, lines):
    """Show *lines* full-screen with scrolling until the operator leaves."""
    import curses

    offset = 0
    while True:
        stdscr.erase()
        height, width = stdscr.getmaxyx()
        header = f" {title} ".center(width - 1, "\u2500")
        _put(stdscr, 0, 0, header, _pair(1, curses.A_BOLD) | curses.A_BOLD)
        body_rows = height - 2
        offset = max(0, min(offset, max(0, len(lines) - body_rows)))
        for i in range(body_rows):
            index = offset + i
            if index >= len(lines):
                break
            _put(stdscr, 1 + i, 0, lines[index])
        more = ""
        if len(lines) > body_rows:
            more = f"  ({offset + 1}-{min(offset + body_rows, len(lines))} of {len(lines)})"
        _put(stdscr, height - 1, 1,
             "\u2191\u2193 scroll   PgUp/PgDn page   q/\u21b5 back" + more,
             _pair(3, curses.A_DIM))
        stdscr.refresh()
        key = stdscr.getch()
        if key in (ord("q"), ord("Q"), curses.KEY_ENTER, 10, 13,
                   curses.KEY_LEFT, curses.KEY_BACKSPACE, 127, 8):
            return
        if key in (curses.KEY_UP, ord("k")):
            offset -= 1
        elif key in (curses.KEY_DOWN, ord("j")):
            offset += 1
        elif key == curses.KEY_NPAGE:
            offset += body_rows
        elif key == curses.KEY_PPAGE:
            offset -= body_rows
        elif key == curses.KEY_HOME:
            offset = 0
        elif key == curses.KEY_END:
            offset = len(lines)


def _read_line(stdscr, label):
    import curses

    height, width = stdscr.getmaxyx()
    curses.echo()
    curses.curs_set(1)
    prompt = (label + ": ")[: width - 1]
    _put(stdscr, height - 1, 0, " " * (width - 1))
    _put(stdscr, height - 1, 0, prompt, _pair(3, curses.A_BOLD))
    try:
        raw = stdscr.getstr(height - 1, min(len(prompt), width - 1), 256)
    except curses.error:
        raw = b""
    finally:
        curses.noecho()
        curses.curs_set(0)
    text = raw.decode("utf-8", "replace").strip() if raw else ""
    return text or None
