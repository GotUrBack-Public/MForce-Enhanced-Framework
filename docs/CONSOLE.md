# The operator console

```bash
python3 -m src.mforce console                 # interactive
python3 -m src.mforce console -x "search tls" # scripted (repeat or ';'-separate)
```

The console is a front end over the module catalog and the external-tool
adapters. It is intentionally close to established security consoles: find a
module, select it, set its options, run it. Running always goes through the
[authorization gate](AUTHORIZATION.md) and is written to the audit trail.

## Commands

| Command | Purpose |
| --- | --- |
| `search [text]` | list modules and external tools, filtered by id, name, category or tag |
| `use <id>` | select a module or external tool |
| `info` | show the selected item's metadata (risk, permission, tags, references) |
| `show options` | list the item's options and current values |
| `set <OPT> <value>` / `unset <OPT>` | configure an option |
| `back` | deselect |
| `run` | run through the authorization gate |
| `workspace ...` | manage engagements (see below) |
| `findings` | list findings in the active engagement |
| `report <markdown\|json\|html> [path]` | render the engagement report |
| `audit [n]` | show the last n audit entries |
| `exit` / `quit` | leave |

## Workspace subcommands

```
workspace list
workspace new "<name>" [client]
workspace use <id>
workspace info
workspace scope add <entry>        # address, CIDR, hostname or *.wildcard
workspace scope remove <entry>
workspace scope list
workspace authorize "<approved by>" <reference> [note]
workspace delete <id>
```

## Inspect a local module

In an isolated practice environment, use a fictional workspace to inspect
the Encoding Workbench. This saves local workspace state and audit entries
without contacting a target. The prompts below assume a new workspace.

```text
mforce > workspace new "Local practice"
mforce [local-practice] > use enc702
mforce [local-practice] enc702 > info
mforce [local-practice] enc702 > back
mforce [local-practice] > audit
mforce [local-practice] > exit
```

See [workspace storage](WORKSPACES.md) and the [authorization rules](AUTHORIZATION.md)
before starting an engagement. Recording approval requires prior permission
from the owner.

Selecting an out-of-scope target, or running an actively-probing module before
`workspace authorize`, is refused with a clear reason and recorded as a refusal
in the audit trail.
