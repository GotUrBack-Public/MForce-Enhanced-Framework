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
    return Row("Back", BACK, detail="Return to the previous menu.")


def build_root(console):
    """Return the top-level menu for *console*."""
    return Menu("MForce", [
        Row("Modules", "branch", builder=lambda: _modules_menu(console),
            detail="Browse the built-in module catalog, configure a module and run it."),
        Row("External tools", "branch", builder=lambda: _tools_menu(console),
            detail="Drive installed third-party tools (nmap, tcpdump, john, msfconsole) "
                   "through the same authorization gate."),
        Row("Workspaces", "branch", builder=lambda: _workspace_menu(console),
            detail="Create engagements, set the authorized scope and record sign-off."),
        Row("Findings (active engagement)", COMMAND, command="findings",
            detail="List the findings recorded in the active engagement, worst first."),
        Row("Report (Markdown)", COMMAND, command="report markdown",
            detail="Render the active engagement as a Markdown report."),
        Row("Audit trail", COMMAND, command="audit",
            detail="Show the most recent entries from the append-only audit log."),
        Row("Quit", QUIT, detail="Leave MForce."),
    ])


def _modules_menu(console):
    rows = []
    for mid in sorted(console.modules):
        module = console.modules[mid]
        label = f"{mid}  {module['name']}" + ("" if module["enabled"] else "  (disabled)")
        detail = (f"{module['name']} - {module['category']}, "
                  f"risk {module.get('risk', '-')}. {module.get('description', '')}").strip()
        rows.append(Row(label, "branch", builder=lambda m=mid: _item_menu(console, m),
                        detail=detail))
    rows.append(_back_row())
    return Menu("Modules", rows)


def _tools_menu(console):
    rows = []
    for tid in sorted(console.adapters):
        adapter = console.adapters[tid]
        installed = adapter.available()
        state = "installed" if installed else "not installed"
        detail = adapter.manifest.get("description", "")
        if not installed:
            detail = (detail + f"  (install '{adapter.binary}' to enable)").strip()
        rows.append(Row(f"{tid}  {adapter.name}  ({state})", "branch",
                        builder=lambda t=tid: _item_menu(console, t), detail=detail))
    rows.append(_back_row())
    return Menu("External tools", rows)


def _item_menu(console, item_id):
    """Select the module/tool in the console, then offer its options and run."""
    console.onecmd(f"use {item_id}")
    manifest = console.selected or {}
    rows = [
        Row("Info", COMMAND, command="info",
            detail="Show this item's metadata: category, permission, risk and references."),
        Row("Show options", COMMAND, command="show options",
            detail="List the options and their current values."),
    ]
    for opt in manifest.get("options", []):
        tag = "required" if opt.get("required") else "optional"
        rows.append(Row(f"Set {opt['name']} ({tag})", PROMPT,
                        template=f"set {opt['name']} {{}}",
                        prompt_label=f"{opt['name']} - {opt['description']}",
                        detail=f"{opt['description']} ({tag})"))
    rows.append(Row("Run", COMMAND, command="run",
                    detail="Run through the authorization gate. Output is shown in the "
                           "terminal; press Enter afterwards to return here."))
    rows.append(_back_row())
    return Menu(f"{item_id}", rows)


def _workspace_menu(console):
    rows = [
        Row("List engagements", COMMAND, command="workspace list",
            detail="List every stored engagement; the active one is marked."),
        Row("Active engagement info", COMMAND, command="workspace info",
            detail="Show the active engagement's scope, authorization and findings."),
        Row("New engagement", PROMPT, template='workspace new "{}"',
            prompt_label="Engagement name",
            detail="Create a new engagement and make it active."),
        Row("Select engagement", "branch", builder=lambda: _select_workspace_menu(console),
            detail="Choose which stored engagement is active."),
        Row("Add scope entry", PROMPT, template="workspace scope add {}",
            prompt_label="Target entry (address, CIDR, hostname or *.wildcard)",
            detail="Add an authorized target to the active engagement's scope."),
        Row("Remove scope entry", PROMPT, template="workspace scope remove {}",
            prompt_label="Scope entry to remove",
            detail="Remove a target from the active engagement's scope."),
        Row("Record authorization", PROMPT, template="workspace authorize {}",
            prompt_label='Approved-by, reference and note, e.g. "CISO" ROE-2026-11 "annual test"',
            detail="Record signed sign-off so active modules may run in scope."),
        _back_row(),
    ]
    return Menu("Workspaces", rows)


def _select_workspace_menu(console):
    rows = []
    for eid in store.list_ids(console.base):
        rows.append(Row(eid, COMMAND, command=f"workspace use {eid}",
                        detail="Make this engagement active."))
    if not rows:
        rows.append(Row("(no engagements yet)", COMMAND, command="workspace list",
                        detail="Create one from the Workspaces menu first."))
    rows.append(_back_row())
    return Menu("Select engagement", rows)
