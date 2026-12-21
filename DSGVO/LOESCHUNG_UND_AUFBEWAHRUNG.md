# Aufbewahrung, Export und Löschung

MForce definiert **keine universelle Aufbewahrungsfrist** für
personenbezogene Daten. Die konkrete Frist muss der jeweils
Verantwortliche anhand des Zwecks, der Rechtsgrundlage und
etwaiger gesetzlicher Pflichten festlegen.

## Kurzreferenz zur lokalen Aufbewahrung

Die Tabelle beschreibt das Verhalten der Software. Lege die Fristen für
deinen Einsatz gesondert fest. Die MariaDB-Bereinigung erfasst weder
Arbeitsbereiche noch Exporte oder Sicherungskopien.

| Daten | Standard und Löschzeitpunkt | Umgebungsvariablen |
| --- | --- | --- |
| Temporäre Sitzung (`session.json`) | Löschung beim regulären Beenden. Nach einem erzwungenen Abbruch können Reste bleiben. | `TMPDIR`, ersatzweise `$PREFIX/tmp` oder `/tmp` |
| Protokoll der klassischen Oberfläche (MariaDB) | Standardmäßig aus. Beim nächsten aktivierten Start werden Einträge gelöscht, die älter als 7 Tage sind. Ohne Neustart läuft keine automatische Bereinigung. | `MF_DB_ENABLE=1` aktiviert die Protokollierung. `MF_DB_DISABLE=1` hat Vorrang. `MF_DB_RETENTION_DAYS` erlaubt 1 bis 365 Tage. |
| Arbeitsbereiche und `audit.log.jsonl` der Python-Konsole | Bleiben lokal gespeichert, ohne automatischen Fristablauf. Standardpfad ist `~/.local/state/mforce`. | `MFORCE_HOME` hat Vorrang vor `$XDG_STATE_HOME/mforce`. |
| Einstellungen (`cfg901`) | Bleiben bis zum Zurücksetzen oder Löschen erhalten. | `MFORCE_SETTINGS_FILE`, sonst `$XDG_CONFIG_HOME/mforce/settings.json` oder `~/.config/mforce/settings.json` |
| Local dashboard | Beim Speichern bleiben die letzten 100 Berichte in `~/.mforce-local/reports.sqlite3` erhalten. | Feste Anzahl, keine Frist in Tagen |
| Exporte und umgeleitete Ausgaben | Bleiben bis zur manuellen Löschung am gewählten Ort. | Keine zentrale Einstellung |

## Welche Daten bleiben möglicherweise erhalten?

| Speicherort | Standardverhalten | Verantwortung |
| --- | --- | --- |
| Terminal-Ausgabe | Wird angezeigt, nicht als zentraler MForce-Bericht gespeichert | Anwender; Terminal-Scrollback und Aufzeichnung prüfen |
| Temporäre Sitzungsdatei | Bei regulärem Beenden entfernt; Absturz/SIGKILL kann Reste hinterlassen | Lokale Installation |
| `--output`-Dateien | Bleiben am gewählten Speicherort | Anwender |
| Lokale MariaDB (`mforce_logs.module_runs`) | Standardmäßig aus; bei `MF_DB_ENABLE=1` nur Modul- bzw. Tool-ID (z. B. `sys193`, `nmap`), Exit-Code, Zeitstempel (UTC); frühere Rohdaten werden beim nächsten aktivierten Start geleert und Metadaten nach 7 Tagen (1–365 konfigurierbar) bereinigt | Anwender; `MF_DB_DISABLE=1` erzwingt Opt-out, manuelle Retention und Backups prüfen |
| Umgeleitete Ausgaben (`>`, `tee`) | Bleiben bis zur manuellen Löschung | Anwender |
| Einstellungsdatei (`cfg901`) | `${XDG_CONFIG_HOME:-$HOME/.config}/mforce/settings.json` (oder `$MFORCE_SETTINGS_FILE`), Modus 0600; enthält nur Anzeige- und Startoptionen, keine personenbezogenen Daten | Anwender; `cfg901 reset --all` oder Datei löschen |
| Integritäts-Baselines (`fil802`) | Bleiben an dem mit `--output` gewählten Ort (Modus 0600); enthalten Pfade, Größen, Modi, SHA-256-Werte und optional Änderungszeiten | Anwender |
| Local dashboard (`~/.mforce-local/`) | `reports.sqlite3` mit den letzten 100 Selbsttest-Berichten (lokal, unverschlüsselt) und `venv/` mit Python-Paketen | Anwender; Ordner nach dem Beenden löschen |
| Website: LocalStorage im Browser | Schlüssel `mforce_tutorial_progress:<uid>`, `mforce_scan_profiles:<uid>`, `mforce_settings:<uid>`; bleiben bis zur Löschung, Abmelden löscht nichts | Nutzer; „Lokale Daten löschen“ auf der Konto-Seite oder Website-Daten im Browser löschen |
| Website: Firebase-Konto (Google) | E-Mail-Adresse, Konto-ID, Anmelde- und Erstellungszeitpunkt bei Google Firebase | Website-Betreiber; Löschung über die Maintainer bzw. die Firebase-Konsole |
| Shell-History | Abhängig von der verwendeten Shell und deren Einstellungen | Anwender |
| Git-Commits / Pull Requests / Issues | Können langfristig erhalten bleiben, auch nach späterem Entfernen | Repository-Betreiber und Plattform |
| DNS-/HTTP-/RDAP-Serverlogs | Außerhalb der Kontrolle des lokalen Programms | Betreiber des jeweiligen Dienstes |
| Backups und Synchronisierung | Können zusätzliche Kopien enthalten | Anwender bzw. beauftragter Dienstleister |

