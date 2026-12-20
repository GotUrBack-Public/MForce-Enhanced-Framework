# Technische Datenflüsse und Drittanbieter

**Stand:** 20.12.2026. Diese Übersicht ist eine technische
Bestandsaufnahme auf Basis des Repository-Codes, keine rechtliche
Bewertung einzelner Einsätze.

## Übersicht

| Funktion / Quelle | Mögliche Daten | Empfänger / Speicherort | Hinweise |
| --- | --- | --- | --- |
| Terminal-UI / Systeminformationen | Hostname, Interface-Adressen, OS-/Geräteinformationen | Lokales Terminal | Keine zentrale MForce-Uploadfunktion; Screenshots und History separat betrachten |
| Sitzungsverwaltung (`src/auth/sns.sh`) | Sitzungskennung, Erstellungszeit, lokales Flag | Privates temporäres Verzeichnis | Wird bei normalem Ende / behandelten Signalen entfernt; nicht garantiert nach SIGKILL oder Stromausfall |
| DNS-/IP-/TLS-Modi | Domain/IP, DNS-Anfragen, TLS-Verbindungsdaten | Resolver, Zielhost, Netzwerkprovider | DNS- und Netzwerkmetadaten können extern protokolliert werden |
| Website-, HTTP-, API-, Rate- und JS-Modi | Ziel-URL, Pfad, Anfrageheader, Quelltext bis zu Modulgrenzen | Angefragter Webserver, lokale Ausgabe | GET-Anfragen können serverseitige Logs erzeugen; keine versteckten Scans |
| Robots / Sitemap | Zielhost, angefragte Dokumente | Zielhost, lokale Ausgabe | Dokumente werden gelesen, verlinkte Pfade nicht automatisch durchlaufen |
| RDAP | Abgefragte Domain/IP | `rdap.org` und ggf. Registry-Weiterleitung | Drittanbieter erhält die Zielangabe und Verbindungsmetadaten |
| TCP Port Scanner | Ziel-IP/Host, Ports, Verbindungsversuche | Zielsystem und dessen Netzwerklogs | Aktive TCP-Verbindungen, ausdrücklich nur mit Freigabe |
| HTTP Reflection Inspector | URL, vorhandene Query-Werte, harmlose Testmarker | Autorisierter Webserver | Bis zu acht GET-Anfragen; URL-Query kann sensible Daten enthalten; Bericht blendet ursprüngliche Query-Werte aus |
| XSS Payload Lab | Beispielpayloads, Suchbegriffe | Lokal | Keine Netzwerkübertragung durch das Modul; Export auf Wunsch |
| Optionale MariaDB-Session-Protokollierung | Modul-ID, Exit-Code und Zeitstempel; keine Roh-Modulausgaben | Lokale persistente Datenbank `mforce_logs.module_runs` unter `${XDG_STATE_HOME:-$HOME/.local/state}/mforce/mariadb/data` | Standardmäßig aus, nur `MF_DB_ENABLE=1` (oder die Einstellung `database_logging` in `cfg901`) aktiviert sie; `MF_DB_DISABLE=1` erzwingt Opt-out. Einträge entstehen nur für Module, die über Tool Manager → Module workspaces gestartet werden, und für Nmap-Läufe im Tool Manager (Tool-ID `nmap`, Exit-Code, UTC-Zeitstempel; nie Ziel oder Ausgabe); direkte Aufrufe von `bash src/functions/*.sh` werden nicht protokolliert. Legacy-Rohdaten werden beim nächsten aktivierten Start geleert; Metadaten älter als `MF_DB_RETENTION_DAYS` (Standard 7 Tage, 1–365) dann gelöscht. Ohne Start keine automatische Bereinigung. |
| Local Secret Scanner (`sec601`) | Lokale Dateiinhalte zur Musterprüfung; ausgegeben werden nur relativer Pfad, Zeilennummer und Regel-ID | Ausschließlich lokales Gerät | Kein Netzwerkverkehr und keine Ausgabe erkannter Geheimniswerte; lokale Berichte können trotzdem vertrauliche Pfadnamen enthalten |
| SSH Config Auditor (`sec602`) | Lokale `sshd_config`/`ssh_config` inkl. Include-Dateien; Ausgabe: Datei, Zeile, Block, Schlüsselwort und Wert der Einstellung | Ausschließlich lokales Gerät | Kein Netzwerkverkehr, führt weder `sshd` noch `ssh` aus; Berichte können Hostnamen, Benutzernamen und Pfade aus `Host`/`Match`-Blöcken enthalten |
| Dependency Pin Auditor (`sec603`) | Lokale Manifest-, Docker- und Workflow-Dateien; Ausgabe: Datei, Zeile, Regel, betroffener Wert und Hinweis | Ausschließlich lokales Gerät | Kein Kontakt zu Paket- oder Container-Registries; Zugangsdaten und Query-Strings in URLs werden maskiert |
| Auth Log Analyzer (`log604`) | Lokale Authentifizierungslogs (auth.log/secure, journalctl-Export, gzip) mit IP-Adressen und Benutzernamen | Ausschließlich lokales Gerät, lokale Ausgabe | Kein Netzwerkverkehr, keine Namensauflösung; verarbeitet personenbezogene Daten aus Logs, gibt aber nur aggregierte Zählungen und Top-Listen aus; sudo-Befehle und nicht erkannte Zeilen werden nie ausgegeben; `--redact` ersetzt IPs und Benutzernamen durch `ip-N`/`user-N` |
| Hash Toolkit / Encoding Workbench / Report Builder (`hsh701`, `enc702`, `rpt703`) | Lokale Dateien, Eingabetext bzw. gespeicherte MForce-JSON-Ausgaben; bei `enc702 jwt` Header und Claims eines Tokens | Ausschließlich lokales Gerät; mit `--output` vom Nutzer gewählte Datei (0600) | Kein Netzwerkverkehr; die JWT-Signatur wird nie ausgegeben; Berichte von `rpt703` enthalten die Daten der Eingabedateien, `--redact` maskiert E-Mail-, IP- und tokenähnliche Werte heuristisch |
| File Permission Auditor / Integrity Baseline (`fil801`, `fil802`) | Pfade, Größen, Rechte, Eigentümer und bei `fil802` SHA-256-Werte und optional Änderungszeiten lokaler Dateien; keine Dateiinhalte im Bericht | Ausschließlich lokales Gerät; Baseline-Datei am mit `--output` gewählten Ort (0600) | Kein Netzwerkverkehr, Symlinks werden nicht verfolgt; Pfadnamen können vertraulich sein |
| MForce Settings (`cfg901`) | Anzeige- und Startoptionen (Bewegung, Farbe, ASCII, Paketinstallation, Datenbank-Protokollierung, Ausgabeformat) | Lokale Datei `${XDG_CONFIG_HOME:-$HOME/.config}/mforce/settings.json` bzw. `$MFORCE_SETTINGS_FILE` (Verzeichnis 0700, Datei 0600) | Kein Netzwerkverkehr, keine personenbezogenen Daten; `xrm742.sh` übernimmt die Werte beim Start, gesetzte Umgebungsvariablen haben Vorrang |
| CORS / HTTP Methods / Cookie / Exposure Path Auditors (`cor404`, `met405`, `coo406`, `pth407`) | Ziel-URL und begrenzte HTTP-Header bzw. Statuscodes; künstliche Origin-Header bei CORS | Autorisierter Ziel-Webserver und dessen Logs | 1–5 Requests pro Prüfung, keine Redirects, keine Cookie-Werte im Bericht, kein Download von Dateiinhalten durch HEAD-Prüfung; vorher schriftliche Freigabe und Rechtsgrundlage prüfen |
| Update Center | Git-Repository-Adresse, Fetch-Metadaten | GitHub / lokale Git-Objekte | Offizieller `main`-Branch, nur Fast-Forward |
| Local dashboard (`src/local_health/`) | Zeitangaben, Paketversionen und Prüfergebnisse der Selbsttests; zufälliger Zugriffsschlüssel pro Start | Lokale SQLite-Datei `~/.mforce-local/reports.sqlite3` (0600) und optional `~/.mforce-local/venv`; Dienst nur auf `127.0.0.1` | Die letzten 100 Berichte bleiben unverschlüsselt gespeichert; kein Netzwerkverkehr außer der einmaligen Paketinstallation über pip aus dem Paketindex |
| Statische Website | IP-Adresse, Browser-/Verbindungsmetadaten beim Abruf | GitHub Pages und ggf. Netzbetreiber | Hosting-Logs außerhalb des Repositorys; kein projekteigenes Analytics-Skript, aber eingebundene Drittdienste (siehe folgende Zeilen) |
| Website: Google AdSense (alle Seiten unter `web/html/`) | IP-Adresse, Geräte- und Browsermerkmale, besuchte Seite, Cookies bzw. ähnliche Kennungen, Werbeinteraktionen | Google (`pagead2.googlesyndication.com` und nachgeladene Google-Dienste), mögliche Drittlandübermittlung (USA) | Werbe- und Tracking-Funktion von Google; Publisher-ID `ca-pub-7992830461968868` (siehe `ads.txt`); läuft im selben Ursprung wie das Anmeldefenster; Einwilligungs- und Informationspflichten (z. B. TTDSG/TDDDG, Art. 13 DSGVO) vor Betrieb prüfen |
| Website: Firebase Authentication (Anmeldefenster, `konto.html`) | E-Mail-Adresse und Passwort, optional Anzeigename; Google-Profil bei Google-Anmeldung; Telefonnummer, SMS-Code und reCAPTCHA-Daten bei Telefon-Anmeldung; IP-Adresse, Anmeldetoken | Google Firebase (Bibliotheken von `www.gstatic.com`, Anmelde-APIs von Google), mögliche Drittlandübermittlung (USA) | Wird auf jeder Seite geladen, um den Anmeldestatus anzuzeigen; Firebase speichert Anmeldetoken im Browser (IndexedDB/LocalStorage); `measurementId` ist konfiguriert, das Analytics-SDK wird nicht geladen |
| Website: externe Bibliotheken und Schriften | IP-Adresse, Browser-/Request-Metadaten | Google Fonts (`fonts.googleapis.com`, `fonts.gstatic.com`), unpkg (`unpkg.com`, Lucide in fester Version und AOS), cdnjs/Cloudflare (`cdnjs.cloudflare.com`, highlight.js) | Feste Versionen mit Subresource-Integrity (SHA-384): veränderte Dateien lädt der Browser nicht; ein Ausfall des Anbieters betrifft weiterhin die Darstellung. AdSense und die dynamisch geladenen Firebase-Module haben keine SRI (Restrisiko, siehe `docs/WEBSITE.md`) |
| Website: Konto-Daten im Browser | Tutorial-Fortschritt, Scan-Profile (Name, Ziel, Befehl, Datum), Standard-Ziel | LocalStorage des Browsers, Schlüssel `mforce_tutorial_progress:<uid>`, `mforce_scan_profiles:<uid>`, `mforce_settings:<uid>` | Keine Übertragung durch den Projektcode, keine Synchronisierung; Abmelden löscht nichts, „Lokale Daten löschen“ auf der Konto-Seite entfernt die Einträge; JSON-Export enthält Ziele und Befehle im Klartext |
| GitHub-Links / README-Badges | Browser-/Request-Metadaten | GitHub, `img.shields.io` beim Badge-Abruf | Externe Ressourcen sind gesondert zu berücksichtigen |
| Manuelle Exporte / Screenshots | Scanergebnisse, URLs, IPs, ggf. personenbezogene Angaben | Vom Nutzer gewähltes Dateisystem, Backups oder geteilte Dienste | Nutzer verwaltet Zugriff, Speicherfrist und Löschung |

