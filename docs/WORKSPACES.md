# Engagement workspaces, findings and reports

An **engagement** is one authorized assessment and everything about it. It is
stored as a single JSON file under the per-operator state directory
(`$MFORCE_HOME` or `$XDG_STATE_HOME/mforce`, default
`~/.local/state/mforce/workspaces/<id>.json`), so it can be version-controlled
or handed to another operator.

## What an engagement holds

| Field | Meaning |
| --- | --- |
| `id`, `name`, `client`, `operator` | identity of the engagement |
| `authorization` | the signed approval: `authorized`, `authorized_by`, `reference`, `authorized_at`, `note` |
| `scope` | the authorized targets (addresses, CIDRs, hostnames, `*.wildcard`) |
| `hosts` | an optional target inventory |
| `findings` | recorded observations (see below) |
| `run_log` | an append-only log of module runs performed |

The active engagement is tracked by a small pointer file; `workspace use`
changes it. Writes are atomic (temp file then replace), so a crash never leaves
a half-written engagement.

## Scope

Scope entries are normalized and matched with the standard library only (names
are never resolved over the network when added):

- `203.0.113.10` or `203.0.113.0/24` — address or CIDR membership;
- `app.example.com` — exact hostname (case-insensitive);
- `*.example.com` — any sub-domain, but not the bare apex.

Nothing is in scope unless listed. The [authorization gate](AUTHORIZATION.md)
calls `scope.contains(target)` before any module reaches a target.

## Findings

A finding has an `id`, `title`, `severity` (`info` < `low` < `medium` < `high`
< `critical`), `target`, optional `module`, `description`, `evidence`,
`recommendation` and a `status` (`open`, `confirmed`, `remediated`, `accepted`,
`false-positive`). Findings sort most-severe-first and are counted per band.

## Reports

```
report markdown [path]
report html [path]
report json [path]
```

The report renders the engagement deterministically: header, authorization,
scope, a severity table, each finding most-severe first, and the run log. The
HTML is a single escaped document with no external assets. JSON includes a
precomputed summary (counts, authorization state) alongside the full
engagement, so it can feed another tool.
