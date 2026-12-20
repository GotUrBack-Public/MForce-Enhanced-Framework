# The authorization gate and audit trail

## The gate

Before any module or external tool runs, `src/mforce/authorization` returns a
`Decision(allowed, reason, module, target)`. The console and the arrow-key
navigation refuse to run when `allowed` is false and show the reason. The gate
**adds** a mandatory layer; it never relaxes a module's own safety checks (for
example a module's `--authorized` flag or the shared scope policy still apply).

The decision depends on the item's permission and metadata:

| Item | Requirement |
| --- | --- |
| `local` / `maintenance`, no sign-off needed | always allowed (no external target) |
| `local` with `requires_authorization` (e.g. traffic capture, offline credential audit) | active engagement with a **signed authorization** |
| `passive-network` | active engagement with the **target in scope** |
| `authorized-network`, or any item with `requires_authorization` that reaches a target | active engagement, **target in scope** and a **signed authorization** |
| operator handoff (e.g. Metasploit console) | active engagement with a **signed, non-empty scope** |

Typical refusals, each recorded:

```
no active engagement; select or create a workspace first
engagement 'acme-external' has an empty scope; add the authorized targets first
target '8.8.8.8' is outside the authorized scope of engagement 'acme-external'
engagement 'acme-external' has no signed authorization; record the rules-of-engagement approval first
```

## The audit trail

`src/mforce/audit` appends one JSON object per line to
`audit.log.jsonl` in the state directory. The file is only ever appended to, so
the trail is tamper-evident by order and usable as evidence.

Each entry has a UTC `at` timestamp, the `actor` (operator), the `workspace`,
the `action` (`workspace-new`, `workspace-use`, `scope-add`, `authorize`,
`module-run`, `report`, …), and for a run the `module`, `target`, `decision`
(`allowed`/`refused`) and `reason`. Both allowed **and** refused runs are
recorded.

Review it from the console with `audit [n]`, or read
`~/.local/state/mforce/audit.log.jsonl` directly.