## Technische Schutzmaßnahmen im aktuellen Code

- OSINT-Anfragen haben Größen- und Timeout-Grenzen; die meisten Modi
  blockieren lokale und nicht öffentliche Zieladressen.
- Der Reflection Inspector erfordert `--authorized` und für öffentliche
  Hosts zusätzlich `--allow-public`. Er folgt Redirects nicht, stoppt
  bei HTTP 429 und sendet keine XSS-Payloads.
- Der TCP Scanner begrenzt Ports, Worker und Zeitlimits.
- Die XSS-Beispielbibliothek arbeitet offline.
- Die Update-Funktion prüft den offiziellen Remote und den sauberen
  Git-Arbeitsbaum; sie lädt Updates von GitHub.
- Temporäre Sitzungsdateien verwenden restriktive Dateirechte und
  werden bei regulärem Ende entfernt.
- Die lokale MariaDB startet mit `--skip-networking` über einen
  Unix-Socket und verwendet restriktive lokale Verzeichnisrechte.
  **Das ist keine Anonymisierung und keine Löschregel.**

## Nicht abgedeckte Risiken

- **DNS-Rebinding / TOCTOU:** Hostnamen können zwischen Auflösung und
  Verbindungsaufbau wechseln. Sicherheitsprüfungen sind keine
  Garantie für eine unveränderliche Zieladresse.
