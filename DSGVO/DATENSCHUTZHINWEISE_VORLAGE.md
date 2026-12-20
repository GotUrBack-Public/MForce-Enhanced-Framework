# Vorlage: Datenschutzhinweise für einen MForce-Betreiber

**ACHTUNG — NICHT UNVERÄNDERT VERÖFFENTLICHEN.**
Dieses Dokument ist eine auszufüllende Arbeitshilfe. Das Repository
enthält **keine verifizierte ladungsfähige Betreiberanschrift**,
keine geprüften Auftragsverarbeitungsverträge und keine
verbindlich festgelegten Speicherfristen. Eine veröffentlichte
Datenschutzerklärung muss die tatsächliche Verarbeitung abbilden.

## 1. Verantwortlicher

- Name / Organisation: **[eintragen]**
- Postanschrift: **[eintragen]**
- E-Mail / Kontakt: **[eintragen]**
- Datenschutzbeauftragte/r, sofern bestellt: **[eintragen]**

## 2. Gegenstand und Zwecke

**[Beschreiben, ob diese Erklärung die Website, eine eigene
MForce-Installation, Kundenaudits, Support oder mehrere Zwecke betrifft.]**

Beispielkategorien, nur soweit tatsächlich zutreffend:

- Bereitstellung der Website und technische Sicherheit.
- Bearbeitung freiwilliger Support- oder Sicherheitsmeldungen.
- Durchführung ausdrücklich beauftragter Sicherheitsprüfungen.
- Erstellung und Aufbewahrung von Berichten im vereinbarten Umfang.

## 3. Datenkategorien

**[Konkret benennen, z. B. IP-Adressen, Zugriffszeitpunkte,
Browserinformationen, Kontaktangaben, URLs, Scanresultate,
Domain-/RDAP-Informationen. Keine fiktiven Datenkategorien aufnehmen.]**

## 4. Rechtsgrundlagen

**[Für jeden Zweck passende Rechtsgrundlage nach Art. 6 Abs. 1 DSGVO
mit konkreter Begründung eintragen. Ggf. Art. 9 prüfen.]**

## 5. Empfänger, Dienstleister und Drittlandübermittlung

**[Tatsächliche Hostinganbieter, DNS-/RDAP-Anbieter, GitHub,
IT-Dienstleister, Empfänger und mögliche Drittlandübermittlungen
benennen; Art. 28 und Art. 44 ff. prüfen.]**

Die öffentliche MForce-Projektwebsite wird über GitHub Pages
bereitgestellt. Daraus folgt **keine** Aussage darüber, welche
Verträge und Transfergarantien für eine individuelle
Organisation vorliegen.

Der aktuelle Website-Code bindet folgende Empfänger ein, die in einer
veröffentlichten Erklärung zu benennen sind, solange sie verwendet werden:

- **Google AdSense** (Google Ireland Limited / Google LLC) auf allen
  Seiten unter `web/html/`: Werbung, Cookies bzw. ähnliche Kennungen,
  Geräte- und Nutzungsdaten. **[Rechtsgrundlage, Einwilligungslösung
  und Drittlandtransfer eintragen.]**
- **Firebase Authentication** (Google) für Registrierung und Anmeldung:
  E-Mail-Adresse, Passwort, Anzeigename, Telefonnummer mit reCAPTCHA
  oder Google-Konto, IP-Adresse und Anmeldetoken. **[Vertragsgrundlage,
  Auftragsverarbeitung und Speicherdauer im Firebase-Projekt eintragen.]**
- **Google Fonts, unpkg, cdnjs (Cloudflare)** für Schriften und
  Bibliotheken: IP-Adresse und Request-Metadaten.

## 6. Speicherdauer

**[Pro Datenkategorie Frist oder nachvollziehbare Kriterien
eintragen; auch Backups und Dienstleister berücksichtigen.]**

## 7. Betroffenenrechte

Je nach gesetzlichen Voraussetzungen bestehen Rechte auf
Auskunft, Berichtigung, Löschung, Einschränkung, Datenübertragbarkeit
und Widerspruch. **[Zuständige Kontaktstelle und Verfahren angeben.]**

## 8. Beschwerderecht

Es besteht ein Beschwerderecht bei einer zuständigen
Datenschutzaufsichtsbehörde. **[Gegebenenfalls konkrete Behörde
für den tatsächlichen Verantwortlichen ergänzen.]**

## 9. Cookies, Analytics und externe Ressourcen

**[Tatsächlich eingesetzte Cookies, Local Storage, Analytics,
CDNs, eingebettete Inhalte und sonstige Dienste prüfen.]**

Stand des Repository-Codes, der eine eigene Prüfung des real
ausgelieferten Angebots nicht ersetzt:

- Es gibt kein projekteigenes Analytics-Skript. Die Firebase-Konfiguration
  enthält eine `measurementId`, das Analytics-SDK wird aber nicht geladen.
- **Google AdSense** wird auf allen Seiten geladen und kann Cookies bzw.
  ähnliche Kennungen setzen und Nutzungsdaten verarbeiten. Ob und wie
  eine Einwilligung eingeholt wird, ist **[eintragen]**.
- **Firebase Authentication** speichert Anmeldetoken im Browser
  (IndexedDB/LocalStorage), solange Nutzer angemeldet sind.
- Die Konto-Seite speichert Fortschritt, Scan-Profile und Einstellungen
  im LocalStorage (`mforce_tutorial_progress:<uid>`,
  `mforce_scan_profiles:<uid>`, `mforce_settings:<uid>`); diese Daten
  verlassen den Browser nicht durch den Projektcode.
- Eine technische Übersicht für Besucher bietet `web/html/datenschutz.html`;
  sie ist keine Datenschutzerklärung im Sinne der Art. 13/14 DSGVO.

## 10. Aktualisierung

- Gültig ab: **[eintragen]**
- Letzte fachliche und rechtliche Prüfung: **[eintragen]**
- Kontakt für Datenschutzanfragen: **[eintragen]**

**Freigabe vor Veröffentlichung erforderlich.** Diese Vorlage
ist weder eine fertige Art.-13/14-Information noch ein
Datenschutz-Zertifikat.
