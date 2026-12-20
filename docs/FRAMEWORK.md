# The MForce framework layer

MForce is more than a collection of scripts: on top of the modules sits a
framework layer that an organization can run under a rules-of-engagement
contract. This page is the map; each area has its own page.

```
            operator
               |
      +--------------------+        arrow-key menu (curses)
      |   tui / console    |  <---- or scriptable console (-x)
      +--------------------+
               |
      +--------------------+
      | authorization gate |  <---- engagement + scope + signed approval
      +--------------------+
         |      |       |
    modules  external  handoff
    (src/   adapters   (msfconsole)
   plugins) (nmap,...)
               |
      +--------------------+
      |  audit trail (UTC) |  <---- every decision appended as JSON
      +--------------------+
               |
      +--------------------+
      | engagement store   |  scope, hosts, findings, run log
      +--------------------+
               |
      +--------------------+
      | engagement report  |  Markdown / HTML / JSON
      +--------------------+
```

## The pieces

| Area | Package | Page |
| --- | --- | --- |
| One-command launch | `mforce` (bootstrap) | [QUICKSTART.md](QUICKSTART.md) |
| Arrow-key navigation | `src/mforce/tui` | [NAVIGATION.md](NAVIGATION.md) |
| Operator console | `src/mforce/console` | [CONSOLE.md](CONSOLE.md) |
| Engagement workspaces | `src/mforce/workspace` | [WORKSPACES.md](WORKSPACES.md) |
| Authorization gate | `src/mforce/authorization` | [AUTHORIZATION.md](AUTHORIZATION.md) |
| Audit trail | `src/mforce/audit` | [AUTHORIZATION.md](AUTHORIZATION.md) |
| Findings & reports | `src/mforce/findings`, `src/mforce/reports` | [WORKSPACES.md](WORKSPACES.md) |
| External-tool adapters | `src/mforce/tools` | [EXTERNAL_TOOLS.md](EXTERNAL_TOOLS.md) |
| Module metadata v2 | `src/mforce/contracts` | [MODULE_AUTHORING.md](MODULE_AUTHORING.md) |

## Design principles

- **Nothing runs unauthorized.** Every module or external tool that reaches a
  target passes through one gate that checks an active engagement, scope and,
  for active probing, a signed approval. The gate only ever *adds* a
  requirement; it never relaxes a module's own safety checks.
- **Everything is on the record.** Workspace changes and every run decision are
  appended to an audit trail with a UTC timestamp, suitable as evidence of how
  an engagement was conducted.
- **One engine, two faces.** The arrow-key navigation and the typed console are
  the same engine; anything you can click you can also script with
  `console -x`, which is what the tests drive.
- **Wrap, don't reinvent.** Established tools (Nmap, tcpdump, John the Ripper,
  Metasploit) are driven through adapters that build bounded, non-evasive
  commands — never stealth, decoy or fragmentation options — and only when the
  tool is installed.
- **Standard library only.** The whole layer is Python 3 stdlib and Bash, so a
  clone runs without a dependency install.

## Out of scope

The framework deliberately excludes tooling whose purpose is to deceive end
users or harvest their credentials (for example reverse-proxy phishing kits).
Such tools are not integrated regardless of engagement.

## Quick start

```bash
git clone https://github.com/GotUrBack-Public/MForce-Enhanced-Framework.git
cd MForce-Enhanced-Framework
./mforce
```

See [QUICKSTART.md](QUICKSTART.md) for what the bootstrap does on first run.