## MariaDB: Kontrolle und manuelle Bereinigung

MForce startet die lokale MariaDB **nur** mit `MF_DB_ENABLE=1` und
vorhandenen `mariadbd`, `mariadb`, `mariadb-install-db`. Die Datenbank
ist nur über Unix-Socket erreichbar. Der persistente Datenordner
liegt unter `${XDG_STATE_HOME:-$HOME/.local/state}/mforce/mariadb/data`.
Ab dieser Version werden keine Modulausgaben gespeichert, nur Modul-ID,
Exit-Code und Zeitstempel. Frühere Rohdaten werden beim nächsten
aktivierten Start geleert, Metadaten nach standardmäßig sieben Tagen
bereinigt (`MF_DB_RETENTION_DAYS=1..365`). Ohne erneuten aktivierten
Start werden Daten nicht automatisch gelöscht.

**Wann wird geschrieben?** Ein Eintrag entsteht, wenn ein Modul über die
Modul-Arbeitsbereiche (Tool Manager → *Module workspaces*) ausgeführt wird
(Modul-ID, z. B. `sys193`) und wenn ein Scan über den Tool Manager läuft
(Tool-ID `nmap`). Ziel-Hosts, URLs, Pfade und Ausgaben werden nicht
gespeichert. Module, die direkt über `bash src/functions/<modul>.sh`
gestartet werden, erzeugen keinen Eintrag.

**Zeitbasis: UTC.** `started_at` ist eine MariaDB-`TIMESTAMP`-Spalte und
wird intern in UTC gespeichert. Der Server startet mit
`--default-time-zone=+00:00`; jede Bereinigung setzt zusätzlich für ihre
eigene Sitzung `time_zone = '+00:00'` und vergleicht mit
`UTC_TIMESTAMP() - INTERVAL n DAY`. Die automatische Bereinigung beim Start
(`src/core/mariadb.sh`) und der manuelle Helfer
(`scripts/mariadb-retention.sh`) verwenden dieselbe Regel. Die
Aufbewahrungsdauer ist damit unabhängig von der Zeitzone des Geräts und von
Sommer-/Winterzeitwechseln: „älter als n Tage“ bedeutet n × 24 Stunden vor
dem aktuellen UTC-Zeitpunkt.

**Protokollierung bei Bedarf ausdrücklich aktivieren:**

```bash
MF_DB_ENABLE=1 bash xrm742.sh
# Optional: Metadaten 30 Tage aufbewahren
MF_DB_ENABLE=1 MF_DB_RETENTION_DAYS=30 bash xrm742.sh
```

**Protokollierung für eine Sitzung deaktivieren:**

```bash
MF_DB_DISABLE=1 bash xrm742.sh
# Bei Installation mit dem mforce-Launcher:
MF_DB_DISABLE=1 mforce
```

**Alte Datensätze gezielt bereinigen:** Der MariaDB-Server muss
laufen; ggf. MForce in einem anderen Terminal geöffnet halten.
`--days` ist die zuvor intern festgelegte Aufbewahrungsdauer,
hier **nur als Beispiel** 30 Tage.

```bash
bash scripts/mariadb-retention.sh --days 30
# Erst nach Prüfung und Freigabe:
bash scripts/mariadb-retention.sh --days 30 --execute
```

Der erste Aufruf ist ein Dry-Run. Der zweite entfernt ausschließlich
Datenbankzeilen, deren `started_at` (UTC) älter als die gewählte Zahl
von Tagen ist. Der manuelle Helfer ist **nicht automatisch geplant**. Bei
`MF_DB_ENABLE=1` findet zusätzlich die oben beschriebene Bereinigung
beim Datenbankstart statt. Keine dieser Maßnahmen löscht Backups,
Shell-History oder Exporte. SQL-Löschung garantiert keine physische
Überschreibung des Datenträgers.

