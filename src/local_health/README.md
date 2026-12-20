# MForce Local — Selbsttest

Im Tool Manager „Local dashboard“ auswählen und Enter drücken. Das Dashboard prüft seine eigene Installation. Es führt keine externen Tools aus.

## Start

Als normaler Benutzer mit Python 3.11+ und SQLite starten. Falls die Paketversionen fehlen oder abweichen, richtet der Menüpunkt automatisch eine virtuelle Umgebung in ~/.mforce-local/venv ein. Dafür sind venv, pip und Zugang zur Paketquelle erforderlich. Die erste Einrichtung kann etwas dauern.

Das Menü wählt einen freien lokalen Port und versucht, den Browser zu öffnen. Falls kein Browser startet, den privaten Link aus dem Terminal auf demselben Gerät öffnen. Enter im Terminal beendet den Dienst und führt zurück zum Menü. Das Schließen des Browser-Tabs allein beendet den Dienst nicht.

Einen aktuellen Browser mit JavaScript und Sitzungsspeicher verwenden. Den Link vertraulich behandeln, weder teilen noch in Screenshots zeigen. Wer den Schlüssel besitzt und den lokalen Dienst erreicht, kann Berichte lesen und Selbsttests starten. Der Schlüssel bleibt im Sitzungsspeicher des Tabs und wird bei jedem Serverstart neu erzeugt. Nach einem Neustart den neuen Link verwenden. Keine Portweiterleitung, kein öffentlicher Betrieb.

## Bedienung

Über „Neuer Audit“ Prüfungen wählen und starten. Das Protokoll zeigt echte Ereignisse. Kurze Prüfungen können bereits vor einem möglichen Abbruch beendet sein. Abbrechen beendet die Übertragung, bereits gespeicherte Ergebnisse bleiben bestehen. Bei Verbindungsabbruch die Seite neu laden, um den gespeicherten Stand zu sehen. Für PDF den Druckdialog des Browsers verwenden. JSON wird direkt im Browser erzeugt.

- Dateiintegrität vergleicht die fünf Programmdateien mit manifest.json. Das lokale Manifest ist keine unabhängige Signatur und belegt keine Herkunft.
- Paketversionen vergleicht installierte Versionen mit requirements.txt. Der Abgleich enthält keine CVE-Bewertung.
- Zugriffsrechte prüft Eigentümer und POSIX-Rechte des Berichtsordners und der Datenbank. Bei unzulässigen Rechten verweigert die Anwendung den Zugriff.
- Datenbank führt SQLite quick_check aus. Das ersetzt keine Datensicherung.

In ~/.mforce-local/reports.sqlite3 bleiben die letzten 100 abgeschlossenen Berichte mit Zeitangaben, Paketversionen und Prüfergebnissen lokal und unverschlüsselt gespeichert. Exportierte Kopien separat verwalten. Für einen vollständigen Reset nach dem Beenden den Ordner bei Bedarf sichern und anschließend entfernen.

## Verifikation und Grenzen

Die Tests liegen in `src/local_health/tests/` und verwenden nur die Standardbibliothek plus die Pakete aus requirements.txt. Vom Repository-Wurzelverzeichnis aus als normaler Benutzer mit dem eingerichteten Python ausführen:

```bash
python3 -m unittest discover -s src/local_health/tests -v
```

- `test_manifest.py` prüft ohne Server, ob manifest.json zu den fünf Programmdateien passt, ob open.sh ausführbar ist und ob die Tests ausschließlich 127.0.0.1 ansprechen.
- `test_api.py` startet den Server mit einem temporären HOME und prüft Schlüssel, Host- und Origin-Prüfung, Sicherheits-Header, ungültige Prüfauswahl, gespeicherte Berichte, private Dateirechte und die Aufbewahrung der letzten 100 Berichte über einen Neustart hinweg.
- `test_launcher.py` startet den echten Menüstart open.sh, fängt den Browseraufruf mit einem Testprogramm ab und prüft, dass Enter den Dienst beendet.

Ohne starlette/uvicorn oder bei Ausführung als root werden die Server-Tests übersprungen; die statischen Prüfungen laufen trotzdem. Die bestehenden Nutzerdaten bleiben unberührt. In GitHub Actions führt der Workflow „Local dashboard checks“ alle Tests mit den exakt angegebenen Paketversionen aus.

Nach einer beabsichtigten Änderung an einer der gehashten Dateien (zum Beispiel einer neuen Paketversion in requirements.txt) das Manifest neu erzeugen und gemeinsam mit der Änderung einreichen:

```bash
python3 src/local_health/tools/update_manifest.py --write
```

Ohne `--write` meldet das Werkzeug nur Abweichungen. Das Manifest belegt weiterhin keine Herkunft, sondern nur den Abgleich mit dem eingereichten Stand.

Getestet wurde der Server mit Python 3.11 und 3.13 unter Linux. Browserdarstellung, PDF-Ausgabe und Termux sind noch nicht automatisiert verifiziert. Vor produktiver Nutzung auf dem Zielgerät Installation, Berechtigungen, Berichtsexport, Wiederanlauf und Datensicherung prüfen. Keine Freigabe für Mehrbenutzerbetrieb.
