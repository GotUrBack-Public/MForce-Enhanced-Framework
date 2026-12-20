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

## A full session

```
mforce > workspace new "Acme external" Acme
mforce [acme-external] > workspace scope add 203.0.113.0/24
mforce [acme-external] > workspace authorize "CISO" ROE-2026-11 "annual test"
mforce [acme-external] > use tcp401
mforce [acme-external] tcp401 > set TARGET 203.0.113.10
mforce [acme-external] tcp401 > run
authorized: target in scope with signed approval
mforce [acme-external] tcp401 > report markdown report.md
```

Selecting an out-of-scope target, or running an actively-probing module before
`workspace authorize`, is refused with a clear reason and recorded as a refusal
in the audit trail.
