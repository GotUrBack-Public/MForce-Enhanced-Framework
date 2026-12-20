"""Build the arrow-key menu tree from a live console instance.

The menus are a thin front over :class:`mforce.console.MForceConsole`: every
leaf dispatches an ordinary console command, so the authorization gate, audit
trail and run logic are exactly the same whether the operator types commands or
navigates with the arrow keys. Branch builders read live state (the module
catalog, installed tools, stored engagements) each time they open, so lists
never go stale. Standard library only.
"""
from __future__ import annotations

from .model import BACK, COMMAND, PROMPT, QUIT, Menu, Row
from ..workspace import store


def _back_row():
    return Row("Back", BACK)


def build_root(console):
    """Return the top-level menu for *console*."""
    return Menu("MForce", [
        Row("Modules", "branch", builder=lambda: _modules_menu(console)),
        Row("External tools", "branch", builder=lambda: _tools_menu(console)),
        Row("Workspaces", "branch", builder=lambda: _workspace_menu(console)),
        Row("Findings (active engagement)", COMMAND, command="findings"),
        Row("Report (Markdown)", COMMAND, command="report markdown"),
        Row("Audit trail", COMMAND, command="audit"),
        Row("Quit", QUIT),
    ])


def _modules_menu(console):
    rows = []
    for mid in sorted(console.modules):
        module = console.modules[mid]
        label = f"{mid}  {module['name']}" + ("" if module["enabled"] else "  (disabled)")
        rows.append(Row(label, "branch", builder=lambda m=mid: _item_menu(console, m)))
    rows.append(_back_row())
    return Menu("Modules", rows)


def _tools_menu(console):
    rows = []
    for tid in sorted(console.adapters):
        adapter = console.adapters[tid]
        state = "installed" if adapter.available() else "not installed"
        rows.append(Row(f"{tid}  {adapter.name}  ({state})", "branch",
                        builder=lambda t=tid: _item_menu(console, t)))
    rows.append(_back_row())
    return Menu("External tools", rows)


def _item_menu(console, item_id):
    """Select the module/tool in the console, then offer its options and run."""
    console.onecmd(f"use {item_id}")
    manifest = console.selected or {}
    rows = [
        Row("Info", COMMAND, command="info"),
        Row("Show options", COMMAND, command="show options"),
    ]
    for opt in manifest.get("options", []):
        tag = "required" if opt.get("required") else "optional"
        rows.append(Row(f"Set {opt['name']} ({tag})", PROMPT,
                        template=f"set {opt['name']} {{}}",
                        prompt_label=f"{opt['name']} - {opt['description']}"))
    rows.append(Row("Run", COMMAND, command="run"))
    rows.append(_back_row())
    return Menu(f"{item_id}", rows)


def _workspace_menu(console):
    rows = [
        Row("List engagements", COMMAND, command="workspace list"),
        Row("Active engagement info", COMMAND, command="workspace info"),
        Row("New engagement", PROMPT, template='workspace new "{}"',
            prompt_label="Engagement name"),
        Row("Select engagement", "branch", builder=lambda: _select_workspace_menu(console)),
        Row("Add scope entry", PROMPT, template="workspace scope add {}",
            prompt_label="Target entry (address, CIDR, hostname or *.wildcard)"),
        Row("Remove scope entry", PROMPT, template="workspace scope remove {}",
            prompt_label="Scope entry to remove"),
        Row("Record authorization", PROMPT, template="workspace authorize {}",
            prompt_label='Approved-by, reference and note, e.g. "CISO" ROE-2026-11 "annual test"'),
        _back_row(),
    ]
    return Menu("Workspaces", rows)


def _select_workspace_menu(console):
    rows = []
    for eid in store.list_ids(console.base):
        rows.append(Row(eid, COMMAND, command=f"workspace use {eid}"))
    if not rows:
        rows.append(Row("(no engagements yet)", COMMAND, command="workspace list"))
    rows.append(_back_row())
    return Menu("Select engagement", rows)
