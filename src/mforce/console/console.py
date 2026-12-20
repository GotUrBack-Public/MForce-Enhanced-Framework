"""An interactive, scriptable console over the MForce module catalog.

The console is the operator-facing front end: it searches modules, selects one,
sets its options, and runs it -- but only through the authorization gate and
with every decision written to the audit trail. It is deliberately close in
feel to established security consoles so professionals are immediately at home:

    mforce > workspace new "Acme external"
    mforce > workspace scope add 203.0.113.0/24
    mforce > workspace authorize "CISO" ROE-2026-11
    mforce > use tcp401
    mforce tcp401 > set TARGET 203.0.113.10
    mforce tcp401 > run

Commands are dispatched by :class:`cmd.Cmd`. Every command is also usable
non-interactively via :func:`run_commands`, which powers ``-x`` and the tests.
Standard library only.
"""
from __future__ import annotations

import cmd
import shlex

from ..catalog.loader import load_modules
from .. import audit
from ..authorization import evaluate
from ..findings import SEVERITIES, severity_counts
from ..reports import engagement as engagement_report
from ..tools import AdapterError, all_adapters
from ..workspace import WorkspaceError, store
from ..workspace.scope import ScopeError
from . import runner


def _match(module, text):
    text = text.lower()
    haystack = " ".join([module["id"], module["name"], module["category"],
                         module.get("description", ""), " ".join(module.get("tags", []))])
    return text in haystack.lower()


