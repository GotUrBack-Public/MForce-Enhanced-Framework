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

In src/local_health mit dem eingerichteten Python zuerst test_menu.py und dann test_local.py ausführen. Der Menütest erfasst den Browseraufruf mit einem Testprogramm. test_local.py startet zwei lokale Prozesse nacheinander mit einem temporären HOME, führt 101 Audits aus und prüft Zugriff, Ergebnisse und Aufbewahrung. Es benötigt die exakt angegebenen Paketversionen. Die bestehenden Nutzerdaten bleiben unberührt.

Getestet wurde der Server mit Python 3.12 unter Linux und bereits installierten Abhängigkeiten. Frische Installation aus dem Paketindex, Browserdarstellung, PDF-Ausgabe und Termux sind noch nicht verifiziert. Vor produktiver Nutzung auf dem Zielgerät Installation, Berechtigungen, Berichtsexport, Wiederanlauf und Datensicherung prüfen. Keine Freigabe für Mehrbenutzerbetrieb.
