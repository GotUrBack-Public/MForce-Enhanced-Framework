"""Read-only developer commands; existing interactive CLI stays unchanged."""
import argparse
import json
from pathlib import Path
from . import __version__
from .catalog.loader import CatalogError, load_modules
from .catalog.query import select
from .config.paths import root as default_root
from .diagnostics.checks import doctor
from .metrics.counts import measure
from .reports.text import doctor_report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m src.mforce")
    parser.add_argument("--root", type=Path, default=default_root())
    subs = parser.add_subparsers(dest="command", required=True)
    check = subs.add_parser(
        "doctor", help="Check manifests, registry and module files (read-only)",
        description="Verify that manifests, src/data registries and every enabled "
                    "module's wrapper, library script, metadata, configuration and "
                    "help agree. Nothing is executed or modified.")
    check.add_argument("--json", action="store_true", help="print a JSON report")
    check.add_argument("--runtime", action="store_true",
                       help="also check host commands; missing required commands fail")
    catalog = subs.add_parser("catalog", help="List registered plugins")
    catalog.add_argument("--category")
    catalog.add_argument("--enabled-only", action="store_true")
    catalog.add_argument("--json", action="store_true")
    describe = subs.add_parser("describe", help="Describe one plugin without executing it")
    describe.add_argument("id")
    describe.add_argument("--json", action="store_true")
    stats = subs.add_parser("stats", help="Track file and folder milestones")
    stats.add_argument("--json", action="store_true")
    subs.add_parser("version", help="Print the framework version")
    console = subs.add_parser(
        "console", help="Open the operator console, or run scripted commands",
        description="Interactive console over the module catalog with engagement "
                    "workspaces, an authorization gate and an audit trail.")
    console.add_argument("--operator", default="", help="operator name recorded in the audit trail")
    console.add_argument("-x", "--execute", action="append", metavar="CMD",
                         help="run a console command non-interactively; repeatable, "
                              "or separate several with ';'")
    tui = subs.add_parser("tui", help="Open the arrow-key navigation (falls back to the console)")
    tui.add_argument("--operator", default="", help="operator name recorded in the audit trail")
    deps = subs.add_parser("deps", help="Report host dependencies and how to install the missing ones")
    deps.add_argument("--json", action="store_true")
    deps.add_argument("--install", action="store_true",
                      help="install the missing required dependencies with the detected "
                           "package manager (refreshes the package index first)")
    repair = subs.add_parser("repair", help="Apply safe automatic fixes to a fresh checkout")
    repair.add_argument("--dry-run", action="store_true", help="report fixes without applying them")
    repair.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.command == "version":
        print(__version__)
        return 0
    if args.command == "console":
        return _run_console(root, args)
    if args.command == "tui":
        return _run_tui(root, args)
    if args.command == "deps":
        return _run_deps(args)
    if args.command == "repair":
        return _run_repair(root, args)
    if args.command == "doctor":
        data = doctor(root, runtime=args.runtime)
        print(json.dumps(data, indent=2) if args.json else doctor_report(data))
        return 0 if data["ok"] else 1
    if args.command == "stats":
        data = measure(root)
        if args.json:
            print(json.dumps(data, indent=2))
        else:
            print(f"Files: {data['files']}/500; folders: {data['directories']}/150")
            print(f"Remaining: {data['remaining']['files']} files, {data['remaining']['directories']} folders")
        return 0
    try:
        modules = load_modules(root)
    except CatalogError as exc:
        parser.exit(1, f"Catalog error: {exc}\n")
    if args.command == "catalog":
        chosen = select(modules, args.category, args.enabled_only)
        if args.json:
            print(json.dumps(chosen, indent=2))
        else:
            for module in chosen:
                print(f"{module['id']} [{module['category']}] {module['name']} "
                      f"({'enabled' if module['enabled'] else 'disabled'})")
        return 0
    module = next((m for m in modules if m["id"] == args.id), None)
    if module is None:
        parser.exit(2, f"Unknown module: {args.id}\n")
    if args.json:
        print(json.dumps(module, indent=2))
    else:
        for key, value in module.items():
            print(f"{key}: {value}")
    return 0


def _run_console(root, args):
    from .console import MForceConsole, run_commands
    try:
        if args.execute:
            commands = []
            for chunk in args.execute:
                commands.extend(part.strip() for part in chunk.split(";") if part.strip())
            run_commands(root, commands, operator=args.operator)
            return 0
        MForceConsole(root, operator=args.operator).cmdloop()
        return 0
    except CatalogError as exc:
        print(f"Catalog error: {exc}")
        return 1


def _run_tui(root, args):
    import sys
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("No interactive terminal; use 'console' (optionally with -x) instead.")
        return 1
    try:
        from .tui.app import run as run_tui
    except Exception as exc:  # pragma: no cover - import guard
        print(f"Cannot start the arrow-key navigation: {exc}")
        return 1
    try:
        run_tui(root, operator=args.operator)
        return 0
    except CatalogError as exc:
        print(f"Catalog error: {exc}")
        return 1


def _run_deps(args):
    from .platform import dependencies
    manager = dependencies.detect_manager()
    missing = dependencies.missing_required()
    if getattr(args, "install", False):
        return _install_missing(dependencies, manager, missing)
    report = dependencies.inspect()
    payload = {"dependencies": report, "package_manager": manager,
               "missing_required": missing}
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0 if not missing else 1
    for group, found in report.items():
        print(f"{group}:")
        for name, present in found.items():
            print(f"  {'ok ' if present else 'MISSING'} {name}")
    print(f"package manager: {manager or 'none detected'}")
    if missing:
        commands = dependencies.install_commands(missing, manager) if manager else []
        if commands:
            joined = " && ".join(" ".join(command) for command in commands)
            print("install missing required with: " + joined)
            print("or let MForce do it: python3 -m src.mforce deps --install")
        else:
            print(f"missing required: {', '.join(missing)}")
        return 1
    return 0


def _install_missing(dependencies, manager, missing):
    """Install the missing required dependencies; return a process exit code."""
    import os
    import shutil
    import subprocess
    if not missing:
        print("all required dependencies are present")
        return 0
    if not manager:
        print(f"no supported package manager found; install these manually: "
              f"{', '.join(missing)}")
        return 1
    is_root = hasattr(os, "geteuid") and os.geteuid() == 0
    use_sudo = not is_root and bool(shutil.which("sudo"))
    commands = dependencies.install_commands(missing, manager, use_sudo=use_sudo)
    if not commands:
        print(f"no package mapping for: {', '.join(missing)}; install them manually")
        return 1
    if not is_root and not use_sudo:
        print("warning: not running as root and 'sudo' was not found; the install "
              "may fail without elevated privileges")
    for command in commands:
        print("running: " + " ".join(command))
        try:
            result = subprocess.run(command)
        except OSError as exc:
            print(f"could not run {command[0]!r}: {exc}")
            return 1
        if result.returncode != 0:
            print("dependency install failed; see the output above")
            return 1
    still_missing = dependencies.missing_required()
    if still_missing:
        print(f"still missing after install: {', '.join(still_missing)}")
        return 1
    print("all required dependencies installed")
    return 0


def _run_repair(root, args):
    from .diagnostics.repair import repair
    report = repair(root, dry_run=args.dry_run)
    if args.json:
        print(json.dumps(report, indent=2))
        return 0
    verb = "would fix" if args.dry_run else "fixed"
    if not report["fixed"]:
        print(f"nothing to repair ({report['checked_scripts']} scripts checked)")
    else:
        for item in report["fixed"]:
            print(f"{verb}: {item['action']} {item['path']}")
    return 0
