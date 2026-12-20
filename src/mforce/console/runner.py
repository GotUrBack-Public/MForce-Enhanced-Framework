"""Turn a selected module and its set options into a real invocation.

The console never reimplements a module; it runs the module's existing entry
script (``src/functions/<entry>``), which passes its arguments through to the
underlying tool. Option-to-argument mapping is uniform:

* the ``TARGET`` option becomes the leading positional argument;
* a boolean option set to ``true`` becomes ``--<name>`` (``ALLOW_PUBLIC`` ->
  ``--allow-public``); other value options become ``--<name> <value>``;
* an actively-probing module (``authorized-network``) always receives
  ``--authorized`` -- the console only reaches this point after the
  authorization gate has confirmed a signed, in-scope engagement.

Execution is injectable (``spawn``) so tests exercise argument building and the
gate without launching a process. Standard library only.
"""
from __future__ import annotations

import subprocess
from pathlib import Path


class RunnerError(RuntimeError):
    """Raised when a module cannot be located or launched."""


def entry_path(root, manifest):
    path = Path(root) / "src" / "functions" / manifest["entry"]
    if not path.is_file():
        raise RunnerError(f"entry script not found for {manifest.get('id','?')}: {path}")
    return path


def _flag(name):
    return "--" + name.lower().replace("_", "-")


def build_args(manifest, options):
    """Return the argument list for the entry script from *options*."""
    options = dict(options or {})
    args = []
    target = None
    for opt in manifest.get("options", []):
        name = opt["name"]
        if name not in options:
            continue
        value = options[name]
        if name == "TARGET":
            target = str(value)
            continue
        default = str(opt.get("default", "")).lower()
        if default in ("true", "false") or str(value).lower() in ("true", "false"):
            if str(value).lower() == "true":
                args.append(_flag(name))
        else:
            args.extend([_flag(name), str(value)])
    positional = [target] if target is not None else []
    if manifest.get("permission") == "authorized-network" and "--authorized" not in args:
        args.append("--authorized")
    return positional + args


def execute(root, manifest, options, spawn=None):
    """Run the module's entry script; return the process exit status."""
    script = entry_path(root, manifest)
    argv = ["bash", str(script)] + build_args(manifest, options)
    runner = spawn if spawn is not None else _default_spawn
    return runner(argv, str(Path(root).resolve()))


def run_argv(argv, root, spawn=None):
    """Run a fully-built argv (for external-tool adapters); return exit status."""
    runner = spawn if spawn is not None else _default_spawn
    return runner(list(argv), str(Path(root).resolve()))


def _default_spawn(argv, cwd):
    completed = subprocess.run(argv, cwd=cwd)
    return completed.returncode
