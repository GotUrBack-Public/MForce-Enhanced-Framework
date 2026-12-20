# Guided Nmap integration

MForce exposes Nmap as an external program through the tool manager. Nmap is not installed automatically: the tool manager shows it as `NOT INSTALLED` until it is on `PATH`. Install it with your package manager or with the tool manager item **Install or upgrade dependencies**, which shows the package commands from `src/tools/catalog.json` and runs them only after confirmation (see [TOOL_MANAGER.md](TOOL_MANAGER.md)).

## User workflow

1. Start the MForce tool manager. It detects whether `nmap` is installed.
2. Select **Nmap** with the arrow keys.
3. Select one fixed scan profile with the arrow keys.
4. Enter one IP address or hostname.
5. Check the target and its type on the **AUTHORIZED USE ONLY** screen, then press Enter to start or Q to cancel.
6. Press Ctrl+C to stop a running scan. MForce reports the scan as interrupted and returns to the tool manager after Enter.

There is no command-line or arbitrary flag input in the UI.

## Profiles

| Profile | Fixed arguments | Purpose |
|---|---|---|
| Host discovery | `-sn -T3 --reason --host-timeout 2m` | Check whether the host appears reachable |
| Quick TCP | `-sT -F -T3 --reason --host-timeout 3m` | Check common TCP ports |
| Service check | `-sT -sV --top-ports 100 -T3 --reason --host-timeout 5m` | Identify services on the 100 most common TCP ports |

For an IPv6 address (for example `::1` or `2001:db8::5`), MForce adds `-6` in front of the profile arguments; without it Nmap scans no host. Hostnames are passed unchanged and resolved by Nmap.

All profiles are non-privileged connect/discovery scans. They do not use spoofing, evasion, brute force, exploit scripts, or broad port ranges.

## Target validation

The adapter accepts one host only:

- one IPv4 address in dotted-quad form (`192.0.2.10`);
- one IPv6 address, optionally with an interface scope (`fe80::1%eth0`);
- one DNS hostname (`scan.example.org`, `localhost`).

Rejected: CIDR ranges, wildcards, shell metacharacters, whitespace, option-like targets (`-oN...`), and names made only of numeric labels such as `127.1`, `2130706433`, `10`, `192.168.1`, `0x7f.1` or `010.0.0.1`. Resolvers expand these shorthands with `inet_aton()` to a different address than the one shown (`192.168.1` becomes `192.168.0.1`, `10` becomes `0.0.0.10`), so the confirmed target would not be the scanned target. A hostname whose last label is all digits is rejected as well, because top-level domains are never numeric.

## Authorization

Only scan systems you own or have explicit permission to assess. A target being publicly reachable does not imply permission to scan it. Nmap output is shown in the terminal and is not uploaded by this adapter. When the optional local database is enabled (`MF_DB_ENABLE=1`), only the tool ID `nmap`, the exit status and a timestamp are recorded; the target and the output are not.
