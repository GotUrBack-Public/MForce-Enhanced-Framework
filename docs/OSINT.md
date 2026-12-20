# MForce OSINT Toolkit

**Educational Purpose · Professional Usage · Authorized targets only.**

Ten passive OSINT modules for **Termux and Linux**, available under Network and OSINT in the MForce terminal UI. **Python 3** is required; **dig** is optional for additional DNS record types.

| Category | Modules |
| --- | --- |
| Network | DNS Records; IP Intelligence; TLS Certificate; HTTP Headers |
| OSINT | Website Inspector; API Metadata; Rate Limit Signals; JavaScript DOM Review; Robots & Sitemap; RDAP Registration |

## Run

```bash
# Termux
pkg install python jq
# Debian/Ubuntu
sudo apt install python3 jq

bash xrm742.sh
# Select Network or OSINT

# Direct, authorized public-data checks
bash src/functions/web311.sh https://example.org
bash src/functions/rat313.sh https://example.org
bash src/functions/jsn314.sh https://example.org
bash src/functions/api312.sh https://api.example.org/status
bash src/functions/dns211.sh example.org
bash src/functions/ipa212.sh 1.1.1.1
bash src/functions/tls213.sh example.org
bash src/functions/rob315.sh https://example.org
bash src/functions/rdp316.sh example.org
```

## Scope flags

The ten OSINT/Network modules (`dns211`, `ipa212`, `tls213`, `hdr214`, `web311`, `api312`, `rat313`, `jsn314`, `rob315`, `rdp316`) are passive and take **no `--authorized` or `--allow-public` flag**; passing one is an argument error. Instead they are **public-only**: the modules that contact the target (`tls213`, `hdr214`, `web311`, `api312`, `rat313`, `jsn314`, `rob315`) resolve every hostname first and refuse the request unless *all* answers are globally routable. Loopback, private, link-local, shared (100.64.0.0/10), reserved and multicast addresses are always blocked, and there is no option to enable them. `dns211` only queries your configured DNS resolver, `ipa212` classifies non-public addresses locally (reverse DNS only for public addresses) and `rdp316` only queries rdap.org; none of these three contacts the target itself.

The active modules in Offensive Security are gated: `tcp401`, `ref403`, `cor404`, `met405`, `coo406` and `pth407` require `--authorized`, and public or shared-address targets additionally require `--allow-public` (see [Security Tools V2](SECURITY_TOOLS_V2.md) and [Offensive XSS](OFFENSIVE_XSS.md)). `xss402` and `sec601` are local tools and make no network requests.

## How to interpret findings

**Rate limits:** An HTTP 429 response means throttling was observed. RateLimit/Retry-After headers indicate advertised limits. No headers means **UNKNOWN**, never “unlimited”. The toolkit never sends bursts, bypasses rate limits, brute-forces or performs load tests.

**JavaScript:** innerHTML, outerHTML, insertAdjacentHTML, document.write, eval, new Function and srcdoc are flagged for manual code review. A match is **not proof of XSS**. The tool does not execute JavaScript or inject payloads. Only inline code and at most three same-origin external scripts are reviewed.

**HTTP:** Missing security headers and cookie attributes are observations, not automatically exploitable vulnerabilities. Public forms are described but never submitted. APIs reveal key names and value types, not sensitive response values.

**Scope and limits:** All HTTP(S) and TLS checks block non-public addresses (private, loopback, link-local, shared, reserved, multicast), use timeouts (8 s HTTP, 7 s TLS) and bound response sizes. Each request — including every redirect hop — is resolved and validated, and the connection is then made **to the validated IP address** while the original hostname is kept for the Host header, TLS SNI and certificate verification, so a DNS answer that changes after validation (DNS rebinding) cannot redirect the connection. For the same reason the environment proxies (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`) are deliberately **not** used: a proxy would resolve the name itself. On a network that only allows traffic through a proxy, these checks fail with a request error. At most three redirects are followed; HTTPS-to-HTTP downgrades stop the check. Script downloads for the JavaScript review only follow **same-origin** redirects; a redirect to another scheme, host or port skips that script. Hostnames with labels longer than 63 characters or that cannot be IDNA-encoded are rejected with a `[NOTICE]` and exit code 2. No authentication attempts, crawler, mass IP port scan or credentials. No result files are written automatically. **rdap.org** is an external provider that receives the target on RDAP lookups; its redirects to registry RDAP servers are followed under the same rules.

**Exit codes:** 0 completed, 2 refused or failed with a `[NOTICE]`, 130 cancelled.

## Educational Purpose / Professional Usage / Datenschutz (DSGVO)

For learning, use systems you own or have permission to inspect. For professional usage, work only within written authorization, contractual scope, service policies and local law.

**DSGVO-konforme Einsatzmöglichkeit** erfordert eine passende Rechtsgrundlage, Zweckbindung, Datenminimierung, Aufbewahrungsfristen und gegebenenfalls eine Prüfung der Drittanbieter-Übermittlung (z. B. RDAP). Personenbezug kann selbst bei öffentlichen IP-Adressen oder URLs bestehen. Es gibt **keine automatische DSGVO-Konformität oder Zertifizierung**. Shell-History, Terminal-Logs und Netzwerk-Provider können Metadaten speichern, auch wenn das Tool selbst Ergebnisse nicht persistiert.