class MForceConsole(cmd.Cmd):
    prompt = "mforce > "
    intro = ("MForce console. Type 'help' for commands, 'search' to find modules, "
             "'workspace' to manage engagements. Active modules run only inside an "
             "authorized, in-scope engagement.")

    def __init__(self, root, base=None, operator="", spawn=None, stdout=None):
        super().__init__(stdout=stdout)
        self.root = root
        self.base = base
        self.operator = operator
        self.spawn = spawn
        self.modules = {m["id"]: m for m in load_modules(root)}
        self.adapters = {a.id: a for a in all_adapters()}
        self.selected = None
        self.selected_adapter = None
        self.options = {}
        self._refresh_prompt()

    # -- infrastructure -------------------------------------------------
    def _print(self, *args):
        print(*args, file=self.stdout)

    def _refresh_prompt(self):
        active = store.get_active(self.base)
        tag = f"[{active}] " if active else ""
        mod = f"{self.selected['id']} " if self.selected else ""
        self.prompt = f"mforce {tag}{mod}> "

    def _catalog(self):
        """All selectable items: catalog modules then external-tool adapters."""
        items = list(self.modules.values())
        items += [a.manifest for a in self.adapters.values()]
        return items

    def _active_engagement(self):
        try:
            return store.load_active(self.base)
        except WorkspaceError:
            return None

    def emptyline(self):
        return False

    # -- search / selection --------------------------------------------
    def do_search(self, arg):
        """search [text] -- list modules and external tools, optionally filtered."""
        text = arg.strip()
        hits = [m for m in self._catalog() if not text or _match(m, text)]
        for m in sorted(hits, key=lambda m: m["id"]):
            kind = ""
            if "external_tool" in m:
                adapter = self.adapters.get(m["id"])
                kind = " [external]" if adapter and adapter.available() else " [external, not installed]"
            elif not m["enabled"]:
                kind = " (disabled)"
            self._print(f"  {m['id']:<10} {m['category']:<10} {m.get('risk','-'):<7} "
                        f"{m['name']}{kind}")
        self._print(f"{len(hits)} item(s).")

    def do_use(self, arg):
        """use <id> -- select a module or external tool to configure and run."""
        mid = arg.strip()
        if mid in self.modules:
            self.selected = self.modules[mid]
            self.selected_adapter = None
        elif mid in self.adapters:
            self.selected_adapter = self.adapters[mid]
            self.selected = self.selected_adapter.manifest
        else:
            self._print(f"no such module or tool: {mid!r} (try 'search')")
            return
        self.options = {}
        self._refresh_prompt()
        extra = ""
        if self.selected_adapter and not self.selected_adapter.available():
            extra = f" -- note: '{self.selected_adapter.binary}' is not installed on this host"
        self._print(f"using {mid} ({self.selected['name']}){extra}")

    def do_back(self, arg):
        """back -- deselect the current module or tool."""
        self.selected = None
        self.selected_adapter = None
        self.options = {}
        self._refresh_prompt()

    def do_info(self, arg):
        """info -- show the selected module's metadata."""
        if not self._require_module():
            return
        m = self.selected
        self._print(f"{m['id']} - {m['name']}")
        self._print(f"  category     : {m['category']}")
        self._print(f"  permission   : {m['permission']}")
        self._print(f"  risk         : {m.get('risk','-')}")
        self._print(f"  authorization: {'required' if m.get('requires_authorization') else 'not required'}")
        if m.get("tags"):
            self._print(f"  tags         : {', '.join(m['tags'])}")
        self._print(f"  description  : {m.get('description','')}")
        for ref in m.get("references", []):
            self._print(f"  reference    : {ref}")

    # -- options --------------------------------------------------------
    def do_show(self, arg):
        """show options -- list the selected module's options and current values."""
        if arg.strip() not in ("", "options"):
            self._print("usage: show options")
            return
        if not self._require_module():
            return
        opts = self.selected.get("options", [])
        if not opts:
            self._print("this module takes no console options")
            return
        for opt in opts:
            current = self.options.get(opt["name"], opt.get("default", ""))
            req = "yes" if opt["required"] else "no"
            self._print(f"  {opt['name']:<14} required={req:<3} current={current!r}")
            self._print(f"      {opt['description']}")

    def do_options(self, arg):
        """options -- alias for 'show options'."""
        self.do_show("options")

    def do_set(self, arg):
        """set <OPTION> <value> -- set a module option."""
        if not self._require_module():
            return
        parts = arg.split(None, 1)
        if len(parts) != 2:
            self._print("usage: set <OPTION> <value>")
            return
        name, value = parts[0], parts[1].strip()
        valid = {o["name"] for o in self.selected.get("options", [])}
        if name not in valid:
            self._print(f"unknown option {name!r}; known: {sorted(valid) or 'none'}")
            return
        self.options[name] = value
        self._print(f"{name} => {value}")

    def do_unset(self, arg):
        """unset <OPTION> -- clear a previously set option."""
        name = arg.strip()
        if name in self.options:
            del self.options[name]
            self._print(f"unset {name}")
        else:
            self._print(f"{name} was not set")

    # -- workspace ------------------------------------------------------
    def do_workspace(self, arg):
        """workspace [list|new|use|info|scope|authorize|delete] ... -- manage engagements."""
        tokens = shlex.split(arg)
        if not tokens or tokens[0] == "list":
            self._workspace_list()
            return
        action, rest = tokens[0], tokens[1:]
        handler = {
            "new": self._workspace_new,
            "use": self._workspace_use,
            "info": self._workspace_info,
            "scope": self._workspace_scope,
            "authorize": self._workspace_authorize,
            "delete": self._workspace_delete,
        }.get(action)
        if handler is None:
            self._print(f"unknown workspace action {action!r}")
            return
        try:
            handler(rest)
        except (WorkspaceError, ScopeError) as exc:
            self._print(f"error: {exc}")

    def _workspace_list(self):
        active = store.get_active(self.base)
        ids = store.list_ids(self.base)
        if not ids:
            self._print("no engagements yet; create one with: workspace new \"<name>\"")
            return
        for eid in ids:
            marker = "*" if eid == active else " "
            self._print(f" {marker} {eid}")

    def _workspace_new(self, rest):
        if not rest:
            self._print('usage: workspace new "<name>" [client]')
            return
        name = rest[0]
        client = rest[1] if len(rest) > 1 else ""
        engagement = store.create(name, client=client, operator=self.operator, base=self.base)
        store.set_active(engagement.id, self.base)
        audit.record("workspace-new", actor=self.operator, workspace=engagement.id,
                     detail=name, base=self.base)
        self._refresh_prompt()
        self._print(f"created and selected engagement {engagement.id!r}")

    def _workspace_use(self, rest):
        if not rest:
            self._print("usage: workspace use <id>")
            return
        store.set_active(rest[0], self.base)
        audit.record("workspace-use", actor=self.operator, workspace=rest[0], base=self.base)
        self._refresh_prompt()
        self._print(f"active engagement: {rest[0]}")

    def _workspace_info(self, rest):
        engagement = self._active_engagement()
        if engagement is None:
            self._print("no active engagement")
            return
        auth = engagement.authorization
        self._print(f"engagement : {engagement.id} ({engagement.name})")
        if engagement.client:
            self._print(f"client     : {engagement.client}")
        self._print(f"operator   : {engagement.operator or '-'}")
        self._print(f"authorized : {'yes, by ' + auth.authorized_by + ' (' + auth.reference + ')' if auth.authorized else 'no'}")
        self._print(f"scope      : {', '.join(engagement.scope.to_list()) or '(empty)'}")
        counts = severity_counts(engagement.findings)
        self._print("findings   : " + ", ".join(f"{s}={counts[s]}" for s in SEVERITIES))

    def _workspace_scope(self, rest):
        engagement = self._active_engagement()
        if engagement is None:
            self._print("no active engagement")
            return
        if not rest or rest[0] == "list":
            self._print("\n".join(f"  {x}" for x in engagement.scope.to_list()) or "  (empty)")
            return
        sub = rest[0]
        if sub == "add" and len(rest) > 1:
            entry = engagement.scope.add(rest[1])
            store.save(engagement, self.base)
            audit.record("scope-add", actor=self.operator, workspace=engagement.id,
                         target=entry, base=self.base)
            self._print(f"added to scope: {entry}")
        elif sub == "remove" and len(rest) > 1:
            engagement.scope.remove(rest[1])
            store.save(engagement, self.base)
            audit.record("scope-remove", actor=self.operator, workspace=engagement.id,
                         target=rest[1], base=self.base)
            self._print(f"removed from scope: {rest[1]}")
        else:
            self._print("usage: workspace scope [list|add <entry>|remove <entry>]")

    def _workspace_authorize(self, rest):
        engagement = self._active_engagement()
        if engagement is None:
            self._print("no active engagement")
            return
        if len(rest) < 2:
            self._print('usage: workspace authorize "<approved by>" <reference> [note]')
            return
        note = rest[2] if len(rest) > 2 else ""
        engagement.authorization.grant(rest[0], rest[1], note)
        store.save(engagement, self.base)
        audit.record("authorize", actor=self.operator, workspace=engagement.id,
                     decision="granted", reason=rest[1], detail=rest[0], base=self.base)
        self._print(f"authorization recorded for {engagement.id}")

    def _workspace_delete(self, rest):
        if not rest:
            self._print("usage: workspace delete <id>")
            return
        store.delete(rest[0], self.base)
        audit.record("workspace-delete", actor=self.operator, workspace=rest[0], base=self.base)
        self._refresh_prompt()
        self._print(f"deleted engagement {rest[0]}")

    # -- run ------------------------------------------------------------
    def do_run(self, arg):
        """run -- run the selected module through the authorization gate."""
        if not self._require_module():
            return
        module = self.selected
        target = self.options.get("TARGET", "")
        engagement = self._active_engagement()
        missing = [o["name"] for o in module.get("options", [])
                   if o["required"] and o["name"] not in self.options]
        if missing:
            self._print(f"missing required option(s): {', '.join(missing)}")
            return
        decision = evaluate(module, target, engagement)
        audit.record_decision(decision, actor=self.operator,
                              workspace=engagement.id if engagement else "", base=self.base)
        if not decision.allowed:
            self._print(f"refused: {decision.reason}")
            return
        if engagement is not None:
            engagement.record_run(module["id"], target, "allowed", decision.reason)
            store.save(engagement, self.base)
        self._print(f"authorized: {decision.reason}")
        if self.selected_adapter is not None:
            status = self._run_adapter()
        else:
            try:
                status = runner.execute(self.root, module, self.options, spawn=self.spawn)
            except runner.RunnerError as exc:
                self._print(f"could not launch module: {exc}")
                return
        if status is not None:
            self._print(f"exited with status {status}")

    def _run_adapter(self):
        adapter = self.selected_adapter
        if not adapter.available():
            self._print(f"external tool '{adapter.binary}' is not installed; "
                        f"install it and try again")
            return None
        try:
            argv = adapter.build_command(self.options)
        except AdapterError as exc:
            self._print(f"cannot build command: {exc}")
            return None
        self._print(f"running: {' '.join(argv)}")
        return runner.run_argv(argv, self.root, spawn=self.spawn)

    # -- findings / report / audit -------------------------------------
    def do_findings(self, arg):
        """findings -- list findings recorded in the active engagement."""
        engagement = self._active_engagement()
        if engagement is None:
            self._print("no active engagement")
            return
        findings = engagement.sorted_findings()
        if not findings:
            self._print("no findings recorded")
            return
        for f in findings:
            self._print(f"  [{f.severity.upper():<8}] {f.id:<10} {f.title} ({f.target})")

    def do_report(self, arg):
        """report <markdown|json|html> [path] -- render the active engagement report."""
        engagement = self._active_engagement()
        if engagement is None:
            self._print("no active engagement")
            return
        tokens = shlex.split(arg)
        fmt = tokens[0] if tokens else "markdown"
        try:
            text = engagement_report.render(engagement, fmt)
        except ValueError as exc:
            self._print(f"error: {exc}")
            return
        if len(tokens) > 1:
            from pathlib import Path
            Path(tokens[1]).write_text(text, encoding="utf-8")
            audit.record("report", actor=self.operator, workspace=engagement.id,
                         detail=f"{fmt}:{tokens[1]}", base=self.base)
            self._print(f"wrote {fmt} report to {tokens[1]}")
        else:
            self._print(text)

    def do_audit(self, arg):
        """audit [n] -- show the last n audit entries (default 20)."""
        try:
            limit = int(arg.strip()) if arg.strip() else 20
        except ValueError:
            self._print("usage: audit [n]")
            return
        entries = audit.read(self.base)[-limit:]
        if not entries:
            self._print("audit trail is empty")
            return
        for entry in entries:
            self._print(f"  {entry['at']} {entry['action']:<14} "
                        f"{entry.get('module',''):<8} {entry.get('target',''):<20} "
                        f"{entry.get('decision','')} {entry.get('reason','')}")

    # -- exit -----------------------------------------------------------
    def do_exit(self, arg):
        """exit -- leave the console."""
        return True

    def do_quit(self, arg):
        """quit -- leave the console."""
        return True

    def do_EOF(self, arg):
        self._print("")
        return True

    # -- helpers --------------------------------------------------------
    def _require_module(self):
        if self.selected is None:
            self._print("no module selected; use 'use <module-id>' first")
            return False
        return True


def run_commands(root, commands, base=None, operator="", spawn=None, stdout=None):
    """Run a sequence of console command strings non-interactively."""
    console = MForceConsole(root, base=base, operator=operator, spawn=spawn, stdout=stdout)
    for line in commands:
        if console.onecmd(line):
            break
    return console
