# External-tool adapters

For the heavy, well-known tools an organization already trusts, MForce does not
reimplement them — it drives the installed binary through an adapter
(`src/mforce/tools`). Every adapter:

- is offered **only when its binary is on PATH** (`discover()` checks);
- carries a gate-compatible manifest, so the same
  [authorization gate](AUTHORIZATION.md) and audit trail apply as to any module;
- builds a **bounded, non-evasive** command line — no stealth, decoy, timing or
  fragmentation options are ever added.

Select and run an adapter exactly like a module: `use nmap`, `set TARGET ...`,
`run` (or pick it under **External tools** in the arrow-key navigation).

## Included adapters

| Id | Tool | Permission | Builds |
| --- | --- | --- | --- |
| `nmap` | Nmap | authorized-network | `nmap -sT -Pn --open [-p PORTS] [-sV] TARGET` |
| `tcpdump` | tcpdump | local (signed) | `tcpdump -n -p -c COUNT -i IFACE [-s SNAPLEN] [FILTER]` |
| `john` | John the Ripper | local (signed) | `john [--format=F] [--wordlist=W] HASHFILE` |
| `msfconsole` | Metasploit | handoff | launches `msfconsole -q` for the operator to drive |

Notes:

- **Nmap** uses a TCP connect scan (`-sT`, no raw sockets, no root) and adds
  only `-p`/`-sV` when you ask; it never adds `-sS`, `-f`, decoys (`-D`),
  spoofing or timing-evasion flags.
- **tcpdump** captures a bounded number of packets and is non-promiscuous by
  default (`-p`). It is treated as a local action that still needs a signed
  engagement.
- **John the Ripper** runs offline against a hash file you own or are
  authorized to assess; it needs a signed engagement.
- **Metasploit** is an operator handoff only: the framework automates nothing
  inside it, requires a signed, scoped engagement, logs the handoff, and then
  opens the console for you to drive.

## What is not included

Tooling whose purpose is to deceive end users or harvest their credentials (for
example reverse-proxy / adversary-in-the-middle phishing kits) is intentionally
not integrated, in any engagement.

## Adding an adapter

Add a `ToolAdapter` to `src/mforce/tools/adapters.py` with a manifest and a
`builder(options) -> list[str]` that returns the arguments after the binary.
Keep the command bounded and non-evasive, set `requires_authorization` for
anything that probes or captures, and add a test in
`tests/test_tool_adapters.py`.