- **Drittanbieter-Logs:** Zielserver, DNS-Resolver, Mobilfunkprovider,
  GitHub und RDAP-Betreiber können Metadaten speichern.
- **Shell-History:** Befehle mit sensiblen URLs oder Parametern können
  in der Shell-History landen.
- **Unbeabsichtigte Datenweitergabe:** Terminal-Logs, Screenshots,
  Issues, Pull Requests, Exporte und KI-Dienste können Daten offenlegen.
- **Kein zentraler Löschknopf:** MForce kann fremde Serverlogs,
  Git-History, Backups oder Nutzerdateien nicht vollständig entfernen.
- **Persistente lokale Datenbank:** Neue Modul-Rohdaten werden nicht
  gespeichert. Altbestände werden beim nächsten Start mit `MF_DB_ENABLE=1`
  geleert und abgelaufene Metadaten gelöscht; bei deaktivierter Datenbank
  findet keine Bereinigung statt. Der manuelle
  [lokale Retention-Helfer](../scripts/mariadb-retention.sh) bleibt verfügbar.

## Prüfpunkte bei Codeänderungen

Neue externe Endpunkte, Tracking-Skripte, Formulare, Datenspeicher,
Exports, APIs oder automatische Uploads müssen hier dokumentiert
und in der Datenschutz-Checkliste bewertet werden. Insbesondere
bei Änderungen an `src/osint/`, `src/offensive/`, `src/update/`,
`src/auth/` oder `web/` ist ein Privacy-Review erforderlich.
Die Tests in `tests/test_website.py` schlagen fehl, wenn eine Seite einen
externen Host lädt, der weder hier noch in `web/html/datenschutz.html`
genannt ist.

**Wichtig:** Diese Tabelle beschreibt technische Möglichkeiten, nicht
automatisch die Zwecke, Rechtsgrundlagen oder Verantwortlichkeiten
eines konkreten Verantwortlichen.