## Lokale MForce-Daten löschen

Die folgenden Befehle betreffen nur Dateien auf dem eigenen Gerät. Vorher
MForce und das Local dashboard beenden und die Pfade prüfen.

**Einstellungsdatei (`cfg901`):** `bash src/functions/cfg901.sh reset --all`
entfernt die Datei; `bash src/functions/cfg901.sh path` zeigt ihren Ort.
Eine ungültige Datei wird nur mit `reset --all --force` entfernt. Alternativ
die Datei `~/.config/mforce/settings.json` (bzw. den mit
`XDG_CONFIG_HOME` oder `MFORCE_SETTINGS_FILE` gewählten Pfad) löschen.

**Integritäts-Baselines (`fil802`):** MForce legt Baseline-Dateien nur an dem
mit `--output` angegebenen Ort an und führt kein Verzeichnis darüber. Nicht
mehr benötigte Baselines dort manuell löschen.

**Local dashboard:** Berichte und virtuelle Umgebung liegen in
`~/.mforce-local/` (`reports.sqlite3`, `venv/`). Für einen vollständigen
Reset den Ordner nach dem Beenden bei Bedarf sichern und anschließend
entfernen, zum Beispiel mit `rm -r ~/.mforce-local`. Exportierte Berichte
(PDF, JSON) werden separat verwaltet.

**Website-Daten im Browser:** Auf der Konto-Seite „Lokale Daten löschen“
verwenden. Das entfernt `mforce_tutorial_progress:<uid>`,
`mforce_scan_profiles:<uid>` und `mforce_settings:<uid>` für das angemeldete
Konto. Einträge anderer Konten im selben Browser entfernt das Löschen der
Website-Daten in den Browser-Einstellungen. Abmelden löscht diese Einträge
nicht.

**Firebase-Konto:** Das Konto bei Google Firebase (E-Mail-Adresse,
Konto-ID, Zeitpunkte) wird nicht durch das Löschen lokaler Daten entfernt.
Die Löschung über die Maintainer anfragen (siehe [SECURITY.md](../SECURITY.md)
bzw. [SUPPORT.md](../SUPPORT.md)); der Website-Betreiber löscht das Konto in
der Firebase-Konsole. Daten, die Google als eigener Verantwortlicher
verarbeitet (z. B. AdSense), richten sich nach den Google-Bedingungen.

## Praktischer Löschablauf

1. Verarbeitung stoppen und erforderliche Nachweise nach Freigabe
   datensparsam sichern.
2. Exportpfade, temporäre Sitzungsreste und manuelle Logdateien
   identifizieren. **Vor jeder Löschung prüfen, dass der Pfad korrekt ist.**
3. Nicht mehr benötigte Dateien mit geeigneten Betriebssystemmitteln
   entfernen; ggf. Papierkorb, Backup und Synchronisationsziele prüfen.
4. Shell-History auf sensible Befehle prüfen. Bei Bedarf Einträge
   gezielt nach der Anleitung der verwendeten Shell bereinigen.
5. Für bereits geteilte Daten (Tickets, Chat, KI-Dienste, GitHub)
   die jeweilige Plattform und deren Löschverfahren verwenden.
6. Löschdatum, Umfang und Ausnahmen intern dokumentieren.

**Hinweis:** Einfaches Löschen garantiert auf Flash-Speichern,
Dateisystem-Snapshots, Backups oder Remote-Diensten keine sichere
physische Vernichtung. Für hohe Schutzbedarfe sind
Datenträgerverschlüsselung, Zugriffskontrolle und geregelte
Medienvernichtung zu prüfen.

## Betroffenenrechte

Anfragen auf Auskunft, Berichtigung, Löschung, Einschränkung,
Datenübertragbarkeit oder Widerspruch müssen vom zuständigen
Verantwortlichen fallbezogen bearbeitet werden. Das Open-Source-Projekt
stellt dafür keine zentrale Nutzer- oder Kundendatenbank und keinen
automatisierten Self-Service-Endpunkt bereit.

## Vorlage für eine interne Löschregel

- Verarbeitung / Zweck: **[eintragen]**
- Datenkategorien: **[eintragen]**
- Speicherorte und Dienstleister: **[eintragen]**
- Rechtsgrundlage: **[eintragen]**
- Aufbewahrungsfrist / Auslöser: **[eintragen]**
- Löschverfahren und Backup-Zyklus: **[eintragen]**
- Verantwortliche Person / Review-Datum: **[eintragen]**

Keine pauschalen Zeitangaben übernehmen, ohne die tatsächliche
Verarbeitung und gesetzliche Anforderungen zu prüfen.
