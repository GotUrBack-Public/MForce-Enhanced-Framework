# Vorlage: Verzeichnis von Verarbeitungstätigkeiten (Art. 30 DSGVO)

**Ausfüllhilfe für den jeweils Verantwortlichen bzw. Auftragsverarbeiter.**
Eine tatsächliche Dokumentationspflicht und der konkrete Inhalt
müssen für die Organisation geprüft werden.

## Stammdaten

| Feld | Auszufüllen |
| --- | --- |
| Organisation / Verantwortlicher | **[Name, Anschrift, Kontakt]** |
| Datenschutzbeauftragte/r (falls vorhanden) | **[Kontakt]** |
| Rolle | **[Verantwortlicher / Auftragsverarbeiter / sonstige]** |
| Tätigkeit / interne ID | **[z. B. autorisierter Security Review]** |
| Datum, Version, letzte Prüfung | **[eintragen]** |

## Verarbeitung

| Feld | Auszufüllen |
| --- | --- |
| Zweck(e) | **[eintragen]** |
| Kategorien betroffener Personen | **[eintragen]** |
| Kategorien personenbezogener Daten | **[eintragen]** |
| Rechtsgrundlage (ergänzend intern) | **[eintragen]** |
| Empfängerkategorien | **[eintragen]** |
| Drittlandübermittlungen / Garantien | **[eintragen]** |
| Löschfristen / Kriterien | **[eintragen]** |
| TOMs / Sicherheitsmaßnahmen | **[eintragen]** |
| Auftragsverarbeiter / Verträge | **[eintragen]** |
| DSFA-Prüfung / Ergebnis | **[eintragen]** |
| Freigabe / verantwortliche Person | **[eintragen]** |

## Technischer Beispielablauf (nicht automatisch übernehmen)

Ein **ausdrücklich autorisierter** HTTP-Parameter-Test kann eine
URL und einen zufälligen Marker an den beauftragten Webserver senden.
Der Server kann die Anfrage protokollieren. Die lokale Konsole zeigt
nur eine zusammengefasste Reflexionsbeobachtung. Ein manuell
gespeicherter Bericht muss gesondert gegen unberechtigten Zugriff
geschützt und nach dem festgelegten Zeitraum gelöscht werden.

### Zweites Beispiel: Projektwebsite mit Konto und Werbung

| Feld | Beispielhafte Vorbefüllung aus dem Code (prüfen!) |
| --- | --- |
| Zweck(e) | Bereitstellung der Website, Benutzerkonto (Anmeldung), Werbefinanzierung |
| Kategorien betroffener Personen | Website-Besucher, registrierte Nutzer |
| Kategorien personenbezogener Daten | IP-Adresse, Browserangaben, Cookies/Kennungen (AdSense), E-Mail-Adresse, Passwort, Telefonnummer, Google-Profilangaben (Firebase) |
| Empfängerkategorien | GitHub (Hosting), Google (AdSense, Firebase Authentication, Google Fonts), unpkg, Cloudflare (cdnjs) |
| Drittlandübermittlungen / Garantien | **[USA: Angemessenheitsbeschluss/Standardvertragsklauseln prüfen und eintragen]** |
| Löschfristen / Kriterien | **[Firebase-Konten, AdSense-Daten und Hosting-Logs eintragen]**; Konto-Seite: LocalStorage bis zur Löschung durch den Nutzer |

Die konkrete Tätigkeit, Personenkategorien, Aufbewahrung und
Dienstleister sind im Einzelfall einzutragen. Sie lassen sich
nicht aus dem Quellcode allein verbindlich ableiten.

## Review

- [ ] Verantwortlichkeiten und Empfänger geprüft.
- [ ] Datenflüsse mit [DATENFLUESSE.md](DATENFLUESSE.md) abgeglichen.
- [ ] Fristen, technische Maßnahmen und Transfers dokumentiert.
- [ ] Relevante Rechtsgrundlagen und DSFA-Bedarf geprüft.
- [ ] Nächster Review-Termin festgelegt.
